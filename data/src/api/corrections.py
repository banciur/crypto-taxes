from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.dependencies import (
    get_correction_repository,
    get_raw_events_repository,
    get_various_persistent_session,
)
from api.params import AssetFilterQuery
from corrections.validation import CorrectionValidationError, validate_ingestion_corrections
from db.ledger_corrections import LedgerCorrectionRepository
from db.ledger_events import LedgerEventRepository
from domain.correction import CorrectionId, LedgerCorrection, LedgerCorrectionDraft
from domain.ledger import AssetId, EventOrigin

router = APIRouter()


def _involves_asset(
    correction: LedgerCorrection,
    *,
    asset_id: AssetId,
    raw_origins_holding_asset: frozenset[EventOrigin],
) -> bool:
    if any(leg.asset_id == asset_id for leg in correction.legs):
        return True

    return bool(correction.sources & raw_origins_holding_asset)


@router.get(
    "/corrections",
    response_model=list[LedgerCorrection],
    response_model_exclude_none=True,
)
def get_corrections(
    repo: Annotated[LedgerCorrectionRepository, Depends(get_correction_repository)],
    raw_repo: Annotated[LedgerEventRepository, Depends(get_raw_events_repository)],
    asset: AssetFilterQuery = None,
) -> list[LedgerCorrection]:
    corrections = repo.list()
    if asset is None:
        return corrections

    raw_origins_holding_asset = frozenset(event.event_origin for event in raw_repo.list(asset_id=asset))
    return [
        correction
        for correction in corrections
        if _involves_asset(correction, asset_id=asset, raw_origins_holding_asset=raw_origins_holding_asset)
    ]


@router.post(
    "/corrections",
    response_model=LedgerCorrection,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
)
def create_correction(
    payload: LedgerCorrectionDraft,
    corrected_repo: Annotated[LedgerCorrectionRepository, Depends(get_correction_repository)],
    raw_repo: Annotated[LedgerEventRepository, Depends(get_raw_events_repository)],
    various_persistent_session: Annotated[Session, Depends(get_various_persistent_session)],
) -> LedgerCorrection:
    try:
        validate_ingestion_corrections(
            raw_events=raw_repo.list(),
            corrections=[*corrected_repo.list(), payload],
        )
    except CorrectionValidationError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error

    try:
        return corrected_repo.create(payload)
    except IntegrityError as error:
        various_persistent_session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Correction source is already consumed by another active correction",
        ) from error


@router.delete("/corrections/{correction_id}", status_code=204)
def delete_correction(
    correction_id: UUID,
    repo: Annotated[LedgerCorrectionRepository, Depends(get_correction_repository)],
) -> Response:
    repo.delete(CorrectionId(correction_id))
    return Response(status_code=204)
