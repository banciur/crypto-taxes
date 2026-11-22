from collections.abc import Generator

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from db.various_persistent import VariousPersistentBase


@pytest.fixture(scope="function")
def various_persistent_session(db_engine: Engine) -> Generator[Session]:
    VariousPersistentBase.metadata.create_all(db_engine)
    with sessionmaker(db_engine)() as session:
        yield session
    VariousPersistentBase.metadata.drop_all(db_engine)
