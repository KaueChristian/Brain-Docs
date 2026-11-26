import os
import re
import tempfile
from typing import Collection, Optional

import pandas as pd
from core.config import settings
from ai_engine.llm_client import get_llm
from data_processing.rbac import (
    classificar_nivel_acesso,
    definir_nivel_planilha,
    planilha_permitida,
    validar_perfil,
)
from parsers.models.base_parser import nome_de_arquivo_seguro
from langchain_experimental.agents.agent_toolkits import create_pandas_dataframe_agent


def save_structured_file(
    file_bytes: bytes,
    filename: str,
    nivel_acesso: Optional[str] = None,
) -> str:
    """
    Salva um arquivo estruturado (.csv, .json) no diretório de dados estruturados
    para ser posteriormente consultado pelo Pandas.

    ING-7: o nome vindo do upload passa por `nome_de_arquivo_seguro` e checagem
    de contenção por `os.path.realpath`, gravando via arquivo temporário +
    `os.replace` (antes `os.path.join(STRUCTURED_DATA_DIR, filename)` permitia
    path traversal com `../evil.csv`).
    GOV-4: grava a classificação RBAC da planilha.
    """
    os.makedirs(settings.STRUCTURED_DATA_DIR, exist_ok=True)
    seguro = nome_de_arquivo_seguro(filename)
    base = os.path.realpath(settings.STRUCTURED_DATA_DIR)
    destino = os.path.realpath(os.path.join(base, seguro))
    if os.path.dirname(destino) != base:
        raise ValueError(f"Nome de arquivo fora do diretório permitido: {filename!r}")

    fd, temporario = tempfile.mkstemp(dir=base, prefix=".upload-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(file_bytes)
        os.replace(temporario, destino)
    except BaseException:
        if os.path.exists(temporario):
            os.remove(temporario)
        raise

    # Classificação RBAC da planilha (explícita ou heurística sobre amostra).
    amostra = file_bytes[:4096].decode("utf-8", errors="ignore")
    nivel = classificar_nivel_acesso(
        amostra, tipo_documento="planilha", nivel_explicito=nivel_acesso, filename=seguro
    )
    definir_nivel_planilha(seguro, nivel)

    return destino


def _ler_csv_inteligente(file_path: str) -> pd.DataFrame:
    """
    Lê CSV padrão (vírgula) e também CSV exportado pelo Excel em PT-BR
    (separado por ponto-e-vírgula, opcionalmente com BOM UTF-8).
    """
    try:
        df = pd.read_csv(file_path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        df = pd.read_csv(file_path, encoding="latin-1")
    if len(df.columns) == 1 and ";" in str(df.columns[0]):
        try:
            df_semi = pd.read_csv(file_path, sep=";", encoding="utf-8-sig")
        except UnicodeDecodeError:
            df_semi = pd.read_csv(file_path, sep=";", encoding="latin-1")
        if len(df_semi.columns) > 1:
            return df_semi
    return df


def get_all_dataframes(
    escopo: Optional[Collection[str]] = None,
    perfil_acesso: Optional[str] = None,
) -> list[pd.DataFrame]:
    """
    Lê os arquivos CSV e JSON do diretório estruturado e os converte em DataFrames.
    Ignora arquivos malformados, vazios ou internos (`.classificacao_rbac.json`).

    `escopo` (REC-9): só as planilhas da auditoria; None = todas as da pasta.
    `perfil_acesso` (GOV-4): só as planilhas autorizadas ao perfil RBAC.
    """
    perfil = validar_perfil(perfil_acesso)
    dfs = []
    if not os.path.exists(settings.STRUCTURED_DATA_DIR):
        return dfs

    escopo_seguro = None
    if escopo is not None:
        escopo_seguro = set(escopo) | {nome_de_arquivo_seguro(n) for n in escopo}

    for filename in sorted(os.listdir(settings.STRUCTURED_DATA_DIR)):
        if filename.startswith("."):
            continue
        if escopo_seguro is not None and filename not in escopo_seguro:
            continue
        if perfil is not None and not planilha_permitida(filename, perfil):
            continue
        file_path = os.path.join(settings.STRUCTURED_DATA_DIR, filename)

        try:
            if filename.endswith(".csv"):
                df = _ler_csv_inteligente(file_path)
                df.name = filename  # Adicionando nome para o agente saber qual DF é
                dfs.append(df)
            elif filename.endswith(".json"):
                df = pd.read_json(file_path)
                df.name = filename
                dfs.append(df)
        except Exception as e:
            print(f"Erro ao carregar DataFrame de {filename}: {e}")
            continue

    return dfs


def get_pandas_audit_agent(
    escopo: Optional[Collection[str]] = None,
    perfil_acesso: Optional[str] = None,
):
    """
    Retorna uma tool/agente capaz de realizar cálculos em linguagem natural
    sobre os DataFrames em memória (só os da auditoria e autorizados pelo RBAC).
    """
    dfs = get_all_dataframes(escopo, perfil_acesso=perfil_acesso)
    
    if not dfs:
        return None
        
    llm = get_llm(temperature=0.0)
    
    # O agente ZERO_SHOT_REACT_DESCRIPTION exige que o suffix final contenha os
    # placeholders {input} e {agent_scratchpad} (create_react_agent valida isso e
    # lança ValueError se faltarem) — sem eles a pergunta do usuário nunca chegaria
    # ao prompt e o agente não teria onde registrar seus passos intermediários.
    # Mantemos nossas instruções de execução antes desse scaffold obrigatório.
    suffix = """
Instruções importantes de execução:
1. O(s) DataFrame(s) JÁ ESTÃO CARREGADOS EM MEMÓRIA nas variáveis `df` (se houver apenas um) ou `df1`, `df2`, etc. (se houver mais de um), conforme indicado acima. NUNCA use pd.read_csv(...), pd.read_json(...) ou qualquer outra leitura de arquivo para recarregá-los — o arquivo original pode não existir no diretório de execução, e isso te levaria a criar dados fictícios em vez de usar os dados reais já fornecidos. Use diretamente a variável já disponível.
2. Sempre verifique as colunas do(s) DataFrame(s) disponível(is) (ex.: df.columns) antes de realizar os cálculos.
3. Escreva código Python limpo e direto usando pandas.
4. Você deve OBRIGATORIAMENTE imprimir o resultado final com a função print() em sua última ação. O resultado impresso será capturado como resposta.
5. Nunca assuma nomes de colunas que não existam. Verifique os dados primeiro se necessário.
6. Se a instrução do usuário não puder ser atendida com o DataFrame atual, forneça uma justificativa clara e retorne a resposta final — nunca invente dados que não estejam no DataFrame já carregado.
7. Para calcular MAIS DE UMA métrica sobre a mesma coluna no groupby().agg(), NUNCA repita a mesma chave no dicionário (em Python, repetir a chave `'valor'` num dicionário sobrescreve silenciosamente `'sum'`). Use SEMPRE lista (`df.groupby('col')['valor'].agg(['sum', 'count'])`) ou named aggregation (`df.groupby('col').agg(total=('valor', 'sum'), quantidade=('valor', 'count'))`).
8. Antes de escrever `Final Answer`, confira se a saída impressa contém TODAS as métricas pedidas pelo usuário (por exemplo, soma monetária E contagem com valores distintos). Se faltar alguma coluna, corrija o código e execute novamente.
9. Escreva o `Final Answer` SEMPRE em Português do Brasil, de forma objetiva e clara, formatando valores monetários em reais (`R$`) com duas casas decimais.
10. Ao filtrar colunas textuais como `contrato`, `fornecedor` ou `lote`, NUNCA assuma igualdade exata `==` quando houver variações de prefixo/formato (ex.: `'142/2024'`, `'Contrato 142/2024'`, `'CTR-142/2024'`). Prefira `df['col'].isin([...])` com TODAS as variações listadas na instrução (ou `astype(str).str.contains(r'(?<!\\d)142/2024(?!\\d)', regex=True, na=False)`) para não perder linhas nem misturar códigos parecidos (como `'1142/2024'`).
11. Escreva TODO o código Python de uma ação em um único bloco após UMA única linha `Action Input:` (separe múltiplos comandos com `;` ou quebra de linha normal, NUNCA repita o texto `Action Input:` dentro do código).

Begin!
Question: {input}
{agent_scratchpad}"""

    agent = create_pandas_dataframe_agent(
        llm,
        dfs if len(dfs) > 1 else dfs[0],
        verbose=True,
        allow_dangerous_code=True,
        max_iterations=5,
        return_intermediate_steps=True,
        suffix=suffix,
        agent_executor_kwargs={"handle_parsing_errors": True},
        # A versão instalada de langchain_experimental exige include_df_in_prompt=None
        # sempre que um suffix customizado é fornecido (senão levanta ValueError).
        # Não perdemos contexto: o prefixo padrão já informa o nome da variável
        # (`df` ou `df1`/`df2`...), a instrução nº1 do suffix já manda o agente
        # inspecionar as colunas antes de calcular, e run_tabular_query() já injeta
        # colunas + amostra de cada planilha no tratamento da pergunta antes deste ponto.
        include_df_in_prompt=None
    )
    
    return agent

def _agente_nao_convergiu(answer: str) -> bool:
    """
    Detecta as strings técnicas que o LangChain devolve quando o agente para sem
    resposta (limite de iterações/tempo, erro de parsing ou parada antecipada).
    """
    if not answer:
        return True
    marcadores = (
        "agent stopped due to",
        "iteration limit",
        "time limit",
        "output parsing error",
        "could not parse llm output",
    )
    baixo = answer.strip().lower()
    return any(m in baixo for m in marcadores)


def _formatar_float_br(valor: float) -> str:
    """Evita notação científica (ex.: 2.100023e+05 -> 210.002,34) que induz o 7B a errar ordem de grandeza."""
    try:
        return f"{float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return str(valor)


def _descobrir_variacoes_na_planilha(df: pd.DataFrame, query: str) -> list[str]:
    """
    Detecta variações de formatação de códigos citados na pergunta (ex.: '142/2024'
    aparecendo como '142/2024', 'Contrato 142/2024' e 'CTR-142/2024' na coluna
    `contrato`) para que o agente Pandas não descarte linhas usando `==` exato
    (achado R10, 24/11/2026).
    """
    codigos = list(dict.fromkeys(re.findall(r"\b\d{1,5}/\d{2,4}\b", query or "")))
    if not codigos:
        return []
    avisos: list[str] = []
    for col in df.columns:
        serie = df[col]
        if not (pd.api.types.is_string_dtype(serie) or serie.dtype == object):
            continue
        unicos = serie.dropna().astype(str).unique()
        if len(unicos) > 2000:
            continue
        for cod in codigos:
            pad = re.compile(rf"(?<!\d){re.escape(cod)}(?!\d)")
            achados = sorted({v for v in unicos if pad.search(v)})
            if len(achados) > 1:
                amostra = achados[:15]
                avisos.append(
                    f"ATENÇÃO — na coluna '{col}', o código '{cod}' aparece em {len(achados)} "
                    f"formatos distintos: {amostra}. Filtre usando TODAS essas variações "
                    f"(ex.: df['{col}'].isin({amostra})), NUNCA apenas == '{cod}'."
                )
    return avisos


def run_tabular_query(
    query: str,
    history=None,
    escopo: Optional[Collection[str]] = None,
    perfil_acesso: Optional[str] = None,
) -> dict:
    """
    Executa uma query tabular tratando a pergunta para evitar alucinações e capturando
    os logs de execução (código python executado). `escopo`: as planilhas da auditoria;
    `perfil_acesso`: perfil RBAC (GOV-4).
    """
    agent = get_pandas_audit_agent(escopo, perfil_acesso=perfil_acesso)
    if not agent:
        return {
            "answer": "Nenhuma planilha ou dados estruturados foram importados ainda.",
            "logs": ["Nenhum dataframe disponível em memória."]
        }

    llm = get_llm(temperature=0.0)

    dfs = get_all_dataframes(escopo, perfil_acesso=perfil_acesso)
    dfs_info = []
    for df in dfs:
        name = getattr(df, "name", "DataFrame")
        columns = list(df.columns)
        head_sample = df.head(2).to_dict(orient="records")
        bloco = f"Planilha: {name}\nColunas: {columns}\nAmostra: {head_sample}"
        variacoes = _descobrir_variacoes_na_planilha(df, query)
        if variacoes:
            bloco += "\n" + "\n".join(variacoes)
        dfs_info.append(bloco)
    dfs_context = "\n\n".join(dfs_info)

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
Regras obrigatórias:
- Evite qualquer ambiguidade. Especifique claramente as colunas e os cálculos desejados com base no que foi perguntado e nas colunas existentes nas planilhas.
- Se houver avisos de "variações encontradas" para um código/contrato acima, OBRIGATORIAMENTE inclua todas as variações exatas na instrução de filtro (ex.: filtrar coluna 'contrato' para todos os valores listados) para não descartar linhas válidas.
- Se a pergunta mencionar também uma comparação com valor/cláusula prevista em contrato ou documento PDF externo, instrua o agente Pandas APENAS a calcular e imprimir os números exatos da planilha (soma, quantidade de linhas, etc.) — NUNCA peça para inventar ou substituir o valor do documento PDF pela soma da planilha.
- Não escreva código Python, apenas descreva a ação a ser executada em linguagem natural.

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
        with pd.option_context(
            "display.float_format", _formatar_float_br,
            "display.max_columns", 30,
            "display.width", 200,
        ):
            result = agent.invoke({"input": treated_query})
        answer = result.get("output", "")

        # Extrair logs de execução
        logs = []
        intermediate_steps = result.get("intermediate_steps", [])
        for action, action_out in intermediate_steps:
            tool_input = getattr(action, "tool_input", "")
            logs.append(f"Código executado:\n{tool_input}\nResultado:\n{action_out}")

        # Quando o agente não converge, o LangChain devolve a string técnica
        # "Agent stopped due to iteration limit or time limit." no campo output.
        # Sem tratamento, esse texto em inglês chegava ao auditor como se fosse
        # o parecer. Em auditoria, não convergir é uma abstenção — precisa ser
        # comunicada como tal, em português, e nunca confundida com resultado.
        if _agente_nao_convergiu(answer):
            print("[Pandas] Agente nao convergiu dentro do limite de iteracoes.")
            return {
                "answer": (
                    "Não foi possível concluir o cálculo sobre os dados estruturados "
                    "dentro do limite de tentativas. Nenhum resultado numérico foi "
                    "obtido, portanto nada é afirmado sobre os valores. Reformule a "
                    "pergunta indicando explicitamente a planilha e as colunas a "
                    "utilizar, ou verifique se os dados necessários foram importados."
                ),
                "logs": logs + ["Abstenção: agente Pandas atingiu o limite de iterações sem produzir resultado."]
            }

        return {
            "answer": answer,
            "logs": logs
        }
    except Exception as e:
        msg_err = str(e)
        if _agente_nao_convergiu(msg_err):
            return {
                "answer": (
                    "Não foi possível concluir o cálculo sobre os dados estruturados "
                    "porque o agente de cálculo não conseguiu estruturar a etapa de execução. "
                    "Nenhum resultado numérico foi obtido, portanto nada é afirmado sobre os "
                    "valores. Reformule a pergunta indicando explicitamente a planilha e as "
                    "colunas desejadas."
                ),
                "logs": [f"Abstenção (erro de formato do agente): {msg_err}"]
            }
        return {
            "answer": f"Ocorreu um erro ao processar os dados tabulares: {msg_err}",
            "logs": [f"Erro na execução: {msg_err}"]
        }

