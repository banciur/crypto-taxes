# TEMP(asset-catalog): migration-only joins of contracts that are one asset but are not in the seed. Each group is
# seeded as one asset, reusing the asset of an already stored contract. Removed when the asset catalog migration is
# over.
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from pydantic import StringConstraints, TypeAdapter

from db.asset_catalog.repository import AssetCatalogRepository, AssetSeed
from domain.assets import Asset, ContractAddress, EvmRepresentation
from domain.ledger import AssetId, Location
from pydantic_base import StrictBaseModel


class MigrationGroup(StrictBaseModel):
    symbol: str
    contracts: tuple[tuple[Location, Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True)]], ...]


def migration_group_seeds(catalog: AssetCatalogRepository, path: Path) -> list[AssetSeed]:
    seeds = []
    for group in TypeAdapter(list[MigrationGroup]).validate_json(path.read_text()):
        stored = next(
            (
                asset
                for location, contract in group.contracts
                if (asset := catalog.find(location, contract)) is not None
            ),
            None,
        )
        asset = stored or Asset(id=AssetId(uuid4()), symbol=group.symbol, is_spam=False)
        seeds.append(
            AssetSeed(
                asset=asset,
                representations=tuple(
                    EvmRepresentation(asset_id=asset.id, location=location, contract_address=ContractAddress(contract))
                    for location, contract in group.contracts
                ),
            )
        )
    return seeds
