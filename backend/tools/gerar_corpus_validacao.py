"""
Gera um acervo sintetico de auditoria com resultado conhecido de antemao.

O `docs/VALIDATION_PROTOCOL.md` exige, para feature nova, "um cenario sintetico
controlado onde o resultado correto e conhecido de antemao -- sem isso nao ha
como saber se funcionou alem de nao quebrou". Os documentos reais do acervo nao
servem a esse papel: sao material didatico de auditoria, sem estrutura
normativa (Art./CLAUSULA), sem clausula de vigencia e sem revogacao, entao nao
exercitam nem o CHK-2 nem o schema de vigencia temporal.

Cada documento aqui tem gabarito declarado em GABARITO, para que a validacao
compare metadado extraido contra valor esperado em vez de "parece razoavel".

Uso:
    python -m tools.gerar_corpus_validacao --destino ../data/corpus_validacao
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate


EDITAL = [
    "EDITAL DE LICITAÇÃO - PREGÃO ELETRÔNICO Nº 12/2024",
    "A UNIÃO FEDERAL, por intermédio da Secretaria de Administração, torna público que "
    "realizará licitação na modalidade Pregão Eletrônico, do tipo menor preço, nos termos "
    "da Lei nº 14.133, de 1º de abril de 2021, e do Decreto nº 11.462/2023, conforme "
    "condições estabelecidas neste Edital. Publicado no Diário Oficial da União em "
    "3 de fevereiro de 2024.",
    "CAPÍTULO I - DO OBJETO",
    "Art. 1º O objeto da presente licitação é a contratação de serviços de auditoria "
    "independente das demonstrações contábeis do exercício de 2024, incluindo a emissão de "
    "parecer técnico conclusivo sobre a regularidade das contas apresentadas, a avaliação "
    "dos controles internos e a verificação do cumprimento das obrigações fiscais e "
    "trabalhistas da entidade contratante durante todo o período examinado.",
    "§ 1º Os serviços deverão observar as Normas Brasileiras de Contabilidade aplicáveis, "
    "em especial a NBC TA 200 e a NBC TA 240, e serão executados por profissional "
    "registrado no Conselho Regional de Contabilidade competente.",
    "§ 2º O prazo de execução dos serviços será de 180 (cento e oitenta) dias corridos, "
    "contados da data de assinatura do instrumento contratual, prorrogável uma única vez "
    "por igual período mediante justificativa fundamentada da autoridade competente.",
    "CAPÍTULO II - DA HABILITAÇÃO",
    "Art. 2º Para fins de habilitação, o licitante deverá apresentar documentação relativa "
    "à habilitação jurídica, à regularidade fiscal e trabalhista, à qualificação econômico-"
    "financeira e à qualificação técnica, na forma dos artigos 62 a 70 da Lei nº 14.133/2021.",
    "Art. 3º A qualificação técnica será comprovada mediante apresentação de atestados de "
    "capacidade técnica emitidos por pessoas jurídicas de direito público ou privado, "
    "comprovando a execução de serviços de auditoria de natureza compatível com o objeto "
    "desta licitação, em quantidade não inferior a 50% (cinquenta por cento) do previsto.",
    "§ 1º Não serão aceitos atestados emitidos pelo próprio licitante ou por empresas do "
    "mesmo grupo econômico, ainda que formalmente distintas.",
    "CAPÍTULO III - DA VIGÊNCIA E DAS SANÇÕES",
    "Art. 4º Este Edital entra em vigor na data de sua publicação.",
    "Art. 5º O descumprimento das obrigações assumidas sujeitará o contratado às sanções "
    "previstas nos artigos 155 a 163 da Lei nº 14.133/2021, assegurados o contraditório e a "
    "ampla defesa, sem prejuízo da rescisão unilateral do ajuste e da apuração de perdas e danos.",
]

# O edital precisa passar de 2.000 tokens para o splitter ter de cortar -- e o
# corte e o que o CHK-2 mede. Com 2 paginas ele viraria um unico documento-pai
# e nao exercitaria separador nenhum.
_ARTIGOS_EXTRA = [
    (
        f"Art. {n}º A fiscalização da execução contratual será exercida por representante "
        "da Administração especialmente designado, ao qual competirá anotar em registro "
        "próprio todas as ocorrências relacionadas à execução do objeto, determinando o que "
        "for necessário à regularização das faltas ou defeitos observados, e atestar as notas "
        "fiscais apenas após a verificação da conformidade dos serviços efetivamente prestados.",
        f"§ 1º As decisões que ultrapassarem a competência do fiscal do contrato serão "
        "submetidas à autoridade superior em tempo hábil para a adoção das medidas cabíveis, "
        "vedada a prática de atos que impliquem alteração do objeto sem o correspondente "
        "termo aditivo formalizado nos autos do processo administrativo.",
    )
    for n in range(6, 26)
]
EDITAL.extend(bloco for par in _ARTIGOS_EXTRA for bloco in par)

CONTRATO = [
    "CONTRATO ADMINISTRATIVO Nº 045/2024",
    "Contrato de prestação de serviços de auditoria firmado entre o MUNICÍPIO DE CONTAGEM, "
    "por meio da Secretaria Municipal de Fazenda, e a empresa AUDITORES ASSOCIADOS LTDA, "
    "com fundamento na Lei nº 14.133/2021 e no Edital de Pregão Eletrônico nº 12/2024.",
    "CLÁUSULA PRIMEIRA - DO OBJETO",
    "Constitui objeto deste contrato a prestação de serviços técnicos especializados de "
    "auditoria independente sobre as demonstrações contábeis do exercício de 2023, "
    "compreendendo o exame da execução orçamentária, da gestão patrimonial e da "
    "conformidade dos atos de gestão às normas aplicáveis à administração pública municipal.",
    "CLÁUSULA SEGUNDA - DO VALOR",
    "O valor global do presente contrato é de R$ 248.500,00 (duzentos e quarenta e oito mil "
    "e quinhentos reais), a ser pago em 6 (seis) parcelas mensais iguais e sucessivas, "
    "mediante apresentação de nota fiscal e comprovação da regularidade fiscal e trabalhista "
    "da contratada, atestada pelo fiscal do contrato designado pela autoridade competente.",
    "CLÁUSULA TERCEIRA - DA VIGÊNCIA",
    "O prazo de vigência até 31/12/2025, contado da data de assinatura, admitida a "
    "prorrogação na forma da legislação de regência, mediante termo aditivo devidamente "
    "justificado e autorizado pela autoridade competente.",
    "CLÁUSULA QUARTA - DAS OBRIGAÇÕES DA CONTRATADA",
    "A contratada obriga-se a manter, durante toda a execução do contrato, todas as "
    "condições de habilitação e qualificação exigidas na licitação, bem como a observar a "
    "segregação de funções na execução dos trabalhos, vedada a acumulação, por um mesmo "
    "profissional, das atribuições de execução e de revisão dos papéis de trabalho.",
    "CLÁUSULA QUINTA - DA GARANTIA",
    "Será exigida garantia de execução correspondente a 5% (cinco por cento) do valor global "
    "do contrato, em uma das modalidades previstas no art. 96 da Lei nº 14.133/2021, a ser "
    "apresentada no prazo de 30 (trinta) dias contados da assinatura do instrumento.",
]

RESOLUCAO_REVOGADA = [
    "RESOLUÇÃO CFC Nº 1.203/2009",
    "Aprova a NBC TA 200 - Objetivos Gerais do Auditor Independente e a Condução da Auditoria "
    "em Conformidade com Normas de Auditoria. Revogada pela Resolução CFC nº 1.599/2020, "
    "publicada em 15 de março de 2020.",
    "Art. 1º Fica aprovada a NBC TA 200, que trata dos objetivos gerais do auditor "
    "independente na condução da auditoria de demonstrações contábeis, estabelecendo os "
    "princípios de ceticismo profissional, julgamento profissional e evidência de auditoria "
    "apropriada e suficiente como fundamentos da opinião a ser emitida.",
    "Art. 2º O auditor deve planejar e executar a auditoria com ceticismo profissional, "
    "reconhecendo que podem existir circunstâncias que façam com que as demonstrações "
    "contábeis contenham distorção relevante, independentemente da integridade da "
    "administração da entidade auditada.",
    "Art. 3º Esta Resolução entra em vigor em 1º de janeiro de 2010.",
]

# A norma que revogou a anterior (diferencial #2). O art. 4º so existe aqui: e o
# que permite saber, na resposta, QUAL das duas versoes sustentou a conclusao.
RESOLUCAO_SUCESSORA = [
    "RESOLUÇÃO CFC Nº 1.599/2020",
    "Aprova a NBC TA 200 (R1) - Objetivos Gerais do Auditor Independente e revoga a Resolução "
    "CFC nº 1.203/2009. Publicada em 15 de março de 2020.",
    "Art. 1º Fica aprovada a NBC TA 200 (R1), que trata dos objetivos gerais do auditor "
    "independente na condução da auditoria de demonstrações contábeis e dos fundamentos da "
    "opinião a ser emitida.",
    "Art. 2º O auditor deve planejar e executar a auditoria com ceticismo profissional, "
    "reconhecendo que podem existir circunstâncias que façam com que as demonstrações "
    "contábeis contenham distorção relevante.",
    "Art. 4º O auditor deve documentar, nos papéis de trabalho, a avaliação dos riscos de "
    "distorção relevante decorrentes de fraude, com a descrição dos procedimentos adicionais "
    "aplicados a cada risco identificado.",
    "Art. 5º Esta Resolução entra em vigor em 1º de abril de 2020.",
]

# Diferenciais #4 (comparacao com documento-modelo) e #5 (exigencias nao
# evidenciadas). O modelo e PRESCRITIVO: cada secao diz o que o relatorio "deve"
# conter, uma exigencia por frase. O relatorio examinado tem lacunas PLANTADAS,
# conhecidas de antemao:
# - a secao "3. PRINCIPAIS ASSUNTOS DE AUDITORIA" nao existe nele (secao ausente,
#   e a exigencia dela nao evidenciada);
# - a "BASE PARA OPINIAO" nao declara a independencia do auditor;
# - a "ASSINATURA" nao traz o numero de registro no CRC;
# - "5. OUTROS ASSUNTOS" so existe nele (secao adicional).
# As demais exigencias (opiniao, normas, responsabilidades, data e assinatura)
# estao evidenciadas, cada uma numa frase do relatorio.
MODELO_RELATORIO = [
    "MODELO DE RELATÓRIO DO AUDITOR INDEPENDENTE",
    "Documento-modelo de referência da Secretaria Municipal de Fazenda: estrutura e conteúdo mínimos do relatório "
    "sobre as demonstrações contábeis do Município, na ordem indicada.",
    "1. OPINIÃO",
    "O relatório deve expressar a opinião do auditor sobre se as demonstrações contábeis apresentam adequadamente, "
    "em todos os aspectos relevantes, a posição patrimonial e financeira da entidade.",
    "2. BASE PARA OPINIÃO",
    "O relatório deve declarar que a auditoria foi conduzida de acordo com as normas brasileiras e internacionais de auditoria.",
    "O relatório deve declarar que o auditor é independente em relação à entidade, de acordo com os princípios éticos "
    "do Código de Ética Profissional do Contador.",
    "3. PRINCIPAIS ASSUNTOS DE AUDITORIA",
    "O relatório deve descrever os principais assuntos de auditoria e o modo como cada um deles foi tratado na auditoria.",
    "4. RESPONSABILIDADES DA ADMINISTRAÇÃO",
    "O relatório deve declarar que a administração é responsável pela elaboração e adequada apresentação das "
    "demonstrações contábeis.",
    "5. RESPONSABILIDADES DO AUDITOR",
    "O relatório deve declarar que o objetivo do auditor é obter segurança razoável de que as demonstrações contábeis "
    "estão livres de distorção relevante.",
    "6. ASSINATURA",
    "O relatório deve ser datado e assinado pelo auditor responsável.",
    "O relatório deve indicar o número de registro do auditor responsável no Conselho Regional de Contabilidade (CRC).",
]

RELATORIO_2024 = [
    "RELATÓRIO DO AUDITOR INDEPENDENTE SOBRE AS DEMONSTRAÇÕES CONTÁBEIS",
    "Aos Administradores do Município de Contagem. Exercício findo em 31 de dezembro de 2024.",
    "1. OPINIÃO",
    "Examinamos as demonstrações contábeis do Município de Contagem referentes ao exercício findo em 31 de dezembro "
    "de 2024. Em nossa opinião, as demonstrações contábeis apresentam adequadamente, em todos os aspectos relevantes, "
    "a posição patrimonial e financeira da entidade.",
    "2. BASE PARA OPINIÃO",
    "Nossa auditoria foi conduzida de acordo com as normas brasileiras e internacionais de auditoria. Acreditamos que "
    "a evidência de auditoria obtida é suficiente e apropriada para fundamentar nossa opinião.",
    "3. RESPONSABILIDADES DA ADMINISTRAÇÃO",
    "A administração é responsável pela elaboração e adequada apresentação das demonstrações contábeis de acordo com "
    "as práticas contábeis adotadas no Brasil.",
    "4. RESPONSABILIDADES DO AUDITOR",
    "Nosso objetivo é obter segurança razoável de que as demonstrações contábeis, tomadas em conjunto, estão livres de "
    "distorção relevante, causada por fraude ou erro.",
    "5. OUTROS ASSUNTOS",
    "As demonstrações contábeis do exercício de 2023 foram examinadas por outros auditores, que emitiram relatório sem modificação.",
    "6. ASSINATURA",
    "Contagem, 28 de fevereiro de 2025. Auditores Associados Ltda. Auditor responsável: João da Silva, contador.",
]

CORPUS = {
    "EDITAL_PREGAO_12_2024.pdf": EDITAL,
    "CONTRATO_045_2024.pdf": CONTRATO,
    "RESOLUCAO_CFC_1203_2009.pdf": RESOLUCAO_REVOGADA,
    "RESOLUCAO_CFC_1599_2020.pdf": RESOLUCAO_SUCESSORA,
    "MODELO_RELATORIO_AUDITORIA.pdf": MODELO_RELATORIO,
    "RELATORIO_AUDITORIA_2024.pdf": RELATORIO_2024,
}

# Diferencial #4 (reconciliacao em lote): pagamentos do contrato 045/2024, com
# divergencias PLANTADAS contra as clausulas dele (valor global R$ 248.500,00 em
# 6 parcelas mensais iguais; vigencia ate 31/12/2025). Linha = linha do arquivo
# (o cabecalho e a 1). Gabarito:
# - linha 4: parcela de R$ 45.000,00 (a parcela e R$ 41.416,67);
# - linhas 6 e 7: a mesma nota fiscal NF-1004;
# - linha 9: paga em 15/01/2026, depois da vigencia, e 7o pagamento de 6 parcelas;
# - a soma (R$ 293.500,02) passa do valor global a partir da linha 8;
# - linha 5: de OUTRO contrato (077/2024), fica fora da conferencia.
PLANILHA_PAGAMENTOS = "PAGAMENTOS_CONTRATO_045_2024.csv"
PAGAMENTOS = [
    ("data_pagamento", "nota_fiscal", "contrato", "valor"),
    ("10/01/2025", "NF-1001", "045/2024", "41416.67"),
    ("10/02/2025", "NF-1002", "045/2024", "41416.67"),
    ("10/03/2025", "NF-1003", "045/2024", "45000.00"),
    ("15/03/2025", "NF-2001", "077/2024", "12000.00"),
    ("10/04/2025", "NF-1004", "045/2024", "41416.67"),
    ("12/05/2025", "NF-1004", "045/2024", "41416.67"),
    ("10/06/2025", "NF-1006", "045/2024", "41416.67"),
    ("15/01/2026", "NF-1007", "045/2024", "41416.67"),
]


def gerar_planilha(caminho: str):
    import csv

    with open(caminho, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(PAGAMENTOS)

# Valor esperado de cada metadado, por arquivo. Campos ausentes nao sao checados.
GABARITO = {
    "EDITAL_PREGAO_12_2024.pdf": {
        "tipo_documento": "edital",
        "jurisdicao": "federal",
        "ano_fiscal": "2024",
        "data_publicacao": "2024-02-03",
        "vigencia_inicio": "2024-02-03",
        "status_vigencia": "vigente",
        "revogado_por": "",
    },
    "CONTRATO_045_2024.pdf": {
        "tipo_documento": "contrato",
        "jurisdicao": "municipal",
        "ano_fiscal": "2023",
        "vigencia_fim": "2025-12-31",
        "revogado_por": "",
    },
    "RESOLUCAO_CFC_1203_2009.pdf": {
        "tipo_documento": "resolucao",
        "status_vigencia": "revogado",
        "revogado_por": "Resolução CFC nº 1.599/2020",
        "data_revogacao": "2020-03-15",
        "vigencia_inicio": "2010-01-01",
    },
    "RESOLUCAO_CFC_1599_2020.pdf": {
        "tipo_documento": "resolucao",
        "status_vigencia": "vigente",
        "revogado_por": "",
        "data_publicacao": "2020-03-15",
        "vigencia_inicio": "2020-04-01",
    },
}


def gerar_pdf(caminho: str, blocos: list):
    doc = SimpleDocTemplate(
        caminho, pagesize=A4,
        leftMargin=2.5 * cm, rightMargin=2.5 * cm, topMargin=2.5 * cm, bottomMargin=2.5 * cm,
    )
    estilos = getSampleStyleSheet()
    corpo = ParagraphStyle("corpo", parent=estilos["Normal"], fontSize=11, leading=16, spaceAfter=10)
    titulo = ParagraphStyle("titulo", parent=estilos["Heading2"], fontSize=12, spaceAfter=12)

    flow = []
    for i, bloco in enumerate(blocos):
        eh_titulo = bloco.isupper() or bloco.startswith(("CAPÍTULO", "CLÁUSULA"))
        flow.append(Paragraph(bloco, titulo if eh_titulo else corpo))
        # Uma quebra no meio para o documento ter mais de uma pagina e exercitar
        # a concatenacao entre paginas do CHK-1.
        if i == len(blocos) // 2:
            flow.append(PageBreak())
    doc.build(flow)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--destino", default="../data/corpus_validacao")
    ap.add_argument("--planilhas", help="pasta da planilha de pagamentos (diferencial #4); padrão: a mesma do --destino")
    args = ap.parse_args()

    os.makedirs(args.destino, exist_ok=True)
    for nome, blocos in CORPUS.items():
        caminho = os.path.join(args.destino, nome)
        gerar_pdf(caminho, blocos)
        print(f"  gerado: {nome} ({os.path.getsize(caminho) / 1024:.0f} KB)")
    pasta = args.planilhas or args.destino
    os.makedirs(pasta, exist_ok=True)
    gerar_planilha(os.path.join(pasta, PLANILHA_PAGAMENTOS))
    print(f"  gerado: {PLANILHA_PAGAMENTOS} ({len(PAGAMENTOS) - 1} linhas)")
    print(f"\n{len(CORPUS)} documentos em {args.destino}; planilha em {pasta}")


if __name__ == "__main__":
    main()
