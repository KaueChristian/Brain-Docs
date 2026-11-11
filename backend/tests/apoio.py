"""
Peças comuns aos testes das rotas de consulta depois da Etapa 3.

Desde a Etapa 3 a rota recupera com `recuperar_documentos` (que devolve a
avaliação de relevância, REC-2) e o modelo responde em JSON (PRM-3). Os testes
que simulam o modelo precisam devolver esse JSON, não markdown.
"""
import json

from data_processing.vector_ops import Recuperacao


def recuperacao(*docs) -> Recuperacao:
    """Recuperação com estes documentos, todos tidos como pertinentes."""
    return Recuperacao(docs=list(docs))


def parecer_json(
    parecer: str = "Conclusão.",
    estado: str = "EVIDENCIA_DIRETA",
    lacuna: str = "",
    base=(),
    desvios=(),
) -> str:
    """
    O JSON que o modelo devolve. `base`: tuplas (arquivo, página, trecho, fundamento);
    `desvios`: tuplas (tipo, descrição, arquivo, página, trecho).
    """
    return json.dumps(
        {
            "parecer": parecer,
            "estado": estado,
            "lacuna": lacuna,
            "base_normativa": [
                {"arquivo": a, "pagina": p, "trecho_citado": t, "fundamento": f} for a, p, t, f in base
            ],
            "desvios_materiais": [
                {"tipo": tp, "descricao": d, "arquivo": a, "pagina": p, "trecho_citado": t}
                for tp, d, a, p, t in desvios
            ],
        },
        ensure_ascii=False,
    )
