import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router

app = FastAPI(title="Brain-Docs API", description="API RAG em Camadas local com Ollama", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Permite o frontend remoto interagir
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

if __name__ == "__main__":
    print("Iniciando Brain-Docs Server")
    print("====================================================")
    print("Lembre-se de certificar-se que o serviço do Ollama está rodando localmente na máquina: `ollama run llama3` e `ollama pull nomic-embed-text`")
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
