import os
import uvicorn

from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router as api_router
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

# BUG-UI-2: o app Electron empacotado não roda em localhost:5173 -- serve a
# interface pelo esquema próprio `app://brain-docs` (frontend/electron/main.ts).
# Sem esta origem, o preflight do /api/chat era recusado e o app instalado não
# conversava com o backend. `null` (file://) NÃO é liberado de propósito:
# valeria para qualquer HTML aberto do disco, não só para o Brain-Docs.
DESKTOP_APP_ORIGIN = "app://brain-docs"
ALLOWED_ORIGINS = [o.strip() for o in FRONTEND_ORIGIN.split(",") if o.strip()] + [DESKTOP_APP_ORIGIN]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)

if __name__ == "__main__":
    print("Iniciando Brain-Docs Server")
    print("====================================================")
    print("Lembre-se de certificar-se que o serviço do Ollama está rodando localmente na máquina: `ollama pull qwen2.5:7b` e `ollama pull nomic-embed-text`")
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
