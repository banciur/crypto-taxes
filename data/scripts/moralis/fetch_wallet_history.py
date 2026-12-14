# flake8: noqa: E402
import argparse
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = PROJECT_ROOT.parent
ARTIFACTS_DIR = REPO_ROOT / "artifacts"
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from accounts import AccountRegistry
from clients.moralis import MoralisClient
from config import ASSET_MIGRATION_GROUPS_PATH, TRANSACTIONS_CACHE_DB_PATH, VARIOUS_PERSISTENT_DB_PATH, config
from db.asset_catalog.migration_groups import migration_group_seeds
from db.asset_catalog.repository import AssetCatalogRepository
from db.asset_catalog.seed import ASSET_SEEDS
from db.ledger_corrections import LedgerCorrectionRepository
from db.session import init_db_session
from db.tx_cache_common import init_transactions_cache_db
from db.tx_cache_moralis import MoralisCacheRepository
from db.various_persistent import VariousPersistentBase
from importers.moralis.moralis_importer import MoralisImporter
from services.moralis import MoralisService, SyncMode


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch wallet history via Moralis and cache results.")
    parser.add_argument(
        "--accounts",
        type=Path,
        default=ARTIFACTS_DIR / "accounts.json",
        help="Path to accounts JSON (default: artifacts/accounts.json)",
    )
    parser.add_argument(
        "--sync_mode",
        type=SyncMode,
        choices=list(SyncMode),
        default=SyncMode.BUDGET,
        help="Sync mode: fresh hits API each time; budget uses cache when possible (default: budget).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("moralis_events.json"),
        help="Where to write emitted LedgerEvents as JSON (default: moralis_events.json)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)

    account_registry = AccountRegistry.from_path(args.accounts)
    cache_session = init_transactions_cache_db(db_path=TRANSACTIONS_CACHE_DB_PATH)
    various_persistent_session = init_db_session(
        db_path=VARIOUS_PERSISTENT_DB_PATH,
        metadata=VariousPersistentBase.metadata,
        reset=False,
    )
    service = MoralisService(
        MoralisClient(api_key=config().moralis_api_key),
        MoralisCacheRepository(cache_session),
    )
    catalog = AssetCatalogRepository(various_persistent_session)
    catalog.seed(ASSET_SEEDS)
    # TEMP(asset-catalog): migration-only groups, see db.asset_catalog.migration_groups.
    catalog.seed(migration_group_seeds(catalog, ASSET_MIGRATION_GROUPS_PATH))
    importer = MoralisImporter(
        service=service,
        account_registry=account_registry,
        catalog=catalog,
        correction_repository=LedgerCorrectionRepository(various_persistent_session),
        sync_mode=args.sync_mode,
    )
    events = importer.load_events()
    args.output.write_text(json.dumps([event.model_dump() for event in events], indent=2, default=str))
    print(f"Synced {len(events)} events (cached in DB) and wrote to {args.output}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    main()
