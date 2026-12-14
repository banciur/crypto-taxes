import re
from csv import DictWriter
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from accounts import account_chain_id_for
from db.asset_catalog import seed
from domain.ledger import Location, WalletAddress
from importers.stakewise.stakewise_importer import StakewiseImporter

WALLET_ADDRESS = WalletAddress("0x6c1086c292a7e1fdf66c68776ea972038467a370")
V3_DATE_COLUMN = "Date (YYYY-MM-DD)"


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_importer_sets_stakewise_note_on_reward_events(tmp_path: Path) -> None:
    account_chain_id = account_chain_id_for(location=Location.ETHEREUM, address=WALLET_ADDRESS)
    reward = Decimal("0.123456789012345678")
    file = tmp_path / "Stakewise.csv"
    write_csv(file, [{"Reward (ETH)": str(reward), "Reward (USD)": "1.23", V3_DATE_COLUMN: "2024-12-29 12:27 UTC"}])

    event = StakewiseImporter([file], wallet_address=WALLET_ADDRESS).load_events()[0]

    assert event.timestamp == datetime(2024, 12, 29, 12, 27, tzinfo=UTC)
    assert event.event_origin.external_id == "reward:2024-12-29:ETH"
    assert event.ingestion == "stakewise_rewards_csv"
    assert event.note == "staking - StakeWise"
    assert len(event.legs) == 1
    leg = event.legs[0]
    assert leg.asset_id == seed.ETH.asset.id
    assert leg.quantity == reward
    assert leg.account_chain_id == account_chain_id


def test_importer_maps_v2_reward_column_to_reth2(tmp_path: Path) -> None:
    file = tmp_path / "Stakewise.csv"
    write_csv(file, [{"Reward (rETH2)": "0.001", "Reward (USD)": "1.23", "Date (MM/DD/YYYY)": "12/29/2022"}])

    event = StakewiseImporter([file], wallet_address=WALLET_ADDRESS).load_events()[0]

    assert event.event_origin.external_id == "reward:2022-12-29:rETH2"
    assert [leg.asset_id for leg in event.legs] == [seed.RETH2.asset.id]


def test_importer_raises_on_unknown_reward_column(tmp_path: Path) -> None:
    column = "Reward (osETH)"
    file = tmp_path / "Stakewise.csv"
    write_csv(file, [{column: "0.001", "Reward (USD)": "1.23", V3_DATE_COLUMN: "2024-12-29 12:27 UTC"}])

    with pytest.raises(ValueError, match=re.escape(column)):
        StakewiseImporter([file], wallet_address=WALLET_ADDRESS).load_events()
