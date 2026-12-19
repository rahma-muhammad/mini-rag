from .providers import QdrantDBProvider, PGVectorProvider
from .VectorDBEnums import VectorDBEnums
from controllers import BaseController
from sqlalchemy.orm import sessionmaker

class VectorDBProviderFactory:
    def __init__(self, config: dict, db_client: sessionmaker=None):
        self.config = config
        self.base_controller = BaseController()
        self.db_client = db_client

    def create_provider(self, provider_name: str):
        if provider_name == VectorDBEnums.QDRANT.value:
            qdrant_db_client = self.base_controller.get_database_path(
                db_name=self.config.VECTORDB_DIR_PATH
            )
            return QdrantDBProvider(
                db_client=qdrant_db_client,
                default_vector_size=self.config.EMBEDDING_SIZE,
                distance_method=self.config.VECTORDB_DISTANCE_METRIC, 
                index_threshold=self.config.VECTORDB_PGVEC_INDEX_THRESHOLD
            )
        elif provider_name == VectorDBEnums.PGVECTOR.value:
            return PGVectorProvider(
                db_client=self.db_client,
                default_vector_size=self.config.EMBEDDING_SIZE,
                distance_method=self.config.VECTORDB_DISTANCE_METRIC, 
                index_threshold=self.config.VECTORDB_PGVEC_INDEX_THRESHOLD
            )
        else: 
            return None