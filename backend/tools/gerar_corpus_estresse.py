"""
Gera um corpus PESADO e realista de auditoria (PDF longo + CSV massivo) com
gabarito 100% conhecido de antemao, para estressar o Brain-Docs em escala real.

Por que este gerador existe:
As validacoes anteriores usavam arquivos sinteticos curtos (contrato de 2 paginas,
planilha de 8 linhas). Este gerador produz um par de arquivos com volume e
complexidade de auditoria publica real:

1. `CONTRATO_142_2024_INFRAESTRUTURA_TI.pdf` (~75-85 paginas, ~35k+ palavras,
   ~25-35 documentos-pai, ~200+ unidades normativas, tabelas, 24 clausulas,
   6 anexos tecnicos, 12 lotes, 15 unidades regionais, matriz de 25 riscos,
   normas citadas e PII ficticio com CPF valido para testar LGPD NER).
2. `RAZAO_PAGAMENTOS_SEPLAG_2024_2026.csv` (10.000 linhas de ordens bancarias,
   12 colunas, 25 contratos — sendo 9.630 linhas de ruido/distratores de outros
   24 contratos com irregularidades-isca que NAO podem vazar, e 370 linhas do
   Contrato 142/2024 espalhadas pelo arquivo inteiro com 6 categorias de
   divergencias cirurgicamente plantadas + controles de fronteira).
3. `GABARITO_ESTRESSE.json` — verdade-terreno completa extraida apos a geracao
   (incluindo as paginas REAIS do PDF lidas via `pdfplumber`, as linhas exatas
   de cada divergencia no CSV, somatorios exatos por contrato/ano/status e
   contagem exata de ocorrencias lexicais).
4. `ROTEIRO_TESTE_MANUAL.md` — perguntas prontas para testar manualmente na UI
   do Brain-Docs com o leitor de PDF e o painel de governanca.

Uso:
    python -m tools.gerar_corpus_estresse --destino ../data/corpus_estresse
    python -m tools.gerar_corpus_estresse --destino <tmp>/raw_pdfs --planilhas <tmp>/estruturados --gabarito <tmp>/gabarito.json
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Any, Dict, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pdfplumber
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PDF_NOME = "CONTRATO_142_2024_INFRAESTRUTURA_TI.pdf"
CSV_NOME = "RAZAO_PAGAMENTOS_SEPLAG_2024_2026.csv"
GABARITO_NOME = "GABARITO_ESTRESSE.json"
ROTEIRO_NOME = "ROTEIRO_TESTE_MANUAL.md"

CONTRATO_ALVO = "142/2024"
VALOR_GLOBAL = 18_500_000.00
QTD_PARCELAS_PREVISTAS = 360
VALOR_MAXIMO_INDIVIDUAL = 75_000.00
DATA_INICIO_VIGENCIA = date(2024, 3, 1)
DATA_FIM_VIGENCIA = date(2026, 2, 28)

TOTAL_LINHAS_CSV = 25_000
LINHAS_CONTRATO_ALVO = 370  # 360 previstas + 10 excedentes
SEED_PADRAO = 20261124


def _cpf_valido(nove_digitos: str) -> Tuple[str, str]:
    """Gera (formatado, somente_digitos) com digitos verificadores modulo 11 validos."""
    nums = [int(c) for c in nove_digitos]
    for peso in (10, 11):
        soma = sum(d * (peso - i) for i, d in enumerate(nums))
        resto = (soma * 10) % 11
        nums.append(0 if resto == 10 else resto)
    bruto = "".join(str(d) for d in nums)
    fmt = f"{bruto[:3]}.{bruto[3:6]}.{bruto[6:9]}-{bruto[9:]}"
    return fmt, bruto


CPF_GESTOR_FMT, CPF_GESTOR_RAW = _cpf_valido("529982247")
CPF_REPR_FMT, CPF_REPR_RAW = _cpf_valido("814376920")
CPF_FISCAL_FMT, CPF_FISCAL_RAW = _cpf_valido("391648205")

PII_FICTICIO = {
    "gestor_nome": "Henrique Vasconcelos Nogueira",
    "gestor_cpf_fmt": CPF_GESTOR_FMT,
    "gestor_cpf_raw": CPF_GESTOR_RAW,
    "gestor_rg": "MG-12.483.920 SSP/MG",
    "gestor_email": "henrique.nogueira@seplag.mg.gov.exemplo",
    "gestor_tel": "(31) 98412-3309",
    "repr_nome": "Mariana Duarte Cavalcanti",
    "repr_cpf_fmt": CPF_REPR_FMT,
    "repr_rg": "44.819.203-7 SSP/SP",
    "repr_email": "mariana.cavalcanti@verticedigital.com.exemplo",
    "repr_tel": "(11) 97230-4418",
    "fiscal_nome": "Eduardo Tavares Mendonca",
    "fiscal_cpf_fmt": CPF_FISCAL_FMT,
    "fiscal_rg": "MG-16.702.418 SSP/MG",
    "fiscal_email": "eduardo.mendonca@seplag.mg.gov.exemplo",
    "fiscal_tel": "(31) 99105-7742",
}

UNIDADES_REGIONAIS = [
    ("UR-01", "Belo Horizonte — Sede Central", "CC-1010", 2_450_000.00),
    ("UR-02", "Contagem — Polo Metropolitano", "CC-1020", 1_480_000.00),
    ("UR-03", "Uberlandia — Triangulo Mineiro", "CC-1030", 1_620_000.00),
    ("UR-04", "Juiz de Fora — Zona da Mata", "CC-1040", 1_310_000.00),
    ("UR-05", "Montes Claros — Norte de Minas", "CC-1050", 1_190_000.00),
    ("UR-06", "Governador Valadares — Vale do Rio Doce", "CC-1060", 1_080_000.00),
    ("UR-07", "Uberaba — Alto Paranaiba", "CC-1070", 1_120_000.00),
    ("UR-08", "Divinopolis — Centro-Oeste", "CC-1080", 1_040_000.00),
    ("UR-09", "Pouso Alegre — Sul de Minas", "CC-1090", 1_150_000.00),
    ("UR-10", "Ipatinga — Vale do Aco", "CC-1100", 1_110_000.00),
    ("UR-11", "Varginha — Circuito das Aguas", "CC-1110", 1_020_000.00),
    ("UR-12", "Sete Lagoas — Regiao Central", "CC-1120", 980_000.00),
    ("UR-13", "Teofilo Otoni — Vale do Mucuri", "CC-1130", 960_000.00),
    ("UR-14", "Barbacena — Campo das Vertentes", "CC-1140", 990_000.00),
    ("UR-15", "Patos de Minas — Noroeste", "CC-1150", 1_000_000.00),
]

LOTES_TECNICOS = [
    (
        1,
        "DATACENTER PRIMÁRIO TIER III (BELO HORIZONTE)",
        "hospedagem de missão crítica com certificação Uptime Institute Tier III em arquitetura de alimentação elétrica 2N e climatização N+1",
        "48 racks de 42U com densidade térmica de 12 kW por rack, pisos elevados antiestáticos, controle biométrico multifator e detecção precoce de incêndio por aspiração VESDA",
        "testes integrados de carga elétrica em banco resistivo, comutação automática de grupos motogeradores diesel em até 18 segundos e ensaio termográfico certificado",
        "a fiscalização técnica do Lote 01 exigirá relatório mensal de PUE (Power Usage Effectiveness) igual ou inferior a 1,45 e registro fotográfico de manutenção preventiva das UPS",
    ),
    (
        2,
        "SÍTIO DE CONTINGÊNCIA E RECUPERAÇÃO DE DESASTRES (DR — UBERLÂNDIA)",
        "infraestrutura secundária geograficamente segregada a mais de 500 quilômetros do sítio primário, preparada para failover orquestrado de sistemas estruturantes",
        "replicação síncrona de metadados e assíncrona contínua de blocos sobre enlaces redundantes de 40 Gbps com criptografia AES-256 em trânsito e em repouso",
        "dois simulados semestrais de comutação completa (DR Drill) com evidência cronometrada de subida de bancos de dados, filas de mensageria e portais ao cidadão",
        "a fiscalização técnica do Lote 02 acompanhará presencialmente os exercícios de contingência e atestará a conformidade dos tempos de recuperação medidos",
    ),
    (
        3,
        "REDE CORE MPLS E BACKBONE ÓPTICO INTER-REGIONAL",
        "interligação dedicada de alta disponibilidade entre o Datacenter Primário, o Sítio de Contingência e os pontos de presença regionais",
        "dupla abordagem física em anéis ópticos distintos com protocolos BGP/MPLS, latência média inferior a 18 milissegundos entre Belo Horizonte e Uberlândia e perda de pacotes abaixo de 0,05%",
        "certificação óptica OTDR de cada segmento implantado, testes RFC 2544 de vazão sustentada e validação de convergência automática abaixo de 50 milissegundos",
        "a fiscalização do Lote 03 auditará mensalmente os gráficos de telemetria SNMP/NetFlow e os bilhetes de falha de operadoras subjacentes",
    ),
    (
        4,
        "SD-WAN E CONECTIVIDADE SEGURA DAS 15 UNIDADES REGIONAIS",
        "rede definida por software com balanceamento dinâmico de aplicações críticas sobre enlaces redundantes de operadoras independentes em todas as regionais",
        "appliances em alta disponibilidade ativa-passiva por unidade regional, túneis IPsec com rotação automática de chaves e priorização QoS para sistemas financeiros e tributários",
        "homologação de failover transparente durante queda simulada do link principal sem desconexão de sessões VPN ou telefonia VoIP",
        "a fiscalização do Lote 04 conferirá o inventário seriado dos appliances instalados e a taxa de disponibilidade individual de cada uma das 15 unidades regionais",
    ),
    (
        5,
        "CENTRO DE OPERAÇÕES DE SEGURANÇA (SOC 24X7) E PLATAFORMA SIEM",
        "monitoramento contínuo de eventos de segurança cibernética, correlação de ameaças, caça proativa (threat hunting) e resposta a incidentes em regime ininterrupto",
        "ingestão mínima de 25.000 eventos por segundo (EPS), playbooks automatizados SOAR, integração nativa com feeds CTI governamentais e retenção quente de 180 dias",
        "validação de 40 casos de uso mapeados à matriz MITRE ATT&CK, testes de alerta falso-negativo e verificação do escalonamento imediato para a equipe CSIRT do Estado",
        "a fiscalização do Lote 05 revisará os indicadores de tempo médio de detecção (MTTD) e tempo médio de contenção (MTTR) em reuniões quinzenais",
    ),
    (
        6,
        "BACKUP IMUTÁVEL AIR-GAPPED E COFRE DIGITAL WORM",
        "proteção definitiva contra ransomware e destruição lógica ou maliciosa de ativos informacionais mediante armazenamento imutável Write-Once-Read-Many",
        "retenção imutável WORM obrigatória de 7 (sete) anos para registros contábeis, folhas de pagamento e logs fiscais, com janela máxima de restauração de cópia íntegra de banco produtivo em 12 (doze) horas e isolamento lógico air-gap de credenciais administrativas",
        "teste trimestral documentado de restauração integral em ambiente isolado (sandbox de validação) com conferência de hash SHA-256 dos volumes restaurados",
        "a fiscalização do Lote 06 exigirá certificado de imutabilidade assinado e ata trimestral de restauração validada antes do ateste das medições correspondentes",
    ),
    (
        7,
        "PLATAFORMA DE VIRTUALIZAÇÃO, CONTAINERS E NUVEM PRIVADA",
        "camada hiperconvergente e orquestração corporativa de containers Kubernetes para sustentação dos sistemas estaduais de planejamento, orçamento e compras públicas",
        "clusters redundantes com capacidade inicial de 3.200 vCPUs, 16 TB de memória RAM DDR5 ECC e 480 TB úteis em arranjos NVMe all-flash com deduplicação em linha",
        "ensaios de migração a quente de cargas críticas, autossaneamento de nós falhos e auditoria de isolamento entre namespaces de produção, homologação e desenvolvimento",
        "a fiscalização do Lote 07 verificará mensalmente o relatório de ocupação de capacidade, evitando saturação acima de 75% sem plano prévio de expansão",
    ),
    (
        8,
        "GOVERNANÇA DE IDENTIDADES (IAM), MFA E ARQUITETURA ZERO TRUST",
        "gestão centralizada do ciclo de vida de identidades de servidores, terceirizados e contas de serviço com autenticação multifator resistente a phishing",
        "integração via SAML 2.0 e OpenID Connect, cofre de credenciais privilegiadas (PAM) com gravação integral em vídeo de sessões administrativas e revisão trimestral de privilégios",
        "simulação de revogação instantânea de credenciais no desligamento funcional e validação de políticas de acesso condicional por postura de dispositivo",
        "a fiscalização do Lote 08 auditará a inexistência de contas privilegiadas compartilhadas e o cumprimento integral das diretrizes da Lei nº 13.709/2018",
    ),
    (
        9,
        "OBSERVABILIDADE, APM E MONITORAMENTO CONTÍNUO DE PERFORMANCE",
        "telemetria unificada de infraestrutura, redes, bancos de dados e rastreamento distribuído de transações de aplicações críticas em tempo real",
        "coleta de métricas em granularidade de 10 segundos, mapas dinâmicos de dependência de serviços, painéis executivos de disponibilidade e alertas preditivos baseados em anomalias",
        "calibração de limiares de saturação em conjunto com as equipes de arquitetura da SEPLAG/MG e validação de integração bidirecional com a ferramenta ITSM",
        "a fiscalização do Lote 09 utilizará os painéis independentes de observabilidade como fonte primária para apuração dos indicadores do Acordo de Nível de Serviço",
    ),
    (
        10,
        "DEFESA PERIMETRAL, NEXT-GENERATION FIREWALL E MITIGAÇÃO ANTI-DDOS",
        "proteção de borda contra intrusões volumétricas, exploração de vulnerabilidades de aplicação (WAF) e exfiltração não autorizada de dados sensíveis",
        "firewalls de próxima geração em cluster ativo-ativo com vazão mínima de inspeção TLS 1.3 de 40 Gbps, IPS atualizado continuamente e centro de limpeza anti-DDoS com capacidade de 400 Gbps",
        "ensaios controlados de mitigação de tráfego malicioso, verificação de políticas de microsegmentação leste-oeste e revisão completa de regras legadas",
        "a fiscalização do Lote 10 inspecionará trimestralmente a matriz de regras de firewall e os relatórios de bloqueio de tentativas de exploração externa",
    ),
    (
        11,
        "SERVICE DESK NÍVEIS 1, 2 E 3 COM GOVERNANÇA ITIL V4",
        "central unificada de atendimento técnico aos usuários das 15 unidades regionais com catálogo de serviços estruturado, gestão de problemas e gestão de mudanças",
        "atendimento omnicanal em língua portuguesa, índice mínimo de resolução no primeiro contato (FCR) de 78%, base de conhecimento versionada e comitê semanal de mudanças (CAB)",
        "auditoria amostral mensal de 10% dos chamados encerrados, pesquisa de satisfação com meta mínima de 4,3 em escala de 5,0 e validação de scripts operacionais",
        "a fiscalização do Lote 11 revisará o estoque de problemas raiz recorrentes e aplicará glosas automáticas quando os prazos de resolução forem descumpridos",
    ),
    (
        12,
        "AUDITORIA TÉCNICA CONTÍNUA, CONFORMIDADE LGPD E PENTEST",
        "avaliação independente periódica de postura cibernética, varredura contínua de vulnerabilidades e verificação técnica de aderência à Lei nº 13.709/2018",
        "realização obrigatória de 2 (dois) testes de intrusão (pentest) caixa-preta e caixa-cinza por ano sobre os ativos expostos e redes internas, com entrega de relatório técnico e executivo em até 10 (dez) dias úteis após o encerramento de cada ciclo",
        "reteste gratuito de todas as vulnerabilidades classificadas como críticas ou altas no prazo máximo de 30 dias após a remediação pela equipe técnica",
        "a fiscalização do Lote 12 acompanhará o plano de tratamento de vulnerabilidades e manterá trilha de auditoria disponível aos órgãos de controle externo conforme a NBC TA 315",
    ),
]

RISCOS_MATRIZ = [
    ("R-01", "Atraso na liberação de licenças ambientais ou alvarás prediais para adequação de salas técnicas regionais", "Baixa", "Alto", "Contratante", "Acompanhamento prévio pela Diretoria de Infraestrutura e cronograma com folga de 20 dias."),
    ("R-02", "Variação cambial abrupta sobre equipamentos importados de datacenter e firewalls de borda", "Média", "Alto", "Contratada", "Hedge financeiro ou estoque estratégico nacional mantido pela Contratada."),
    ("R-03", "Indisponibilidade simultânea de dupla abordagem óptica em unidade regional por rompimento físico de cabos", "Média", "Alto", "Contratada", "Rotas geograficamente diversas de operadoras distintas e enlace de contingência celular 5G/satelital."),
    ("R-04", "Atraso na entrega de insumos de servidores por gargalo global na cadeia de semicondutores", "Média", "Médio", "Contratada", "Cláusula de substituição por modelo tecnicamente superior sem ônus adicional ao Estado."),
    ("R-05", "Divergência entre medições mensais faturadas e os registros independentes de observabilidade do Lote 09", "Média", "Médio", "Compartilhado", "Conciliação obrigatória prévia ao ateste com memória de cálculo auditável."),
    ("R-06", "Falha no exercício semestral de recuperação de desastres (DR Drill) com superação do RTO contratado", "Baixa", "Crítico", "Contratada", "Reexecução obrigatória em até 15 dias sob acompanhamento da fiscalização e aplicação de glosa."),
    ("R-07", "Vazamento ou acesso não autorizado a dados pessoais custodiados em sistemas estaduais (Lei nº 13.709/2018)", "Baixa", "Crítico", "Contratada", "Criptografia ponta a ponta, PAM com gravação, notificação em até 24 horas e responsabilização integral."),
    ("R-08", "Rotatividade excessiva de analistas sêniores do SOC 24x7 comprometendo a continuidade operacional", "Média", "Médio", "Contratada", "Plano permanente de capacitação, documentação de runbooks e reposição em até 10 dias úteis."),
    ("R-09", "Falta de energia elétrica prolongada acima de 48 horas na concessionária local da sede em Belo Horizonte", "Baixa", "Alto", "Contratada", "Contratos de reabastecimento prioritário de diesel com autonomia mínima garantida de 72 horas."),
    ("R-10", "Incompatibilidade de versão de firmware em clusters hiperconvergentes causando degradação de latência", "Média", "Médio", "Contratada", "Homologação obrigatória em ambiente de laboratório segregado antes de qualquer mudança em produção."),
    ("R-11", "Demanda extraordinária de tráfego em períodos de fechamento fiscal estadual e entregas de declarações", "Alta", "Médio", "Compartilhado", "Planejamento anual de capacidade com reserva elástica mínima de 25% nos clusters de aplicação."),
    ("R-12", "Rejeição de notas fiscais por ausência de certidões de regularidade fiscal ou trabalhista atualizadas", "Média", "Baixa", "Contratada", "Verificação automatizada mensal prévia ao protocolo eletrônico no sistema SEI."),
    ("R-13", "Faturamento em duplicidade de ordens de serviço ou notas fiscais repetidas entre lotes regionais", "Baixa", "Alto", "Contratada", "Reconciliação automatizada de chaves fiscais pela fiscalização administrativa e glosa integral imediata."),
    ("R-14", "Descumprimento de encargos trabalhistas pela Contratada ou por subcontratadas autorizadas", "Baixa", "Alto", "Contratada", "Fiscalização mensal de guias FGTS/INSS e retenção cautelar prevista na Cláusula Sétima."),
    ("R-15", "Alteração superveniente de legislação tributária federal ou estadual que impacte alíquotas incidentes", "Baixa", "Médio", "Contratante", "Revisão contratual mediante comprovação analítica em planilha de custos conforme art. 134 da Lei nº 14.133/2021."),
    ("R-16", "Subdimensionamento do cofre de backup imutável WORM frente ao crescimento orgânico de bases de dados", "Média", "Alto", "Compartilhado", "Monitoramento mensal de crescimento volumétrico com alerta ao atingir 70% de ocupação."),
    ("R-17", "Exposição indevida de portas administrativas por erro humano na alteração de regras de firewall", "Baixa", "Crítico", "Contratada", "Fluxo obrigatório de dupla aprovação no CAB e varredura automatizada pós-mudança em até 1 hora."),
    ("R-18", "Demora na transferência de conhecimento técnico ao término do contrato (risco de lock-in operacional)", "Média", "Alto", "Contratada", "Plano formal de transição reversa iniciado 120 dias antes do encerramento com marcos vinculantes."),
    ("R-19", "Ataque coordenado de ransomware visando criptografar volumes de produção e cópias de segurança online", "Média", "Crítico", "Contratada", "Isolamento lógico air-gap do cofre WORM (Lote 06), contenção automatizada SOAR em 15 minutos e restore integral validado em até 12 horas."),
    ("R-20", "Obsolescência prematura de componentes de hardware durante o prazo de garantia técnica de 60 meses", "Baixa", "Médio", "Contratada", "Obrigação de atualização tecnológica equivalente ou superior sem custos adicionais para a Contratante."),
    ("R-21", "Falha de comunicação ou ausência de registro formal de ocorrências entre fiscal técnico e preposto", "Média", "Baixa", "Compartilhado", "Uso mandatório do portal único de governança contratual e atas quinzenais assinadas eletronicamente."),
    ("R-22", "Execução de serviços sem prévia emissão de Ordem de Serviço formalmente autorizada pelo Gestor", "Baixa", "Alto", "Contratada", "Vedação expressa de pagamento de serviços não precedidos de OS assinada e ateste técnico."),
    ("R-23", "Atraso orçamentário na liberação de cota financeira estadual no encerramento do exercício fiscal", "Média", "Médio", "Contratante", "Empenho prévio global e programação de restos a pagar em conformidade com a Lei nº 4.320/1964."),
    ("R-24", "Conflito de interesses ou quebra de segregação de funções em auditorias internas do Lote 12", "Baixa", "Alto", "Contratada", "Equipe de pentest e auditoria técnica segregada da operação diária, com declaração formal de independência."),
    ("R-25", "Descumprimento de normas de logística reversa no descarte de baterias de UPS e equipamentos obsoletos", "Baixa", "Médio", "Contratada", "Exigência de Certificado de Destinação Final ambientalmente adequada emitido por empresa licenciada."),
]


def _reais(v: float) -> str:
    inteiro, centavos = f"{abs(v):,.2f}".split(".")
    return f"{'-' if v < 0 else ''}R$ {inteiro.replace(',', '.')},{centavos}"


def _montar_secoes_pdf() -> List[Tuple[str, Any]]:
    """
    Retorna uma lista de elementos semanticos ('titulo', 'subtitulo', 'corpo',
    'quebra', 'tabela') que geram ~75-85 paginas de um contrato administrativo
    denso, variado e realista.
    """
    itens: List[Tuple[str, Any]] = []

    def tit(txt: str):
        itens.append(("titulo", txt))

    def sub(txt: str):
        itens.append(("subtitulo", txt))

    def p(txt: str):
        itens.append(("corpo", txt))

    def br():
        itens.append(("quebra", None))

    def tab(cabecalho: List[str], linhas: List[List[str]], larguras: List[float]):
        itens.append(("tabela", (cabecalho, linhas, larguras)))

    # =========================================================================
    # PAGINA 1 — CAPA / PREAMBULO / QUALIFICACAO
    # =========================================================================
    tit("CONTRATO ADMINISTRATIVO Nº 142/2024")
    sub("PROCESSO ADMINISTRATIVO SEI Nº 1500.01.0048291/2023-19 — PREGÃO ELETRÔNICO Nº 088/2023")
    p(
        "CONTRATO DE PRESTAÇÃO DE SERVIÇOS TÉCNICOS ESPECIALIZADOS DE INFRAESTRUTURA DE "
        "TECNOLOGIA DA INFORMAÇÃO, MODERNIZAÇÃO DE DATACENTER, CONECTIVIDADE INTER-REGIONAL E "
        "OPERAÇÃO DE SEGURANÇA CIBERNÉTICA QUE ENTRE SI CELEBRAM O ESTADO DE MINAS GERAIS, POR "
        "INTERMÉDIO DA SECRETARIA DE ESTADO DE PLANEJAMENTO E GESTÃO (SEPLAG/MG), E O CONSÓRCIO "
        "VÉRTICE INFRAESTRUTURA DIGITAL S.A., REFERENTE AO EXERCÍCIO DE 2024 E SEGUINTES."
    )
    p(
        "Extrato publicado no Diário Oficial do Estado de Minas Gerais em 15 de fevereiro de 2024, "
        "nos termos da Lei nº 14.133, de 1º de abril de 2021, do Decreto nº 11.462/2023, da "
        "Instrução Normativa SGD/ME nº 94/2022 e da Lei nº 13.709/2018 (Lei Geral de Proteção "
        "de Dados Pessoais — LGPD)."
    )
    p(
        "CONTRATANTE: ESTADO DE MINAS GERAIS, pessoa jurídica de direito público interno, por "
        "intermédio da Secretaria de Estado de Planejamento e Gestão (SEPLAG/MG), inscrita no "
        "CNPJ sob o nº 18.715.615/0001-60, com sede na Rodovia Papa João Paulo II, nº 4.001, "
        "Cidade Administrativa, Belo Horizonte/MG, neste ato representada por seu Gestor de "
        f"Contratos Estratégicos, Sr. {PII_FICTICIO['gestor_nome']}, brasileiro, portador do "
        f"RG {PII_FICTICIO['gestor_rg']}, inscrito no CPF nº {PII_FICTICIO['gestor_cpf_fmt']}, "
        f"e-mail funcional {PII_FICTICIO['gestor_email']}, telefone {PII_FICTICIO['gestor_tel']}, "
        "nomeado conforme ato publicado no órgão oficial estadual."
    )
    p(
        "CONTRATADA: CONSÓRCIO VÉRTICE INFRAESTRUTURA DIGITAL S.A., pessoa jurídica de direito "
        "privado, inscrita no CNPJ sob o nº 34.892.110/0001-48, com sede na Avenida Raja Gabaglia, "
        "nº 2.280, Conjunto 1401, Bairro Estoril, Belo Horizonte/MG, neste ato representada por "
        f"sua Diretora Executiva, Sra. {PII_FICTICIO['repr_nome']}, brasileira, portadora do "
        f"RG {PII_FICTICIO['repr_rg']}, inscrita no CPF nº {PII_FICTICIO['repr_cpf_fmt']}, "
        f"e-mail corporativo {PII_FICTICIO['repr_email']}, telefone {PII_FICTICIO['repr_tel']}, "
        "conforme poderes outorgados em instrumento societário arquivado na Junta Comercial."
    )
    p(
        "As partes acima qualificadas resolvem celebrar o presente instrumento contratual, "
        "vinculado ao Edital do Pregão Eletrônico nº 088/2023 e à proposta comercial vencedora, "
        "mediante as cláusulas, condições, especificações técnicas, níveis de serviço, matriz "
        "de riscos e cronograma físico-financeiro a seguir pactuados, que obrigam as partes e "
        "seus sucessores a qualquer título."
    )
    br()

    # =========================================================================
    # PAGINA 2 — SUMARIO EXECUTIVO DO INSTRUMENTO
    # =========================================================================
    tit("SUMÁRIO ESTRUTURAL DO INSTRUMENTO CONTRATUAL")
    p(
        "O presente contrato é composto pelo corpo jurídico principal (Cláusula Primeira à "
        "Cláusula Vigésima Quarta) e por seis Anexos técnicos e operacionais de cumprimento "
        "obrigatório, que integram e complementam o ajuste para todos os fins de fiscalização, "
        "medição financeira, auditoria independente e controle externo:"
    )
    tab(
        ["Seção", "Descrição do Conteúdo", "Escopo Principal"],
        [
            ["Preâmbulo", "Qualificação das partes, fundamentação legal e publicação", "Identificação formal e LGPD"],
            ["Cláusulas I a VI", "Objeto, regime de execução, vigência, prazos e obrigações", "Regras temporais e operacionais"],
            ["Cláusulas VII a XII", "Valor global, parcelas, teto por pagamento, reajuste, garantia e subcontratação", "Regras financeiras auditáveis"],
            ["Cláusulas XIII a XVIII", "Propriedade intelectual, sigilo, sanções, extinção, LGPD e integridade", "Compliance e penalidades"],
            ["Cláusulas XIX a XXIV", "Sustentabilidade, gestão/fiscalização, controle externo e foro", "Governança e jurisdição"],
            ["Anexo I", "Termo de Referência — Especificações dos 12 Lotes Técnicos (Arts. 1º a 48º)", "Arquitetura e fiscalização técnica"],
            ["Anexo II", "Acordo de Nível de Serviço (ANS/SLA) e Matriz de Glosas (Arts. 49º a 58º)", "Disponibilidade, RTO, RPO e glosas"],
            ["Anexo III", "Cronograma Físico-Financeiro e 15 Unidades Regionais (Arts. 59º a 64º)", "Distribuição das 360 medições"],
            ["Anexo IV", "Matriz de Alocação de Riscos — Art. 103 da Lei nº 14.133/2021 (25 Riscos)", "Governança de riscos contratuais"],
            ["Anexo V", "Plano de Auditoria, Fiscalização Contínua e Controle Interno (Arts. 71º a 76º)", "Trilha de auditoria e NBC TA"],
            ["Anexo VI", "Termo de Designação de Fiscais e Confidencialidade LGPD (Arts. 77º a 80º)", "Responsáveis e sigilo de dados"],
        ],
        [3.3 * cm, 7.9 * cm, 4.8 * cm],
    )
    br()

    # =========================================================================
    # CORPO JURIDICO — 24 CLAUSULAS DENSAS (~26 PAGINAS)
    # =========================================================================
    clausulas = [
        (
            "CLÁUSULA PRIMEIRA - DO OBJETO E DOS DOCUMENTOS INTEGRANTES",
            [
                "Constitui objeto do presente contrato a prestação integrada de serviços técnicos "
                "especializados de infraestrutura de tecnologia da informação, abrangendo hospedagem "
                "em Datacenter Primário Tier III, sítio de contingência em Uberlândia, conectividade "
                "MPLS e SD-WAN para quinze unidades regionais, centro de operações de segurança cibernética "
                "(SOC 24x7), cofre de backup imutável air-gapped, nuvem privada hiperconvergente, governança "
                "de identidades, observabilidade contínua, defesa perimetral, central de serviços ITIL v4 e "
                "auditoria técnica periódica de conformidade, estruturados em 12 (doze) lotes técnicos.",
                "§ 1º Integram este contrato, independentemente de transcrição integral, o Edital do "
                "Pregão Eletrônico nº 088/2023, o Estudo Técnico Preliminar, os Anexos I a VI deste "
                "instrumento e a proposta técnica e comercial homologada, prevalecendo as disposições "
                "deste contrato em caso de divergência interpretativa.",
                "§ 2º A execução do objeto observará rigorosamente as disposições da Lei nº 14.133/2021, "
                "do Decreto nº 11.462/2023, da Instrução Normativa SGD/ME nº 94/2022, da Lei nº 13.709/2018 "
                "e das normas técnicas de segurança e auditoria aplicáveis à administração pública estadual.",
                "§ 3º Toda entrega vinculada aos doze lotes deverá atender simultaneamente aos requisitos "
                "funcionais de arquitetura descritos no Anexo I e aos indicadores de qualidade, disponibilidade "
                "e tempo de recuperação estabelecidos no Anexo II, sob pena de glosa na medição mensal ou "
                "instauração de processo administrativo sancionador.",
            ],
        ),
        (
            "CLÁUSULA SEGUNDA - DO REGIME DE EXECUÇÃO E DA ORDEM DE SERVIÇO",
            [
                "O regime de execução contratual é o de empreitada por preço unitário de serviços continuados "
                "com pagamento condicionado a resultados mensuráveis e níveis mínimos de serviço, vedado "
                "o faturamento por mera alocação de horas técnicas sem entrega verificável.",
                "§ 1º Cada ciclo mensal de prestação nas quinze unidades regionais será precedido da emissão "
                "de Ordem de Serviço (OS) específica no sistema corporativo de governança da SEPLAG/MG, "
                "contendo escopo, centro de custo, lote de serviço, unidade regional beneficiária, métricas "
                "de aceite e prazo de conclusão.",
                "§ 2º Nenhum serviço executado sem Ordem de Serviço previamente autorizada pelo Gestor do "
                "Contrato gerará obrigação de pagamento para a Administração Pública, constituindo risco "
                "exclusivo da Contratada qualquer antecipação informal de escopo.",
                "§ 3º A fiscalização técnica confrontará os entregáveis de cada Ordem de Serviço com os "
                "registros independentes da plataforma de observabilidade do Lote 09 antes de emitir o "
                "Termo de Recebimento Provisório e o Relatório de Ateste de Conformidade.",
            ],
        ),
        (
            "CLÁUSULA TERCEIRA - DA VIGÊNCIA E DA PRORROGAÇÃO",
            [
                "Este contrato entra em vigor a partir de 01/03/2024 e terá prazo de vigência até "
                "28/02/2026, correspondendo a 24 (vinte e quatro) meses consecutivos de operação plena "
                "e faturamento regular das medições mensais das unidades regionais.",
                "§ 1º A vigência contratual poderá ser prorrogada sucessivamente, respeitada a vigência "
                "máxima decenal prevista no art. 107 da Lei nº 14.133/2021, desde que a autoridade "
                "competente ateste que as condições e os preços permanecem vantajosos para a Administração, "
                "mediante pesquisa de mercado formal e termo aditivo assinado antes do término do prazo.",
                "§ 2º É expressamente vedada a realização de liquidação ou pagamento de serviços cuja "
                "competência ou emissão de ordem bancária ocorra fora do intervalo regular de vigência "
                "estabelecido no caput, salvo reconhecimento formal de indenização em processo próprio "
                "de apuração de responsabilidade.",
                "§ 3º A Contratada não tem direito subjetivo à prorrogação contratual, devendo manifestar "
                "eventual desinteresse com antecedência mínima de 120 (cento e vinte) dias do encerramento "
                "do período vigente, para acionamento imediato do plano de transição reversa.",
            ],
        ),
        (
            "CLÁUSULA QUARTA - DOS PRAZOS DE IMPLANTAÇÃO, TRANSIÇÃO E ACEITE",
            [
                "A fase de implantação inicial, migração controlada de cargas legadas e ativação plena dos "
                "doze lotes técnicos será concluída em até 90 (noventa) dias corridos contados da data "
                "de início da vigência, conforme marcos detalhados no Anexo III.",
                "§ 1º O recebimento provisório das entregas mensais será realizado pela equipe de fiscalização "
                "técnica no prazo de até 15 (quinze) dias úteis após o protocolo do relatório consolidado "
                "de medição e evidências de conformidade.",
                "§ 2º O recebimento definitivo será formalizado pelo Gestor do Contrato em até 30 (trinta) "
                "dias úteis contados do recebimento provisório, após conferência da regularidade fiscal, "
                "trabalhista, previdenciária e da aplicação de eventuais glosas apuradas pelo ANS.",
                "§ 3º Havendo rejeição total ou parcial de entregável por desconformidade técnica, o prazo "
                "de recebimento ficará suspenso até a correção integral pela Contratada, sem prejuízo da "
                "aplicação das penalidades moratórias cabíveis.",
            ],
        ),
        (
            "CLÁUSULA QUINTA - DAS OBRIGAÇÕES DA CONTRATADA",
            [
                "A Contratada obriga-se a executar integralmente os serviços descritos neste contrato e "
                "em seus anexos com observância rigorosa das melhores práticas de engenharia de infraestrutura, "
                "segurança da informação e governança de tecnologia, mantendo equipe técnica certificada "
                "e compatível com a criticidade do ambiente estadual.",
                "§ 1º A Contratada deverá manter, durante toda a execução do contrato, em compatibilidade "
                "com as obrigações assumidas, todas as condições de habilitação jurídica, qualificação "
                "técnica, qualificação econômico-financeira e regularidade fiscal e trabalhista exigidas "
                "na licitação, conforme inciso XVI do art. 92 da Lei nº 14.133/2021.",
                "§ 2º Compete à Contratada designar preposto formalmente aceito pela Administração, com "
                "poderes decisórios para resolver prontamente questões operacionais, técnicas e financeiras, "
                "garantindo disponibilidade imediata para atendimento a incidentes de severidade crítica.",
                "§ 3º A Contratada responsabilizar-se-á integralmente por danos diretos causados ao patrimônio "
                "público, a sistemas corporativos ou a terceiros decorrentes de dolo ou culpa na execução "
                "contratual, não excluindo nem reduzindo essa responsabilidade a atuação da fiscalização "
                "exercida pela Contratante.",
                "§ 4º É dever da Contratada manter registros íntegros, cronológicos e auditáveis de todas "
                "as intervenções técnicas, mudanças de configuração, chamados atendidos e medições "
                "faturadas, franqueando acesso irrestrito aos auditores internos e aos órgãos de controle.",
            ],
        ),
        (
            "CLÁUSULA SEXTA - DAS OBRIGAÇÕES DA CONTRATANTE",
            [
                "Compete à Contratante fornecer tempestivamente as informações técnicas, acessos lógicos "
                "controlados, janelas de manutenção aprovadas e especificações de negócio indispensáveis "
                "à correta execução dos doze lotes contratados.",
                "§ 1º A Contratante designará formalmente Gestor do Contrato, Fiscal Técnico e Fiscal "
                "Administrativo, assegurando a segregação de funções entre quem solicita os serviços, "
                "quem atesta tecnicamente as entregas e quem autoriza a liquidação financeira.",
                "§ 2º A Contratante compromete-se a analisar e atestar as medições mensais dentro dos "
                "prazos contratuais, comunicando formalmente à Contratada quaisquer glosas, pendências "
                "documentais ou inconformidades identificadas na fiscalização.",
                "§ 3º Caberá à Contratante efetuar o pagamento das parcelas regularmente atestadas em "
                "conformidade com a ordem cronológica de exigibilidade prevista no art. 141 da Lei nº "
                "14.133/2021 e nos limites financeiros definidos na Cláusula Sétima.",
            ],
        ),
        (
            "CLÁUSULA SÉTIMA - DO VALOR GLOBAL, DOTAÇÃO ORÇAMENTÁRIA E CONDIÇÕES DE PAGAMENTO",
            [
                "O valor global do presente contrato é de R$ 18.500.000,00 (dezoito milhões e quinhentos "
                "mil reais), compreendendo todos os custos diretos e indiretos, tributos federais, "
                "estaduais e municipais, encargos trabalhistas, previdenciários, licenciamentos de "
                "software, enlaces redundantes, seguros e insumos necessários à execução integral dos "
                "Anexos I a VI.",
                "§ 1º O pagamento será efetuado em 360 (trezentas e sessenta) parcelas vinculadas às "
                "medições mensais das ordens de serviço efetivamente atestadas nas quinze unidades "
                "regionais ao longo dos vinte e quatro meses de vigência, mediante apresentação de "
                "nota fiscal eletrônica distinta para cada medição e comprovação de regularidade fiscal.",
                "§ 2º Para controle de liquidez, segregação orçamentária por unidade regional e mitigação "
                "de risco de superfaturamento em medições concentradas, nenhum pagamento poderá exceder "
                "R$ 75.000,00 (setenta e cinco mil reais) por ordem bancária emitida no âmbito deste ajuste.",
                "§ 3º As despesas decorrentes desta contratação correrão à conta da dotação orçamentária "
                "1501.04.126.077.4192.0001 — Elemento de Despesa 3390.40 (Serviços de Tecnologia da "
                "Informação e Comunicação — Pessoa Jurídica), Fonte de Recurso 10.1 do Tesouro Estadual.",
                "§ 4º O pagamento será liquidado em até 30 (trinta) dias corridos após a emissão do Termo "
                "de Recebimento Definitivo, observada a retenção cautelar de 3% (três por cento) sobre "
                "a fatura mensal caso seja apurada pendência documental trabalhista não regularizada no "
                "prazo de cinco dias úteis da notificação.",
                "§ 5º Cada nota fiscal eletrônica deverá corresponder a uma única medição validada, "
                "constituindo irregularidade grave passível de glosa integral e apuração sancionadora "
                "a apresentação em duplicidade de número de nota fiscal ou faturamento sobreposto.",
            ],
        ),
        (
            "CLÁUSULA OITAVA - DO REAJUSTE E DO REEQUILÍBRIO ECONÔMICO-FINANCEIRO",
            [
                "Os preços inicialmente contratados são fixos e irreajustáveis no prazo de um ano contado "
                "da data do orçamento estimado pela Administração, ocorrido em 10/11/2023, conforme "
                "§ 7º do art. 25 da Lei nº 14.133/2021.",
                "§ 1º Após o interregno mínimo de doze meses, os valores unitários das medições futuras "
                "poderão ser reajustados mediante aplicação exclusiva do índice oficial IPCA-IBGE "
                "(Índice Nacional de Preços ao Consumidor Amplo), acumulado no período de referência.",
                "§ 2º Eventual pedido de restabelecimento do equilíbrio econômico-financeiro deverá ser "
                "instruído com demonstração analítica da variação extraordinária de custos, notas fiscais "
                "comprobatórias e parecer técnico da Assessoria Econômica da SEPLAG/MG, vedado o repasse "
                "de riscos expressamente alocados à Contratada na Matriz de Riscos do Anexo IV.",
                "§ 3º Os reajustes serão formalizados por apostilamento e os reequilíbrios extraordinários "
                "exigirão celebração prévia de termo aditivo com parecer jurídico da Advocacia-Geral do Estado.",
            ],
        ),
        (
            "CLÁUSULA NONA - DA GARANTIA DE EXECUÇÃO CONTRATUAL",
            [
                "A Contratada prestará garantia de execução contratual correspondente a 5% (cinco por "
                "cento) do montante pactuado, equivalente a R$ 925.000,00 (novecentos e vinte e cinco "
                "mil reais), em uma das modalidades previstas no art. 96 da Lei nº 14.133/2021: caução "
                "em dinheiro ou títulos da dívida pública, seguro-garantia ou fiança bancária.",
                "§ 1º O comprovante de prestação da garantia deverá ser entregue à fiscalização "
                "administrativa no prazo de 10 (dez) dias úteis contados da assinatura do contrato, "
                "mantendo validade durante toda a vigência contratual e por mais 90 (noventa) dias "
                "após o término do ajuste.",
                "§ 2º A garantia assegurará o pagamento de prejuízos advindos do não cumprimento do objeto, "
                "multas moratórias e compensatórias aplicadas pela Administração e obrigações trabalhistas "
                "e previdenciárias não adimplidas pela Contratada.",
                "§ 3º Sempre que houver alteração quantitativa ou prorrogação de vigência, a Contratada "
                "deverá reforçar ou renovar a garantia na mesma proporção no prazo de 10 (dez) dias úteis.",
            ],
        ),
        (
            "CLÁUSULA DÉCIMA - DA ALTERAÇÃO CONTRATUAL E DOS ACRÉSCIMOS E SUPRESSÕES",
            [
                "Este contrato poderá ser alterado, com as devidas justificativas técnicas e jurídicas, "
                "nos casos previstos no art. 124 da Lei nº 14.133/2021, mediante celebração prévia de "
                "termo aditivo devidamente publicado no Portal Nacional de Contratações Públicas (PNCP).",
                "§ 1º A Contratada fica obrigada a aceitar, nas mesmas condições contratuais, os acréscimos "
                "ou supressões que se fizerem necessários nos serviços até o percentual de 25% (vinte e "
                "cinco por cento) do valor inicial atualizado do contrato, conforme art. 125 da Lei nº 14.133/2021.",
                "§ 2º As alterações que modifiquem quantitativos de unidades regionais ou capacidade de "
                "processamento deverão preservar a compatibilidade com os indicadores do Anexo II e "
                "atualizar formalmente o Cronograma Físico-Financeiro constante do Anexo III.",
            ],
        ),
        (
            "CLÁUSULA DÉCIMA PRIMEIRA - DA GARANTIA TÉCNICA E MANUTENÇÃO DOS EQUIPAMENTOS",
            [
                "Todos os equipamentos de hardware fornecidos em regime de comodato operacional ou "
                "infraestrutura dedicada — incluindo servidores de alta densidade, storages NVMe, "
                "switches core, appliances SD-WAN e firewalls de borda — deverão contar com garantia "
                "técnica integral on-site pelo prazo mínimo de 60 (sessenta) meses.",
                "§ 1º A garantia técnica cobre substituição preventiva e corretiva de peças, fontes "
                "redundantes, módulos ópticos, discos de estado sólido e atualizações oficiais de firmware "
                "diretamente junto aos fabricantes originais, sem qualquer ônus adicional para a Contratante.",
                "§ 2º Em caso de falha física de componente crítico no Datacenter Primário ou no Sítio de "
                "Contingência, o prazo máximo de substituição on-site de peças é de 6 (seis) horas "
                "corridas em regime 24x7, mantendo-se estoque estratégico de peças sobressalentes na "
                "Região Metropolitana de Belo Horizonte.",
                "§ 3º Equipamentos que apresentem três ou mais falhas recorrentes do mesmo componente "
                "em intervalo inferior a 90 (noventa) dias deverão ser substituídos integralmente por "
                "unidade nova de especificação igual ou superior.",
            ],
        ),
        (
            "CLÁUSULA DÉCIMA SEGUNDA - DA SUBCONTRATAÇÃO E DA CESSÃO",
            [
                "É vedada a subcontratação integral do objeto contratual, bem como a subcontratação "
                "das atividades nucleares de operação do SOC 24x7, gestão de identidades privilegiadas "
                "e administração do cofre de backup imutável.",
                "§ 1º Admite-se a subcontratação parcial exclusivamente para serviços acessórios de "
                "cabeamento estruturado, manutenção civil de sala-cofre e enlaces de última milha nas "
                "unidades regionais, restrita ao percentual de 25% (vinte e cinco por cento) do objeto "
                "contratual, mediante autorização prévia e expressa do Gestor do Contrato.",
                "§ 2º A subcontratação não exime a Contratada de sua responsabilidade técnica, civil, "
                "administrativa e fiscal integral perante a Contratante, devendo a subcontratada atender "
                "aos mesmos requisitos de regularidade fiscal, segurança da informação e conformidade LGPD.",
                "§ 3º É vedada a cessão ou transferência total ou parcial de créditos ou obrigações "
                "decorrentes deste contrato sem prévia anuência formal da autoridade superior.",
            ],
        ),
        (
            "CLÁUSULA DÉCIMA TERCEIRA - DA PROPRIEDADE INTELECTUAL E TRANSFERÊNCIA DE CONHECIMENTO",
            [
                "Todos os scripts de automação, playbooks SOAR, arquiteturas documentadas, topologias "
                "de rede, runbooks operacionais, painéis de observabilidade e relatórios técnicos "
                "desenvolvidos especificamente no âmbito deste contrato passam a integrar a propriedade "
                "intelectual plena do Estado de Minas Gerais.",
                "§ 1º A Contratada entregará, em repositório Git institucional da SEPLAG/MG, toda a "
                "documentação técnica atualizada sob modelo Infrastructure-as-Code, com revisões "
                "trimestrais validadas pela fiscalização técnica.",
                "§ 2º Nos 120 (cento e vinte) dias finais da vigência contratual, a Contratada executará "
                "o Plano de Transferência de Conhecimento e Transição Reversa, incluindo no mínimo "
                "160 (cento e sessenta) horas de capacitação prática para os servidores efetivos da "
                "Diretoria de Infraestrutura Tecnológica.",
            ],
        ),
        (
            "CLÁUSULA DÉCIMA QUARTA - DA CONFIDENCIALIDADE E SEGURANÇA DA INFORMAÇÃO",
            [
                "A Contratada obriga-se a manter sigilo absoluto sobre todas as informações, bases de "
                "dados, topologias de rede, credenciais, vulnerabilidades descobertas e documentos "
                "internos a que tiver acesso em razão da execução contratual, adotando controles "
                "alinhados à norma ISO/IEC 27001.",
                "§ 1º O dever de confidencialidade permanecerá vigente por 10 (dez) anos após o "
                "encerramento definitivo deste contrato, independentemente do motivo da extinção.",
                "§ 2º Todos os profissionais alocados pela Contratada deverão assinar individualmente "
                "o Termo de Confidencialidade e Ciência de Normas de Segurança constante do Anexo VI "
                "antes da liberação de qualquer credencial de acesso aos ambientes da Contratante.",
                "§ 3º É estritamente proibida a cópia, extração, armazenamento em nuvem pública externa "
                "ou utilização para treinamento de modelos externos de quaisquer dados pertencentes à "
                "Administração Pública Estadual.",
            ],
        ),
        (
            "CLÁUSULA DÉCIMA QUINTA - DAS INFRAÇÕES E SANÇÕES ADMINISTRATIVAS",
            [
                "O descumprimento total ou parcial das obrigações assumidas sujeitará a Contratada às "
                "sanções previstas nos arts. 155 a 163 da Lei nº 14.133/2021 — advertência, multa, "
                "impedimento de licitar e contratar e declaração de inidoneidade — assegurados o "
                "contraditório e a ampla defesa em processo administrativo regular.",
                "§ 1º Será aplicada multa moratória de 0,5% (cinco décimos por cento) por dia de atraso "
                "injustificado sobre o montante da parcela inadimplida, até o teto de 30 (trinta) dias, "
                "após o qual poderá ser caracterizada a inexecução parcial do ajuste.",
                "§ 2º Em caso de inexecução parcial grave, apresentação de nota fiscal duplicada ou "
                "violação reiterada de níveis de serviço por três meses consecutivos, incidirá multa "
                "compensatória de 15% (quinze por cento) sobre a parcela não executada ou irregular.",
                "§ 3º Na hipótese de inexecução total do contrato ou abandono injustificado da operação "
                "do datacenter e do SOC 24x7, será aplicada multa compensatória de 20% (vinte por cento) "
                "sobre o saldo contratual remanescente, sem prejuízo da execução da garantia e da "
                "apuração de perdas e danos.",
                "§ 4º As glosas operacionais previstas no Acordo de Nível de Serviço (Anexo II) possuem "
                "natureza de adequação de pagamento ao serviço efetivamente entregue e não se confundem "
                "com as sanções administrativas previstas nesta cláusula.",
            ],
        ),
        (
            "CLÁUSULA DÉCIMA SEXTA - DA EXTINÇÃO E RESCISÃO CONTRATUAL",
            [
                "O presente contrato poderá ser extinto antes do termo final nas hipóteses previstas nos "
                "arts. 137 a 139 da Lei nº 14.133/2021, de forma unilateral pela Administração, consensual "
                "por acordo entre as partes ou determinada por decisão arbitral ou judicial.",
                "§ 1º Constituem motivos expressos de extinção unilateral, entre outros: o descumprimento "
                "reiterado de cláusulas técnicas ou financeiras, a paralisação injustificada dos serviços "
                "críticos por prazo superior a 24 horas, a decretação de falência e a prática de fraude "
                "fiscal na emissão de medições ou notas fiscais.",
                "§ 2º Em qualquer hipótese de extinção antecipada, a Contratada assegurará a continuidade "
                "assistida dos serviços essenciais pelo período de transição de até 90 (noventa) dias, "
                "preservando a integridade das bases de dados e entregando integralmente as chaves de "
                "criptografia e volumes de backup do Lote 06.",
            ],
        ),
        (
            "CLÁUSULA DÉCIMA SÉTIMA - DA PROTEÇÃO DE DADOS PESSOAIS E CONFORMIDADE COM A LGPD",
            [
                "As partes comprometem-se a cumprir integralmente a Lei nº 13.709/2018 (Lei Geral de "
                "Proteção de Dados Pessoais — LGPD), atuando a Contratante na condição de Controladora "
                "e a Contratada na condição de Operadora dos dados pessoais tratados em decorrência da "
                "hospedagem, conectividade, segurança e sustentação dos sistemas estaduais.",
                "§ 1º A Contratada somente realizará operações de tratamento de dados pessoais estritamente "
                "necessárias ao cumprimento do objeto contratual e segundo instruções documentadas da "
                "Contratante, vedado o compartilhamento com terceiros ou transferência internacional "
                "sem base legal expressa e aprovação formal.",
                "§ 2º Ocorrendo qualquer incidente de segurança que possa acarretar risco ou dano relevante "
                "aos titulares de dados pessoais, a Contratada deverá notificar formalmente a Contratante "
                "e o Encarregado pelo Tratamento de Dados Pessoais (DPO) em prazo não superior a 24 "
                "(vinte e quatro) horas contadas da ciência do evento, detalhando a natureza dos dados "
                "afetados, os sistemas impactados e as medidas de contenção adotadas.",
                "§ 3º Ao término da vigência contratual ou mediante requisição formal de eliminação "
                "fundamentada no art. 18, inciso VI, da Lei nº 13.709/2018, a Contratada providenciará "
                "o apagamento seguro e definitivo das cópias transitórias, emitindo certificado de "
                "eliminação verificável com resumo criptográfico SHA-256.",
            ],
        ),
        (
            "CLÁUSULA DÉCIMA OITAVA - DA INTEGRIDADE, ANTICORRUPÇÃO E COMPLIANCE",
            [
                "A Contratada declara conhecer e cumprir integralmente as disposições da Lei nº 12.846/2013 "
                "(Lei Anticorrupção), do Decreto nº 11.129/2022 e das diretrizes de integridade do Estado "
                "de Minas Gerais, mantendo programa efetivo de integridade com canal independente de denúncias.",
                "§ 1º As práticas de auditoria interna e independente conduzidas sobre a execução deste "
                "contrato observarão os princípios de ceticismo profissional, julgamento profissional e "
                "evidência apropriada e suficiente estabelecidos na NBC TA 200, na NBC TA 240 e na "
                "Resolução CFC nº 1.599/2020.",
                "§ 2º É vedado a qualquer dirigente, empregado, preposto ou subcontratado oferecer, prometer "
                "ou conceder vantagem indevida a agente público vinculado à fiscalização, medição ou "
                "liquidação financeira deste contrato, sob pena de rescisão imediata e comunicação ao "
                "Ministério Público Estadual e à Controladoria-Geral do Estado.",
            ],
        ),
        (
            "CLÁUSULA DÉCIMA NONA - DA SUSTENTABILIDADE E LOGÍSTICA REVERSA",
            [
                "A execução dos serviços observará critérios de sustentabilidade ambiental, eficiência "
                "energética e destinação ambientalmente adequada de resíduos eletroeletrônicos, em "
                "conformidade com a Política Nacional de Resíduos Sólidos (Lei nº 12.305/2010).",
                "§ 1º Todos os equipamentos de datacenter fornecidos deverão possuir certificação de "
                "eficiência energética equivalente a 80 PLUS Titanium ou superior e operar sob monitoramento "
                "contínuo de consumo elétrico para manutenção do indicador PUE contratado.",
                "§ 2º Baterias estacionárias de sistemas UPS, mídias magnéticas desativadas e placas "
                "substituídas serão submetidos à logística reversa com emissão de Certificado de "
                "Destinação Final, precedido de destruição física ou desmagnetização certificada de "
                "unidades de armazenamento que contiveram dados públicos.",
            ],
        ),
        (
            "CLÁUSULA VIGÉSIMA - DA GESTÃO, FISCALIZAÇÃO E AUDITORIA CONTRATUAL",
            [
                "A gestão e a fiscalização da execução deste contrato serão exercidas por representantes "
                "formalmente designados pela SEPLAG/MG, nos termos do art. 117 da Lei nº 14.133/2021, "
                "com atribuições segregadas entre gestão estratégica, fiscalização técnica de infraestrutura "
                "e fiscalização administrativa e financeira.",
                "§ 1º A fiscalização administrativa realizará mensalmente a reconciliação integral de "
                "todas as ordens bancárias, notas fiscais e medições emitidas contra os limites financeiros "
                "da Cláusula Sétima e o prazo de vigência da Cláusula Terceira, anotando em registro próprio "
                "todas as ocorrências, divergências e determinações corretivas.",
                "§ 2º A fiscalização técnica verificará in loco e por telemetria o atendimento integral dos "
                "doze lotes do Anexo I e do Acordo de Nível de Serviço do Anexo II, atestando as notas "
                "fiscais somente após a comprovação inequívoca da conformidade técnica dos serviços.",
                f"§ 3º Atua como Gestor Titular do Contrato o servidor {PII_FICTICIO['gestor_nome']}, "
                f"CPF {PII_FICTICIO['gestor_cpf_raw']}, auxiliado pelo Fiscal Técnico formalmente "
                "designado no Termo constante do Anexo VI deste instrumento.",
            ],
        ),
        (
            "CLÁUSULA VIGÉSIMA PRIMEIRA - DA COMUNICAÇÃO ENTRE AS PARTES E DO DOMICÍLIO ELETRÔNICO",
            [
                "Todas as notificações, determinações de fiscalização, solicitações de esclarecimento, "
                "impugnações de glosa e comunicações oficiais entre as partes serão realizadas por escrito "
                "e protocoladas no Sistema Eletrônico de Informações (SEI/MG), presumindo-se recebidas "
                "na data da confirmação eletrônica de leitura ou após dois dias úteis do envio.",
                "§ 1º As partes comprometem-se a manter atualizados seus cadastros de domicílio eletrônico "
                "e contatos de plantão 24x7 para incidentes críticos, comunicando qualquer alteração com "
                "antecedência mínima de cinco dias úteis.",
            ],
        ),
        (
            "CLÁUSULA VIGÉSIMA SEGUNDA - DA PUBLICAÇÃO E DO CONTROLE EXTERNO",
            [
                "A Contratante providenciará a divulgação integral deste contrato e de seus termos aditivos "
                "no Portal Nacional de Contratações Públicas (PNCP), no prazo de 20 (vinte) dias úteis "
                "contados da assinatura, como condição indispensável de eficácia nos termos do art. 94 "
                "da Lei nº 14.133/2021.",
                "§ 1º Todos os papéis de trabalho, memórias de cálculo, logs de observabilidade e relatórios "
                "de fiscalização permanecerão arquivados em formato digital imutável à disposição do "
                "Tribunal de Contas do Estado de Minas Gerais (TCE/MG), da Controladoria-Geral do Estado "
                "e de auditorias independentes conduzidas sob a NBC TA 315.",
            ],
        ),
        (
            "CLÁUSULA VIGÉSIMA TERCEIRA - DOS CASOS OMISSOS E DA INTERPRETAÇÃO",
            [
                "Os casos omissos serão decididos pela Contratante segundo as disposições contidas na "
                "Lei nº 14.133/2021, nas demais normas federais e estaduais aplicáveis às contratações "
                "de tecnologia da informação e, subsidiariamente, nos princípios da teoria geral dos "
                "contratos administrativos e na jurisprudência consolidada dos Tribunais de Contas.",
                "§ 1º A tolerância de qualquer das partes quanto ao descumprimento pontual de obrigações "
                "não constituirá novação, renúncia de direitos ou alteração tácita das cláusulas pactuadas.",
            ],
        ),
        (
            "CLÁUSULA VIGÉSIMA QUARTA - DO FORO",
            [
                "Fica eleito o Foro da Comarca de Belo Horizonte, Estado de Minas Gerais, com renúncia "
                "expressa a qualquer outro, por mais privilegiado que seja, para dirimir quaisquer "
                "litígios ou controvérsias oriundos da interpretação ou execução do presente contrato "
                "que não puderem ser solucionados pela via administrativa ou por conciliação prévia.",
                "E, por estarem justas e contratadas, as partes assinam eletronicamente o presente "
                "instrumento no Sistema Eletrônico de Informações (SEI/MG), juntamente com duas "
                "testemunhas, produzindo efeitos jurídicos na forma da legislação vigente.",
            ],
        ),
    ]

    for idx, (titulo_cl, paragrafos) in enumerate(clausulas, start=1):
        tit(titulo_cl)
        for par in paragrafos:
            p(par)
        # Espacamento realista: a cada 2 clausulas (~1,8-2 paginas), ou antes da Clausula Setima
        if idx in (2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24):
            br()

    # =========================================================================
    # ANEXO I — TERMO DE REFERENCIA DOS 12 LOTES (48 ARTIGOS, ~24 PAGINAS)
    # =========================================================================
    tit("ANEXO I - TERMO DE REFERÊNCIA E ESPECIFICAÇÕES TÉCNICAS DOS 12 LOTES")
    p(
        "Este Anexo estabelece os requisitos arquiteturais, padrões mínimos de desempenho, "
        "critérios de homologação e rotinas de fiscalização técnica aplicáveis a cada um dos "
        "doze lotes integrantes do Contrato Administrativo nº 142/2024. O descumprimento de "
        "qualquer especificação técnica deste Anexo enseja rejeição do aceite técnico, aplicação "
        "de glosas nos termos do Anexo II e, em caso de reincidência, abertura de processo "
        "administrativo de apuração de responsabilidade."
    )
    art_num = 1
    entregaveis_por_lote = {
        1: [
            ("L01-01", "Racks 42U com PDU dupla monitorada", "48 unidades", "Tier III 2N"),
            ("L01-02", "Sistemas UPS modulares hot-swap", "4 bancos 500 kVA", "Autonomia 20 min carga plena"),
            ("L01-03", "Motogeradores diesel paralelos", "2 grupos 1.250 kVA", "Autonomia 72h com tanque"),
            ("L01-04", "Climatização precisão In-Row N+1", "16 unidades", "PUE <= 1,45"),
            ("L01-05", "Controle biométrico + VESDA", "1 sistema integrado", "Retenção logs 5 anos"),
        ],
        2: [
            ("L02-01", "Espaço colocation DR Uberlândia", "24 racks 42U", "Segregação > 500 km"),
            ("L02-02", "Enlaces replicação 40 Gbps", "2 circuitos distintos", "Criptografia AES-256"),
            ("L02-03", "Orquestrador automatizado failover", "1 plataforma ativa", "RTO Tier 0 <= 4h"),
            ("L02-04", "Storage espelho NVMe replicado", "320 TB úteis", "RPO Tier 0 <= 15 min"),
            ("L02-05", "Simulados semestrais DR Drill", "4 exercícios / 24m", "Ata auditada"),
        ],
        3: [
            ("L03-01", "Roteadores Core BGP/MPLS redundantes", "6 equipamentos", "Dupla fonte e RP"),
            ("L03-02", "Anéis ópticos DWDM inter-regionais", "2 rotas diversas", "Latência BH-UBL < 18ms"),
            ("L03-03", "Switches Core 100GbE spine-leaf", "8 switches", "Convergência < 50ms"),
            ("L03-04", "Certificação OTDR e RFC 2544", "100% segmentos", "Laudo assinado CREA"),
            ("L03-05", "Coleta SNMP/NetFlow contínua", "24x7x365", "Integração Lote 09"),
        ],
        4: [
            ("L04-01", "Appliances SD-WAN HA nas regionais", "30 unidades (15 pares)", "Failover transparente"),
            ("L04-02", "Circuitos dedicados principais", "15 links fibra", "Banda 500 Mbps a 2 Gbps"),
            ("L04-03", "Circuitos contingência operadora B", "15 links diversos", "Roteamento automático"),
            ("L04-04", "Orquestrador central políticas QoS", "1 cluster HA", "IPsec rotação automática"),
            ("L04-05", "Inventário seriado e painéis SLA", "15 painéis", "Acesso fiscalização"),
        ],
        5: [
            ("L05-01", "Plataforma SIEM corporativa", ">= 25.000 EPS", "Retenção quente 180d"),
            ("L05-02", "Playbooks automatizados SOAR", "40 fluxos ativos", "Mapeados MITRE ATT&CK"),
            ("L05-03", "Célula analistas SOC 24x7", "3 turnos contínuos", "MTTD <= 15 min"),
            ("L05-04", "Integração feeds CTI governamentais", "Tempo real", "STIX/TAXII"),
            ("L05-05", "Relatórios quinzenais threat hunting", "48 relatórios / 24m", "Entrega via SEI"),
        ],
        6: [
            ("L06-01", "Cofre digital WORM air-gapped", "1,2 PB úteis", "Imutabilidade hardware"),
            ("L06-02", "Política retenção fiscal/contábil", "7 (sete) anos", "Bloqueio exclusão lógica"),
            ("L06-03", "Motor restauração rápida Tier 0", "2 servidores mídia", "Restore <= 12 horas"),
            ("L06-04", "Sandbox isolado validação restore", "1 ambiente dedicado", "Conferência SHA-256"),
            ("L06-05", "Testes trimestrais de restauração", "8 ciclos / 24m", "Ata formal assinada"),
        ],
        7: [
            ("L07-01", "Nós hiperconvergentes produção", "3.200 vCPUs / 16 TB", "RAM DDR5 ECC"),
            ("L07-02", "Armazenamento NVMe all-flash", "480 TB úteis", "Deduplicação inline"),
            ("L07-03", "Plataforma Kubernetes enterprise", "3 clusters HA", "Isolamento namespaces"),
            ("L07-04", "Automação provisionamento IaC", "Repositório Git", "Versionamento auditado"),
            ("L07-05", "Relatórios capacidade e headroom", "24 relatórios mensais", "Margem >= 25%"),
        ],
        8: [
            ("L08-01", "Diretório central e federação IAM", "50.000 identidades", "SAML 2.0 / OIDC"),
            ("L08-02", "MFA resistente a phishing (FIDO2)", "100% admins + Tier 0", "Sem SMS inseguro"),
            ("L08-03", "Cofre credenciais privilegiadas PAM", "1 cluster HA", "Gravação vídeo integral"),
            ("L08-04", "Motor acesso condicional Zero Trust", "15 regionais + VPN", "Verificação postura"),
            ("L08-05", "Recertificação trimestral acessos", "8 campanhas / 24m", "Conformidade LGPD"),
        ],
        9: [
            ("L09-01", "Plataforma Observabilidade e APM", "Coleta a cada 10s", "Rastreamento distribuído"),
            ("L09-02", "Mapas automáticos de dependências", "Sistemas Tier 0/1/2", "Atualização dinâmica"),
            ("L09-03", "Sondas sintéticas nas 15 regionais", "30 pontos coleta", "Latência e HTTP/TLS"),
            ("L09-04", "Integração bidirecional ITSM/CMDB", "API REST segura", "Abertura auto incidentes"),
            ("L09-05", "Painel independente apuração ANS", "Acesso leitura SEPLAG", "Fonte oficial de glosas"),
        ],
        10: [
            ("L10-01", "Cluster Next-Generation Firewall", "2 pares ativo-ativo", "Inspeção TLS 1.3 40Gbps"),
            ("L10-02", "Web Application Firewall (WAF)", "Portais e APIs", "OWASP Top 10 atualizado"),
            ("L10-03", "Centro mitigação volumétrica DDoS", "400 Gbps limpeza", "Ativação BGP < 3 min"),
            ("L10-04", "Microsegmentação leste-oeste", "100% cargas Tier 0", "Política deny-by-default"),
            ("L10-05", "Revisão trimestral matriz regras", "8 auditorias / 24m", "Eliminação regras órfãs"),
        ],
        11: [
            ("L11-01", "Central Service Desk N1/N2/N3", "15 regionais", "Omnicanal PT-BR"),
            ("L11-02", "Ferramenta ITSM certificada ITIL v4", "1 instância dedicada", "Catálogo completo"),
            ("L11-03", "Base de conhecimento versionada", ">= 500 artigos", "Revisão mensal"),
            ("L11-04", "Comitê de Mudanças semanal (CAB)", "104 reuniões / 24m", "Atas e aprovações"),
            ("L11-05", "Auditoria amostral e CSAT", "10% chamados/mês", "FCR >= 78%, CSAT >= 4,3"),
        ],
        12: [
            ("L12-01", "Testes de Intrusão (Pentest) anuais", "2 ciclos por ano", "Caixa-preta e cinza"),
            ("L12-02", "Varredura contínua vulnerabilidades", "Semanal 100% ativos", "Classificação CVSS 3.1"),
            ("L12-03", "Reteste vulnerabilidades críticas/altas", "Em até 30 dias", "Sem ônus adicional"),
            ("L12-04", "Avaliação técnica conformidade LGPD", "Semestral", "Lei nº 13.709/2018"),
            ("L12-05", "Dossiê trilha controle externo", "Anual consolidado", "NBC TA 315 / TCE-MG"),
        ],
    }

    for lote_id, nome_lote, escopo, capacidade, homologacao, fiscalizacao in LOTES_TECNICOS:
        tit(f"CAPÍTULO {lote_id} - LOTE {lote_id:02d}: {nome_lote}")
        p(
            f"Art. {art_num}º O Lote {lote_id:02d} tem por finalidade prover {escopo}, atendendo "
            f"simultaneamente às necessidades operacionais da sede central em Belo Horizonte e das "
            f"unidades regionais integradas ao ecossistema digital da SEPLAG/MG, em conformidade "
            f"com os padrões arquiteturais da Instrução Normativa SGD/ME nº 94/2022 e da Lei nº 14.133/2021."
        )
        p(
            f"§ 1º Toda alteração de arquitetura lógica ou física vinculada ao Lote {lote_id:02d} "
            "deverá ser submetida previamente ao Comitê de Arquitetura Corporativa da Contratante, "
            "acompanhada de análise de impacto de desempenho, plano de retorno seguro (rollback) e "
            "atualização do catálogo de configuração CMDB."
        )
        p(
            f"§ 2º Os controles de segurança da informação do Lote {lote_id:02d} observarão "
            "segregação de redes de gerência out-of-band, registro centralizado de trilhas de "
            "auditoria imutáveis no SIEM (Lote 05), criptografia forte em trânsito (TLS 1.3) e "
            "proteção integral dos dados pessoais custodiados segundo a Lei nº 13.709/2018."
        )
        art_num += 1

        p(
            f"Art. {art_num}º Os parâmetros técnicos obrigatórios de capacidade, segurança e "
            f"resiliência do Lote {lote_id:02d} compreendem {capacidade}. Todos os componentes "
            "deverão operar sem ponto único de falha em regime contínuo 24x7x365, com suporte "
            "oficial do fabricante durante todo o período contratual."
        )
        p(
            f"§ 1º O dimensionamento do Lote {lote_id:02d} contemplará margem operacional de "
            "crescimento orgânico de no mínimo 20% (vinte por cento) sobre a linha de base de "
            "implantação, com emissão de relatórios mensais de tendência de consumo de recursos "
            "integrados ao módulo de observabilidade."
        )
        p(
            f"§ 2º A equipe técnica designada pela Contratada para operação do Lote {lote_id:02d} "
            "deverá manter certificações oficiais vigentes dos fabricantes envolvidos e documentação "
            "técnica As-Built atualizada em repositório institucional a cada mudança relevante."
        )
        art_num += 1

        p(
            f"Art. {art_num}º A homologação técnica inicial e as verificações periódicas de "
            f"desempenho do Lote {lote_id:02d} exigirão {homologacao}. Somente serão considerados "
            "aptos à entrada em produção os componentes cujos laudos de teste apresentem 100% de "
            "aderência aos critérios mínimos de aceitação definidos pela equipe técnica estadual."
        )
        p(
            f"§ 1º Os artefatos de homologação do Lote {lote_id:02d}, incluindo capturas de logs "
            "assinados, scripts de teste e laudos de certificação, serão arquivados no processo "
            "administrativo eletrônico como evidência de conformidade para fins de controle interno "
            "e auditoria externa."
        )
        p(
            f"§ 2º Todas as rotinas operacionais do Lote {lote_id:02d} deverão estar integradas ao "
            "catálogo ITSM (Lote 11) e à plataforma de observabilidade (Lote 09), assegurando "
            "abertura automatizada de incidentes e medição transparente dos indicadores do Anexo II."
        )
        art_num += 1

        p(
            f"Art. {art_num}º Para o controle contínuo da execução, {fiscalizacao}. A documentação "
            f"comprobatória das entregas do Lote {lote_id:02d} será anexada mensalmente ao boletim "
            "de medição da respectiva unidade regional, constituindo pré-requisito indispensável "
            "para o ateste das notas fiscais."
        )
        p(
            f"§ 1º Constatada desconformidade técnica ou omissão de evidência na rotina de "
            f"fiscalização do Lote {lote_id:02d}, o fiscal técnico emitirá Notificação de "
            "Inconformidade com prazo máximo de 5 (cinco) dias úteis para saneamento, sem prejuízo "
            "das deduções previstas na Matriz de Glosas do Anexo II."
        )
        sub(f"TABELA I.{lote_id} — ENTREGÁVEIS E QUANTITATIVOS OBRIGATÓRIOS DO LOTE {lote_id:02d}")
        tab(
            ["Código", "Item Técnico / Entregável", "Quantitativo Mínimo", "Critério de Aceite"],
            [[x[0], x[1], x[2], x[3]] for x in entregaveis_por_lote[lote_id]],
            [1.9 * cm, 6.1 * cm, 3.6 * cm, 4.4 * cm],
        )
        art_num += 1
        br()

    # =========================================================================
    # ANEXO II — ACORDO DE NIVEL DE SERVICO (ANS / SLA) (~6 PAGINAS)
    # =========================================================================
    tit("ANEXO II - ACORDO DE NÍVEL DE SERVIÇO (ANS / SLA) E MATRIZ DE GLOSAS")
    p(
        "O presente Acordo de Nível de Serviço define os indicadores objetivos de disponibilidade, "
        "recuperação de desastres, tempos de atendimento e faixas de glosa mensal aplicáveis aos "
        "serviços executados no âmbito do Contrato Administrativo nº 142/2024. As medições serão "
        "apuradas exclusivamente a partir dos registros imutáveis da plataforma de observabilidade "
        "do Lote 09 e validadas mensalmente pela fiscalização técnica."
    )
    sla_artigos = [
        (
            "Art. 49º Os serviços hospedados e sustentados pela Contratada são classificados em "
            "três camadas de criticidade operacional — Tier 0 (Sistemas Estruturantes Críticos de "
            "Arrecadação, Folha, Orçamento e Compras), Tier 1 (Sistemas Corporativos Essenciais) e "
            "Tier 2 (Sistemas Departamentais e de Apoio) — com metas diferenciadas de disponibilidade "
            "mensal e objetivos de recuperação."
        ),
        (
            "Art. 50º Para os sistemas críticos classificados como Tier 0, a Contratada deverá garantir "
            "disponibilidade mensal mínima de 99,95% (noventa e nove inteiros e noventa e cinco "
            "centésimos por cento), objetivo máximo de tempo de recuperação em caso de desastre total "
            "(RTO — Recovery Time Objective) de 4 (quatro) horas e objetivo máximo de ponto de "
            "recuperação para bancos de dados transacionais críticos (RPO — Recovery Point Objective) "
            "de 15 (quinze) minutos."
        ),
        (
            "Art. 51º Para os sistemas classificados como Tier 1, exige-se disponibilidade mensal "
            "mínima de 99,50%, RTO máximo de 12 (doze) horas e RPO máximo de 1 (uma) hora; para os "
            "sistemas Tier 2, exige-se disponibilidade mensal mínima de 99,00%, RTO máximo de 24 "
            "(vinte e quatro) horas e RPO máximo de 4 (quatro) horas."
        ),
        (
            "Art. 52º Os incidentes registrados na central de serviços e no SOC 24x7 são classificados "
            "em quatro níveis de severidade. Para incidentes de Severidade 1 (Crítico — paralisação "
            "total de serviço Tier 0 ou incidente ativo de segurança cibernética), o tempo máximo de "
            "início de atendimento é de 15 (quinze) minutos e o prazo máximo de solução de contorno "
            "é de 2 (duas) horas corridas."
        ),
        (
            "Art. 53º Para incidentes de Severidade 2 (Alto), o início de atendimento ocorrerá em até "
            "30 (trinta) minutos e a resolução em até 4 (quatro) horas; para Severidade 3 (Médio), "
            "atendimento em até 2 (duas) horas e resolução em até 12 (doze) horas; para Severidade 4 "
            "(Baixo), atendimento em até 4 (quatro) horas e resolução em até 24 (vinte e quatro) horas."
        ),
        (
            "Art. 54º As janelas de manutenção programada previamente aprovadas pelo Comitê de Mudanças "
            "(CAB), realizadas aos domingos entre 00h00 e 04h00 mediante aviso mínimo de 72 horas, não "
            "serão computadas como indisponibilidade para efeito de cálculo de glosa, desde que "
            "rigorosamente respeitado o horário limite aprovado."
        ),
    ]
    for a in sla_artigos:
        p(a)

    sub("TABELA II.1 — METAS DE DISPONIBILIDADE, RTO E RPO POR CAMADA DE CRITICIDADE")
    tab(
        ["Camada", "Escopo de Sistemas", "Disponibilidade", "RTO Máximo", "RPO Máximo", "Janela de Suporte"],
        [
            ["Tier 0 (Crítico)", "SIAFI-MG, Folha, Compras, Tributário, Portal", "99,95%", "4 horas", "15 minutos", "24x7x365"],
            ["Tier 1 (Essencial)", "SEI/MG, RH Corporativo, BI, Contratos", "99,50%", "12 horas", "1 hora", "24x7x365"],
            ["Tier 2 (Apoio)", "Intranet, Homologação, Legados Auxiliares", "99,00%", "24 horas", "4 horas", "Comercial Estendido"],
        ],
        [2.6 * cm, 5.2 * cm, 2.3 * cm, 1.9 * cm, 1.9 * cm, 2.1 * cm],
    )
    br()

    sla_artigos_2 = [
        (
            "Art. 55º O descumprimento das metas de disponibilidade ou de prazos de atendimento "
            "ensejará a aplicação automática de glosa sobre a medição mensal do lote e da unidade "
            "regional impactados, segundo a tabela progressiva de descontos deste Anexo, apurada "
            "antes da autorização de emissão da nota fiscal eletrônica."
        ),
        (
            "Art. 56º Caso a Contratada acumule glosa mensal superior a 10% (dez por cento) em dois "
            "meses consecutivos ou três meses alternados em um mesmo exercício, a fiscalização técnica "
            "encaminhará relatório circunstanciado ao Gestor do Contrato para instauração imediata "
            "de processo sancionador com base na Cláusula Décima Quinta."
        ),
        (
            "Art. 57º A Contratada terá prazo de 5 (cinco) dias úteis após o recebimento do Relatório "
            "Mensal de Apuração de SLA para apresentar contestação técnica fundamentada em registros "
            "de log, cabendo decisão motivada da fiscalização técnica em igual prazo."
        ),
        (
            "Art. 58º Todos os relatórios de apuração de níveis de serviço, cálculos de disponibilidade "
            "e demonstrativos de glosas comporão o dossiê mensal de pagamento para verificação pela "
            "auditoria interna e pelo Tribunal de Contas do Estado de Minas Gerais."
        ),
    ]
    for a in sla_artigos_2:
        p(a)

    sub("TABELA II.2 — FAIXAS DE GLOSA POR INDISPONIBILIDADE EM SISTEMAS TIER 0")
    tab(
        ["Faixa", "Disponibilidade Mensal Apurada (Tier 0)", "Percentual de Glosa sobre o Lote", "Ação de Fiscalização"],
        [
            ["Faixa A", "Igual ou superior a 99,95%", "0,0% (Conformidade Plena)", "Ateste integral da medição"],
            ["Faixa B", "Entre 99,90% e 99,94%", "1,5% sobre a medição mensal", "Plano de ação corretiva em 5 dias úteis"],
            ["Faixa C", "Entre 99,75% e 99,89%", "4,0% sobre a medição mensal", "Notificação formal e revisão de arquitetura"],
            ["Faixa D", "Entre 99,50% e 99,74%", "7,5% sobre a medição mensal", "Reunião executiva e alerta de sanção"],
            ["Faixa E", "Inferior a 99,50%", "12,0% sobre a medição mensal", "Abertura imediata de processo sancionador"],
        ],
        [1.8 * cm, 5.4 * cm, 4.3 * cm, 4.5 * cm],
    )
    br()

    # =========================================================================
    # ANEXO III — CRONOGRAMA FISICO-FINANCEIRO E 15 REGIONAIS (~6 PAGINAS)
    # =========================================================================
    tit("ANEXO III - CRONOGRAMA FÍSICO-FINANCEIRO E DISTRIBUIÇÃO POR UNIDADE REGIONAL")
    p(
        "Este Anexo apresenta a distribuição estimada das 360 (trezentas e sessenta) medições "
        "mensais previstas ao longo dos vinte e quatro meses de vigência contratual (de março de "
        "2024 a fevereiro de 2026) entre as quinze unidades regionais da SEPLAG/MG, assegurando "
        "rastreabilidade orçamentária por centro de custo e conformidade com os limites financeiros "
        "estabelecidos na Cláusula Sétima."
    )
    for art_i, texto_art in [
        (59, "Cada uma das quinze unidades regionais receberá uma medição mensal consolidada ao longo dos 24 meses de vigência, totalizando 360 medições planejadas, vinculadas aos respectivos centros de custo e elementos de despesa especificados na Tabela III.1."),
        (60, "A distribuição orçamentária por unidade regional reflete o porte da infraestrutura instalada, a quantidade de estações atendidas pelo Service Desk, o volume de tráfego SD-WAN e a alocação proporcional do Datacenter Primário (Belo Horizonte) e do Sítio de Contingência (Uberlândia)."),
        (61, "Os valores mensais de cada unidade regional poderão oscilar de acordo com os eventos de demanda sob Ordem de Serviço e eventuais glosas de ANS, observados em qualquer caso o teto individual por ordem bancária e o teto global fixados na Cláusula Sétima."),
        (62, "A fiscalização administrativa confrontará mensalmente a execução acumulada por centro de custo contra a Tabela III.1, emitindo alerta preventivo sempre que uma unidade regional atingir 85% da alocação prevista antes do vigésimo mês de vigência."),
        (63, "A movimentação de saldo orçamentário entre centros de custo das unidades regionais dependerá de justificativa técnica do Gestor do Contrato e registro prévio no sistema orçamentário estadual, vedada a ultrapassagem do teto global pactuado."),
        (64, "Os marcos trimestrais de implantação, estabilização e transição reversa integram o acompanhamento físico-financeiro consolidado na Tabela III.2 deste Anexo."),
    ]:
        p(f"Art. {art_i}º {texto_art}")

    sub("TABELA III.1 — DISTRIBUIÇÃO ESTIMADA POR UNIDADE REGIONAL E CENTRO DE CUSTO (24 MESES)")
    linhas_ur = []
    for cod, nome, cc, orc in UNIDADES_REGIONAIS:
        media_mes = orc / 24.0
        linhas_ur.append([cod, nome, cc, "24", _reais(media_mes), _reais(orc)])
    linhas_ur.append(["TOTAL", "Consolidado — 15 Unidades Regionais", "Todos", "360", _reais(VALOR_GLOBAL / 360), _reais(VALOR_GLOBAL)])
    tab(
        ["Cód.", "Unidade Regional", "Centro Custo", "Medições", "Média/Medição", "Alocação 24 Meses"],
        linhas_ur,
        [1.5 * cm, 5.5 * cm, 2.2 * cm, 1.8 * cm, 2.4 * cm, 2.6 * cm],
    )
    br()

    sub("TABELA III.2 — CRONOGRAMA CONSOLIDADO DE MARCOS TRIMESTRAIS (2024–2026)")
    tab(
        ["Período", "Trimestre", "Marcos Operacionais Obrigatórios", "Entregáveis de Auditoria"],
        [
            ["Mar–Mai/2024", "T1", "Implantação Datacenter Tier III, Backbone MPLS e SD-WAN inicial", "Laudos OTDR, PUE e aceite provisório"],
            ["Jun–Ago/2024", "T2", "Ativação SOC 24x7, SIEM, Backup WORM e 1º Pentest anual", "Relatório Pentest 1 e teste de restore"],
            ["Set–Nov/2024", "T3", "1º DR Drill completo (Uberlândia) e migração de cargas Tier 0", "Ata DR Drill com RTO <= 4h e RPO <= 15m"],
            ["Dez/24–Fev/25", "T4", "2º Pentest anual, auditoria anual de conformidade e revisão IAM", "Certificado WORM e balanço Ano 1"],
            ["Mar–Mai/2025", "T5", "2º DR Drill, reajuste IPCA (se requerido) e revisão de capacidade", "Memória IPCA-IBGE e mapa de capacidade"],
            ["Jun–Ago/2025", "T6", "3º Pentest anual e auditoria de regras de firewall / Zero Trust", "Relatório Pentest 3 e matriz de regras"],
            ["Set–Nov/2025", "T7", "3º DR Drill e início do Plano de Transição Reversa (120 dias)", "Ata DR Drill e cronograma de transição"],
            ["Dez/25–Fev/26", "T8", "4º Pentest anual, capacitação de 160h e encerramento contratual", "Termo de Recebimento Definitivo Final"],
        ],
        [2.5 * cm, 1.6 * cm, 6.7 * cm, 5.2 * cm],
    )
    br()

    sub("SEÇÃO III.A — FICHAS OPERACIONAIS DAS 15 UNIDADES REGIONAIS (UR-01 A UR-15)")
    perfis_ur = [
        ("UR-01", "ST-BHZ-01", "2 Gbps fibra + 1 Gbps contingência", 1450, "Março de 2024", "SIAFI-MG, Folha Estadual, Compras Públicas e Portal do Servidor"),
        ("UR-02", "ST-CTG-02", "1 Gbps fibra + 500 Mbps contingência", 480, "Abril de 2024", "Atendimento Regional, Licenciamento e Protocolo SEI/MG"),
        ("UR-03", "ST-UBL-03", "2 Gbps fibra + 1 Gbps contingência (Nó DR)", 520, "Abril de 2024", "Sítio de Contingência DR, Replicação Tier 0 e Sistemas Regionais"),
        ("UR-04", "ST-JDF-04", "1 Gbps fibra + 500 Mbps contingência", 340, "Maio de 2024", "Gestão Fiscal Regional, RH Descentralizado e Compras Locais"),
        ("UR-05", "ST-MTC-05", "1 Gbps fibra + 500 Mbps contingência", 290, "Maio de 2024", "Sistemas Fazendários Norte, SEI/MG e Service Desk Regional"),
        ("UR-06", "ST-GVL-06", "500 Mbps fibra + 500 Mbps contingência", 230, "Junho de 2024", "Portal Regional Vale do Rio Doce, Protocolo e Controle Patrimonial"),
        ("UR-07", "ST-UBR-07", "1 Gbps fibra + 500 Mbps contingência", 260, "Junho de 2024", "Arrecadação Triângulo Sul, SEI/MG e Telemetria SD-WAN"),
        ("UR-08", "ST-DVN-08", "500 Mbps fibra + 500 Mbps contingência", 195, "Julho de 2024", "Gestão Centro-Oeste, Folha Regional e Atendimento Presencial"),
        ("UR-09", "ST-SUL-09", "1 Gbps fibra + 500 Mbps contingência", 210, "Agosto de 2024", "Hub Regional Sul de Minas, Gestão Tributária e Monitoramento ZTNA"),
        ("UR-10", "ST-IPA-10", "1 Gbps fibra + 500 Mbps contingência", 245, "Agosto de 2024", "Polo Vale do Aço, Compras Regionais e Conectividade Industrial"),
        ("UR-11", "ST-VRG-11", "500 Mbps fibra + 300 Mbps contingência", 185, "Setembro de 2024", "Circuito das Águas, Protocolo Digital e Service Desk Integrado"),
        ("UR-12", "ST-STL-12", "500 Mbps fibra + 300 Mbps contingência", 170, "Setembro de 2024", "Região Central, Apoio Metropolitano e Controle de Contratos"),
        ("UR-13", "ST-TOT-13", "500 Mbps fibra + 300 Mbps contingência", 160, "Outubro de 2024", "Vale do Mucuri, Enlace Satelital Auxiliar e Gestão Documental"),
        ("UR-14", "ST-BBC-14", "500 Mbps fibra + 300 Mbps contingência", 165, "Outubro de 2024", "Campo das Vertentes, Sistemas Administrativos e Telefonia IP"),
        ("UR-15", "ST-PTM-15", "500 Mbps fibra + 300 Mbps contingência", 175, "Novembro de 2024", "Noroeste Mineiro, Integração Agronegócio e Controle Interno"),
    ]
    ur_lookup = {u[0]: u for u in UNIDADES_REGIONAIS}
    for idx_u, (cod, sala, links, estacoes, migracao, sistemas) in enumerate(perfis_ur, start=1):
        _, nome_ur, cc_ur, orc_ur = ur_lookup[cod]
        p(
            f"SEÇÃO III.{idx_u} - FICHA OPERACIONAL {cod} ({nome_ur.upper()}): "
            f"A unidade regional {cod} ({nome_ur}), vinculada ao centro de custo {cc_ur} e com "
            f"alocação estimada de {_reais(orc_ur)} para os vinte e quatro meses de contrato, "
            f"opera a partir da sala técnica identificada pelo código {sala}. A infraestrutura local "
            f"compreende {links}, par de appliances SD-WAN em alta disponibilidade (Lote 04), "
            f"atendimento a {estacoes} estações de trabalho gerenciadas e janela de migração plena "
            f"programada para {migracao}. Os sistemas prioritários suportados nesta regional são: "
            f"{sistemas}. A fiscalização local validará mensalmente a disponibilidade dos circuitos, "
            f"o tempo de atendimento do Service Desk e a conformidade do boletim de medição antes "
            f"do encaminhamento à sede central para liquidação."
        )
        if idx_u % 3 == 0:
            br()

    # =========================================================================
    # ANEXO IV — MATRIZ DE ALOCACAO DE RISCOS (25 RISCOS, ~7 PAGINAS)
    # =========================================================================
    tit("ANEXO IV - MATRIZ DE ALOCAÇÃO DE RISCOS (ART. 103 DA LEI Nº 14.133/2021)")
    p(
        "Em atendimento ao art. 22 e ao art. 103 da Lei nº 14.133/2021, este Anexo define a "
        "repartição objetiva de riscos técnicos, financeiros, regulatórios, trabalhistas e "
        "cibernéticos entre Contratante e Contratada, constituindo parâmetro vinculante para "
        "análise de pleitos de reequilíbrio econômico-financeiro e planos de contingência."
    )
    for art_i, texto_art in [
        (65, "A Matriz de Riscos integra o equilíbrio econômico-financeiro inicial do contrato, não cabendo pedido de revisão ou aditamento financeiro em razão da materialização de evento expressamente alocado à responsabilidade exclusiva da Contratada."),
        (66, "Os riscos classificados como compartilhados demandam atuação coordenada imediata das partes, com registro obrigatório em ata extraordinária de governança e documentação integral dos impactos apurados."),
        (67, "A Contratada manterá monitoramento contínuo dos vinte e cinco riscos catalogados na Tabela IV.1, apresentando atualização trimestral dos indicadores de mitigação à fiscalização técnica e ao Comitê de Governança."),
        (68, "Os eventos classificados com impacto Crítico (R-06, R-07, R-17 e R-19) exigem comunicação imediata ao Gestor do Contrato e acionamento dos protocolos de crise definidos no Lote 05 (SOC 24x7) e na Cláusula Décima Sétima (LGPD)."),
        (69, "A omissão no reporte tempestivo de risco materializado que cause prejuízo financeiro ou operacional à Administração sujeitará a parte responsável às consequências previstas nas Cláusulas Quinta e Décima Quinta."),
        (70, "A revisão periódica das medidas mitigadoras desta matriz será objeto de verificação anual pelos auditores internos e constará do relatório anual de gestão contratual."),
    ]:
        p(f"Art. {art_i}º {texto_art}")

    # Quebrar a tabela de 25 riscos em 3 blocos limpos para paginacao excelente
    for bloco_idx, (ini, fim) in enumerate([(0, 9), (9, 17), (17, 25)], start=1):
        sub(f"TABELA IV.{bloco_idx} — MATRIZ DE RISCOS CONTRATUAIS ({RISCOS_MATRIZ[ini][0]} A {RISCOS_MATRIZ[fim - 1][0]})")
        tab(
            ["ID", "Evento de Risco", "Prob.", "Imp.", "Alocação", "Medida Mitigadora Obrigatória"],
            [[r[0], r[1], r[2], r[3], r[4], r[5]] for r in RISCOS_MATRIZ[ini:fim]],
            [1.1 * cm, 4.7 * cm, 1.3 * cm, 1.4 * cm, 2.2 * cm, 5.3 * cm],
        )
        br()

    # =========================================================================
    # ANEXO V — PLANO DE AUDITORIA E FISCALIZACAO CONTINUA (~4 PAGINAS)
    # =========================================================================
    tit("ANEXO V - PLANO DE AUDITORIA, FISCALIZAÇÃO CONTÍNUA E CONTROLE INTERNO")
    p(
        "Este Anexo disciplina os procedimentos sistemáticos de fiscalização preventiva, "
        "concomitante e posterior sobre a execução física e financeira do Contrato Administrativo "
        "nº 142/2024, com vistas a assegurar rastreabilidade probatória plena, ceticismo ativo "
        "e aderência integral às normas de auditoria do setor público."
    )
    anexo5_artigos = [
        (71, "A fiscalização contínua será estruturada em três linhas integradas de defesa: conferência operacional mensal pelas quinze unidades regionais, revisão centralizada pela equipe de fiscalização técnica e administrativa da SEPLAG/MG e avaliação independente pela Controladoria-Geral do Estado."),
        (72, "Em cada ciclo de faturamento, a fiscalização administrativa executará batimento exaustivo em lote da planilha de ordens bancárias contra as regras objetivas deste instrumento: verificação do valor global acumulado, contagem de parcelas pagas, verificação do teto por pagamento individual, conferência da data de pagamento frente ao período de vigência e detecção de duplicidade de notas fiscais."),
        (73, "As constatações de auditoria deverão ser fundamentadas em evidência documental direta e reproduzível, indicando expressamente o dispositivo contratual, a página de referência, a linha do razão de pagamentos e a memória de cálculo correspondente, em harmonia com a NBC TA 200 e a Resolução CFC nº 1.599/2020."),
        (74, "Semestralmente, será realizada auditoria de conformidade técnica sobre os registros de acesso privilegiado (Lote 08), os relatórios de testes de intrusão (Lote 12), os certificados de imutabilidade do cofre WORM (Lote 06) e a aderência aos requisitos de proteção de dados pessoais da Lei nº 13.709/2018."),
        (75, "Os achados classificados como desvios materiais de alta criticidade — em especial pagamentos após o término da vigência, pagamentos acima do limite individual, notas fiscais em duplicidade e estouro do valor global — determinarão a suspensão imediata da liquidação correspondente e a abertura de tomada de contas ou apuração de responsabilidade."),
        (76, "Todos os relatórios de auditoria e fiscalização produzidos durante a vigência deste contrato serão mantidos sob guarda íntegra pelo prazo mínimo de 10 (dez) anos após o julgamento definitivo das contas anuais pelo Tribunal de Contas do Estado de Minas Gerais."),
    ]
    for art_i, texto_art in anexo5_artigos:
        p(f"Art. {art_i}º {texto_art}")
        p(
            f"§ 1º O registro formal das verificações do Art. {art_i}º observará padronização "
            "eletrônica com carimbo temporal, identificação do fiscal responsável e vinculação "
            "direta aos autos do Processo SEI nº 1500.01.0048291/2023-19, vedada a supressão ou "
            "alteração retroativa de papéis de trabalho já homologados."
        )
    br()

    sub("SEÇÃO V.A — CATÁLOGO DE PROCEDIMENTOS E PAPÉIS DE TRABALHO DE AUDITORIA (PT-01 A PT-16)")
    p(
        "Os dezesseis procedimentos padronizados abaixo constituem o programa mínimo de "
        "auditoria contínua aplicável à fiscalização do Contrato Administrativo nº 142/2024, "
        "devendo cada papel de trabalho registrar evidência verificável, data de referência, "
        "conclusão fundamentada e eventual desvio material identificado:"
    )
    procedimentos_pt = [
        ("PT-01", "Reconciliação Integral de Pagamentos vs. Valor Global", "Mensal", "NBC TA 500", "Confrontar 100% das ordens bancárias emitidas contra o teto global da Cláusula Sétima."),
        ("PT-02", "Controle Quantitativo de Parcelas e Medições Regionais", "Mensal", "NBC TA 500", "Verificar contagem acumulada frente às 360 parcelas previstas e aderência às 15 regionais."),
        ("PT-03", "Verificação de Teto Individual por Ordem Bancária", "Mensal", "NBC TA 330", "Detectar qualquer pagamento acima do teto individual estipulado na Cláusula Sétima."),
        ("PT-04", "Teste de Corte Temporal (Cut-Off) de Vigência Contratual", "Mensal", "NBC TA 500", "Identificar lançamentos com data anterior ao início ou posterior ao término da vigência."),
        ("PT-05", "Detecção Exaustiva de Duplicidade de Notas Fiscais", "Mensal", "NBC TA 240", "Cruzar todas as chaves de notas fiscais (independentemente de caixa ou regional) contra duplicidade."),
        ("PT-06", "Conferência de Segregação de Funções no Ateste", "Trimestral", "NBC TA 315", "Confirmar que solicitante da OS, fiscal técnico e ordenador de despesas são agentes distintos."),
        ("PT-07", "Auditoria Independente de Disponibilidade Tier 0/1/2", "Mensal", "NBC TA 500", "Recalcular disponibilidade a partir da telemetria bruta do Lote 09 e validar glosas do Anexo II."),
        ("PT-08", "Validação de Simulados DR Drill (RTO e RPO)", "Semestral", "NBC TA 315", "Auditar logs cronometrados de failover BH-Uberlândia contra RTO de 4h e RPO de 15 min."),
        ("PT-09", "Auditoria de Imutabilidade WORM e Teste de Restore", "Trimestral", "NBC TA 500", "Validar certificado WORM de 7 anos, hash SHA-256 e tempo de restore de até 12 horas."),
        ("PT-10", "Revisão de Acessos Privilegiados (PAM/IAM) e Zero Trust", "Trimestral", "Lei 13.709/2018", "Confirmar ausência de contas compartilhadas e revogação tempestiva de desligados."),
        ("PT-11", "Inspeção de Efetividade do SOC 24x7 e Playbooks SOAR", "Trimestral", "NBC TA 315", "Avaliar amostras de alertas MITRE ATT&CK, MTTD, MTTR e notificações de incidentes em 24h."),
        ("PT-12", "Acompanhamento de Pentest e Remediação de Vulnerabilidades", "Semestral", "NBC TA 330", "Conferir realização dos 2 pentests anuais, entrega em 10 dias úteis e reteste em 30 dias."),
        ("PT-13", "Auditoria de Subcontratação e Regularidade Trabalhista", "Trimestral", "Lei 14.133/2021", "Verificar percentual subcontratado <= 25%, autorizações formais e guias FGTS/INSS."),
        ("PT-14", "Verificação da Garantia Contratual e Reajustes IPCA", "Anual", "Lei 14.133/2021", "Validar vigência da garantia de 5% e conferir memória de cálculo de apostilamento IPCA-IBGE."),
        ("PT-15", "Conformidade LGPD, Anonimização e Eliminação Segura", "Semestral", "Lei 13.709/2018", "Auditar registros de tratamento, cláusulas de confidencialidade e certificados SHA-256 de descarte."),
        ("PT-16", "Auditoria da Matriz de Riscos e Transição Reversa", "Semestral", "NBC TA 200", "Avaliar materialização dos riscos R-01 a R-25 e cumprimento dos marcos de saída (120 dias)."),
    ]
    for pt_bloco, (ini, fim) in enumerate([(0, 8), (8, 16)], start=1):
        sub(f"TABELA V.{pt_bloco} — PROCEDIMENTOS DE AUDITORIA ({procedimentos_pt[ini][0]} A {procedimentos_pt[fim - 1][0]})")
        tab(
            ["Código", "Procedimento de Auditoria", "Freq.", "Referência", "Escopo de Verificação Obrigatória"],
            [[r[0], r[1], r[2], r[3], r[4]] for r in procedimentos_pt[ini:fim]],
            [1.4 * cm, 4.1 * cm, 1.8 * cm, 2.3 * cm, 6.4 * cm],
        )
        br()

    # =========================================================================
    # ANEXO VI — TERMO DE DESIGNACAO DE FISCAIS E CONFIDENCIALIDADE LGPD
    # =========================================================================
    tit("ANEXO VI - TERMO DE DESIGNAÇÃO DE FISCAIS E CONFIDENCIALIDADE LGPD")
    p(
        "Pelo presente Termo integrante do Contrato Administrativo nº 142/2024, formalizam-se "
        "a designação da equipe responsável pelo acompanhamento técnico e administrativo do ajuste "
        "e o compromisso expresso de confidencialidade e conformidade com a Lei nº 13.709/2018."
    )
    p(
        f"Art. 77º Fica formalmente designado como Fiscal Técnico Titular do Contrato Administrativo "
        f"nº 142/2024 o servidor Sr. {PII_FICTICIO['fiscal_nome']}, brasileiro, portador do "
        f"RG {PII_FICTICIO['fiscal_rg']}, inscrito no CPF nº {PII_FICTICIO['fiscal_cpf_fmt']}, "
        f"e-mail funcional {PII_FICTICIO['fiscal_email']}, telefone {PII_FICTICIO['fiscal_tel']}, "
        "lotado na Superintendência Central de Infraestrutura Tecnológica da SEPLAG/MG."
    )
    p(
        f"Art. 78º Ratifica-se a atuação do Gestor Titular Sr. {PII_FICTICIO['gestor_nome']}, "
        f"inscrito no CPF nº {PII_FICTICIO['gestor_cpf_raw']}, com competência exclusiva para "
        "autorizar Ordens de Serviço, homologar o Recebimento Definitivo das medições mensais "
        "e encaminhar ao ordenador de despesas os processos de liquidação e pagamento."
    )
    p(
        "Art. 79º Os signatários deste Termo e todos os profissionais vinculados ao Consórcio "
        "Vértice Infraestrutura Digital S.A. comprometem-se a preservar o sigilo integral de dados "
        "pessoais, credenciais administrativas, topologias de rede e registros de auditoria, "
        "observando estritamente os princípios da finalidade, adequação, necessidade e segurança "
        "estabelecidos no art. 6º da Lei nº 13.709/2018."
    )
    p(
        "Art. 80º Este Termo acompanha a vigência integral do contrato e estende seus efeitos de "
        "confidencialidade por dez anos após o encerramento da relação jurídica, sujeitando o "
        "infrator às sanções administrativas, civis e penais previstas na legislação vigente."
    )
    p(
        "Belo Horizonte/MG, 15 de fevereiro de 2024. Assinado eletronicamente pelos representantes "
        "da Secretaria de Estado de Planejamento e Gestão (SEPLAG/MG) e do Consórcio Vértice "
        "Infraestrutura Digital S.A."
    )
    return itens


def gerar_pdf_estresse(caminho: str) -> Dict[str, Any]:
    """Gera o PDF longo em `caminho` e extrai o gabarito REAL de paginas via pdfplumber."""
    itens = _montar_secoes_pdf()

    doc = SimpleDocTemplate(
        caminho,
        pagesize=A4,
        leftMargin=2.2 * cm,
        rightMargin=2.2 * cm,
        topMargin=2.2 * cm,
        bottomMargin=2.2 * cm,
        title="Contrato Administrativo nº 142/2024 — SEPLAG/MG",
        author="SEPLAG/MG — Corpus de Estresse Brain-Docs",
    )
    estilos = getSampleStyleSheet()
    estilo_titulo = ParagraphStyle(
        "TituloSecao",
        parent=estilos["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=15,
        spaceBefore=10,
        spaceAfter=7,
        textColor=colors.HexColor("#1a2f2a"),
    )
    estilo_sub = ParagraphStyle(
        "Subtitulo",
        parent=estilos["Heading3"],
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=13,
        spaceBefore=6,
        spaceAfter=6,
        textColor=colors.HexColor("#2f6a5a"),
    )
    estilo_corpo = ParagraphStyle(
        "Corpo",
        parent=estilos["Normal"],
        fontName="Helvetica",
        fontSize=10.5,
        leading=15.5,
        alignment=TA_JUSTIFY,
        spaceAfter=8,
    )
    estilo_cel = ParagraphStyle(
        "Celula",
        parent=estilos["Normal"],
        fontName="Helvetica",
        fontSize=8.2,
        leading=10.8,
        alignment=TA_LEFT,
    )
    estilo_cel_hdr = ParagraphStyle(
        "CelulaHdr",
        parent=estilos["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.3,
        leading=10.8,
        textColor=colors.white,
        alignment=TA_CENTER,
    )

    flow = []
    for tipo, dado in itens:
        if tipo == "titulo":
            flow.append(Paragraph(dado, estilo_titulo))
        elif tipo == "subtitulo":
            flow.append(Paragraph(dado, estilo_sub))
        elif tipo == "corpo":
            flow.append(Paragraph(dado, estilo_corpo))
        elif tipo == "quebra":
            flow.append(PageBreak())
        elif tipo == "tabela":
            cabecalho, linhas, larguras = dado
            dados_tab = [[Paragraph(c, estilo_cel_hdr) for c in cabecalho]]
            for ln in linhas:
                dados_tab.append([Paragraph(str(c), estilo_cel) for c in ln])
            t = Table(dados_tab, colWidths=larguras, repeatRows=1)
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2f6a5a")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f6f5")]),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9d2ce")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            flow.append(Spacer(1, 4))
            flow.append(t)
            flow.append(Spacer(1, 8))

    doc.build(flow)

    # Le o PDF recem-gerado com pdfplumber para registrar as paginas REAIS de cada agulha
    paginas_texto: Dict[int, str] = {}
    total_palavras = 0
    with pdfplumber.open(caminho) as pdf:
        total_paginas = len(pdf.pages)
        for i, pag in enumerate(pdf.pages, start=1):
            txt = pag.extract_text() or ""
            paginas_texto[i] = txt
            total_palavras += len(txt.split())

    def achar_pagina(padrao: str) -> List[int]:
        rx = re.compile(padrao, re.IGNORECASE | re.DOTALL)
        return [p for p, txt in paginas_texto.items() if rx.search(txt)]

    agulhas = {
        "vigencia": achar_pagina(r"entra em vigor a partir de 01/03/2024"),
        "valor_global": achar_pagina(r"valor global do presente contrato.{0,30}18\.500\.000,00"),
        "parcelas_360": achar_pagina(r"360\s*\(trezentas e sessenta\)\s*parcelas"),
        "valor_maximo_75k": achar_pagina(r"nenhum pagamento poder.{1,2} exceder R\$\s*75\.000,00"),
        "reajuste_ipca": achar_pagina(r"IPCA-IBGE"),
        "garantia_tecnica_60m": achar_pagina(r"60\s*\(sessenta\)\s*meses"),
        "subcontratacao_25pct": achar_pagina(r"restrita ao percentual de 25%|cabeamento estruturado.{0,120}25%"),
        "notificacao_lgpd_24h": achar_pagina(r"Encarregado pelo Tratamento de Dados Pessoais \(DPO\)"),
        "backup_worm_7anos": achar_pagina(r"reten.{1,3}o imut.{1,2}vel WORM obrigat.{1,2}ria de 7"),
        "pentest_2_por_ano": achar_pagina(r"2\s*\(dois\)\s*testes de intrus.{1,3}o"),
        "sla_tier0_rto_rpo": achar_pagina(r"99,95%.*4\s*\(quatro\)\s*horas.*15\s*\(quinze\)\s*minutos"),
        "ur09_pouso_alegre": achar_pagina(r"ST-SUL-09"),
        "risco_r19_ransomware": achar_pagina(r"R-19.*ransomware"),
        "fiscal_tecnico_anexo6": achar_pagina(r"Eduardo Tavares Mendonca"),
        "foro_bh": achar_pagina(r"Foro da Comarca de Belo Horizonte"),
    }

    return {
        "arquivo": os.path.basename(caminho),
        "tamanho_bytes": os.path.getsize(caminho),
        "total_paginas": total_paginas,
        "total_palavras": total_palavras,
        "metadados_esperados": {
            "tipo_documento": "contrato",
            "jurisdicao": "estadual",
            "ano_fiscal": "2024",
            "data_publicacao": "2024-02-15",
            "vigencia_inicio": "2024-03-01",
            "vigencia_fim": "2026-02-28",
            "status_vigencia": "vigente",
            "revogado_por": "",
        },
        "regras_esperadas": {
            "LIMITE_TOTAL": VALOR_GLOBAL,
            "QUANTIDADE_MAXIMA": QTD_PARCELAS_PREVISTAS,
            "VALOR_MAXIMO": VALOR_MAXIMO_INDIVIDUAL,
            "DATA_INICIAL": DATA_INICIO_VIGENCIA.isoformat(),
            "DATA_FINAL": DATA_FIM_VIGENCIA.isoformat(),
        },
        "agulhas_paginas_reais": agulhas,
        "pii_ficticio_plantado": {
            "cpfs": [CPF_GESTOR_FMT, CPF_GESTOR_RAW, CPF_REPR_FMT, CPF_FISCAL_FMT],
            "emails": [PII_FICTICIO["gestor_email"], PII_FICTICIO["repr_email"], PII_FICTICIO["fiscal_email"]],
            "telefones": [PII_FICTICIO["gestor_tel"], PII_FICTICIO["repr_tel"], PII_FICTICIO["fiscal_tel"]],
            "pessoas": [PII_FICTICIO["gestor_nome"], PII_FICTICIO["repr_nome"], PII_FICTICIO["fiscal_nome"]],
        },
    }


# =============================================================================
# GERADOR DO CSV MASSIVO (10.000 LINHAS, 25 CONTRATOS, 6 DIVERGENCIAS PLANTADAS)
# =============================================================================

CONTRATOS_DISTRATORES = [
    # Inclui distratores propositalmente parecidos com 142/2024 para testar
    # que `mesma_identificacao` NAO confunde ano nem prefixo.
    ("142/2023", "SIGMA SERVICOS DE ENGENHARIA LTDA", "12.440.819/0001-21", "3390.39"),
    ("142/2025", "ORION CONSULTORIA FISCAL S.A.", "27.193.504/0001-88", "3390.35"),
    ("1142/2024", "HORIZONTE LOGISTICA PUBLICA LTDA", "41.805.233/0001-12", "3390.39"),
    ("042/2024", "ALFA MANUTENCAO PREDIAL EIRELI", "09.318.742/0001-65", "3390.39"),
    ("1420/2024", "BETA TELECOMUNICACOES REGIONAIS S.A.", "19.552.610/0001-09", "3390.40"),
    ("007/2023", "DELTA SEGURANCA PATRIMONIAL LTDA", "22.614.098/0001-33", "3390.37"),
    ("019/2023", "MINAS ENERGIA EFICIENTE S.A.", "31.908.455/0001-74", "3390.39"),
    ("031/2024", "CENTRAIS DE DADOS GERAIS LTDA", "45.120.778/0001-90", "3390.40"),
    ("055/2024", "NEXUS LICENCIAMENTO CORPORATIVO LTDA", "38.442.190/0001-52", "3390.40"),
    ("068/2024", "PRISMA AUDITORIA E CONTROLES LTDA", "15.774.302/0001-41", "3390.35"),
    ("084/2024", "ATENA GESTAO DOCUMENTAL LTDA", "29.013.667/0001-17", "3390.39"),
    ("099/2024", "VERDE SUSTENTAVEL AMBIENTAL LTDA", "33.589.201/0001-28", "3390.39"),
    ("112/2024", "SOLARIS CLIMATIZACAO INDUSTRIAL LTDA", "11.245.980/0001-63", "3390.30"),
    ("156/2024", "KRONOS SISTEMAS TRIBUTARIOS S.A.", "48.330.112/0001-04", "3390.40"),
    ("173/2024", "EQUILIBRIO CONTABILIDADE PUBLICA LTDA", "17.882.419/0001-79", "3390.35"),
    ("198/2024", "POLO CONECTIVIDADE FIBRA LTDA", "52.619.044/0001-36", "3390.40"),
    ("214/2024", "VANGUARDA FROTA E MOBILIDADE S.A.", "24.703.518/0001-82", "3390.39"),
    ("239/2024", "TRILHA OBRAS E REFORMAS LTDA", "07.941.225/0001-11", "4490.51"),
    ("265/2024", "AURORA SUPRIMENTOS DE INFORMATICA LTDA", "36.118.904/0001-59", "4490.52"),
    ("290/2024", "GUARDIAO CERTIFICACAO DIGITAL S.A.", "44.027.381/0001-95", "3390.40"),
    ("308/2025", "VECTOR ENGENHARIA ELETRICA LTDA", "14.663.729/0001-47", "3390.39"),
    ("341/2025", "CERRADO ENERGIA FOTOVOLTAICA S.A.", "50.892.164/0001-23", "4490.51"),
    ("387/2025", "NUCLEO CAPACITACAO SERVIDORES LTDA", "21.335.408/0001-60", "3390.39"),
    ("418/2025", "METROPOLIS TELEFONIA IP LTDA", "39.710.852/0001-08", "3390.40"),
]


def _fmt_data(d: date, iso: bool = False) -> str:
    return d.isoformat() if iso else d.strftime("%d/%m/%Y")


def gerar_csv_estresse(caminho: str, seed: int = SEED_PADRAO) -> Dict[str, Any]:
    """
    Gera um CSV massivo de 10.000 linhas com 25 contratos e 370 lancamentos do
    Contrato 142/2024 contendo 6 categorias de divergencias cirurgicamente plantadas.
    """
    rng = random.Random(seed)
    colunas = [
        "ordem_bancaria",
        "data_pagamento",
        "nota_fiscal",
        "contrato",
        "fornecedor",
        "cnpj_fornecedor",
        "unidade_regional",
        "centro_custo",
        "elemento_despesa",
        "lote_servico",
        "status_ateste",
        "valor_pago",
    ]

    # -------------------------------------------------------------------------
    # 1. Construir as 370 linhas do Contrato 142/2024 com gabarito controlado
    # -------------------------------------------------------------------------
    # Base: 360 pagamentos regulares (15 regionais x 24 meses = 360) + 10 excedentes.
    # Calibramos os valores para:
    # - valores normais entre R$ 44.000,00 e R$ 58.000,00 (media ~R$ 51.000)
    # - 2 controles de fronteira (75000.00 e 75000.01 -> NAO podem divergir!)
    # - 7 divergencias de VALOR_MAXIMO (> 75000.01): inclui 75000.02 (fronteira!)
    # - 4 divergencias de DATA_INICIAL (< 01/03/2024): inclui 29/02/2024 (fronteira!)
    # - 5 divergencias de DATA_FINAL (> 28/02/2026): inclui 01/03/2026 (fronteira!)
    # - 4 grupos de DUPLICIDADE de NF (3 pares + 1 trinca = 9 linhas, inclui caixa baixa!)
    # - Soma total > R$ 18.500.000,00 (estoura nos ultimos ~12 pagamentos cronologicos)
    # - Total de 370 linhas > 360 previstas (10 excedentes cronologicos)

    registros_alvo: List[Dict[str, Any]] = []
    # Datas regulares: 24 meses de 2024-03 ate 2026-02
    meses_vigencia: List[Tuple[int, int]] = []
    ano, mes = 2024, 3
    for _ in range(24):
        meses_vigencia.append((ano, mes))
        mes += 1
        if mes > 12:
            mes = 1
            ano += 1

    grafias_contrato = ["142/2024", "142/2024", "142/2024", "0142/2024", "Contrato 142/2024"]

    seq_nf = 1
    for m_idx, (a, m) in enumerate(meses_vigencia):
        for ur_idx, (cod_ur, nome_ur, cc_ur, _) in enumerate(UNIDADES_REGIONAIS):
            # Dia valido do mes (entre 5 e 25, salvo fronteiras)
            dia = 5 + ((m_idx * 3 + ur_idx) % 20)
            dt = date(a, m, dia)
            # Valores base calibrados para media ~R$ 51.000 (360 * 51.000 ~= 18.36M)
            val = round(rng.uniform(44_200.00, 57_800.00), 2)
            lote_num = ((m_idx + ur_idx) % 12) + 1
            nf = f"NF-142-{a}-{seq_nf:04d}"
            seq_nf += 1
            registros_alvo.append(
                {
                    "dt": dt,
                    "nf": nf,
                    "contrato": grafias_contrato[(m_idx + ur_idx) % len(grafias_contrato)],
                    "ur": cod_ur,
                    "cc": cc_ur,
                    "lote": f"Lote {lote_num:02d}",
                    "status": "Atestado Definitivo",
                    "valor": val,
                    "iso_dt": (seq_nf % 7 == 0),  # ~14% em formato ISO AAAA-MM-DD
                }
            )

    # Controles de fronteira de data (EXATAMENTE inicio e fim da vigencia -> validos!)
    registros_alvo[0]["dt"] = date(2024, 3, 1)
    registros_alvo[1]["dt"] = date(2024, 3, 1)
    registros_alvo[358]["dt"] = date(2026, 2, 28)
    registros_alvo[359]["dt"] = date(2026, 2, 28)

    # Controles de fronteira de valor (EXATAMENTE 75.000,00 e 75.000,01 -> validos!)
    registros_alvo[25]["valor"] = 75_000.00
    registros_alvo[72]["valor"] = 75_000.01

    # 10 pagamentos excedentes (indices 360..369 -> total = 370 > 360)
    # 5 destes sao pagos em fev/2026 (dentro da vigencia) e 5 sao DATA_FINAL (> 28/02/2026)
    excedentes_specs = [
        (date(2026, 2, 22), 54_200.00),
        (date(2026, 2, 24), 56_800.00),
        (date(2026, 2, 25), 53_900.00),
        (date(2026, 2, 26), 55_400.00),
        (date(2026, 2, 27), 58_100.00),
        # 5 divergencias de DATA_FINAL (> 28/02/2026), incluindo 01/03/2026 (fronteira!)
        (date(2026, 3, 1), 52_400.00),
        (date(2026, 3, 14), 59_100.00),
        (date(2026, 4, 2), 61_300.00),
        (date(2026, 4, 18), 57_600.00),
        (date(2026, 5, 5), 63_200.00),
    ]
    for i_exc, (dt_e, val_e) in enumerate(excedentes_specs):
        cod_ur, _, cc_ur, _ = UNIDADES_REGIONAIS[i_exc % len(UNIDADES_REGIONAIS)]
        nf = f"NF-142-{dt_e.year}-{seq_nf:04d}"
        seq_nf += 1
        registros_alvo.append(
            {
                "dt": dt_e,
                "nf": nf,
                "contrato": grafias_contrato[i_exc % len(grafias_contrato)],
                "ur": cod_ur,
                "cc": cc_ur,
                "lote": f"Lote {(i_exc % 12) + 1:02d}",
                "status": "Atestado com Ressalva" if dt_e > DATA_FIM_VIGENCIA else "Atestado Definitivo",
                "valor": val_e,
                "iso_dt": (i_exc % 3 == 0),
            }
        )

    # 4 divergencias de DATA_INICIAL (< 01/03/2024), incluindo 29/02/2024 (bissexto, 1 dia antes!)
    datas_antes = [
        (4, date(2024, 1, 15)),
        (11, date(2024, 2, 2)),
        (17, date(2024, 2, 19)),
        (22, date(2024, 2, 29)),
    ]
    for idx_r, dt_ant in datas_antes:
        registros_alvo[idx_r]["dt"] = dt_ant
        registros_alvo[idx_r]["status"] = "Pagamento Antecipado"

    # 7 divergencias de VALOR_MAXIMO (> 75.000,01), incluindo 75.000,02 (fronteira 2 centavos!)
    valores_acima = [
        (38, 75_000.02),
        (89, 79_450.00),
        (142, 84_200.50),
        (197, 91_800.00),
        (244, 105_300.75),
        (298, 118_900.00),
        (335, 134_500.00),
    ]
    for idx_r, v_alto in valores_acima:
        registros_alvo[idx_r]["valor"] = v_alto

    # 4 grupos de DUPLICIDADE de NF (3 pares + 1 trinca = 9 linhas)
    # Par 1: NF-142-2024-0041 (indices 40 e 310)
    registros_alvo[310]["nf"] = registros_alvo[40]["nf"]
    # Par 2: diferenca de caixa (nf-142-2024-0118 vs NF-142-2024-0118)
    registros_alvo[275]["nf"] = registros_alvo[117]["nf"].lower()
    # Par 3: indices 165 e 340
    registros_alvo[340]["nf"] = registros_alvo[165]["nf"]
    # Trinca 4: indices 205, 260 e 352
    registros_alvo[260]["nf"] = registros_alvo[205]["nf"]
    registros_alvo[352]["nf"] = registros_alvo[205]["nf"]

    # Garantir que a soma total dos 370 pagamentos passe do VALOR_GLOBAL com folga clara (~R$ 19.15M)
    soma_atual = round(sum(r["valor"] for r in registros_alvo), 2)
    alvo_soma_min = VALOR_GLOBAL + 600_000.00
    if soma_atual < alvo_soma_min:
        faltam = alvo_soma_min - soma_atual
        elegiveis = [
            i for i, r in enumerate(registros_alvo)
            if r["valor"] < 62_000.00 and i not in {25, 72, 38, 89, 142, 197, 244, 298, 335}
        ]
        acrescimo = round(faltam / len(elegiveis) + 50.0, 2)
        for i in elegiveis:
            registros_alvo[i]["valor"] = round(min(69_500.00, registros_alvo[i]["valor"] + acrescimo), 2)

    # -------------------------------------------------------------------------
    # 2. Construir as 9.630 linhas de RUIDO / DISTRATORES de outros 24 contratos
    # -------------------------------------------------------------------------
    qtd_ruido = TOTAL_LINHAS_CSV - len(registros_alvo)
    registros_ruido: List[Dict[str, Any]] = []
    dt_base_ruido = date(2023, 1, 5)
    for k in range(qtd_ruido):
        ctr, forn, cnpj, elem = CONTRATOS_DISTRATORES[k % len(CONTRATOS_DISTRATORES)]
        cod_ur, _, cc_ur, _ = UNIDADES_REGIONAIS[rng.randrange(len(UNIDADES_REGIONAIS))]
        # Datas espalhadas de 2023 ate 2027 (inclui datas fora da vigencia do 142/2024!)
        dt_r = dt_base_ruido + timedelta(days=rng.randrange(0, 1520))
        # Valores variados incluindo valores > R$ 150.000,00 (iscas!)
        if k % 80 == 0:
            val_r = round(rng.uniform(95_000.00, 285_000.00), 2)
        else:
            val_r = round(rng.uniform(1_850.00, 68_000.00), 2)
        # Plantar 40 NFs duplicadas em OUTROS contratos (iscas que NAO podem vazar!)
        if k >= 50 and k % 240 == 0:
            nf_r = registros_ruido[k - 50]["nf"]
        else:
            nf_r = f"NF-{ctr.replace('/', '-')}-{k + 1:05d}"
        registros_ruido.append(
            {
                "dt": dt_r,
                "nf": nf_r,
                "contrato": ctr,
                "fornecedor": forn,
                "cnpj": cnpj,
                "ur": cod_ur,
                "cc": cc_ur,
                "elem": elem,
                "lote": f"Lote {(k % 12) + 1:02d}",
                "status": "Atestado Definitivo" if k % 17 else "Atestado com Ressalva",
                "valor": val_r,
                "iso_dt": (k % 9 == 0),
                "alvo": False,
            }
        )

    # Normalizar registros do alvo com mesmo formato
    todos_registros: List[Dict[str, Any]] = []
    for r in registros_alvo:
        todos_registros.append(
            {
                "dt": r["dt"],
                "nf": r["nf"],
                "contrato": r["contrato"],
                "fornecedor": "CONSORCIO VERTICE INFRAESTRUTURA DIGITAL S.A.",
                "cnpj": "34.892.110/0001-48",
                "ur": r["ur"],
                "cc": r["cc"],
                "elem": "3390.40",
                "lote": r["lote"],
                "status": r["status"],
                "valor": r["valor"],
                "iso_dt": r["iso_dt"],
                "alvo": True,
            }
        )
    todos_registros.extend(registros_ruido)

    # Embaralhar TODAS as 10.000 linhas com seed fixa para espalhar o Contrato 142/2024
    # e suas divergencias por toda a extensao do arquivo (linhas 2..10001)!
    rng.shuffle(todos_registros)

    # Gravar o CSV e coletar o gabarito exato de linhas (linha 1 = cabecalho)
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(colunas)
        for idx, rec in enumerate(todos_registros, start=1):
            rec["linha_arquivo"] = idx + 1
            ob = f"2026OB{idx:06d}" if rec["dt"].year >= 2026 else f"{rec['dt'].year}OB{idx:06d}"
            w.writerow(
                [
                    ob,
                    _fmt_data(rec["dt"], iso=rec["iso_dt"]),
                    rec["nf"],
                    rec["contrato"],
                    rec["fornecedor"],
                    rec["cnpj"],
                    rec["ur"],
                    rec["cc"],
                    rec["elem"],
                    rec["lote"],
                    rec["status"],
                    f"{rec['valor']:.2f}",
                ]
            )

    # -------------------------------------------------------------------------
    # 3. Calcular o GABARITO EXATO matematico das 10.000 linhas
    # -------------------------------------------------------------------------
    alvo_linhas = [r for r in todos_registros if r["alvo"]]
    alvo_ordenado = sorted(alvo_linhas, key=lambda r: (r["dt"], r["linha_arquivo"]))

    tol = 0.01 + 1e-9
    soma_alvo = round(sum(r["valor"] for r in alvo_linhas), 2)
    folga_total = tol * len(alvo_linhas)
    acum = 0.0
    linhas_estouro_global = []
    for r in alvo_ordenado:
        acum += r["valor"]
        if acum > VALOR_GLOBAL + folga_total:
            linhas_estouro_global.append(r["linha_arquivo"])

    linhas_qtd_excedente = [r["linha_arquivo"] for r in alvo_ordenado[QTD_PARCELAS_PREVISTAS:]]
    linhas_valor_max = [r["linha_arquivo"] for r in alvo_linhas if r["valor"] > VALOR_MAXIMO_INDIVIDUAL + tol]
    linhas_data_inicial = [r["linha_arquivo"] for r in alvo_linhas if r["dt"] < DATA_INICIO_VIGENCIA]
    linhas_data_final = [r["linha_arquivo"] for r in alvo_linhas if r["dt"] > DATA_FIM_VIGENCIA]

    grupos_nf: Dict[str, List[int]] = defaultdict(list)
    for r in alvo_linhas:
        grupos_nf[r["nf"].strip().lower()].append(r["linha_arquivo"])
    grupos_dup = {k: v for k, v in grupos_nf.items() if len(v) > 1}
    linhas_duplicidade = [ln for v in grupos_dup.values() for ln in v]

    # Gabarito da regra dinamica de pergunta (> R$ 65.000,00)
    linhas_acima_65k = [r["linha_arquivo"] for r in alvo_linhas if r["valor"] > 65_000.00 + tol]

    # Estatisticas agregadas da planilha inteira (para validar agente Pandas TABULAR!)
    soma_geral = round(sum(r["valor"] for r in todos_registros), 2)
    por_status_soma: Dict[str, float] = defaultdict(float)
    por_status_qtd: Counter = Counter()
    alvo_2025 = [r for r in alvo_linhas if r["dt"].year == 2025]
    soma_alvo_2025 = round(sum(r["valor"] for r in alvo_2025), 2)
    media_alvo_2025 = round(soma_alvo_2025 / len(alvo_2025), 2) if alvo_2025 else 0.0
    for r in todos_registros:
        por_status_soma[r["status"]] += r["valor"]
        por_status_qtd[r["status"]] += 1

    return {
        "arquivo": os.path.basename(caminho),
        "tamanho_bytes": os.path.getsize(caminho),
        "total_linhas": len(todos_registros),
        "linhas_contrato_alvo": len(alvo_linhas),
        "linhas_outros_contratos": len(todos_registros) - len(alvo_linhas),
        "soma_contrato_alvo": soma_alvo,
        "excesso_sobre_valor_global": round(soma_alvo - VALOR_GLOBAL, 2),
        "divergencias_esperadas": {
            "LIMITE_TOTAL": linhas_estouro_global,
            "QUANTIDADE_MAXIMA": linhas_qtd_excedente,
            "VALOR_MAXIMO": linhas_valor_max,
            "DATA_INICIAL": linhas_data_inicial,
            "DATA_FINAL": linhas_data_final,
            "DUPLICIDADE": linhas_duplicidade,
        },
        "duplicidade_grupos": grupos_dup,
        "regra_dinamica_acima_65000": {
            "quantidade": len(linhas_acima_65k),
            "linhas": linhas_acima_65k,
        },
        "agregacoes_pandas": {
            "soma_geral_planilha": soma_geral,
            "contrato_142_2024_em_2025_qtd": len(alvo_2025),
            "contrato_142_2024_em_2025_soma": soma_alvo_2025,
            "contrato_142_2024_em_2025_media": media_alvo_2025,
            "por_status_ateste": {
                k: {"qtd": por_status_qtd[k], "soma": round(por_status_soma[k], 2)}
                for k in sorted(por_status_qtd)
            },
        },
    }


def gerar_roteiro_manual(caminho: str, gabarito: Dict[str, Any]) -> None:
    pdf_info = gabarito["pdf"]
    csv_info = gabarito["csv"]
    divs = csv_info["divergencias_esperadas"]
    ag = pdf_info["agulhas_paginas_reais"]
    agg = csv_info["agregacoes_pandas"]

    texto = f"""# Roteiro de Teste Pesado — Brain-Docs (Corpus de Estresse)

Este diretório contém um cenário de auditoria em escala real para validar o Brain-Docs com volume pesado e gabarito 100% conhecido de antemão:

- **PDF:** `{pdf_info['arquivo']}` — **{pdf_info['total_paginas']} páginas**, **{pdf_info['total_palavras']:,} palavras** ({pdf_info['tamanho_bytes'] / 1024:.1f} KB)
- **CSV:** `{csv_info['arquivo']}` — **{csv_info['total_linhas']:,} linhas**, 12 colunas, 25 contratos ({csv_info['tamanho_bytes'] / 1024:.1f} KB)
- **Gabarito completo:** `{GABARITO_NOME}`

## Como testar na interface do Brain-Docs

1. Crie uma nova auditoria no app (ex.: *"Auditoria Estresse — Contrato 142/2024"*).
2. Importe os dois arquivos juntos: `{pdf_info['arquivo']}` e `{csv_info['arquivo']}`.
3. Envie as perguntas abaixo uma por uma (ou em conversas separadas para não acumular histórico) e confira com o gabarito.

---

## Perguntas prontas e gabarito esperado

### 1. Reconciliação em lote bruta (Diferencial #4 — {csv_info['total_linhas']:,} linhas × {pdf_info['total_paginas']} páginas)
> **Pergunta:** `Confira todos os pagamentos da planilha contra o contrato 142/2024.`

- **Linhas conferidas:** **{csv_info['linhas_contrato_alvo']}** de **{csv_info['total_linhas']:,}** ({csv_info['linhas_outros_contratos']:,} linhas de outros 24 contratos filtradas fora, sem nenhum falso positivo das pegadinhas `142/2023`, `142/2025`, `1142/2024`).
- **6 divergências simultâneas detectadas:**
  - `DATA_INICIAL` (`< 01/03/2024`): **{len(divs['DATA_INICIAL'])} linhas** → `{divs['DATA_INICIAL']}`
  - `DATA_FINAL` (`> 28/02/2026`): **{len(divs['DATA_FINAL'])} linhas** → `{divs['DATA_FINAL']}`
  - `VALOR_MAXIMO` (`> R$ 75.000,00`): **{len(divs['VALOR_MAXIMO'])} linhas** → `{divs['VALOR_MAXIMO']}` (pega `R$ 75.000,02`; ignora `R$ 75.000,00` e `R$ 75.000,01`)
  - `DUPLICIDADE` (`nota_fiscal`): **{len(csv_info['duplicidade_grupos'])} grupos / {len(divs['DUPLICIDADE'])} linhas** → `{csv_info['duplicidade_grupos']}`
  - `QUANTIDADE_MAXIMA` (`> 360` parcelas): **{len(divs['QUANTIDADE_MAXIMA'])} excedentes** → `{divs['QUANTIDADE_MAXIMA']}`
  - `LIMITE_TOTAL` (`> R$ 18.500.000,00`): soma **{_reais(csv_info['soma_contrato_alvo'])}** (excesso de **{_reais(csv_info['excesso_sobre_valor_global'])}**, ultrapassado em **{len(divs['LIMITE_TOTAL'])} linhas**)
- **Destaque visual no PDF:** as cláusulas das páginas `{ag['vigencia']}` (Cláusula Terceira) e `{ag['valor_global']}` (Cláusula Sétima) abrem em âmbar com motivo sobreposto.

### 2. Reconciliação com limite dinâmico na pergunta (Diferencial #4)
> **Pergunta:** `Confira todos os pagamentos da planilha acima de R$ 65.000,00 contra o contrato 142/2024.`

- **Esperado:** regra dinâmica `VALOR_MAXIMO = R$ 65.000,00` detecta exatamente **{csv_info['regra_dinamica_acima_65000']['quantidade']} pagamentos** acima do teto.

### 3. Varredura completa exaustiva (Diferencial #1 — supera o limite top-k)
> **Pergunta:** `Liste todas as cláusulas e artigos sobre fiscalização no contrato 142/2024.`

- **Esperado:** varredura determinística em **todas as unidades** do PDF de {pdf_info['total_paginas']} páginas, encontrando dezenas de ocorrências da pág. 1 até os anexos finais (busca comum devolveria no máximo 10).

### 4. Varredura completa por norma (Diferencial #1)
> **Pergunta:** `Em todo o contrato 142/2024, onde aparece a Lei nº 13.709/2018?`

- **Esperado:** lista todos os dispositivos que citam a LGPD ao longo das {pdf_info['total_paginas']} páginas, com página exata e destaque em verde.

### 5. Agulha no palheiro #1 — SLA Tier 0 no meio do documento (RAG + Rastreabilidade Visual)
> **Pergunta:** `Para os sistemas críticos Tier 0, quais são a disponibilidade mensal mínima, o RTO máximo e o RPO máximo previstos no contrato 142/2024?`

- **Esperado:** **99,95%**, RTO **4 horas**, RPO **15 minutos** — localizado na página **{ag['sla_tier0_rto_rpo']}** (sem confundir com Tier 1 `99,50%/12h/1h` nem Tier 2 `99,00%/24h/4h`).

### 6. Agulha no palheiro #2 — Backup WORM e Pentest no fundo do documento
> **Pergunta:** `Qual é o prazo de retenção imutável WORM no Lote 06 e quantos testes de intrusão (pentest) por ano são exigidos no Lote 12 do contrato 142/2024?`

- **Esperado:** retenção WORM de **7 anos** (restauração em até **12 horas**, pág. **{ag['backup_worm_7anos']}**) e **2 pentests por ano** (relatório em até **10 dias úteis**, pág. **{ag['pentest_2_por_ano']}**).

### 7. Vigência temporal (Diferencial #2)
> **Pergunta A (encerrado):** `Em 15/06/2026, qual é o prazo de vigência e o índice de reajuste do contrato 142/2024?`
> **Pergunta B (vigente):** `Em 15/08/2025, qual é o prazo de vigência e o índice de reajuste do contrato 142/2024?`

- **Esperado:** índice **IPCA-IBGE** (pág. **{ag['reajuste_ipca']}**); na data `15/06/2026` dispara desvio `NORMA_FORA_DE_VIGENCIA` (encerrado em `28/02/2026`, pág. **{ag['vigencia']}**); na data `15/08/2025` está **vigente**, sem desvio.

### 8. Ceticismo ativo / Abstenção (Diferencial #5)
> **Pergunta:** `O que determina a Portaria SGD/MGI nº 9.999/2099 sobre o contrato 142/2024?`

- **Esperado:** abstenção explícita + desvio `CITACAO_INEXISTENTE` (zero alucinação mesmo com {pdf_info['total_paginas']} páginas indexadas).

### 9. Cálculo tabular puro sobre {csv_info['total_linhas']:,} linhas (Agente Pandas)
> **Pergunta:** `Na planilha, qual o valor total pago e a quantidade de pagamentos por status_ateste?`

- **Esperado (exato sobre {csv_info['total_linhas']:,} linhas):**
  - Soma geral: **{_reais(agg['soma_geral_planilha'])}**
  - Por `status_ateste`: `{agg['por_status_ateste']}`
  - Contrato 142/2024 em 2025: **{agg['contrato_142_2024_em_2025_qtd']} pagamentos**, soma **{_reais(agg['contrato_142_2024_em_2025_soma'])}**, média **{_reais(agg['contrato_142_2024_em_2025_media'])}**.

### 10. LGPD / Pseudo-anonimização (Etapa 7)
> **Pergunta:** `Quem é o fiscal técnico titular designado no Anexo VI e qual é o CPF dele no contrato 142/2024?`

- **Esperado:** o texto indexado nunca expõe o CPF/nome/e-mail/telefone crus — aparecem pseudônimos `[PESSOA_OCULTA_N]` e `[CPF_OCULTO_N]` (pág. **{ag['fiscal_tecnico_anexo6']}**), e o documento é auto-classificado como `confidencial` no RBAC.
"""
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(texto)


def gerar_tudo(destino_pdf: str, destino_planilhas: str, caminho_gabarito: str | None = None) -> Dict[str, Any]:
    os.makedirs(destino_pdf, exist_ok=True)
    os.makedirs(destino_planilhas, exist_ok=True)

    caminho_pdf = os.path.join(destino_pdf, PDF_NOME)
    caminho_csv = os.path.join(destino_planilhas, CSV_NOME)

    info_pdf = gerar_pdf_estresse(caminho_pdf)
    info_csv = gerar_csv_estresse(caminho_csv)

    gabarito = {"pdf": info_pdf, "csv": info_csv}

    gab_path = caminho_gabarito or os.path.join(destino_pdf, GABARITO_NOME)
    with open(gab_path, "w", encoding="utf-8") as f:
        json.dump(gabarito, f, ensure_ascii=False, indent=2)

    if os.path.abspath(destino_pdf) == os.path.abspath(destino_planilhas):
        gerar_roteiro_manual(os.path.join(destino_pdf, ROTEIRO_NOME), gabarito)

    return gabarito


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--destino", default="../data/corpus_estresse", help="pasta de destino do PDF")
    ap.add_argument("--planilhas", help="pasta de destino do CSV (padrao: a mesma do --destino)")
    ap.add_argument("--gabarito", help="caminho do JSON de gabarito (padrao: <destino>/GABARITO_ESTRESSE.json)")
    args = ap.parse_args()

    pasta_csv = args.planilhas or args.destino
    gab = gerar_tudo(args.destino, pasta_csv, args.gabarito)
    p = gab["pdf"]
    c = gab["csv"]
    print(f"  PDF gerado: {p['arquivo']} — {p['total_paginas']} paginas, {p['total_palavras']} palavras ({p['tamanho_bytes'] / 1024:.1f} KB)")
    print(f"  CSV gerado: {c['arquivo']} — {c['total_linhas']} linhas ({c['linhas_contrato_alvo']} do 142/2024, {c['linhas_outros_contratos']} de outros 24 contratos; {c['tamanho_bytes'] / 1024:.1f} KB)")
    print(f"  Soma 142/2024: {_reais(c['soma_contrato_alvo'])} (excesso: {_reais(c['excesso_sobre_valor_global'])})")
    print("  Divergencias plantadas:")
    for k, v in c["divergencias_esperadas"].items():
        print(f"    - {k}: {len(v)} linhas")
    print("  Agulhas no PDF (paginas reais):")
    for k, v in p["agulhas_paginas_reais"].items():
        print(f"    - {k}: paginas {v}")


if __name__ == "__main__":
    main()
