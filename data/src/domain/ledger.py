from abc import ABC
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, NewType
from uuid import UUID, uuid4

from pydantic import Field, StringConstraints, field_validator

from errors import CryptoTaxesError
from pydantic_base import StrictBaseModel

AssetId = NewType("AssetId", UUID)
DisposalId = NewType("DisposalId", UUID)
LedgerEventId = NewType("LedgerEventId", UUID)
LegId = NewType("LegId", UUID)
LotId = NewType("LotId", UUID)
WalletAddress = NewType("WalletAddress", str)
AccountChainId = NewType("AccountChainId", str)


class Location(StrEnum):
    ETHEREUM = "ETHEREUM"
    ARBITRUM = "ARBITRUM"
    BASE = "BASE"
    OPTIMISM = "OPTIMISM"
    KRAKEN = "KRAKEN"
    COINBASE = "COINBASE"
    BINANCE = "BINANCE"
    INTERNAL = "INTERNAL"


EVM_LOCATIONS = frozenset({Location.ETHEREUM, Location.ARBITRUM, Location.BASE, Location.OPTIMISM})
EXCHANGE_LOCATIONS = frozenset({Location.KRAKEN, Location.COINBASE, Location.BINANCE})


class EventOrigin(StrictBaseModel):
    location: Location
    external_id: Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]

    def __str__(self) -> str:
        return f"{self.location.value}/{self.external_id}"


# TODO: Idea maybe this should be just a deterministic hash and stored further downstream
@dataclass(frozen=True, order=True)
class LegKey:
    account_chain_id: AccountChainId
    asset_id: AssetId
    is_fee: bool


@dataclass(frozen=True, order=True)
class EventLegRef:
    event_origin: EventOrigin
    leg_key: LegKey


class LedgerLeg(StrictBaseModel):
    """A single leg within an event.

    Quantity sign convention:
    - Positive quantity indicates an asset/position increase.
    - Negative quantity indicates an asset/position decrease.
    """

    id: LegId = LegId(Field(default_factory=uuid4))
    asset_id: AssetId
    quantity: Decimal
    account_chain_id: AccountChainId
    is_fee: bool = False

    @field_validator("quantity")
    @classmethod
    def _validate_quantity(cls, value: Decimal) -> Decimal:
        if value == 0:
            raise ValueError("LedgerLeg.quantity must be non-zero")
        return value

    @property
    def leg_key(self) -> LegKey:
        return LegKey(
            account_chain_id=self.account_chain_id,
            asset_id=self.asset_id,
            is_fee=self.is_fee,
        )


def duplicate_leg_keys(legs: Iterable[LedgerLeg]) -> tuple[LegKey, ...]:
    seen: set[LegKey] = set()
    duplicates: set[LegKey] = set()
    for leg in legs:
        key = leg.leg_key
        if key in seen:
            duplicates.add(key)
        else:
            seen.add(key)
    return tuple(sorted(duplicates))


# TODO: This here seems to complicated
class DuplicateLegIdentityError(CryptoTaxesError, ValueError):
    def __init__(self, duplicates: tuple[LegKey, ...]) -> None:
        self.duplicates = duplicates
        duplicates_summary = ", ".join(
            f"account={duplicate.account_chain_id} asset={duplicate.asset_id} is_fee={duplicate.is_fee}"
            for duplicate in duplicates
        )
        super().__init__(f"legs contain duplicate leg identities: {duplicates_summary}")


class AbstractEvent(StrictBaseModel, ABC):
    timestamp: datetime
    legs: list[LedgerLeg] = Field(min_length=1)

    @field_validator("legs")
    @classmethod
    def _validate_unique_leg_identity(cls, legs: list[LedgerLeg]) -> list[LedgerLeg]:
        duplicates = duplicate_leg_keys(legs)
        if duplicates:
            raise DuplicateLegIdentityError(duplicates)
        return legs


class LedgerEvent(AbstractEvent):
    id: LedgerEventId = LedgerEventId(Field(default_factory=uuid4))

    event_origin: EventOrigin
    ingestion: Annotated[str, Field(min_length=1)]
    note: Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)] | None = None
