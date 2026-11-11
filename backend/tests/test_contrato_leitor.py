"""
Contrato entre o markdown do parecer e o leitor de documentos (Etapa 4).

A tela liga cada item citado do parecer ao trecho destacado no PDF pela LINHA
do markdown: `marcacoesPorLinha`, em `frontend/src/features/visualizador/marcacoes.ts`,
conta as linhas `- ` sob "## Base Normativa" e "## Desvios Materiais" e casa a
n-ésima linha com o n-ésimo item do parecer estruturado. Se `renderizar_markdown`
mudar de formato (um item em duas linhas, outra ordem, outro título de seção),
o atalho de um item pode abrir o trecho de OUTRO — e é isto que estes testes
pegam. A tela fecha na dúvida (contagem diferente = seção sem atalho), mas só
este lado sabe se o formato mudou de propósito.

`_itens_por_secao` é a mesma leitura que o frontend faz, linha por linha.
"""
import re

from ai_engine.parecer import (
    DesvioModelo,
    ItemBaseModelo,
    ParecerModelo,
    TrechoContexto,
    renderizar_markdown,
    verificar_parecer,
)

_TITULO = re.compile(r"^#{1,6}\s+(.+?)\s*$")
_SECOES = {"base normativa": "base", "desvios materiais": "desvio"}


def _itens_por_secao(markdown: str) -> dict:
    """Linhas `- ` de cada seção com citação, como `marcacoesPorLinha` as lê."""
    itens = {"base": [], "desvio": []}
    secao = None
    for linha in markdown.split("\n"):
        titulo = _TITULO.match(linha)
        if titulo:
            secao = _SECOES.get(titulo.group(1).lower())
        elif secao and linha.startswith("- "):
            itens[secao].append(linha)
    return itens


def _contexto():
    contrato = TrechoContexto(
        arquivo="CONTRATO_045_2024.pdf", pagina_inicial=1, pagina_final=2,
        conteudo=(
            "--- [Documento: CONTRATO_045_2024.pdf | Página: 1] ---\n"
            "CLÁUSULA PRIMEIRA – DO OBJETO. Prestação de serviços de auditoria independente "
            "sobre as demonstrações contábeis do Município.\n"
            "--- [Documento: CONTRATO_045_2024.pdf | Página: 2] ---\n"
            "CLÁUSULA TERCEIRA – DA VIGÊNCIA. O presente contrato terá vigência até 31/12/2025, "
            "contada da data de sua assinatura."
        ),
    )
    edital = TrechoContexto(
        arquivo="EDITAL_PREGAO_12_2024.pdf", pagina_inicial=3, pagina_final=3,
        conteudo="--- [Documento: EDITAL_PREGAO_12_2024.pdf | Página: 3] ---\n"
                 "Art. 9º O prazo de execução dos serviços será de 180 (cento e oitenta) dias.",
    )
    return [contrato, edital]


def _parecer():
    """Um parecer com tudo o que muda a forma de um item: conferido, corrigido,
    não localizado, de dois arquivos, desvio com e sem trecho e o acrescentado
    pelo sistema, mais a "Verificação automática" (outra lista, com `> - `)."""
    modelo = ParecerModelo(
        parecer="A vigência vai até 31/12/2025 e o prazo de execução é de 180 dias.",
        estado="EVIDENCIA_DIRETA",
        base_normativa=[
            ItemBaseModelo(arquivo="CONTRATO_045_2024.pdf", pagina=2,
                           trecho_citado="O presente contrato terá vigência até 31/12/2025", fundamento="prazo de vigência"),
            # página errada: o sistema corrige para a 1
            ItemBaseModelo(arquivo="CONTRATO_045_2024.pdf", pagina=2,
                           trecho_citado="Prestação de serviços de auditoria independente", fundamento="objeto"),
            ItemBaseModelo(arquivo="EDITAL_PREGAO_12_2024.pdf", pagina=3,
                           trecho_citado="O prazo de execução dos serviços será de 180", fundamento="prazo de execução"),
            # não está em lugar nenhum
            ItemBaseModelo(arquivo="EDITAL_PREGAO_12_2024.pdf", pagina=7,
                           trecho_citado="a multa será de dez por cento do valor global", fundamento="multa"),
        ],
        desvios_materiais=[
            DesvioModelo(tipo="NAO_CONFORMIDADE", descricao="O prazo do edital diverge do contrato.",
                         arquivo="EDITAL_PREGAO_12_2024.pdf", pagina=3,
                         trecho_citado="O prazo de execução dos serviços será de 180"),
            DesvioModelo(tipo="LACUNA", descricao="O contrato não prevê multa.",
                         arquivo="CONTRATO_045_2024.pdf", pagina=0, trecho_citado=""),
        ],
    )
    return verificar_parecer(modelo, _contexto(), ["Resolução CFC nº 9.999/2099"],
                             pergunta="O contrato cumpre a Resolução CFC nº 9.999/2099?")


def test_uma_linha_por_item_na_ordem_do_parecer_e_com_o_arquivo_dele():
    p = _parecer()
    itens = _itens_por_secao(renderizar_markdown(p))

    assert len(itens["base"]) == len(p.base_normativa) == 4
    for linha, item in zip(itens["base"], p.base_normativa):
        assert item.arquivo in linha

    # o desvio do sistema (citação inexistente, sem arquivo) também é uma linha
    assert len(itens["desvio"]) == len(p.desvios_materiais) == 3
    for linha, desvio in zip(itens["desvio"], p.desvios_materiais):
        if desvio.arquivo:
            assert desvio.arquivo in linha


def test_o_selo_da_conferencia_fica_na_linha_do_proprio_item():
    """O selo é o atalho para o documento: precisa estar DENTRO do item que ele confere."""
    p = _parecer()
    itens = _itens_por_secao(renderizar_markdown(p))
    situacoes = [e.verificacao.situacao for e in p.base_normativa]
    assert situacoes == ["conferido", "local_corrigido", "conferido", "nao_localizado"]

    assert itens["base"][0].endswith("· trecho conferido no documento")
    assert itens["base"][1].endswith("· trecho conferido no documento; referência corrigida")
    assert itens["base"][3].endswith("· trecho não localizado no documento")
    assert itens["desvio"][0].endswith("· trecho conferido no documento")
    # desvio sem trecho não tem selo: não há lugar no documento para abrir
    assert "trecho" not in itens["desvio"][1].split("—")[-1]


def test_a_verificacao_automatica_nao_conta_como_item_citado():
    p = _parecer()
    assert p.ajustes  # a correção de página e o desvio do sistema aparecem lá
    md = renderizar_markdown(p)
    assert "> - " in md
    itens = _itens_por_secao(md)
    assert all(not linha.startswith("> ") for linha in itens["base"] + itens["desvio"])


def test_secao_sem_citacao_nao_tem_linha_de_item():
    modelo = ParecerModelo(parecer="Não há base no acervo.", estado="ABSTENCAO", lacuna="sem trecho")
    itens = _itens_por_secao(renderizar_markdown(verificar_parecer(modelo, _contexto())))
    assert itens == {"base": [], "desvio": []}
