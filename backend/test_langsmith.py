import os
import sys
from dotenv import load_dotenv

# Carregar variáveis do .env do backend
load_dotenv()

# Ajustar PYTHONPATH para achar o ai_engine
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from ai_engine.llm_client import get_llm

print("=====================================================================")
print(" DIAGNÓSTICO DE CONEXÃO LANGSMITH")
print("=====================================================================")
print(f"LANGCHAIN_TRACING_V2 : {os.getenv('LANGCHAIN_TRACING_V2')}")
print(f"LANGCHAIN_PROJECT    : {os.getenv('LANGCHAIN_PROJECT')}")
# Esconder a API key por segurança exibindo apenas os primeiros caracteres
api_key = os.getenv('LANGCHAIN_API_KEY')
api_key_preview = f"{api_key[:8]}..." if api_key and len(api_key) > 8 else "Não definida"
print(f"LANGCHAIN_API_KEY    : {api_key_preview}")
print("=====================================================================\n")

if not api_key or "INSIRA_SUA_API_KEY" in api_key:
    print("[ATENÇÃO] Altere o arquivo backend/.env e coloque sua chave real do LangSmith em LANGCHAIN_API_KEY!")
    sys.exit(1)

llm = get_llm(temperature=0.0)

print("Disparando chamada real para a LLM...")
try:
    response = llm.invoke("Diga 'Conexão LangSmith OK' em português de forma curta.")
    content = response.content if hasattr(response, 'content') else str(response)
    print(f"\n[LLM Retornou]: {content}")
    print("\n[SUCESSO] Chamada executada! Verifique o painel do seu LangSmith (projeto 'brain-docs').")
except Exception as e:
    print(f"\n[AVISO/ERRO de Execução]: {e}")
    print("\nMesmo se o Ollama estiver desligado ou der erro de conexão com o Llama 3, "
          "se as credenciais do LangSmith no seu .env estiverem corretas, uma chamada vermelha "
          "(com falha) deve ter sido registrada no painel do LangSmith agora!")
