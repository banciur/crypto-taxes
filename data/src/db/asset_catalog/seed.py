from collections.abc import Iterable
from uuid import UUID

from db.asset_catalog.repository import AssetSeed
from domain.assets import Asset, ContractAddress, EvmRepresentation
from domain.ledger import AssetId, Location


def _seed(asset_id: str, symbol: str, evm: Iterable[tuple[Location, str | None]] = ()) -> AssetSeed:
    asset = Asset(id=AssetId(UUID(asset_id)), symbol=symbol, is_spam=False)
    return AssetSeed(
        asset=asset,
        representations=tuple(
            EvmRepresentation(
                asset_id=asset.id,
                location=location,
                contract_address=None if contract is None else ContractAddress(contract),
            )
            for location, contract in evm
        ),
    )


EUR = _seed("48606c67-705a-41e8-9499-d89ad54a83be", "EUR")
USD = _seed("e9309f05-fdc7-40f7-8e3b-c90f0dd5e0b8", "USD")
ETH = _seed(
    "5fdd9917-e88a-46de-8576-938dc4571938",
    "ETH",
    [
        (Location.ETHEREUM, None),
        (Location.ARBITRUM, None),
        (Location.OPTIMISM, None),
        (Location.BASE, None),
    ],
)
WETH = _seed(
    "860892c5-d265-402c-87e8-e14ee18f7655",
    "WETH",
    [
        (Location.ETHEREUM, "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"),
        (Location.ARBITRUM, "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"),
        (Location.OPTIMISM, "0x4200000000000000000000000000000000000006"),
        (Location.BASE, "0x4200000000000000000000000000000000000006"),
    ],
)
USDC = _seed(
    "d55bb5e9-b203-4c0e-a618-ae34b57a3c20",
    "USDC",
    [
        (Location.ETHEREUM, "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"),
        (Location.ARBITRUM, "0xaf88d065e77c8cc2239327c5edb3a432268e5831"),
        # Bridged USDC.e, replaced by the issuer's native USDC.
        (Location.ARBITRUM, "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8"),
        (Location.OPTIMISM, "0x0b2c639c533813f4aa9d7837caf62653d097ff85"),
        # Bridged USDC.e, replaced by the issuer's native USDC.
        (Location.OPTIMISM, "0x7f5c764cbc14f9669b88837ca1490cca17c31607"),
        (Location.BASE, "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"),
    ],
)
USDT = _seed(
    "970a641c-99c4-4b96-bf32-f23d58017f8f",
    "USDT",
    [
        (Location.ETHEREUM, "0xdac17f958d2ee523a2206206994597c13d831ec7"),
        (Location.ARBITRUM, "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9"),
        (Location.OPTIMISM, "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58"),
        (Location.BASE, "0xfde4c96c8593536e31f229ea8f37b2ada2699bb2"),
    ],
)
DAI = _seed(
    "1c04f51b-202f-4ae0-b11f-17185667a6ec",
    "DAI",
    [
        (Location.ETHEREUM, "0x6b175474e89094c44da98b954eedeac495271d0f"),
        (Location.ARBITRUM, "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1"),
        (Location.OPTIMISM, "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1"),
        (Location.BASE, "0x50c5725949a6f0c72e6c4a641f24049a917db0cb"),
    ],
)

STETH = _seed(
    "f94df3d4-fffd-4368-af1a-50e557649f16",
    "stETH",
    [(Location.ETHEREUM, "0xae7ab96520de3a18e5e111b5eaab095312d7fe84")],
)
RETH2 = _seed(
    "9bf59e2a-18a8-4526-b7a5-46decc9b50fa",
    "rETH2",
    [(Location.ETHEREUM, "0x20bc832ca081b91433ff6c17f85701b6e92486c5")],
)

ASSET_SEEDS = (EUR, USD, ETH, WETH, USDC, USDT, DAI, STETH, RETH2)
