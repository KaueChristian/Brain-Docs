"""
Mede o erro do cl100k_base (tiktoken) contra o tokenizador REAL do modelo em uso.

`data_processing/token_utils.py` usa cl100k_base como proxy do tokenizador do
LLM configurado (`OLLAMA_LLM_MODEL`), porque o Ollama nao expoe endpoint de
tokenizacao e o tokenizador oficial exigiria download autenticado da Hugging
Face. Este script existe para que essa escolha seja uma aproximacao MEDIDA e
nao uma suposicao -- e precisa ser rodado de novo a cada troca de modelo
(resultados do llama3.1 e do qwen2.5 em `token_utils.py`).

Truque: o `/api/generate` do Ollama devolve `prompt_eval_count`, que e a
contagem de tokens que o proprio modelo fez do prompt. Com `num_predict=0` o
modelo nao gera nada, entao a chamada e barata e serve so de tokenizador.

Uso:
    python -m tools.calibrate_tokenizer
"""

import json
import os
import statistics
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import settings
from data_processing.token_utils import count_tokens

# Amostras representativas do dominio: portugues juridico/contabil, com
# numeracao, siglas e simbolos que costumam quebrar tokenizadores.
SAMPLES = [
    "CLÁUSULA PRIMEIRA - DO OBJETO. O presente contrato tem por objeto a prestação "
    "de serviços de auditoria independente das demonstrações contábeis do exercício "
    "findo em 31 de dezembro de 2024.",

    "Art. 5º Os órgãos e entidades da administração pública direta e indireta deverão "
    "observar, no que couber, o disposto na Lei nº 14.133, de 1º de abril de 2021, e "
    "no Decreto nº 11.462/2023.",

    "§ 2º A inobservância do prazo previsto no caput sujeitará o responsável às "
    "penalidades administrativas cabíveis, sem prejuízo da apuração de responsabilidade "
    "civil e criminal.",

    "O saldo da conta 1.1.02.001 - Clientes a Receber apresentou variação de R$ "
    "1.234.567,89 em relação ao período anterior, equivalente a 12,45% do ativo circulante.",

    "NBC TA 240 (R1) - Responsabilidade do auditor em relação a fraude, no contexto "
    "da auditoria de demonstrações contábeis. Item 26: o auditor deve avaliar se as "
    "informações obtidas indicam a existência de fator de risco de fraude.",

    "A segregação de funções é um controle interno essencial: a mesma pessoa não deve "
    "acumular as atribuições de autorizar, executar e registrar uma transação, tampouco "
    "custodiar os ativos correspondentes.",

    # Amostras curtas e longas de proposito: se a diferenca entre o contador real
    # e o proxy for CONSTANTE ao longo dessa faixa de tamanhos, ela e o envelope
    # do template; se crescer com o tamanho, e vies do tokenizador.
    "Art. 1º",

    "O parecer do auditor independente.",

    "CAPÍTULO II - DOS PRAZOS E CONDIÇÕES. Art. 12. O contratado deverá apresentar, "
    "no prazo de 30 (trinta) dias contados da assinatura do instrumento, a garantia "
    "de execução correspondente a 5% (cinco por cento) do valor global do contrato, "
    "em uma das modalidades previstas no art. 96 da Lei nº 14.133/2021. § 1º A garantia "
    "prestada em dinheiro será depositada em conta vinculada junto à instituição "
    "financeira oficial. § 2º O descumprimento do prazo previsto no caput enseja a "
    "aplicação de multa moratória de 0,5% (meio por cento) por dia de atraso, limitada "
    "a 10% (dez por cento) do valor da garantia exigida, sem prejuízo das demais "
    "sanções administrativas cabíveis. § 3º A liberação da garantia fica condicionada "
    "à emissão do termo de recebimento definitivo do objeto contratado.",
]


def ollama_token_count(text: str) -> int:
    payload = json.dumps(
        {
            "model": settings.OLLAMA_LLM_MODEL,
            "prompt": text,
            "stream": False,
            "options": {"num_predict": 0, "temperature": 0},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{settings.OLLAMA_BASE_URL}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())["prompt_eval_count"]


def main():
    print(f"Modelo de referencia: {settings.OLLAMA_LLM_MODEL}")
    print(f"Proxy medido:         cl100k_base (tiktoken)\n")

    # O Ollama envolve o prompt no template de chat do modelo
    # (<|begin_of_text|>, <|start_header_id|>, ...), somando um custo fixo ao
    # `prompt_eval_count`. O teste decisivo e olhar a DIFERENCA (real - proxy)
    # em amostras de tamanhos bem diferentes:
    #   - diferenca constante  => e o envelope do template, e o proxy nao tem vies;
    #   - diferenca proporcional ao tamanho => o proxy tem vies real.
    print(f"{'real':>6} {'proxy':>6} {'delta':>6}   amostra")
    print("-" * 84)

    deltas = []
    for text in sorted(SAMPLES, key=len):
        real = ollama_token_count(text)
        proxy = count_tokens(text)
        deltas.append(real - proxy)
        print(f"{real:>6} {proxy:>6} {real - proxy:>+6}   {text[:46]!r}")

    print("-" * 84)
    spread = max(deltas) - min(deltas)
    print(f"delta: min={min(deltas)} max={max(deltas)} amplitude={spread}")

    if spread == 0:
        print(
            f"\nDelta CONSTANTE em toda a faixa de tamanhos ({min(len(s) for s in SAMPLES)} a "
            f"{max(len(s) for s in SAMPLES)} chars):\n"
            f"os {deltas[0]} tokens sao o envelope fixo do template de chat, e o cl100k_base\n"
            "reproduz o tokenizador do modelo sem erro residual neste corpus.\n"
            "Contar 1.800 tokens no splitter equivale a 1.800 tokens reais do modelo."
        )
    else:
        base = statistics.median(deltas)
        errs = [100 * (d - base) / max(1, real) for d in deltas]
        print(
            f"\nDelta VARIAVEL (amplitude {spread}): ha vies residual do proxy, "
            f"da ordem de {max(errs, key=abs):+.1f}%.\n"
            "Ajustar o alvo do splitter para compensar."
        )


if __name__ == "__main__":
    main()
