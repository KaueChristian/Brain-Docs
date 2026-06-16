import uvicorn

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router as api_router
from api.user_routes import router as user_router
from db.database import wait_for_db, create_tables

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Aguardando conexão com o PostgreSQL...")
    wait_for_db()
    print("Conexão com PostgreSQL estabelecida.")
    print("Criando tabelas no banco de dados...")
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Permite o frontend remoto interagir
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
