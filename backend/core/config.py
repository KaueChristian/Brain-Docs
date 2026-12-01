import os
from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()

class Settings:
    """Configurações centrais do sistema focadas em Ollama Local."""
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    # qwen2.5:7b desde 24/09/2026 (antes llama3.1:8b). Escolhido por comparacao
    # medida no pipeline real, nao por reputacao: 36/39 acertos contra 27/39 do
    # llama3.1 no gabarito do corpus sintetico, sem o laco de repeticao do
    # llama, e cabe melhor na GPU (cache de contexto 2,3x menor) -- ver §7 do
    # PROJECT_CONTEXT e `tools/comparar_modelos.py`.
    OLLAMA_LLM_MODEL = os.getenv("OLLAMA_LLM_MODEL", "qwen2.5:7b")
    OLLAMA_EMBEDDING_MODEL = os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")
    # A janela precisa comportar o que o proprio PDR entrega: k documentos-pai
    # de ate PARENT_CHUNK_SIZE tokens. Com pais de ~217 tokens (o tamanho fora
    # de spec que a Etapa 1 corrigiu), 10 deles cabiam de sobra em 8.192; com
    # pais de 1.500-2.000, nao cabem. Medido: prompt de 14.487 tokens com
    # num_ctx=8192 chegou ao modelo com 8.192 (o Ollama corta em silencio) e a
    # resposta negou um contrato que estava no contexto; com 16.384 o prompt
    # entrou inteiro e a resposta saiu correta e com as 4 secoes.
    OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "16384"))

    # Teto de tokens gerados por chamada. Sem ele, o llama3.1 entrou em laco de
    # repeticao reproduzivel (repetia "Desvios Materiais / Relacao de
    # Evidencias" sem parar) e uma resposta durou 28 min ate o cliente
    # desconectar. Nenhuma resposta legitima de nenhum modelo testado passou de
    # 400 tokens; 1.536 da ~4x de folga para pareceres longos. Quando o teto e
    # atingido, a resposta sai com um aviso explicito (`routes.AVISO_CORTE`),
    # nunca cortada em silencio.
    # 1.536 -> 2.048 na Etapa 3 (10/11/2026): com a saida em JSON na ordem
    # evidencia -> conclusao, o parecer e o ULTIMO campo, entao um corte no teto
    # perde justamente a conclusao. Maximo medido no gabarito: 1.234 tokens
    # (antes, em markdown, 353). O orcamento da entrada (CTX-1) desconta o teto.
    OLLAMA_NUM_PREDICT = int(os.getenv("OLLAMA_NUM_PREDICT", "2048"))

    # Reserva da janela para instrucoes do prompt, historico e a resposta. O
    # que sobra e o teto do contexto documental (ver `montar_contexto`).
    # 3.000 -> 4.000 na troca para o qwen2.5 (24/09/2026): o orcamento e
    # contado em cl100k, e o qwen tokeniza digito a digito -- medido com
    # `tools/calibrate_tokenizer.py`, o proxy subestima o qwen em ate ~18% em
    # texto com valores monetarios. Com 3.000 e o teto de resposta
    # (OLLAMA_NUM_PREDICT=1.536), o pior prompt medido (14.375 tokens reais)
    # deixava so ~470 tokens de folga; com 4.000 a folga cobre ~11% de vies
    # sobre o contexto documental inteiro sem cair no corte silencioso da janela.
    CONTEXT_TOKEN_RESERVE = int(os.getenv("CONTEXT_TOKEN_RESERVE", "4000"))

    # CTX-1 (Etapa 3): o orcamento do contexto documental deixou de ser "janela
    # menos uma reserva fixa" e passou a ser CONTADO por consulta: janela menos
    # o teto da resposta, menos uma margem, menos o que o prompt de fato leva
    # alem dos documentos (instrucoes, alerta de premissa, historico e
    # pergunta). A reserva fixa acima so vale para quem chama `montar_contexto`
    # sem orcamento (testes antigos). Medido em 10/09: com 4 turnos de historico
    # a entrada passava de 6.800 tokens sem nada contar o historico.
    CONTEXT_SAFETY_MARGIN = int(os.getenv("CONTEXT_SAFETY_MARGIN", "256"))
    # O orcamento e contado em cl100k e o qwen2.5 tokeniza mais (digito a
    # digito): ~3% em texto normativo, ate ~18% numa frase so de valores em R$
    # (`tools/calibrate_tokenizer.py`, 24/09). 1,12 cobre o texto real do
    # acervo, que mistura os dois; o que sobrar de vies cai na margem acima.
    TOKENIZER_BIAS_FACTOR = float(os.getenv("TOKENIZER_BIAS_FACTOR", "1.12"))

    # CTX-2 (Etapa 3): historico limitado. A tela reenviava a conversa inteira,
    # inclusive a pergunta atual, a cada consulta; o historico ia inteiro para o
    # roteador, para a reescrita e para a sintese, sem limite nenhum.
    HISTORY_TOKEN_BUDGET = int(os.getenv("HISTORY_TOKEN_BUDGET", "1200"))
    HISTORY_MAX_MESSAGES = int(os.getenv("HISTORY_MAX_MESSAGES", "6"))
    # Parecer anterior entra no historico so pela conclusao (secao "Parecer"),
    # e no maximo com este tamanho: a Base Normativa e a Relacao de Evidencias
    # dele citam paginas de um contexto que nao esta no prompt atual, e reenvia-
    # las convidaria o modelo a citar o que nao leu nesta consulta.
    HISTORY_AI_MAX_TOKENS = int(os.getenv("HISTORY_AI_MAX_TOKENS", "300"))

    # REC-2 (Etapa 3): limiar de relevancia. Cada documento-pai recebe
    #   relevancia = cosseno do melhor filho + PESO * cobertura lexical (IDF)
    # e so entra no contexto com relevancia >= RELEVANCE_MIN_SCORE. Sem nenhum
    # pertinente, o sistema se abstem SEM chamar o modelo. Calibrado no acervo
    # real com `tools/calibrar_relevancia.py` (10/11/2026): o cosseno sozinho
    # nao separa (pergunta fora do acervo ate 0,753; pai com o fato a partir de
    # 0,713), a combinacao separa: melhor pai com o fato >= 1,007 nas 10
    # perguntas do gabarito; melhor candidato de 8 perguntas fora do acervo
    # <= 0,848; pior pergunta legitima sobre o acervo (so de passagem nele)
    # 0,897. O limiar fica no meio da faixa vazia entre 0,848 e 0,897, porque
    # errar para cima custa mais: abstencao indevida recusa o que o acervo sabe,
    # passagem indevida so devolve ao modelo a decisao de se abster.
    RELEVANCE_MIN_SCORE = float(os.getenv("RELEVANCE_MIN_SCORE", "0.87"))
    RELEVANCE_LEXICAL_WEIGHT = float(os.getenv("RELEVANCE_LEXICAL_WEIGHT", "0.3"))
    # Quantos filhos a busca densa examina para pontuar os pais.
    RELEVANCE_CHILD_POOL = int(os.getenv("RELEVANCE_CHILD_POOL", "40"))

    # ING-2 (Etapa 3): pre-processamento OpenCV das paginas que vao para o OCR.
    # Cada passo liga e desliga sozinho, e o padrao de cada um vem de medicao
    # (`tools/medir_preprocessamento_ocr.py`, 10/11/2026: 7 paginas com texto
    # verdadeiro conhecido, escaneamento simulado leve e forte, docTR real):
    #   - deskew: escaneamento forte (3,5 graus) de 55,8% para 98,2% das
    #     palavras; leve, de 97,2% para 98,5%. Caixas no lugar certo depois da
    #     rotacao inversa (erro mediano ~0,1% da largura). LIGADO.
    #   - denoise: com o deskew ligado, nenhum ganho medido (98,5 = 98,5;
    #     98,2 = 98,2) e +0,25 s por pagina. DESLIGADO ate haver acervo
    #     escaneado real em que ele ajude.
    #   - binarizacao: PIORA cerca de 2 pontos (o docTR e uma rede treinada em
    #     imagem comum de documento). DESLIGADO.
    OCR_DESKEW = os.getenv("OCR_DESKEW", "true").lower() == "true"
    OCR_DENOISE = os.getenv("OCR_DENOISE", "false").lower() == "true"
    OCR_BINARIZE = os.getenv("OCR_BINARIZE", "false").lower() == "true"

    DATA_DIR = os.getenv("DATA_DIR", "../data/raw_pdfs")
    CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "../data/chromadb_store")
    STRUCTURED_DATA_DIR = os.getenv("STRUCTURED_DATA_DIR", "../data/structured")
    PARENT_STORE_DIR = os.getenv("PARENT_STORE_DIR", "../data/parent_store")
    # ING-9: caixas das palavras, base do destaque visual da citacao.
    COORD_STORE_DIR = os.getenv("COORD_STORE_DIR", "../data/coords_store")
    # Diario de indexacoes em curso: uma marca por arquivo, apagada so quando o
    # indice daquele arquivo esta consistente (concluido ou limpo). Uma marca
    # que sobrevive a queda do processo diz, na proxima subida, o que purgar.
    INGEST_JOURNAL_DIR = os.getenv("INGEST_JOURNAL_DIR", "../data/ingest_journal")
    # Etapa 2 (diferencial #3): registro imutável de consultas, dossiês e
    # pista de auditoria para reprodutibilidade e determinismo.
    AUDIT_LOG_DIR = os.getenv("AUDIT_LOG_DIR", "../data/audit_logs")
    # Etapa 7 (GOV-4, Fase 5): log estruturado encadeado (JSONL com cadeia
    # SHA-256) para eventos de governança, LGPD, RBAC e eliminações.
    GOVERNANCE_LOG_DIR = os.getenv("GOVERNANCE_LOG_DIR", "../data/governance_logs")
    # Etapa 7 (GOV-4, Fase 5): pseudo-anonimização LGPD determinística antes da
    # vetorização e gravação de coordenadas (CPF, RG, e-mail, telefone, nomes
    # qualificados de pessoas físicas).
    LGPD_ANONYMIZATION_ENABLED = os.getenv("LGPD_ANONYMIZATION_ENABLED", "true").lower() == "true"
    # Etapa 7 (GOV-4, Fase 5): classificação RBAC padrão quando o documento não
    # traz marcação explícita nem é normativo público.
    RBAC_DEFAULT_LEVEL = os.getenv("RBAC_DEFAULT_LEVEL", "interno")
    # Preferências operacionais persistidas pela tela de Configurações e Perfil
    # (`GET/PATCH /api/settings`). Sobrepõe os padrões ao subir o servidor sem
    # exigir edição manual de `.env`.
    RUNTIME_SETTINGS_PATH = os.getenv("RUNTIME_SETTINGS_PATH", "../data/runtime_settings.json")
    AUDITOR_AREA_ATUACAO = os.getenv("AUDITOR_AREA_ATUACAO", "geral")
    AUDITOR_ESTILO_PARECER = os.getenv("AUDITOR_ESTILO_PARECER", "padrao")
    AUDITOR_FOCO_PROFISSIONAL = os.getenv("AUDITOR_FOCO_PROFISSIONAL", "")
    AUDITOR_INSTRUCOES_ADICIONAIS = os.getenv("AUDITOR_INSTRUCOES_ADICIONAIS", "")
    # Quanto a remocao espera a indexacao cancelada parar (ela para entre
    # paginas/lotes, nao no meio de uma chamada ao modelo de OCR/embedding).
    INGEST_CANCEL_TIMEOUT = float(os.getenv("INGEST_CANCEL_TIMEOUT", "180"))

    # CHK-1: a partir da Etapa 1 estes valores estao em TOKENS, nao em
    # caracteres -- o splitter usa `count_tokens` como length_function. Os
    # mesmos numeros lidos como caracteres produziam pais de ~217 tokens.
    # Pai: 1.500-2.000 tokens (fase-1-infraestrutura-semantica, "Documentos Pai").
    # O valor e o TETO do splitter, por isso vale 2.000 e nao 1.800: o
    # empacotamento junta blocos inteiros de pagina, entao um teto mais baixo
    # deixa sobra grande sempre que o proximo bloco nao cabe. Medido no acervo
    # real (documento.pdf, 96 paginas): teto 1.800 -> mediana 1.335 e 36% dos
    # pais na faixa; teto 2.000 -> mediana 1.517 e 55% na faixa, sem nenhum pai
    # acima do limite superior da especificacao.
    PARENT_CHUNK_SIZE = int(os.getenv("PARENT_CHUNK_SIZE", "2000"))
    PARENT_CHUNK_OVERLAP = int(os.getenv("PARENT_CHUNK_OVERLAP", "200"))
    # Filho: 100-200 tokens pela mesma especificacao ("focados em fatos
    # isolados"). Estava em 400, e como a medida era em caracteres o filho real
    # ficava ainda menor -- os dois lados do PDR estavam fora do spec, nao so o
    # pai apontado pelo CHK-1.
    CHILD_CHUNK_SIZE = int(os.getenv("CHILD_CHUNK_SIZE", "180"))
    CHILD_CHUNK_OVERLAP = int(os.getenv("CHILD_CHUNK_OVERLAP", "36"))

    # CHK-3: piso de conteudo util (sem contar o cabecalho de pagina) para um
    # trecho merecer virar documento-pai proprio.
    MIN_PARENT_CHARS = int(os.getenv("MIN_PARENT_CHARS", "120"))

    # REC-1: metrica de similaridade da colecao. O default do Chroma e L2, que
    # nao e a metrica para a qual embeddings de texto sao treinados.
    CHROMA_DISTANCE_METRIC = os.getenv("CHROMA_DISTANCE_METRIC", "cosine")

    # CHK-5: o nomic-embed-text exige prefixo declarando a tarefa.
    EMBED_PREFIX_DOCUMENT = os.getenv("EMBED_PREFIX_DOCUMENT", "search_document: ")
    EMBED_PREFIX_QUERY = os.getenv("EMBED_PREFIX_QUERY", "search_query: ")

settings = Settings()

class DBSettings(BaseSettings):
    """Banco local em arquivo (SQLite) — sem servidor externo para desenvolvimento single-dev."""
    DATABASE_URL: str = "sqlite:///../data/braindocs.db"

    @property
    def database_url(self) -> str:
        return self.DATABASE_URL


DB_settings = DBSettings()