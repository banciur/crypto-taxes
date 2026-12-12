from abc import ABC, abstractmethod
from typing import Annotated, NewType

from pydantic import StringConstraints, field_validator

from domain.ledger import EVM_LOCATIONS, EXCHANGE_LOCATIONS, AssetId, Location
from pydantic_base import StrictBaseModel

ContractAddress = NewType("ContractAddress", str)


class Asset(StrictBaseModel):
    id: AssetId
    symbol: str
    is_spam: bool


class AssetRepresentation(StrictBaseModel, ABC):
    asset_id: AssetId
    location: Location

    @property
    @abstractmethod
    def external_id(self) -> str | None: ...


class EvmRepresentation(AssetRepresentation):
    contract_address: (
        Annotated[ContractAddress, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1)] | None
    )

    @field_validator("location")
    @classmethod
    def _location_is_evm(cls, location: Location) -> Location:
        if location not in EVM_LOCATIONS:
            raise ValueError(f"{location} is not an EVM location")
        return location

    @property
    def external_id(self) -> str | None:
        return self.contract_address


class ExchangeRepresentation(AssetRepresentation):
    code: Annotated[str, StringConstraints(min_length=1)]

    @field_validator("location")
    @classmethod
    def _location_is_exchange(cls, location: Location) -> Location:
        if location not in EXCHANGE_LOCATIONS:
            raise ValueError(f"{location} is not an exchange location")
        return location

    @property
    def external_id(self) -> str:
        return self.code
