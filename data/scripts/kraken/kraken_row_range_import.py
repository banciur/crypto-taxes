# flake8: noqa: E402
# uv run scripts/kraken/kraken_row_range_import.py 10 25 --csv artifacts/kraken-ledger.csv
import argparse
import sys
from collections.abc import Iterable
from csv import DictReader
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = PROJECT_ROOT.parent
ARTIFACTS_DIR = REPO_ROOT / "artifacts"
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from in_memory_catalog import in_memory_catalog

from db.asset_catalog.repository import AssetCatalogRepository
from domain.ledger import LedgerEvent
from importers.kraken.kraken_importer import KrakenImporter, KrakenLedgerEntry


def _load_rows(csv_path: Path, start_row: int, end_row: int) -> list[tuple[int, KrakenLedgerEntry]]:
    selected: list[tuple[int, KrakenLedgerEntry]] = []
    with csv_path.open(encoding="utf-8") as handle:
        reader = DictReader(handle)
        for row_number, row in enumerate(reader, start=1):
            if row_number < start_row:
                continue
            if row_number > end_row:
                break
            selected.append((row_number, KrakenLedgerEntry.model_validate(row)))
    return selected


def _format_event(event: LedgerEvent, refid: str, row_numbers: list[int], catalog: AssetCatalogRepository) -> str:
    rows = ", ".join(str(number) for number in row_numbers) or "n/a"
    header = [
        f"refid={refid}",
        f"rows={rows}",
        f"origin={event.event_origin.location.value}/{event.event_origin.external_id}",
        f"timestamp={event.timestamp.isoformat()}",
    ]
    lines = [" | ".join(header)]
    for leg in event.legs:
        asset = catalog.get(leg.asset_id)
        assert asset is not None
        lines.append(
            f"    asset={asset.symbol:<8} qty={leg.quantity} account={leg.account_chain_id}",
        )
    return "\n".join(lines)


def run(csv_path: Path, start_row: int, end_row: int) -> None:
    if start_row < 1:
        raise ValueError("start_row must be >= 1")
    if end_row < start_row:
        raise ValueError("end_row must be >= start_row")

    rows = _load_rows(csv_path, start_row, end_row)
    if not rows:
        print(f"No ledger rows found in range {start_row}-{end_row}.")
        return

    catalog = in_memory_catalog()
    importer = KrakenImporter(str(csv_path), catalog)

    entries = [entry for _, entry in rows]
    importer._resolve_assets(entries)
    row_numbers_by_txid = {entry.txid: row_number for row_number, entry in rows}
    preprocessed = importer._preprocess_entries(entries)
    if not preprocessed:
        print("Selected rows did not yield any entries after preprocessing.")
        return

    groups = importer._group_by_refid(preprocessed)
    ordered = sorted(groups.items(), key=lambda pair: min(entry.time for entry in pair[1]))

    produced_events = 0
    skipped_groups = 0
    failed_groups = 0

    print(
        f"Processing rows {start_row}-{end_row} ({len(rows)} source rows, "
        f"{len(preprocessed)} entries after preprocessing)",
    )

    for refid, group_entries in ordered:
        group_row_numbers = sorted(
            row_number for entry in group_entries if (row_number := row_numbers_by_txid.get(entry.txid)) is not None
        )
        try:
            event = importer._build_event(group_entries)
        except Exception as exc:  # noqa: BLE001
            failed_groups += 1
            print(f"[refid={refid}] ERROR: {type(exc).__name__}: {exc}")
            continue
        if event is None:
            skipped_groups += 1
            print(f"[refid={refid}] Skipped (importer returned None).")
            continue
        produced_events += 1
        print()
        print(_format_event(event, refid, [number for number in group_row_numbers if number is not None], catalog))

    print()
    print(
        f"Completed. Events: {produced_events}, skipped groups: {skipped_groups}, errors: {failed_groups}",
    )


def main(argv: Iterable[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Feed a row range from the Kraken ledger CSV into the importer and display the resulting events. "
            "Row numbers are 1-based and count data rows (header excluded)."
        ),
    )
    parser.add_argument("start_row", type=int, help="First CSV row to include (1-based).")
    parser.add_argument("end_row", type=int, help="Last CSV row to include (1-based, inclusive).")
    parser.add_argument(
        "--csv",
        type=Path,
        default=ARTIFACTS_DIR / "kraken-ledger.csv",
        help="Path to the Kraken ledger CSV (default: artifacts/kraken-ledger.csv).",
    )
    args = parser.parse_args(argv)
    run(args.csv, args.start_row, args.end_row)


if __name__ == "__main__":
    main()
