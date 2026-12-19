from ..VectorDBInterface import VectorDBInterface
from ..VectorDBEnums import VectorDBDistanceMetric
from models.NLPModel import RetrievedDocument
from qdrant_client import QdrantClient, models
from qdrant_client.models import PointStruct
from typing import List
import uuid
import logging 

class QdrantDBProvider(VectorDBInterface):
    async def __init__(self, db_client: str, default_vector_size: int = 384, distance_method: str=None, index_threshold: int=100):

        self.db_client = db_client
        self.client = None
        self.distance_method = None
        self.default_vector_size = default_vector_size

        if distance_method == VectorDBDistanceMetric.COSINE.value:
            self.distance_method = models.Distance.COSINE
        
        elif distance_method == VectorDBDistanceMetric.DOT.value:
            self.distance_method = models.Distance.DOT
        else:
            self.distance_method = models.Distance.COSINE   # async default for now

        self.logger = logging.getLogger("uvicorn")  

    async def connect(self):
        self.client = QdrantClient(path = self.db_client)

    async def disconnect(self):
        self.client = None

    async def list_collections(self):
        return self.client.get_collections()

    async def get_collection_info(self, collection_name: str):
        return self.client.get_collection(collection_name=collection_name)

    async def collection_exists(self, collection_name: str) -> bool:
        if not self.client:
            self.logger.error("Qdrant client not initialized.")
            return False
        
        return self.client.collection_exists(collection_name=collection_name)
    
    async def delete_collection(self, collection_name: str):
        if not self.client:
            self.logger.error("Qdrant client not initialized.")
            return False
        if self.collection_exists(collection_name=collection_name):
            return self.client.delete_collection(collection_name=collection_name)
    
    async def create_collection(self, 
            collection_name: str,
            embedding_size: int,
            do_reset: bool= False):

        if do_reset:
            _ = self.delete_collection(collection_name=collection_name)

        if not self.collection_exists(collection_name=collection_name):
            self.logger.info(f"Creating new Qdrant collection: {collection_name}")
            
            _ = self.client.create_collection(
                collection_name=collection_name,
                vectors_config=models.VectorParams(
                    size=embedding_size, 
                    distance=self.distance_method),
            )
            return True
        
        return False
    
    async def insert_vector(self, collection_name: str, vector: list, text: str, metadata: dict=None, record_id: str = None):
        if not self.collection_exists(collection_name):
            self.logger.error(f"Can not insert new record to non-existed collection: {collection_name}")
            return False
        try:
            _ = self.client.upsert(
                collection_name=collection_name,
                points=[
                    PointStruct(
                        id=record_id,
                        vector=vector, 
                        payload={"text": text, "metadata": metadata})
                ],
            )
        except Exception as e:
            self.logger.error(f"Can not insert new record to collection: {collection_name}")
            return False
        
        return True
        
    async def insert_vectors(self, collection_name: str, vectors: list, texts: list, metadatas: list=None,record_ids: list = None, batch_size: int=100):
        if not self.collection_exists(collection_name):
            self.logger.error(f"Can not insert new records to non-existed collection: {collection_name}")
            return False
        
        if metadatas == None:
            metadatas = [None] * len(texts)

        if record_ids is None:
            record_ids = list(range(0, len(texts)))

        for i in range(0, len(texts), batch_size):
            batch_end = i + batch_size
            batch_vectors = vectors[i: batch_end]
            batch_texts = texts[i: batch_end]
            batch_metadatas = metadatas[i: batch_end]
            batch_record_ids = record_ids[i:batch_end]

            batch_records = [
                    PointStruct(
                        id=batch_record_ids[x],
                        vector=batch_vectors[x], 
                        payload={"text": batch_texts[x], "metadata": batch_metadatas[x]})
                for x in range(len(batch_texts))
                ]
        
            try:
                _ = self.client.upsert(
                    collection_name=collection_name,
                    points= batch_records
                )
            except Exception as e:
                self.logger.error(f"Can not insert records to collection: {collection_name}")
                return False
        
        return True
    
    async def search_vector(self, collection_name: str, query_vector: list, limit: int) -> List[RetrievedDocument]:
        if not self.collection_exists(collection_name):
            self.logger.error(f"Can not insert new record to non-existed collection: {collection_name}")
            return None
        
        results = self.client.query_points(
            collection_name=collection_name,
            query=query_vector,
            limit=limit,
        ).points

        if not results or len(results) == 0:
            return None
        
        return [
            RetrievedDocument(**{
                "text": result.payload['text'],
                "score": result.score
            })
            for result in results
        ]