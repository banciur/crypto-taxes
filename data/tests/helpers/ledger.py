from decimal import Decimal

from domain.ledger import AccountChainId, AssetId, EventOrigin, LedgerLeg, Location
from tests.constants import BASE_WALLET, ETH


def make_origin(external_id: str, *, location: Location = Location.ETHEREUM) -> EventOrigin:
    return EventOrigin(location=location, external_id=external_id)


def make_leg(
    *,
    quantity: Decimal,
    asset_id: AssetId = ETH,
    account_chain_id: AccountChainId = BASE_WALLET,
    is_fee: bool = False,
) -> LedgerLeg:
    return LedgerLeg(
        asset_id=asset_id,
        quantity=quantity,
        account_chain_id=account_chain_id,
        is_fee=is_fee,
    )
