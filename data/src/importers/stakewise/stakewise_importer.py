from collections.abc import Iterable
from csv import DictReader
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from accounts import account_chain_id_for
from db.asset_catalog import seed
from domain.ledger import AssetId, EventOrigin, LedgerEvent, LedgerLeg, Location, WalletAddress

STAKEWISE_INGESTION_SOURCE = "stakewise_rewards_csv"
STAKEWISE_EVENT_NOTE = "staking - StakeWise"

_REWARD_ASSETS = {
    "rETH2": seed.RETH2.asset.id,
    "ETH": seed.ETH.asset.id,
}


@dataclass(frozen=True)
class _StakewiseRewardRow:
    timestamp: datetime
    asset_id: AssetId
    quantity: Decimal
    external_id: str


@dataclass(frozen=True)
class _StakewiseSourceBatch:
    path: Path
    rows: tuple[_StakewiseRewardRow, ...]
    span_days: int


def _extract_reward_column(fieldnames: list[str]) -> str:
    reward_columns = [name for name in fieldnames if name.startswith("Reward (") and name != "Reward (USD)"]
    if len(reward_columns) != 1:
        raise ValueError(f"Stakewise CSV must contain exactly one non-USD reward column, got {reward_columns}")
    return reward_columns[0]


def _extract_date_column(fieldnames: list[str]) -> str:
    date_columns = [name for name in fieldnames if name.startswith("Date (")]
    if len(date_columns) != 1:
        raise ValueError(f"Stakewise CSV must contain exactly one date column, got {date_columns}")
    return date_columns[0]


def _parse_reward_code(column_name: str) -> str:
    code = column_name[len("Reward (") : -1]
    if not column_name.endswith(")") or code not in _REWARD_ASSETS:
        raise ValueError(f"Unsupported Stakewise reward column {column_name}")
    return code


def _parse_timestamp(raw_value: str, *, date_column: str) -> datetime:
    if date_column == "Date (MM/DD/YYYY)":
        parsed = datetime.strptime(raw_value, "%m/%d/%Y")
        return parsed.replace(tzinfo=UTC)
    if date_column == "Date (YYYY-MM-DD)":
        return datetime.strptime(raw_value, "%Y-%m-%d %H:%M UTC").replace(tzinfo=UTC)
    raise ValueError(f"Unsupported Stakewise date column {date_column}")


def _build_external_id(*, timestamp: datetime, code: str) -> str:
    return f"reward:{timestamp.date().isoformat()}:{code}"


class StakewiseImporter:
    def __init__(self, source_paths: Iterable[str | Path], *, wallet_address: str | WalletAddress) -> None:
        self._source_paths = tuple(Path(path) for path in source_paths)
        self._account_chain_id = account_chain_id_for(
            location=Location.ETHEREUM,
            address=WalletAddress(wallet_address),
        )

    def load_events(self) -> list[LedgerEvent]:
        merged_rows: dict[str, _StakewiseRewardRow] = {}
        for batch in sorted(self._read_batches(), key=lambda item: (item.span_days, len(item.rows), item.path.name)):
            for row in batch.rows:
                merged_rows[row.external_id] = row

        events = [
            LedgerEvent(
                timestamp=row.timestamp,
                event_origin=EventOrigin(location=Location.ETHEREUM, external_id=row.external_id),
                ingestion=STAKEWISE_INGESTION_SOURCE,
                note=STAKEWISE_EVENT_NOTE,
                legs=[
                    LedgerLeg(
                        asset_id=row.asset_id,
                        quantity=row.quantity,
                        account_chain_id=self._account_chain_id,
                    )
                ],
            )
            for row in merged_rows.values()
            if row.quantity != 0
        ]
        events.sort(key=lambda event: (event.timestamp, event.event_origin.external_id))
        return events

    def _read_batches(self) -> list[_StakewiseSourceBatch]:
        return [self._read_batch(path) for path in self._source_paths]

    def _read_batch(self, path: Path) -> _StakewiseSourceBatch:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = DictReader(handle)
            fieldnames = list(reader.fieldnames or [])
            reward_column = _extract_reward_column(fieldnames)
            date_column = _extract_date_column(fieldnames)
            code = _parse_reward_code(reward_column)

            parsed_rows: list[_StakewiseRewardRow] = []
            for raw_row in reader:
                timestamp = _parse_timestamp(raw_row[date_column], date_column=date_column)
                parsed_rows.append(
                    _StakewiseRewardRow(
                        timestamp=timestamp,
                        asset_id=_REWARD_ASSETS[code],
                        quantity=Decimal(raw_row[reward_column]),
                        external_id=_build_external_id(timestamp=timestamp, code=code),
                    )
                )
            rows = tuple(parsed_rows)

        if not rows:
            return _StakewiseSourceBatch(path=path, rows=rows, span_days=0)

        timestamps = [row.timestamp for row in rows]
        span_days = (max(timestamps).date() - min(timestamps).date()).days + 1
        return _StakewiseSourceBatch(path=path, rows=rows, span_days=span_days)
