from collections.abc import Generator

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from db.asset_catalog.repository import AssetCatalogRepository
from db.asset_catalog.seed import ASSET_SEEDS
from db.base import Base
from db.various_persistent import VariousPersistentBase
from domain.acquisition_disposal.projector import AcquisitionDisposalProjector
from tests.helpers.random_price_service import TestPriceService
from tests.helpers.time_utils import DEFAULT_TIME_GEN


@pytest.fixture(scope="module")
def db_engine() -> Generator[Engine]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    yield engine
    engine.dispose()


@pytest.fixture(scope="function")
def test_session(db_engine: Engine) -> Generator[Session]:
    Base.metadata.create_all(db_engine)
    with sessionmaker(db_engine)() as session:
        yield session
    Base.metadata.drop_all(db_engine)


@pytest.fixture(scope="function")
def various_persistent_session(db_engine: Engine) -> Generator[Session]:
    VariousPersistentBase.metadata.create_all(db_engine)
    with sessionmaker(db_engine)() as session:
        yield session
    VariousPersistentBase.metadata.drop_all(db_engine)


@pytest.fixture(scope="function")
def asset_catalog(various_persistent_session: Session) -> AssetCatalogRepository:
    catalog = AssetCatalogRepository(various_persistent_session)
    catalog.seed(ASSET_SEEDS)
    return catalog


@pytest.fixture(autouse=True)
def _reset_default_time_gen() -> None:
    DEFAULT_TIME_GEN.reset()


@pytest.fixture(scope="function")
def price_service() -> TestPriceService:
    return TestPriceService(seed=3)


@pytest.fixture(scope="function")
def acquisition_disposal_projector(price_service: TestPriceService) -> AcquisitionDisposalProjector:
    return AcquisitionDisposalProjector(
        price_provider=price_service,
        overrides_by_event_origin={},
    )
