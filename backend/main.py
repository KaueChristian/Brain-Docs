import os
import uvicorn

from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router as api_router
from api.user_routes import router as user_router
from db.database import create_tables

load_dotenv()

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Criando tabelas no banco de dados (SQLite local)...")
    create_tables()
    print("Tabelas criadas no banco de dados...")

    yield

    print("Encerrando aplicação...")

app = FastAPI(
    title="Brain-Docs API",
    description="API RAG em Camadas local com Ollama",
    version="2.0.0",
    lifespan=lifespan
)

FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
app.include_router(user_router)

if __name__ == "__main__":
    print("Iniciando Brain-Docs Server")
    print("====================================================")
    print("Lembre-se de certificar-se que o serviço do Ollama está rodando localmente na máquina: `ollama run llama3` e `ollama pull nomic-embed-text`")
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
