from uuid import UUID

from db.asset_catalog.repository import AssetSeed
from domain.assets import Asset
from domain.ledger import AssetId


def _seed(asset_id: str, symbol: str) -> AssetSeed:
    return AssetSeed(
        asset=Asset(id=AssetId(UUID(asset_id)), symbol=symbol, is_spam=False),
        representations=(),
    )


EUR = _seed("48606c67-705a-41e8-9499-d89ad54a83be", "EUR")
USD = _seed("e9309f05-fdc7-40f7-8e3b-c90f0dd5e0b8", "USD")
ETH = _seed("5fdd9917-e88a-46de-8576-938dc4571938", "ETH")
USDC = _seed("d55bb5e9-b203-4c0e-a618-ae34b57a3c20", "USDC")
USDT = _seed("970a641c-99c4-4b96-bf32-f23d58017f8f", "USDT")
DAI = _seed("1c04f51b-202f-4ae0-b11f-17185667a6ec", "DAI")

ASSET_SEEDS = (EUR, USD, ETH, USDC, USDT, DAI)
