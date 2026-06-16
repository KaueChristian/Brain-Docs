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
    
    suffix = """
Instruções importantes de execução:
1. Sempre verifique e entenda as colunas do(s) DataFrame(s) disponível(is) antes de realizar os cálculos. O(s) DataFrame(s) fornecido(s) possui(em) nomes.
2. Escreva código Python limpo e direto usando pandas. 
3. Você deve OBRIGATORIAMENTE imprimir o resultado final com a função print() em sua última ação. O resultado impresso será capturado como resposta.
4. Nunca assuma nomes de colunas que não existam. Verifique os dados primeiro se necessário.
5. Se a instrução do usuário não puder ser atendida com o DataFrame atual, forneça uma justificativa clara e retorne a resposta final.
"""

    agent = create_pandas_dataframe_agent(
        llm,
        dfs if len(dfs) > 1 else dfs[0],
        verbose=True,
        allow_dangerous_code=True,
        max_iterations=5,
        return_intermediate_steps=True,
        suffix=suffix
    )
    
    return agent

def run_tabular_query(query: str, history = None) -> dict:
    """
    Executa uma query tabular tratando a pergunta para evitar alucinações e capturando
    os logs de execução (código python executado).
    """
    agent = get_pandas_audit_agent()
    if not agent:
        return {
            "answer": "Nenhuma planilha ou dados estruturados foram importados ainda.",
            "logs": ["Nenhum dataframe disponível em memória."]
        }
    
    llm = get_llm(temperature=0.0)
    
    # Obter informações das colunas das planilhas para ajudar no tratamento
    dfs = get_all_dataframes()
    dfs_info = []
    for df in dfs:
        name = getattr(df, "name", "DataFrame")
        columns = list(df.columns)
        head_sample = df.head(2).to_dict(orient="records")
        dfs_info.append(f"Planilha: {name}\nColunas: {columns}\nAmostra: {head_sample}")
    dfs_context = "\n\n".join(dfs_info)

    # Se houver histórico, formatar para contextualizar a pergunta do usuário
    history_context = ""
    if history:
        history_context = "\n".join([
            f"{msg.role if hasattr(msg, 'role') else msg.get('role')}: {msg.content if hasattr(msg, 'content') else msg.get('content')}"
            for msg in history
        ])
        
    treatment_prompt = f"""Você é um analista de dados especialista em preparar instruções precisas para agentes de Pandas.
Você tem acesso às seguintes planilhas carregadas no sistema:
{dfs_context}

Dada a pergunta do usuário, as planilhas acima e o histórico de conversa, gere uma instrução direta, clara e detalhada para filtrar, agrupar ou calcular dados em um DataFrame do Pandas.
Evite qualquer ambiguidade. Especifique claramente as colunas e os cálculos desejados com base no que foi perguntado e nas colunas existentes nas planilhas.
Não escreva código Python, apenas descreva a ação a ser executada em linguagem natural.

Histórico:
{history_context}

Pergunta: {query}

Instrução Tratada:"""
    
    try:
        treated_response = llm.invoke(treatment_prompt)
        treated_query = treated_response.content if hasattr(treated_response, "content") else str(treated_response)
        treated_query = treated_query.strip()
    except Exception as e:
        print(f"Erro ao tratar query tabular com LLM, usando original: {e}")
        treated_query = query

    print(f"[Pandas] Query tratada: '{treated_query}'")
    
    try:
        result = agent.invoke({"input": treated_query})
        answer = result.get("output", "")
        
        # Extrair logs de execução
        logs = []
        intermediate_steps = result.get("intermediate_steps", [])
        for action, action_out in intermediate_steps:
            tool_input = getattr(action, "tool_input", "")
            logs.append(f"Código executado:\n{tool_input}\nResultado:\n{action_out}")
            
        return {
            "answer": answer,
            "logs": logs
        }
    except Exception as e:
        return {
            "answer": f"Ocorreu um erro ao processar os dados tabulares: {str(e)}",
            "logs": [f"Erro na execução: {str(e)}"]
        }

