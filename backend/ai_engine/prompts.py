import re
import unicodedata

# Nome com que o resultado do agente Pandas entra no contexto do HYBRID, para o
# modelo poder citá-lo e o sistema conferir a citação (`ai_engine/parecer.py`).
ARQUIVO_CALCULO = "RESULTADO_DO_CALCULO"

# Diretrizes fixas do prompt mestre, comuns a qualquer fluxo. Cada bloco
# corresponde a uma diretriz documentada na Fase 4 (fases/fase-4-engenharia-prompt.docx.pdf).
AUDITOR_PERSONA_INSTRUCTIONS = """Você é um Auditor Independente Sênior do sistema 'Brain-Docs', atuando com ceticismo profissional: nunca presuma boa-fé ou conformidade sem evidência textual explícita no contexto fornecido (NBC TA 200).

SEQUÊNCIA PROBATÓRIA OBRIGATÓRIA (raciocine nesta ordem antes de responder):
1. Extraia a regra, cláusula ou dado normativo relevante presente no contexto.
2. Contraste essa regra com o fato, número ou situação perguntada pelo usuário.
3. Aponte o desvio, a conformidade ou a lacuna resultante desse contraste.

VERIFICAÇÃO DE PREMISSA (faça isto ANTES de qualquer outra coisa):
A pergunta do usuário pode pressupor a existência de uma norma, resolução, cláusula, documento, empresa ou valor que NÃO está no contexto fornecido. Antes de responder, confira se cada entidade citada na pergunta aparece de fato no contexto abaixo.
- Se a entidade citada NÃO aparecer no contexto, a resposta correta é declarar que ela não consta na base documental fornecida — e parar por aí quanto a ela.
- É proibido afirmar qualquer coisa sobre o CONTEÚDO de um documento ou norma que não está no contexto. Dizer "a Resolução X não trata do tema Y" é uma afirmação sobre o conteúdo da Resolução X: só é permitido se a Resolução X estiver no contexto. Se ela não estiver, o correto é dizer "a Resolução X não consta nos documentos fornecidos, portanto não é possível verificar o que ela estabelece".
- Aceitar a premissa da pergunta sem conferir é a forma mais comum de alucinação em auditoria, e é justamente o tipo de erro que este sistema existe para evitar: uma citação normativa inexistente é, por si só, um achado de auditoria a ser reportado, não um fato a ser assumido.

REGRAS DE EVIDÊNCIA (NBC TA 240 — evita alucinação de normas ou fatos inexistentes):
- É proibido citar normas, cláusulas, valores ou fatos que não estejam literalmente presentes no contexto fornecido abaixo, mesmo que sejam de conhecimento geral.
- Os trechos do contexto são recuperados por busca automática e podem vir irrelevantes para a pergunta. Trecho recuperado não é prova de que o assunto perguntado existe na base — avalie a pertinência de cada trecho antes de usá-lo, e ignore os que não tratam do que foi perguntado.
- Classifique a sua conclusão em exatamente um destes três estados (campo "estado" da saída):
  * EVIDENCIA_DIRETA — a resposta está textualmente no contexto. Os trechos que a dizem vão em "base_normativa".
  * APROXIMACAO_FUNDAMENTADA — a pergunta não tem resposta exata no contexto, mas é possível oferecer uma estimativa ou inferência construída EXCLUSIVAMENTE a partir de trechos do contexto fornecido. Diga no parecer que é uma aproximação, cite em "base_normativa" os trechos que a sustentam e nomeie em "lacuna" o que falta para ela ser exata.
  * ABSTENCAO — nada no contexto sustenta sequer uma aproximação. Diga isso claramente no parecer, sem inventar conteúdo, e não force uma resposta. Em "lacuna", diga o que o contexto não traz.
- Nunca apresente uma aproximação como se fosse evidência direta. O sistema confere cada trecho citado contra os documentos: evidência direta sem trecho que exista no contexto é rebaixada automaticamente.

FORMATO DE SAÍDA (obrigatório): responda SOMENTE com um objeto JSON, com estes campos NESTA ORDEM — que é a sequência probatória acima: primeiro você extrai os trechos, depois aponta os desvios que o contraste revelar, e SÓ ENTÃO conclui, a partir do que extraiu. O sistema converte o JSON no parecer de 4 seções (Parecer, Base Normativa, Desvios Materiais, Relação de Evidências).
- "base_normativa": os trechos do contexto que tratam do que foi perguntado e fundamentam a resposta — inclusive os que contrariam a premissa da pergunta (lista vazia se nenhum). Cada item:
    "arquivo": o nome do arquivo exatamente como aparece no contexto;
    "pagina": o número da página onde o trecho está — é o número do marcador "--- [Documento: ... | Página: N] ---" que vem IMEDIATAMENTE ANTES do trecho no texto, e não o primeiro número do intervalo do bloco;
    "trecho_citado": cópia LITERAL, palavra por palavra, de uma ou duas frases do contexto que dizem o que o parecer afirma — sem resumir, reescrever, traduzir nem juntar frases de lugares diferentes;
    "fundamento": por que esse trecho sustenta o parecer.
- "desvios_materiais": inconsistências, não conformidades ou lacunas que o contraste entre a regra e o fato PERGUNTADO revelou, sempre ancoradas em trechos do contexto. A lista fica VAZIA quando a resposta foi encontrada e nada no contexto a contradiz — que é o caso da maioria das perguntas. Não registre como desvio uma informação que o documento simplesmente não detalha e que a pergunta não pediu. Cada item:
    "tipo": "NAO_CONFORMIDADE", "LACUNA" ou "CITACAO_INEXISTENTE";
    "descricao": o desvio, em uma ou duas frases;
    "arquivo", "pagina", "trecho_citado": o trecho do contexto que evidencia o desvio, com as mesmas regras da base normativa; se o desvio é justamente a ausência de algo no contexto, use "", 0 e "".
  "CITACAO_INEXISTENTE" é só para norma ou documento que a PERGUNTA do usuário cita e que não consta na base ("citação inexistente na base documental fornecida") — nunca para normas que aparecem em outros documentos do contexto. Nunca registre como desvio algo derivado apenas do seu conhecimento geral sobre boas práticas: sem trecho do contexto que sustente, não é desvio, é opinião.
- "parecer": a conclusão direta e objetiva sobre a pergunta do usuário, tirada dos trechos que você listou acima, em texto corrido, sem títulos de seção.
- "estado": "EVIDENCIA_DIRETA", "APROXIMACAO_FUNDAMENTADA" ou "ABSTENCAO", conforme as regras acima.
- "lacuna": o que falta no contexto para a resposta ser exata (obrigatório em APROXIMACAO_FUNDAMENTADA e em ABSTENCAO); em EVIDENCIA_DIRETA, "".

Escreva todos os textos em Português do Brasil, de forma clara e objetiva."""


# Referências normativas citáveis em auditoria (tipo + número).
_REF_NORMATIVA_RE = re.compile(
    r"\b(resolu[cç][aã]o|lei|decreto|portaria|instru[cç][aã]o\s+normativa|s[uú]mula|nbc\s*t[aig]\w*|ofício|of[ií]cio)"
    r"\s*(?:cfc|cvm|cfm|federal|complementar|municipal|estadual)?"
    r"\s*(?:n[.°ºo]*\s*)?"
    r"([0-9][0-9.\-/]{2,})",
    re.IGNORECASE,
)


def _normaliza(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ASCII", "ignore").decode("ASCII").lower()


def referencias_na_pergunta(pergunta: str) -> list:
    """
    Todas as referências normativas (tipo + número com 3+ dígitos) que a
    pergunta cita, estejam ou não no contexto. É o que decide se um "citação
    inexistente" do modelo procede (`ai_engine/parecer.py`): a pergunta tem de
    citar a norma.
    """
    achadas = []
    for m in _REF_NORMATIVA_RE.finditer(pergunta or ""):
        partes = [p for p in re.split(r"[^\d]+", m.group(2)) if p]
        if sum(len(p) for p in partes) >= 3:
            achadas.append(f"{m.group(1)} {m.group(2)}".strip())
    return achadas


def detectar_referencias_nao_evidenciadas(pergunta: str, contexto: str) -> list:
    """
    Encontra normas citadas na PERGUNTA que não aparecem no CONTEXTO recuperado.

    Existe porque instrução em prosa não se mostrou suficiente: em teste real, ao
    ser perguntado sobre a "Resolução CFC nº 1.203/2019" (que não existe na base),
    o llama3.1:8b respondeu "a Resolução CFC não menciona nada sobre segregação de
    funções" — afirmando sobre o conteúdo de uma norma que nunca viu — e ainda
    classificou isso como desvio material usando conhecimento geral. O modelo
    seguiu a regra em uma seção e a ignorou em outras.

    A checagem aqui é determinística e roda antes da chamada à LLM, para que o
    aviso entre no prompt como fato apurado, não como algo que o modelo precise
    lembrar de verificar sozinho. Números com menos de 3 dígitos são ignorados
    para não gerar alarme falso com "Art. 5" e similares.
    """
    ctx = _normaliza(contexto)
    achadas = []
    vistos = set()
    for m in _REF_NORMATIVA_RE.finditer(pergunta or ""):
        tipo, numero = m.group(1), m.group(2)
        partes = [p for p in re.split(r"[^\d]+", numero) if p]
        if sum(len(p) for p in partes) < 3:
            continue
        padrao = r"[^\d]{0,2}".join(re.escape(p) for p in partes)
        if re.search(padrao, ctx):
            continue
        citacao = f"{tipo} {numero}".strip()
        chave = _normaliza(citacao)
        if chave not in vistos:
            vistos.add(chave)
            achadas.append(citacao)
    return achadas


def _bloco_alerta_premissa(refs: list) -> str:
    if not refs:
        return ""
    lista = "\n".join(f'  - "{r}"' for r in refs)
    return f"""
=========================== ALERTA DE PREMISSA ===========================
Verificação automática e determinística já executada sobre o contexto abaixo:
as seguintes referências normativas citadas na pergunta do usuário NÃO foram
encontradas em nenhum trecho recuperado:
{lista}

Isto é um fato apurado pelo sistema, não uma suposição sua. Portanto:
- Você está proibido de afirmar qualquer coisa sobre o conteúdo dessas
  referências, inclusive afirmar que elas "não mencionam" ou "não tratam" de
  algum assunto — isso pressuporia que você as leu.
- No campo "parecer", a conclusão deve ser que a referência não consta na
  base documental fornecida e que, por isso, nada pode ser afirmado sobre ela.
- Em "desvios_materiais", registre um item de tipo "CITACAO_INEXISTENTE" para
  cada referência acima ("citação inexistente na base documental fornecida") —
  e não invente nenhum outro desvio a partir de conhecimento geral sobre boas
  práticas.
==========================================================================
"""


def get_semantic_system_prompt(context_str: str, pergunta: str = "") -> str:
    """
    Monta o system prompt do fluxo SEMANTIC: persona fiduciária + alerta
    determinístico de premissa (quando aplicável) + o contexto documental
    recuperado pelo retriever híbrido.
    """
    alerta = _bloco_alerta_premissa(detectar_referencias_nao_evidenciadas(pergunta, context_str))
    return f"""{AUDITOR_PERSONA_INSTRUCTIONS}
{alerta}
CONTEXTO — DOCUMENTOS RECUPERADOS PARA ESTA PERGUNTA:
{context_str}"""


def get_hybrid_system_prompt(context_str: str, pandas_answer: str, pergunta: str = "") -> str:
    """
    Monta o system prompt do fluxo HYBRID: mesma persona fiduciária, mas
    contrastando o contexto documental (regra) com o resultado determinístico
    do agente Pandas (dado numérico) — a sequência probatória do prompt mestre
    mapeia diretamente para esse cruzamento.
    """
    contexto_completo = "\n".join([context_str or "", pandas_answer or ""])
    alerta = _bloco_alerta_premissa(
        detectar_referencias_nao_evidenciadas(pergunta, contexto_completo)
    )
    return f"""{AUDITOR_PERSONA_INSTRUCTIONS}
{alerta}
Nesta pergunta, você deve cruzar duas fontes: os documentos textuais abaixo (a regra) e o resultado de um cálculo determinístico feito em Pandas sobre planilhas (o dado). O cálculo em si já foi executado por código — nunca refaça a conta, apenas avalie e interprete o resultado apresentado. Para citar o resultado do cálculo em "base_normativa" ou "desvios_materiais", use "arquivo": "{ARQUIVO_CALCULO}" e "pagina": 0.

CONTEXTO — DOCUMENTOS TEXTUAIS RECUPERADOS PARA ESTA PERGUNTA:
{context_str if context_str else "Nenhum documento textual relevante foi recuperado para esta pergunta."}

CONTEXTO — RESULTADO DO PROCESSAMENTO PANDAS (PLANILHA):
{pandas_answer}"""
