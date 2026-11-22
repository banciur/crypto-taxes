from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from db.acquisition_disposal import AcquisitionDisposalProjectionRepository
from db.ledger_corrections import LedgerCorrectionRepository
from db.ledger_events import CorrectedLedgerEventRepository, LedgerEventRepository
from db.price_overrides import PriceOverrideRepository
from db.system_state import SystemStateRepository
from db.wallet_projection import WalletBalanceRepository


def get_session(request: Request) -> Generator[Session]:
    with request.app.state.sessionmaker() as session:
        yield session


def get_various_persistent_session(request: Request) -> Generator[Session]:
    with request.app.state.various_persistent_sessionmaker() as session:
        yield session


def get_corrected_events_repository(
    session: Annotated[Session, Depends(get_session)],
) -> CorrectedLedgerEventRepository:
    return CorrectedLedgerEventRepository(session)


def get_raw_events_repository(session: Annotated[Session, Depends(get_session)]) -> LedgerEventRepository:
    return LedgerEventRepository(session)


def get_correction_repository(
    session: Annotated[Session, Depends(get_various_persistent_session)],
) -> LedgerCorrectionRepository:
    return LedgerCorrectionRepository(session)


def get_price_override_repository(
    session: Annotated[Session, Depends(get_various_persistent_session)],
) -> PriceOverrideRepository:
    return PriceOverrideRepository(session)


def get_wallet_balance_repository(
    session: Annotated[Session, Depends(get_session)],
) -> WalletBalanceRepository:
    return WalletBalanceRepository(session)


def get_system_state_repository(
    session: Annotated[Session, Depends(get_session)],
) -> SystemStateRepository:
    return SystemStateRepository(session)


def get_acquisition_disposal_projection_repository(
    session: Annotated[Session, Depends(get_session)],
) -> AcquisitionDisposalProjectionRepository:
    return AcquisitionDisposalProjectionRepository(session)
