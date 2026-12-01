"""
Filtro NER / Pseudo-Anonimização LGPD determinístico (GOV-4, Fase 5).

Intercepta o texto dos documentos ANTES da vetorização (ChromaDB), do
armazenamento de pais (`parent_store`) e da gravação de coordenadas
(`coords_store`), substituindo dados pessoais de pessoas naturais (LGPD,
Lei nº 13.709/2018) por pseudônimos consistentes dentro do documento:

- CPF:       `[CPF_OCULTO_1]`, `[CPF_OCULTO_2]`, ...
- RG:        `[RG_OCULTO_1]`, ...
- E-mail:    `[EMAIL_OCULTO_1]`, ...
- Telefone:  `[TELEFONE_OCULTO_1]`, ...
- Pessoa:    `[PESSOA_OCULTA_1]`, ... (nomes de pessoas físicas em contexto
             de dado pessoal / qualificação civil)

Por que determinístico e sem LLM/download externo (decisão §7):
- execução 100% local e sem rede;
- mesma entrada sempre produz os mesmos pseudônimos (compatível com o
  Diferencial #3 — reprodutibilidade);
- preserva integralmente nomes de pessoas jurídicas (empresas contratadas),
  órgãos públicos, normas, artigos, valores monetários e datas de auditoria;
- mesma entidade em páginas diferentes do mesmo documento recebe o MESMO
  pseudônimo (pseudo-anonimização, permitindo checar consistência sem expor
  o dado cru ao índice ou ao LLM).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


# --- Padrões de detecção -----------------------------------------------------

# CPF formatado: NNN.NNN.NNN-NN (não colide com CNPJ NN.NNN.NNN/NNNN-NN nem
# com numeração CNJ NNNNNNN-NN.NNNN.N.NN.NNNN).
_RE_CPF_FORMATADO = re.compile(r"(?<!\d)(\d{3}\.\d{3}\.\d{3}-\d{2})(?!\d)")

# CPF sem pontuação: só quando ancorado por "CPF" no texto imediato.
_RE_CPF_ANCORADO = re.compile(
    r"(\bCPF(?:/MF)?\s*(?:(?:sob\s+o\s+)?n[ºo°.]?\s*)?:?\s*)(\d{11})(?!\d)",
    re.IGNORECASE,
)

# RG: sempre ancorado por rótulo explícito para não confundir com números de
# contrato, norma, processo ou valores monetários.
_ORGAOS_RG = (
    r"SSP|PC|DGPC|IFP|SESP|DETRAN|SDS|SEJUSP|DIC|IGP|II|PTC|DPF|SJS|SSPC|PM|CGP|SPTC"
)
_RE_RG_ANCORADO = re.compile(
    r"(\b(?:R\.?G\.?|Registro\s+Geral|C[ée]dula\s+de\s+Identidade|"
    r"Carteira\s+de\s+Identidade|Identidade)\s*"
    r"(?:(?:sob\s+o\s+)?n[ºo°.]?\s*)?:?\s*)"
    r"((?:[A-Z]{2}[-.\s])?\d{1,3}(?:\.?\d{3}){1,2}(?:-[0-9Xx])?"
    r"(?:\s+(?:" + _ORGAOS_RG + r")(?:[/\-][A-Z]{2})?)?)",
    re.IGNORECASE,
)

# E-mail pessoal/corporativo.
_RE_EMAIL = re.compile(
    r"\b([a-zA-Z0-9._%+-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)\b"
)

# Telefone brasileiro com DDD entre parênteses ou ancorado por rótulo.
_RE_TELEFONE_DDD = re.compile(
    r"(?<!\d)((?:\+55\s*)?\(\d{2}\)\s*9?\d{4}[-.\s]?\d{4})(?!\d)"
)
_RE_TELEFONE_ANCORADO = re.compile(
    r"(\b(?:Tel(?:efone)?\.?|Cel(?:ular)?\.?|WhatsApp|Fone)\s*:?\s*)"
    r"((?:\+55\s*)?(?:\(?\d{2}\)?\s*)?9?\d{4}[-.\s]\d{4})(?!\d)",
    re.IGNORECASE,
)

# Nome próprio candidato (2 a 6 palavras capitalizadas, com partículas opcionais).
_PARTICULA = r"(?:da|de|do|das|dos|e)"
_PALAVRA_NOME = r"[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]{1,30}"
_PALAVRA_NOME_MAIUSC = r"[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,30}"
_NOME_TITULO = (
    rf"{_PALAVRA_NOME}(?:\s+(?:{_PARTICULA}\s+)?{_PALAVRA_NOME}){{1,5}}"
)
_NOME_MAIUSC = (
    rf"{_PALAVRA_NOME_MAIUSC}(?:\s+(?:DA|DE|DO|DAS|DOS|E)\s+{_PALAVRA_NOME_MAIUSC}|\s+{_PALAVRA_NOME_MAIUSC}){{1,5}}"
)
_NOME_CANDIDATO = rf"(?:{_NOME_TITULO}|{_NOME_MAIUSC})"

# Padrão A: nome seguido imediatamente de qualificação civil / documento pessoal.
_RE_PESSOA_QUALIFICADA = re.compile(
    rf"\b({_NOME_CANDIDATO})"
    r"(?=\s*,\s*(?:brasileir[oa]|estrangeir[oa]|portador[a]?\s+d[oa]|"
    r"inscrit[oa]\s+no\s+CPF|RG\b|R\.G\.|CPF\b|nascid[oa]\s+em|"
    r"residente\s+e\s+domiciliad[oa]|solteir[oa]|casad[oa]|divorciad[oa]|vi[uú]v[oa]))"
)

# Padrão B: nome precedido por pronome de tratamento ou campo explícito de pessoa natural.
_RE_PESSOA_ROTULADA = re.compile(
    r"(\b(?:Sr\.|Sra\.|Senhor(?:a)?|Titular|Benefici[aá]ri[oa]|Servidor(?:a)?|"
    r"Empregad[oa]|Funcion[aá]ri[oa]|Contribuinte|Pessoa\s+F[ií]sica)\s*:?\s+)"
    rf"({_NOME_CANDIDATO})\b"
)

# Palavras que indicam pessoa jurídica, órgão público, cargo ou título estrutural
# — nunca mascaradas como nome de pessoa física.
_TERMOS_NAO_PESSOA = frozenset({
    "ltda", "eireli", "epp", "me", "sa", "cia", "companhia", "empresa",
    "municipio", "prefeitura", "secretaria", "ministerio", "tribunal",
    "conselho", "uniao", "estado", "camara", "governo", "banco", "instituto",
    "associacao", "fundacao", "cooperativa", "sociedade", "auditores",
    "associados", "servicos", "solucoes", "comercio", "industria",
    "engenharia", "consultoria", "administracao", "fazenda", "federal",
    "estadual", "municipal", "distrital", "nacional", "regional", "geral",
    "clausula", "capitulo", "artigo", "secao", "subsecao", "titulo", "anexo",
    "contrato", "edital", "resolucao", "lei", "decreto", "portaria",
    "relatorio", "parecer", "termo", "ata", "demonstracoes", "contabeis",
    "contratada", "contratante", "licitante", "representante", "fiscal",
    "auditor", "contador", "responsavel", "tecnico", "presidente", "diretor",
    "secretario", "prefeito", "juiz", "procurador", "servidor", "titular",
    "beneficiario", "empregado", "funcionario", "contribuinte", "senhor",
    "senhora", "pessoa", "fisica", "juridica", "publico", "privado",
    "brasileiro", "brasileira", "portador", "portadora", "inscrito", "inscrita",
})

_ROTULOS_TIPO = {
    "CPF": "CPF_OCULTO",
    "RG": "RG_OCULTO",
    "EMAIL": "EMAIL_OCULTO",
    "TELEFONE": "TELEFONE_OCULTO",
    "PESSOA": "PESSOA_OCULTA",
}


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ASCII", "ignore").decode("ASCII")


def cpf_valido(texto: str) -> bool:
    """Valida os dígitos verificadores (módulo 11) de um CPF brasileiro."""
    digitos = re.sub(r"\D", "", texto or "")
    if len(digitos) != 11 or len(set(digitos)) == 1:
        return False
    for peso_inicial in (10, 11):
        soma = sum(int(digitos[i]) * (peso_inicial - i) for i in range(peso_inicial - 1))
        resto = (soma * 10) % 11
        dv = 0 if resto == 10 else resto
        if dv != int(digitos[peso_inicial - 1]):
            return False
    return True


def _chave_canonica(tipo: str, valor: str) -> str:
    if tipo in ("CPF", "TELEFONE"):
        return re.sub(r"\D", "", valor)
    if tipo == "RG":
        return re.sub(r"[^A-Z0-9]", "", _sem_acento(valor).upper())
    return re.sub(r"\s+", " ", _sem_acento(valor).strip().lower())


def _e_nome_pessoa_fisica(candidato: str) -> bool:
    """Confere se o trecho candidato é plausivelmente um nome de pessoa natural."""
    limpo = re.sub(r"\s+", " ", (candidato or "").strip())
    palavras = limpo.split(" ")
    significativas = [
        _sem_acento(p).lower().strip(".,;:")
        for p in palavras
        if _sem_acento(p).lower().strip(".,;:") not in {"da", "de", "do", "das", "dos", "e"}
    ]
    if len(significativas) < 2 or len(significativas) > 6:
        return False
    if any(p in _TERMOS_NAO_PESSOA for p in significativas):
        return False
    if any(any(ch.isdigit() for ch in p) for p in significativas):
        return False
    return True


class MapaPseudonimos:
    """
    Tabela determinística de pseudônimos para um documento inteiro.

    A mesma entidade em páginas diferentes recebe o mesmo marcador (ex.:
    `[CPF_OCULTO_1]`), mantendo consistência referencial sem armazenar ou
    expor o dado pessoal no índice vetorial.
    """

    def __init__(self) -> None:
        self._por_tipo: Dict[str, Dict[str, str]] = {t: {} for t in _ROTULOS_TIPO}
        self._ocorrencias: Dict[str, int] = {t: 0 for t in _ROTULOS_TIPO}
        # Nomes de pessoas identificados por âncora (para propagação no documento).
        self._pessoas_conhecidas: Dict[str, str] = {}

    def mascarar(self, tipo: str, valor: str) -> str:
        chave = _chave_canonica(tipo, valor)
        tabela = self._por_tipo[tipo]
        if chave not in tabela:
            rotulo = _ROTULOS_TIPO[tipo]
            tabela[chave] = f"[{rotulo}_{len(tabela) + 1}]"
        self._ocorrencias[tipo] += 1
        if tipo == "PESSOA":
            self._pessoas_conhecidas[re.sub(r"\s+", " ", valor.strip())] = tabela[chave]
        return tabela[chave]

    @property
    def entidades_distintas(self) -> Dict[str, int]:
        return {t: len(tab) for t, tab in self._por_tipo.items() if tab}

    @property
    def total_ocorrencias(self) -> int:
        return sum(self._ocorrencias.values())

    @property
    def total_entidades_distintas(self) -> int:
        return sum(len(tab) for tab in self._por_tipo.values())

    @property
    def ocorrencias_por_tipo(self) -> Dict[str, int]:
        return {t: n for t, n in self._ocorrencias.items() if n > 0}


@dataclass
class RelatorioAnonimizacao:
    """Resumo seguro (sem dados pessoais crus) da pseudo-anonimização aplicada."""
    ativo: bool = True
    total_ocorrencias: int = 0
    total_entidades: int = 0
    entidades_por_tipo: Dict[str, int] = field(default_factory=dict)
    ocorrencias_por_tipo: Dict[str, int] = field(default_factory=dict)

    def como_metadados(self) -> Dict[str, object]:
        """Campos escalares compatíveis com ChromaDB."""
        tipos = sorted(self.entidades_por_tipo.keys())
        return {
            "lgpd_anonimizado": bool(self.ativo),
            "lgpd_entidades_mascaradas": int(self.total_entidades),
            "lgpd_ocorrencias_mascaradas": int(self.total_ocorrencias),
            "lgpd_tipos_mascarados": ",".join(tipos),
        }

    def como_dict(self) -> Dict[str, object]:
        return {
            "ativo": self.ativo,
            "total_entidades": self.total_entidades,
            "total_ocorrencias": self.total_ocorrencias,
            "entidades_por_tipo": dict(self.entidades_por_tipo),
            "ocorrencias_por_tipo": dict(self.ocorrencias_por_tipo),
        }


@dataclass
class ResultadoAnonimizacao:
    texto: str
    relatorio: RelatorioAnonimizacao
    substituicoes: List[Tuple[str, str]] = field(default_factory=list)


def _aplicar_em_texto(
    texto: str,
    mapa: MapaPseudonimos,
) -> Tuple[str, List[Tuple[str, str]]]:
    """Aplica todas as regras de detecção em `texto` e devolve `(texto_mascarado, substituicoes)`."""
    if not texto:
        return texto, []

    substituicoes: List[Tuple[str, str]] = []

    def _trocar(tipo: str, valor: str) -> str:
        mascara = mapa.mascarar(tipo, valor)
        substituicoes.append((valor, mascara))
        return mascara

    # 1. CPF formatado (NNN.NNN.NNN-NN)
    resultado = _RE_CPF_FORMATADO.sub(lambda m: _trocar("CPF", m.group(1)), texto)

    # 2. CPF sem pontuação ancorado por "CPF"
    resultado = _RE_CPF_ANCORADO.sub(
        lambda m: f"{m.group(1)}{_trocar('CPF', m.group(2))}", resultado
    )

    # 3. RG ancorado
    resultado = _RE_RG_ANCORADO.sub(
        lambda m: f"{m.group(1)}{_trocar('RG', m.group(2).strip())}", resultado
    )

    # 4. E-mail
    resultado = _RE_EMAIL.sub(lambda m: _trocar("EMAIL", m.group(1)), resultado)

    # 5. Telefone brasileiro (DDD entre parênteses ou ancorado)
    resultado = _RE_TELEFONE_DDD.sub(lambda m: _trocar("TELEFONE", m.group(1)), resultado)
    resultado = _RE_TELEFONE_ANCORADO.sub(
        lambda m: f"{m.group(1)}{_trocar('TELEFONE', m.group(2).strip())}", resultado
    )

    # 6. Nomes de pessoas naturais em contexto qualificado
    def _sub_qualificada(m: re.Match) -> str:
        nome = m.group(1)
        if not _e_nome_pessoa_fisica(nome):
            return nome
        return _trocar("PESSOA", nome)

    resultado = _RE_PESSOA_QUALIFICADA.sub(_sub_qualificada, resultado)

    def _sub_rotulada(m: re.Match) -> str:
        prefixo, nome = m.group(1), m.group(2)
        if not _e_nome_pessoa_fisica(nome):
            return m.group(0)
        return f"{prefixo}{_trocar('PESSOA', nome)}"

    resultado = _RE_PESSOA_ROTULADA.sub(_sub_rotulada, resultado)

    return resultado, substituicoes


def _propagar_pessoas(
    texto: str,
    mapa: MapaPseudonimos,
) -> Tuple[str, List[Tuple[str, str]]]:
    """
    Segunda passada: qualquer pessoa física já identificada por qualificação
    ou rótulo no documento é mascarada também nas demais menções literais.
    """
    if not texto or not mapa._pessoas_conhecidas:
        return texto, []

    substituicoes: List[Tuple[str, str]] = []
    resultado = texto
    # Mais longos primeiro para evitar substituição parcial.
    for nome_orig, mascara in sorted(
        mapa._pessoas_conhecidas.items(), key=lambda kv: -len(kv[0])
    ):
        padrao = re.compile(r"\b" + re.escape(nome_orig) + r"\b")

        def _repl(m: re.Match, _orig=nome_orig, _masc=mascara) -> str:
            mapa._ocorrencias["PESSOA"] += 1
            substituicoes.append((_orig, _masc))
            return _masc

        resultado = padrao.sub(_repl, resultado)

    return resultado, substituicoes


def anonimizar_texto(
    texto: str,
    mapa: Optional[MapaPseudonimos] = None,
    ativo: bool = True,
) -> ResultadoAnonimizacao:
    """Pseudo-anonimiza `texto` de forma determinística."""
    if not ativo or not texto:
        return ResultadoAnonimizacao(
            texto=texto or "",
            relatorio=RelatorioAnonimizacao(ativo=ativo),
            substituicoes=[],
        )

    mapa_uso = mapa if mapa is not None else MapaPseudonimos()
    t1, subs1 = _aplicar_em_texto(texto, mapa_uso)
    t2, subs2 = _propagar_pessoas(t1, mapa_uso)

    relatorio = RelatorioAnonimizacao(
        ativo=True,
        total_ocorrencias=mapa_uso.total_ocorrencias,
        total_entidades=mapa_uso.total_entidades_distintas,
        entidades_por_tipo=mapa_uso.entidades_distintas,
        ocorrencias_por_tipo=mapa_uso.ocorrencias_por_tipo,
    )
    return ResultadoAnonimizacao(
        texto=t2,
        relatorio=relatorio,
        substituicoes=subs1 + subs2,
    )


def _strip_pontuacao(token: str) -> Tuple[str, str, str]:
    """Separa `(prefixo_pontuacao, nucleo, sufixo_pontuacao)` de uma palavra."""
    m = re.match(r"^([^\w\[\]]*)(.*?)([^\w\[\]]*)$", token)
    if not m:
        return "", token, ""
    return m.group(1), m.group(2), m.group(3)


def _mascarar_palavras(palavras: Sequence, substituicoes: Sequence[Tuple[str, str]]) -> list:
    """
    Substitui os textos originais nas caixas de palavras (`ocr_pipeline.Palavra`)
    mantendo as coordenadas exatas (e fundindo caixas quando a entidade ocupa
    mais de uma palavra).

    Dois efeitos simultâneos:
    1. dados pessoais crus não vazam para `data/coords_store/`;
    2. o destaque visual da Etapa 4 continua localizando trechos que contenham
       `[CPF_OCULTO_1]` ou `[PESSOA_OCULTA_1]` na posição exata do PDF.
    """
    if not palavras or not substituicoes:
        return list(palavras)

    from data_processing.ocr_pipeline import PalavraPosicionada

    lista = [
        PalavraPosicionada(texto=p.texto, x0=p.x0, y0=p.y0, x1=p.x1, y1=p.y1)
        for p in palavras
    ]

    # Deduplica preservando ordem e priorizando entidades com mais palavras.
    pares_vistos: Dict[Tuple[str, str], None] = {}
    for orig, masc in substituicoes:
        if orig:
            pares_vistos[(orig, masc)] = None
    pares = sorted(pares_vistos.keys(), key=lambda kv: (-len(kv[0].split()), -len(kv[0])))

    for orig, masc in pares:
        partes_orig = orig.split()
        if not partes_orig:
            continue
        m = len(partes_orig)

        if m == 1:
            alvo = partes_orig[0]
            for p in lista:
                if alvo in p.texto:
                    p.texto = p.texto.replace(alvo, masc)
            continue

        alvo_norm = [_strip_pontuacao(t)[1] for t in partes_orig]
        nova: list = []
        i = 0
        while i < len(lista):
            if i + m <= len(lista):
                janela = lista[i : i + m]
                nucleos = [_strip_pontuacao(w.texto)[1] for w in janela]
                if nucleos == alvo_norm:
                    pref = _strip_pontuacao(janela[0].texto)[0]
                    suf = _strip_pontuacao(janela[-1].texto)[2]
                    nova.append(
                        PalavraPosicionada(
                            texto=f"{pref}{masc}{suf}",
                            x0=min(w.x0 for w in janela),
                            y0=min(w.y0 for w in janela),
                            x1=max(w.x1 for w in janela),
                            y1=max(w.y1 for w in janela),
                        )
                    )
                    i += m
                    continue
            nova.append(lista[i])
            i += 1
        lista = nova

    return lista


def anonimizar_paginas(paginas: Sequence, ativo: bool = True) -> Tuple[list, RelatorioAnonimizacao]:
    """
    Pseudo-anonimiza todas as páginas de um documento compartilhando um único
    `MapaPseudonimos` (consistência entre páginas) e mascarando também as
    palavras das caixas de coordenadas.
    """
    if not ativo or not paginas:
        return list(paginas), RelatorioAnonimizacao(ativo=ativo)

    from data_processing.ocr_pipeline import PaginaExtraida

    mapa = MapaPseudonimos()
    intermediarias = []
    subs_por_pagina: List[List[Tuple[str, str]]] = []

    # 1ª passada: coleta todas as entidades em todas as páginas com mapa único.
    for p in paginas:
        t1, subs1 = _aplicar_em_texto(p.texto or "", mapa)
        intermediarias.append((p, t1))
        subs_por_pagina.append(subs1)

    # 2ª passada: propaga nomes de pessoas identificados em qualquer página.
    saida = []
    for (p, t1), subs1 in zip(intermediarias, subs_por_pagina):
        t2, subs2 = _propagar_pessoas(t1, mapa)
        todas_subs = subs1 + subs2
        palavras_masc = _mascarar_palavras(p.palavras, todas_subs) if todas_subs and p.palavras else list(p.palavras)
        saida.append(
            PaginaExtraida(
                numero=p.numero,
                texto=t2,
                origem=p.origem,
                palavras=palavras_masc,
                largura=p.largura,
                altura=p.altura,
                motivo_ocr=getattr(p, "motivo_ocr", None),
            )
        )

    relatorio = RelatorioAnonimizacao(
        ativo=True,
        total_ocorrencias=mapa.total_ocorrencias,
        total_entidades=mapa.total_entidades_distintas,
        entidades_por_tipo=mapa.entidades_distintas,
        ocorrencias_por_tipo=mapa.ocorrencias_por_tipo,
    )
    return saida, relatorio
