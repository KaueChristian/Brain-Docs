"""
Testes da construcao dos documentos-pai (CHK-1, CHK-2, CHK-3) e dos metadados
reais (ING-4 + vigencia).

Cobrem comportamento que nao existia antes da Etapa 1, entao nao substituem
nenhum teste anterior.
"""

from data_processing.chunker import (
    RE_PAGE_HEADER,
    construir_documentos_pai,
    construir_documentos_pai_de_texto,
)
from data_processing.ocr_pipeline import PaginaExtraida
from data_processing.token_utils import count_tokens
from core.config import settings


CLAUSULA = (
    "CLÁUSULA {n} - DAS OBRIGAÇÕES. O contratado obriga-se a manter, durante toda a "
    "execução do contrato, todas as condições de habilitação e qualificação exigidas "
    "na licitação, apresentando mensalmente a comprovação de regularidade fiscal e "
    "trabalhista, sob pena de rescisão unilateral do ajuste e aplicação das sanções "
    "administrativas previstas no instrumento convocatório e na legislação de regência. "
)


def paginas_sinteticas(n_paginas: int, repeticoes: int = 2) -> list:
    """Paginas curtas de proposito: uma so nao chega perto de 1.500 tokens."""
    return [
        PaginaExtraida(
            numero=i + 1,
            texto="".join(CLAUSULA.format(n=i * repeticoes + j) for j in range(repeticoes)),
            origem="nativo",
        )
        for i in range(n_paginas)
    ]


# --- CHK-1 -----------------------------------------------------------------

def test_documento_pai_atravessa_paginas_para_atingir_o_tamanho_de_spec():
    """
    O gargalo real do CHK-1: com uma pagina por Document, nenhum pai podia
    passar do tamanho de uma pagina, qualquer que fosse o chunk_size.
    """
    paginas = paginas_sinteticas(40)
    tokens_por_pagina = count_tokens(paginas[0].texto)

    docs = construir_documentos_pai(paginas, "contrato.pdf")
    tokens = [count_tokens(d.page_content) for d in docs]

    print(f"\n  [ENTRADA] 40 páginas de ~{tokens_por_pagina} tokens cada")
    print(f"  [SAÍDA]   {len(docs)} documento(s)-pai")
    for d, t in zip(docs, tokens):
        print(f"            {t:>5} tokens | páginas {d.metadata['paginas']}")

    assert tokens_por_pagina < 1500, "fixture inválida: a página sozinha já teria o tamanho alvo"
    assert max(tokens) > tokens_por_pagina, "o pai continuou preso ao tamanho de uma página"
    assert any(1500 <= t <= 2000 for t in tokens)
    # Nenhum pai pode ultrapassar o teto configurado de forma relevante.
    assert max(tokens) <= settings.PARENT_CHUNK_SIZE * 1.2


def test_metadados_de_pagina_cobrem_o_intervalo_do_trecho():
    docs = construir_documentos_pai(paginas_sinteticas(40), "contrato.pdf")
    primeiro = docs[0]

    paginas = [int(p) for p in primeiro.metadata["paginas"].split(",")]
    print(f"\n  [SAÍDA] pagina={primeiro.metadata['pagina']} "
          f"inicial={primeiro.metadata['pagina_inicial']} final={primeiro.metadata['pagina_final']}")
    print(f"          paginas={primeiro.metadata['paginas']}")

    assert primeiro.metadata["pagina"] == primeiro.metadata["pagina_inicial"]
    assert primeiro.metadata["pagina_final"] >= primeiro.metadata["pagina_inicial"]
    assert paginas[0] == primeiro.metadata["pagina_inicial"]
    assert paginas[-1] == primeiro.metadata["pagina_final"]


def test_toda_pagina_com_texto_permanece_referenciada_no_indice():
    """Nenhuma página pode sumir silenciosamente ao concatenar (regressão ING-3)."""
    paginas = paginas_sinteticas(40)
    docs = construir_documentos_pai(paginas, "contrato.pdf")

    referenciadas = set()
    for d in docs:
        referenciadas.update(int(p) for p in d.metadata["paginas"].split(","))
    marcadas = {int(m.group(2)) for d in docs for m in RE_PAGE_HEADER.finditer(d.page_content)}

    print(f"\n  [ENTRADA] 40 páginas")
    print(f"  [SAÍDA]   {len(referenciadas)} referenciadas em metadado, {len(marcadas)} marcadas no texto")

    assert referenciadas == set(range(1, 41))
    assert marcadas == set(range(1, 41))


def test_pai_cortado_no_meio_da_pagina_carrega_o_marcador_dela():
    """
    BUG-CHK-4: toda pagina que o metadado atribui a um pai precisa estar
    marcada no TEXTO desse pai. Senao o sistema cita uma pagina que o modelo
    nao consegue enxergar no contexto.
    """
    docs = construir_documentos_pai(paginas_sinteticas(40), "contrato.pdf")

    continuacoes = 0
    for anterior, atual in zip(docs, docs[1:]):
        no_texto = [int(m.group(2)) for m in RE_PAGE_HEADER.finditer(atual.page_content)]
        no_metadado = [int(p) for p in atual.metadata["paginas"].split(",")]
        print(f"\n  paginas={atual.metadata['paginas']} | marcadores={no_texto}")

        assert RE_PAGE_HEADER.match(atual.page_content), "pai não começa com marcador de página"
        assert set(no_texto) == set(no_metadado)
        if no_texto[0] == int(anterior.metadata["pagina_final"]):
            continuacoes += 1

    # Garante que a fixture de fato exercita o corte no meio de uma pagina.
    assert continuacoes > 0, "fixture inválida: nenhum pai começou no meio de uma página"


# --- CHK-2 -----------------------------------------------------------------

def test_corte_ocorre_em_fronteira_normativa():
    paginas = paginas_sinteticas(40)
    docs = construir_documentos_pai(paginas, "contrato.pdf")

    inicios = []
    for d in docs:
        corpo = RE_PAGE_HEADER.sub("", d.page_content).strip()
        inicios.append(corpo[:40])

    print(f"\n  [SAÍDA] início de cada documento-pai:")
    for i in inicios:
        print(f"           {i!r}")

    normativos = sum(1 for i in inicios if i.startswith("CLÁUSULA"))
    assert normativos == len(inicios), "algum pai começou no meio de uma cláusula"


# --- CHK-3 -----------------------------------------------------------------

def test_fragmento_degenerado_e_fundido_e_nao_vira_documento_proprio():
    paginas = paginas_sinteticas(6)
    paginas.append(PaginaExtraida(numero=7, texto="FIM", origem="nativo"))

    docs = construir_documentos_pai(paginas, "contrato.pdf")
    corpos = [RE_PAGE_HEADER.sub("", d.page_content).strip() for d in docs]

    print(f"\n  [ENTRADA] 6 páginas normais + 1 página contendo apenas 'FIM'")
    print(f"  [SAÍDA]   {len(docs)} documento(s)-pai; menor corpo = {min(len(c) for c in corpos)} chars")

    assert all(len(c) >= settings.MIN_PARENT_CHARS for c in corpos)
    assert any("FIM" in c for c in corpos), "o conteúdo da página degenerada foi perdido"


def test_documento_legitimamente_curto_continua_indexado():
    """Filtrar por tamanho minimo nao pode apagar um despacho de uma pagina."""
    paginas = [PaginaExtraida(numero=1, texto="Defiro o pedido. Encaminhe-se ao setor competente.", origem="nativo")]
    docs = construir_documentos_pai(paginas, "despacho.pdf")

    print(f"\n  [ENTRADA] documento de 1 página com {len(paginas[0].texto)} chars")
    print(f"  [SAÍDA]   {len(docs)} documento(s)-pai")

    assert len(docs) == 1
    assert "Defiro o pedido" in docs[0].page_content


# --- ING-4 + vigencia ------------------------------------------------------

def test_metadados_sao_extraidos_do_documento_e_nao_constantes():
    texto = (
        "CONTRATO Nº 045/2024 firmado pela Prefeitura Municipal de Contagem.\n"
        "CLÁUSULA PRIMEIRA - DO OBJETO. Auditoria das demonstrações contábeis do "
        "exercício de 2023, nos termos da Lei nº 14.133/2021.\n"
        "CLÁUSULA SEGUNDA - DA VIGÊNCIA. O prazo de vigência até 31/12/2025."
    )
    docs = construir_documentos_pai_de_texto(texto, "contrato_045.pdf")
    meta = docs[0].metadata

    print(f"\n  [SAÍDA] tipo={meta['tipo_documento']} jurisdicao={meta['jurisdicao']} "
          f"ano_fiscal={meta['ano_fiscal']}")
    print(f"          vigencia_fim={meta['vigencia_fim']} normas={meta['normas_citadas']}")

    assert meta["tipo_documento"] == "contrato"
    assert meta["jurisdicao"] == "municipal"
    assert meta["ano_fiscal"] == "2023"
    assert meta["vigencia_fim"] == "2025-12-31"
    assert "14.133" in meta["normas_citadas"]


def test_metadado_indeterminado_quando_o_texto_nao_permite_decidir():
    """Constante falsa foi o defeito do ING-4; inventar um default seria repeti-lo."""
    docs = construir_documentos_pai_de_texto(
        "Anotações diversas sobre o andamento dos trabalhos da equipe.", "notas.txt"
    )
    meta = docs[0].metadata

    print(f"\n  [SAÍDA] tipo={meta['tipo_documento']} jurisdicao={meta['jurisdicao']} "
          f"status_vigencia={meta['status_vigencia']}")

    assert meta["tipo_documento"] == "indeterminado"
    assert meta["jurisdicao"] == "indeterminado"
    assert meta["status_vigencia"] == "indeterminado"


def test_metadados_sao_escalares_aceitos_pelo_chroma():
    """O Chroma rejeita metadado None ou aninhado, e o filho herda o do pai."""
    docs = construir_documentos_pai(paginas_sinteticas(4), "contrato.pdf")

    for d in docs:
        for chave, valor in d.metadata.items():
            assert valor is not None, f"metadado {chave!r} veio None"
            assert isinstance(valor, (str, int, float, bool)), f"{chave!r} = {type(valor)}"

    print(f"\n  [SAÍDA] {len(docs[0].metadata)} campos, todos escalares não-nulos")
