from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db.asset_catalog.repository import AssetCatalogRepository
from db.asset_catalog.seed import ASSET_SEEDS
from db.various_persistent import VariousPersistentBase


def in_memory_catalog() -> AssetCatalogRepository:
    engine = create_engine("sqlite://")
    VariousPersistentBase.metadata.create_all(engine)
    catalog = AssetCatalogRepository(sessionmaker(engine)())
    catalog.seed(ASSET_SEEDS)
    return catalog
