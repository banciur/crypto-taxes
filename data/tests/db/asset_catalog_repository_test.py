from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db.asset_catalog.repository import (
    AmbiguousAssetSymbolError,
    AssetCatalogRepository,
    AssetOrm,
    AssetRepresentationOrm,
    AssetSeed,
    AssetSeedConflictError,
)
from domain.assets import Asset, ContractAddress, EvmRepresentation, ExchangeRepresentation
from domain.ledger import AssetId, Location

USDC_CONTRACT = ContractAddress("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48")


def _asset(symbol: str, *, is_spam: bool = False) -> Asset:
    return Asset(id=AssetId(uuid4()), symbol=symbol, is_spam=is_spam)


def _evm(
    asset: Asset, location: Location = Location.ETHEREUM, contract_address: ContractAddress | None = None
) -> EvmRepresentation:
    return EvmRepresentation(asset_id=asset.id, location=location, contract_address=contract_address)


def _exchange(asset: Asset, code: str, location: Location = Location.KRAKEN) -> ExchangeRepresentation:
    return ExchangeRepresentation(asset_id=asset.id, location=location, code=code)


@pytest.fixture()
def repo(various_persistent_session: Session) -> AssetCatalogRepository:
    return AssetCatalogRepository(various_persistent_session)


def test_find_by_contract(repo: AssetCatalogRepository) -> None:
    usdc = _asset("USDC")
    representation = _evm(usdc, contract_address=USDC_CONTRACT)

    repo.create(usdc, representation)

    assert repo.get(usdc.id) == usdc
    assert repo.find(representation.location, USDC_CONTRACT) == usdc
    assert repo.find(Location.BASE, USDC_CONTRACT) is None
    assert repo.find(representation.location, None) is None
    assert repo.get(AssetId(uuid4())) is None


def test_find_native(repo: AssetCatalogRepository) -> None:
    eth = _asset("ETH")
    repo.create(eth, _evm(eth, Location.ARBITRUM))

    assert repo.find(Location.ARBITRUM, None) == eth
    assert repo.find(Location.ETHEREUM, None) is None


def test_find_by_exchange_code(repo: AssetCatalogRepository) -> None:
    btc = _asset("BTC")
    representation = _exchange(btc, "XXBT")
    repo.create(btc, representation)

    assert repo.find(representation.location, representation.code) == btc
    assert repo.find(Location.COINBASE, representation.code) is None


def test_resolve_uses_stored_representation(repo: AssetCatalogRepository) -> None:
    eth = _asset("ETH")
    representation = _exchange(eth, "XETH")
    repo.create(eth, representation)

    assert (
        repo.resolve(
            location=representation.location, external_id=representation.code, symbol=eth.symbol, is_spam=False
        )
        == eth.id
    )


def test_resolve_joins_asset_by_symbol(repo: AssetCatalogRepository) -> None:
    eth = _asset("ETH")
    repo.create(eth, _exchange(eth, eth.symbol, Location.KRAKEN))

    assert repo.resolve(location=Location.COINBASE, external_id=eth.symbol, symbol=eth.symbol, is_spam=False) == eth.id
    assert repo.find(Location.COINBASE, eth.symbol) == eth


def test_resolve_never_joins_token_by_symbol(repo: AssetCatalogRepository) -> None:
    usdc = _asset("USDC")
    repo.create(usdc, _exchange(usdc, usdc.symbol, Location.COINBASE))

    asset_id = repo.resolve(location=Location.ETHEREUM, external_id=USDC_CONTRACT, symbol=usdc.symbol, is_spam=False)

    assert repo.get(asset_id) == Asset(id=asset_id, symbol=usdc.symbol, is_spam=False)
    assert asset_id != usdc.id


def test_resolve_joins_symbol_ignoring_case(repo: AssetCatalogRepository) -> None:
    cbeth = _asset("cbETH")
    repo.create(cbeth, _evm(cbeth, contract_address=USDC_CONTRACT))

    assert (
        repo.resolve(
            location=Location.COINBASE, external_id=cbeth.symbol.upper(), symbol=cbeth.symbol.upper(), is_spam=False
        )
        == cbeth.id
    )


def test_resolve_joins_asset_without_representations(repo: AssetCatalogRepository) -> None:
    usd = _asset("USD")
    repo.seed([AssetSeed(asset=usd, representations=())])

    assert repo.resolve(location=Location.KRAKEN, external_id=usd.symbol, symbol=usd.symbol, is_spam=False) == usd.id


def test_resolve_skips_spam_assets(repo: AssetCatalogRepository) -> None:
    spam = _asset("FOO", is_spam=True)
    repo.create(spam, _evm(spam, contract_address=USDC_CONTRACT))

    asset_id = repo.resolve(location=Location.COINBASE, external_id=spam.symbol, symbol=spam.symbol, is_spam=False)

    assert asset_id != spam.id
    assert repo.get(asset_id) == Asset(id=asset_id, symbol=spam.symbol, is_spam=False)


def test_resolve_creates_missing_asset(repo: AssetCatalogRepository) -> None:
    code = "NEW"

    asset_id = repo.resolve(location=Location.KRAKEN, external_id=code, symbol=code, is_spam=False)

    assert repo.get(asset_id) == Asset(id=asset_id, symbol=code, is_spam=False)
    assert repo.resolve(location=Location.KRAKEN, external_id=code, symbol=code, is_spam=False) == asset_id


def test_resolve_creates_spam_asset_for_source_spam(repo: AssetCatalogRepository) -> None:
    symbol = "USDC"

    asset_id = repo.resolve(location=Location.ETHEREUM, external_id=USDC_CONTRACT, symbol=symbol, is_spam=True)

    assert repo.get(asset_id) == Asset(id=asset_id, symbol=symbol, is_spam=True)


def test_resolve_stops_on_several_symbol_matches(repo: AssetCatalogRepository) -> None:
    first = _asset("FOO")
    second = _asset(first.symbol)
    repo.create(first, _exchange(first, "FOO1"))
    repo.create(second, _exchange(second, "FOO2"))

    with pytest.raises(AmbiguousAssetSymbolError) as error:
        repo.resolve(location=Location.COINBASE, external_id=first.symbol, symbol=first.symbol, is_spam=False)

    assert all(str(asset.id) in str(error.value) for asset in (first, second))


def test_list_returns_assets_with_representations(repo: AssetCatalogRepository) -> None:
    eth = _asset("ETH")
    usdc = _asset("USDC")
    eth_mainnet = _evm(eth)
    eth_base = _evm(eth, Location.BASE)
    eth_kraken = _exchange(eth, "XETH")
    usdc_mainnet = _evm(usdc, contract_address=USDC_CONTRACT)
    repo.seed(
        [
            AssetSeed(asset=usdc, representations=(usdc_mainnet,)),
            AssetSeed(asset=eth, representations=(eth_mainnet, eth_base, eth_kraken)),
        ]
    )

    listed = repo.list()

    assert [(asset, set(representations)) for asset, representations in listed] == [
        (eth, {eth_mainnet, eth_base, eth_kraken}),
        (usdc, {usdc_mainnet}),
    ]


def test_set_spam(repo: AssetCatalogRepository) -> None:
    token = _asset("TKN")
    repo.create(token, _evm(token, contract_address=USDC_CONTRACT))

    repo.set_spam(token.id, True)

    assert repo.get(token.id) == token.model_copy(update={"is_spam": True})


def test_contract_is_unique_per_location(various_persistent_session: Session, repo: AssetCatalogRepository) -> None:
    first = _asset("USDC")
    second = _asset("USDC")
    repo.create(first, _evm(first, contract_address=USDC_CONTRACT))

    with pytest.raises(IntegrityError):
        repo.create(second, _evm(second, contract_address=USDC_CONTRACT))
    various_persistent_session.rollback()

    repo.create(second, _evm(second, Location.BASE, USDC_CONTRACT))
    assert repo.find(Location.BASE, USDC_CONTRACT) == second


def test_one_native_representation_per_location(
    various_persistent_session: Session, repo: AssetCatalogRepository
) -> None:
    first = _asset("ETH")
    second = _asset("ETH")
    repo.create(first, _evm(first))

    with pytest.raises(IntegrityError):
        repo.create(second, _evm(second))
    various_persistent_session.rollback()

    repo.create(second, _evm(second, Location.BASE))
    assert repo.find(Location.BASE, None) == second


def test_exchange_code_is_unique_per_location(
    various_persistent_session: Session, repo: AssetCatalogRepository
) -> None:
    first = _asset("BTC")
    second = _asset("BTC")
    code = "XXBT"
    repo.create(first, _exchange(first, code))

    with pytest.raises(IntegrityError):
        repo.create(second, _exchange(second, code))
    various_persistent_session.rollback()

    repo.create(second, _exchange(second, code, Location.COINBASE))
    assert repo.find(Location.COINBASE, code) == second


def test_repeated_seeding_inserts_missing_rows_only(
    various_persistent_session: Session, repo: AssetCatalogRepository
) -> None:
    eth = _asset("ETH")
    usdc = _asset("USDC")
    eth_seed = AssetSeed(asset=eth, representations=(_evm(eth), _exchange(eth, "ETH", Location.COINBASE)))
    usdc_seed = AssetSeed(asset=usdc, representations=(_evm(usdc, contract_address=USDC_CONTRACT),))
    repo.seed([eth_seed])

    repo.seed([eth_seed, usdc_seed])

    assert [asset for asset, _ in repo.list()] == [eth, usdc]
    assert various_persistent_session.query(AssetRepresentationOrm).count() == len(eth_seed.representations) + len(
        usdc_seed.representations
    )


def test_seed_keeps_operator_changes_to_existing_assets(
    various_persistent_session: Session, repo: AssetCatalogRepository
) -> None:
    eth = _asset("ETH")
    seed = AssetSeed(asset=eth, representations=(_evm(eth),))
    repo.seed([seed])
    renamed = eth.model_copy(update={"symbol": "ETHER"})
    various_persistent_session.get_one(AssetOrm, eth.id).symbol = renamed.symbol
    various_persistent_session.commit()

    repo.seed([seed])

    assert repo.get(eth.id) == renamed


def test_seed_conflict_stops_and_writes_nothing(repo: AssetCatalogRepository) -> None:
    imported = _asset("USDC")
    repo.create(imported, _evm(imported, contract_address=USDC_CONTRACT))
    seeded = _asset("USDC")
    other = _asset("ETH")

    with pytest.raises(AssetSeedConflictError, match=str(imported.id)):
        repo.seed(
            [
                AssetSeed(asset=other, representations=(_evm(other, Location.BASE),)),
                AssetSeed(asset=seeded, representations=(_evm(seeded, contract_address=USDC_CONTRACT),)),
            ]
        )

    assert [asset for asset, _ in repo.list()] == [imported]


def test_seed_exchange_code_conflict_stops(repo: AssetCatalogRepository) -> None:
    first = _asset("BTC")
    second = _asset("BTC")
    code = "XXBT"
    repo.seed([AssetSeed(asset=first, representations=(_exchange(first, code),))])

    with pytest.raises(AssetSeedConflictError, match=code):
        repo.seed([AssetSeed(asset=second, representations=(_exchange(second, code),))])


def test_seed_rejects_representation_of_another_asset() -> None:
    eth = _asset("ETH")

    with pytest.raises(ValidationError):
        AssetSeed(asset=eth, representations=(_evm(_asset("WETH")),))


def test_representation_location_must_match_its_kind() -> None:
    asset = _asset("BTC")

    with pytest.raises(ValidationError):
        _evm(asset, Location.KRAKEN)
    with pytest.raises(ValidationError):
        _exchange(asset, "XXBT", Location.ETHEREUM)
