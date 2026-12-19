from fastapi import FastAPI, APIRouter, Request, status
from fastapi.responses import JSONResponse
import logging
from models import ResponseSignal
from models.ProjectModel import ProjectModel
from models.ChunkModel import ChunkModel
from routes.schemes.nlp import PushRequest, SearchRequest
from controllers import NLPController
from tqdm.auto import tqdm

logger = logging.getLogger("uvicorn.error")

nlp_router = APIRouter(
    prefix="/api/v1/nlp",
    tags=["api_v1", "nlp"]
)

@nlp_router.post("/index/push/{project_id}")
async def index_project(request: Request, project_id: int, push_request: PushRequest):
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project_or_create_one(
        project_id=project_id
    )
    if not project:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "signal": ResponseSignal.NO_PROJECT_FOUND.value
            }
        )
    
    chunk_model = await ChunkModel.create_instance(db_client=request.app.db_client)

    nlp_controller = NLPController(
        embedding_client = request.app.embedding_client,
        vectordb_client = request.app.vectordb_client,
        generation_client=request.app.generation_client,
        template_parser=request.app.template_parser
    )


    # create collection if it doesn't exist
    collection_name = nlp_controller.create_collection_name(
        project_id= project_id
    )
    _ = await request.app.vectordb_client.create_collection(
        collection_name=collection_name,
        embedding_size=request.app.embedding_client.embedding_size,
        do_reset=push_request.do_reset
    )

    # setup batching
    total_chunks_count = await chunk_model.get_total_chunks_count(
        project_id=project.project_id
    )
    pbar = tqdm(
        total=total_chunks_count,
        desc="Vector DB Indexing",
        position=0,
    )
    page_number = 1
    page_size = 100
    idx = 0
    has_records = True
    inserted_items_count = 0

    while has_records:
        chunks = await chunk_model.get_chunks_by_project_id(
            project_id=project.project_id,
            page_number=page_number,
            page_size=page_size
        )
        if len(chunks):
            page_number += 1

        if not chunks or len(chunks) == 0:
            has_records = False
            break

        chunks_ids = [ chunk.chunk_id for chunk in chunks]
        idx += len(chunks)

        is_inserted = await nlp_controller.index_into_vector_db(
            project= project, 
            data_chunks= chunks, 
            chunks_ids= chunks_ids,
        )

        if not is_inserted:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "signal": ResponseSignal.ERROR_INDEXING_TO_VECTOR_DB.value
                }
            )

        pbar.update(len(chunks))
        inserted_items_count += len(chunks)

    return JSONResponse(
        content={
            "signal": ResponseSignal.SUCCESS_INDEXING_TO_VECTOR_DB.value,
            "num_chunks_indexed": inserted_items_count
        }
    )

@nlp_router.get("/index/info/{project_id}")
async def get_index_info(request: Request, project_id: int):
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project_or_create_one(
        project_id=project_id
    )
    if not project:
        return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "signal": ResponseSignal.NO_PROJECT_FOUND.value
                }
            )
    
    nlp_controller = NLPController(
        embedding_client = request.app.embedding_client,
        vectordb_client = request.app.vectordb_client,
        generation_client=request.app.generation_client,
        template_parser=request.app.template_parser
    )
    try:
        info = await nlp_controller.get_vector_db_collection_info(project=project)
    except Exception as e:
        logger.error(f"Error getting vector DB collection info: {str(e)}")
        return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "signal": ResponseSignal.ERROR_GETTING_VECTOR_DB_COLLECTION_INFO.value
                }
            )
    return JSONResponse(
        content={
            "signal": ResponseSignal.SUCCESS_GETTING_VECTOR_DB_COLLECTION_INFO.value,
            "collection_info": info
        }
    )

@nlp_router.post("/index/search/{project_id}")
async def search_project(request: Request, project_id: int, search_request: SearchRequest):
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project_or_create_one(
        project_id=project_id
    )
    if not project:
        return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "signal": ResponseSignal.NO_PROJECT_FOUND.value
                }
            )
    
    nlp_controller = NLPController(
        embedding_client = request.app.embedding_client,
        vectordb_client = request.app.vectordb_client,
        generation_client = request.app.generation_client,
        template_parser = request.app.template_parser
    )

    results = await nlp_controller.search_from_vector_db(
        project=project, 
        query=search_request.text, 
        limit=search_request.limit)
    
    if not results:
        return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "signal": ResponseSignal.ERROR_SEARCHING_VECTOR_DB.value
                }
            )
    
    return JSONResponse(
        content={
            "signal": ResponseSignal.SUCCESS_SEARCHING_VECTOR_DB.value,
            "results": [result.dict() for result in results]
        }
    )


@nlp_router.post("/index/answer/{project_id}")
async def answer_query(request: Request, project_id: int, search_request: SearchRequest):
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project_or_create_one(
        project_id=project_id
    )
    if not project:
        return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "signal": ResponseSignal.NO_PROJECT_FOUND.value
                }
            )
    
    nlp_controller = NLPController(
        embedding_client = request.app.embedding_client,
        vectordb_client = request.app.vectordb_client,
        generation_client = request.app.generation_client,
        template_parser = request.app.template_parser
    )

    answer, full_prompt, history = await nlp_controller.answer_rag_question(
        project=project, 
        query=search_request.text, 
        limit=search_request.limit)
    
    if not answer:
        return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "signal": ResponseSignal.ERROR_RAG_ANSWER.value
                }
            )
    
    return JSONResponse(
        content={
            "signal": ResponseSignal.SUCCESS_RAG_ANSWER.value,
            "answer": answer,
            "full_prompt": full_prompt,
            "history": history
        }
    )