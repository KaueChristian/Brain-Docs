import os
import pandas as pd
from core.config import settings
from ai_engine.llm_client import get_llm
from langchain_experimental.agents.agent_toolkits import create_pandas_dataframe_agent

def save_structured_file(file_bytes: bytes, filename: str) -> str:
    """
    Salva um arquivo estruturado (.csv, .json) no diretório de dados estruturados
    para ser posteriormente consultado pelo Pandas.
    """
    os.makedirs(settings.STRUCTURED_DATA_DIR, exist_ok=True)
    file_path = os.path.join(settings.STRUCTURED_DATA_DIR, filename)
    
    with open(file_path, "wb") as f:
        f.write(file_bytes)
        
    return file_path

def get_all_dataframes() -> list[pd.DataFrame]:
    """
    Lê todos os arquivos CSV e JSON do diretório estruturado e os converte em DataFrames.
    Ignora arquivos malformados ou vazios.
    """
    dfs = []
    if not os.path.exists(settings.STRUCTURED_DATA_DIR):
        return dfs
        
    for filename in os.listdir(settings.STRUCTURED_DATA_DIR):
        file_path = os.path.join(settings.STRUCTURED_DATA_DIR, filename)
        
        try:
            if filename.endswith(".csv"):
                df = pd.read_csv(file_path)
                df.name = filename  # Adicionando nome para o agente saber qual DF é
                dfs.append(df)
            elif filename.endswith(".json"):
                # Alguns JSONs podem não ser tabulares (como listas de dicionários)
                # O pandas tenta normalizar da melhor forma.
                df = pd.read_json(file_path)
                df.name = filename
                dfs.append(df)
        except Exception as e:
            print(f"Erro ao carregar DataFrame de {filename}: {e}")
            continue
            
    return dfs

def get_pandas_audit_agent():
    """
    Retorna uma tool/agente capaz de realizar cálculos em linguagem natural 
    sobre os DataFrames em memória.
    """
    dfs = get_all_dataframes()
    
    if not dfs:
        return None
        
    llm = get_llm(temperature=0.0)
    
    agent = create_pandas_dataframe_agent(
        llm,
        dfs if len(dfs) > 1 else dfs[0],
        verbose=True,
        allow_dangerous_code=True,
        max_iterations=5,
    )
    
    return agent
