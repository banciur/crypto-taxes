import json
from pathlib import Path
from uuid import uuid4

from db.asset_catalog.migration_groups import migration_group_seeds
from db.asset_catalog.repository import AssetCatalogRepository
from domain.assets import Asset, ContractAddress, EvmRepresentation
from domain.ledger import AssetId, Location

CONTRACT = "0x5555555555555555555555555555555555555555"
MIXED_CASE_CONTRACT = "0x6666666666666666666666666666666666AbCdEf"


def _write_group(path: Path, symbol: str, contracts: list[tuple[Location, str]]) -> Path:
    path.write_text(json.dumps([{"symbol": symbol, "contracts": contracts}]))
    return path


def test_group_is_seeded_as_one_asset_on_every_run(tmp_path: Path, asset_catalog: AssetCatalogRepository) -> None:
    symbol = "FOO"
    contracts = [(Location.ETHEREUM, CONTRACT), (Location.BASE, MIXED_CASE_CONTRACT)]
    path = _write_group(tmp_path / "groups.json", symbol, contracts)

    asset_catalog.seed(migration_group_seeds(asset_catalog, path))
    asset_catalog.seed(migration_group_seeds(asset_catalog, path))

    assets = {asset_catalog.find(location, contract.lower()) for location, contract in contracts}
    assert len(assets) == 1
    asset = assets.pop()
    assert asset is not None
    assert (asset.symbol, asset.is_spam) == (symbol, False)


def test_group_joins_asset_of_stored_contract(tmp_path: Path, asset_catalog: AssetCatalogRepository) -> None:
    stored = Asset(id=AssetId(uuid4()), symbol="Foo", is_spam=False)
    asset_catalog.create(
        stored,
        EvmRepresentation(asset_id=stored.id, location=Location.ETHEREUM, contract_address=ContractAddress(CONTRACT)),
    )
    path = _write_group(
        tmp_path / "groups.json", "FOO", [(Location.ETHEREUM, CONTRACT), (Location.BASE, MIXED_CASE_CONTRACT)]
    )

    asset_catalog.seed(migration_group_seeds(asset_catalog, path))

    assert asset_catalog.find(Location.BASE, MIXED_CASE_CONTRACT.lower()) == stored
