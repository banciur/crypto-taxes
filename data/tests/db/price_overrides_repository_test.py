from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db.price_overrides import PriceOverrideOrm, PriceOverrideRepository
from domain.ledger import AssetId, EventLocation
from domain.price_override import PriceOverrideDraft
from tests.constants import ETH, USDC
from tests.helpers.ledger import make_origin


def _draft(
    *,
    external_id: str = "0xaaa",
    location: EventLocation = EventLocation.ETHEREUM,
    asset_id: str = ETH,
    rate_eur: str = "1500",
    note: str | None = None,
) -> PriceOverrideDraft:
    return PriceOverrideDraft(
        event_origin=make_origin(external_id, location=location),
        asset_id=AssetId(asset_id),
        rate_eur=Decimal(rate_eur),
        note=note,
    )


@pytest.fixture()
def repo(various_persistent_session: Session) -> PriceOverrideRepository:
    return PriceOverrideRepository(various_persistent_session)


def test_create_round_trips_all_fields(repo: PriceOverrideRepository) -> None:
    origin = make_origin("0xaaa")
    rate_eur = Decimal("1234.56")
    note = "OTC deal"
    created = repo.create(_draft(external_id=origin.external_id, asset_id=ETH, rate_eur=str(rate_eur), note=note))

    listed = repo.list()

    assert len(listed) == 1
    override = listed[0]
    assert override.id == created.id
    assert override.asset_id == ETH
    assert override.rate_eur == rate_eur
    assert override.note == note
    assert override.event_origin == origin


def test_persists_internal_synthetic_origin(repo: PriceOverrideRepository) -> None:
    created = repo.create(_draft(external_id="correction-uuid", location=EventLocation.INTERNAL))

    assert repo.list()[0].event_origin == created.event_origin
    assert created.event_origin.location == EventLocation.INTERNAL


def test_multiple_overrides_may_share_an_event_origin(repo: PriceOverrideRepository) -> None:
    repo.create(_draft(external_id="0xshared", asset_id=ETH))
    repo.create(_draft(external_id="0xshared", asset_id=USDC, rate_eur="1"))

    assert {override.asset_id for override in repo.list()} == {ETH, USDC}


def test_rejects_a_second_override_for_the_same_origin_and_asset(repo: PriceOverrideRepository) -> None:
    repo.create(_draft(external_id="0xshared", asset_id=ETH, rate_eur="1500"))

    with pytest.raises(IntegrityError):
        repo.create(_draft(external_id="0xshared", asset_id=ETH, rate_eur="1600"))


def test_rates_by_origin_groups_by_event_origin_then_asset(repo: PriceOverrideRepository) -> None:
    eth_rate, usdc_rate = Decimal(1500), Decimal(1)
    priced, other = make_origin("0xpriced"), make_origin("0xother")
    repo.create(_draft(external_id=priced.external_id, asset_id=ETH, rate_eur=str(eth_rate)))
    repo.create(_draft(external_id=priced.external_id, asset_id=USDC, rate_eur=str(usdc_rate)))
    repo.create(_draft(external_id=other.external_id, asset_id=ETH, rate_eur=str(eth_rate)))

    assert repo.rates_by_origin() == {
        priced: {ETH: eth_rate, USDC: usdc_rate},
        other: {ETH: eth_rate},
    }


def test_delete_removes_override(
    various_persistent_session: Session,
    repo: PriceOverrideRepository,
) -> None:
    override = repo.create(_draft(external_id="0xaaa"))

    repo.delete(override.id)

    assert repo.list() == []
    assert various_persistent_session.get(PriceOverrideOrm, override.id) is None


def test_delete_unknown_id_is_a_noop(repo: PriceOverrideRepository) -> None:
    created = repo.create(_draft(external_id="0xaaa"))

    repo.delete(created.id)
    repo.delete(created.id)

    assert repo.list() == []
