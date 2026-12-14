import logging
from collections.abc import Iterable
from uuid import UUID, uuid4

from pydantic import model_validator
from sqlalchemy import Boolean, ForeignKey, Index, String, UniqueConstraint, Uuid, func, select, text
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from db.mixins import TimestampAuditMixin
from db.various_persistent import VariousPersistentBase
from domain.assets import (
    Asset,
    AssetRepresentation,
    ContractAddress,
    EvmRepresentation,
    ExchangeRepresentation,
)
from domain.ledger import EVM_LOCATIONS, EXCHANGE_LOCATIONS, AssetId, Location
from errors import CryptoTaxesError
from pydantic_base import StrictBaseModel

logger = logging.getLogger(__name__)


class AssetOrm(TimestampAuditMixin, VariousPersistentBase):
    __tablename__ = "assets"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    symbol: Mapped[str] = mapped_column(String, nullable=False)
    is_spam: Mapped[bool] = mapped_column(Boolean, nullable=False)

    representations: Mapped[list[AssetRepresentationOrm]] = relationship(lazy="selectin")


class AssetRepresentationOrm(TimestampAuditMixin, VariousPersistentBase):
    __tablename__ = "asset_representations"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    asset_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("assets.id"), nullable=False)
    location: Mapped[str] = mapped_column(String, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String, nullable=True)

    __table_args__ = (
        UniqueConstraint("location", "external_id", name="uq_asset_representations_location_external_id"),
        # SQLite treats NULLs as distinct in the constraint above, so one native coin per network needs its own index.
        Index(
            "uq_asset_representations_native_location",
            "location",
            unique=True,
            sqlite_where=text("external_id IS NULL"),
        ),
    )


class AssetSeed(StrictBaseModel):
    asset: Asset
    representations: tuple[AssetRepresentation, ...]

    @model_validator(mode="after")
    def _representations_belong_to_asset(self) -> AssetSeed:
        if any(representation.asset_id != self.asset.id for representation in self.representations):
            raise ValueError(f"AssetSeed {self.asset.symbol} has a representation of another asset")
        return self


class AssetSeedConflictError(CryptoTaxesError):
    pass


class AmbiguousAssetSymbolError(CryptoTaxesError):
    pass


class AssetCatalogRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, asset_id: AssetId) -> Asset | None:
        row = self._session.get(AssetOrm, asset_id)
        return None if row is None else self._to_domain(row)

    def find(self, location: Location, external_id: str | None) -> Asset | None:
        row = self._representation_row(location, external_id)
        return None if row is None else self.get(AssetId(row.asset_id))

    def resolve(self, *, location: Location, external_id: str, symbol: str, is_spam: bool) -> AssetId:
        representation = self._representation_row(location, external_id)
        if representation is not None:
            return AssetId(representation.asset_id)

        asset_id: AssetId | None = None
        if location in EXCHANGE_LOCATIONS and not is_spam:
            candidates = (
                self._session.execute(
                    select(AssetOrm).where(
                        func.upper(AssetOrm.symbol) == symbol.upper(),
                        AssetOrm.is_spam.is_(False),
                    )
                )
                .scalars()
                .all()
            )
            if len(candidates) > 1:
                raise AmbiguousAssetSymbolError(
                    f"{location.value}/{external_id} ({symbol}) matches several assets: "
                    + ", ".join(str(candidate.id) for candidate in candidates)
                )
            if candidates:
                asset_id = AssetId(candidates[0].id)
                logger.info("%s/%s joined asset %s by symbol %s", location.value, external_id, asset_id, symbol)
        if asset_id is None:
            asset_id = AssetId(uuid4())
            self._session.add(self._asset_row(Asset(id=asset_id, symbol=symbol, is_spam=is_spam)))
        self._session.add(AssetRepresentationOrm(asset_id=asset_id, location=location.value, external_id=external_id))
        self._session.commit()
        return asset_id

    def create(self, asset: Asset, representation: AssetRepresentation) -> None:
        self._session.add(self._asset_row(asset))
        self._session.add(self._representation_row_from_domain(representation))
        self._session.commit()

    def list(self) -> list[tuple[Asset, list[AssetRepresentation]]]:
        rows = self._session.execute(select(AssetOrm).order_by(AssetOrm.symbol, AssetOrm.id)).scalars().all()
        return [
            (
                self._to_domain(row),
                [self._representation_to_domain(representation) for representation in row.representations],
            )
            for row in rows
        ]

    def set_spam(self, asset_id: AssetId, is_spam: bool) -> None:
        self._session.get_one(AssetOrm, asset_id).is_spam = is_spam
        self._session.commit()

    def seed(self, seeds: Iterable[AssetSeed]) -> None:
        conflicts: list[str] = []
        for seed in seeds:
            if self._session.get(AssetOrm, seed.asset.id) is None:
                self._session.add(self._asset_row(seed.asset))

            for representation in seed.representations:
                existing = self._representation_row(representation.location, representation.external_id)
                if existing is None:
                    self._session.add(self._representation_row_from_domain(representation))
                elif existing.asset_id != seed.asset.id:
                    conflicts.append(
                        f"{representation.location.value}/{representation.external_id} "
                        f"of {seed.asset.symbol} ({seed.asset.id}) belongs to asset {existing.asset_id}"
                    )

        if conflicts:
            self._session.rollback()
            raise AssetSeedConflictError("Asset seed conflicts with the catalog:\n" + "\n".join(conflicts))
        self._session.commit()

    def _representation_row(self, location: Location, external_id: str | None) -> AssetRepresentationOrm | None:
        stmt = select(AssetRepresentationOrm).where(
            AssetRepresentationOrm.location == location.value,
            AssetRepresentationOrm.external_id.is_(None)
            if external_id is None
            else AssetRepresentationOrm.external_id == external_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    @staticmethod
    def _asset_row(asset: Asset) -> AssetOrm:
        return AssetOrm(id=asset.id, symbol=asset.symbol, is_spam=asset.is_spam)

    @staticmethod
    def _representation_row_from_domain(representation: AssetRepresentation) -> AssetRepresentationOrm:
        return AssetRepresentationOrm(
            asset_id=representation.asset_id,
            location=representation.location.value,
            external_id=representation.external_id,
        )

    @staticmethod
    def _representation_to_domain(row: AssetRepresentationOrm) -> AssetRepresentation:
        asset_id = AssetId(row.asset_id)
        location = Location(row.location)
        if location in EVM_LOCATIONS:
            contract_address = None if row.external_id is None else ContractAddress(row.external_id)
            return EvmRepresentation(asset_id=asset_id, location=location, contract_address=contract_address)
        assert row.external_id is not None
        return ExchangeRepresentation(asset_id=asset_id, location=location, code=row.external_id)

    @staticmethod
    def _to_domain(row: AssetOrm) -> Asset:
        return Asset(id=AssetId(row.id), symbol=row.symbol, is_spam=row.is_spam)
