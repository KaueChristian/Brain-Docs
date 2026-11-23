# -*- coding: utf-8 -*-
"""Elementos pré-textuais (resumo, abstract, siglas), introdução e o problema."""

RESUMO = (
    "Auditores e equipes de compliance precisam cruzar documentos não estruturados, como editais, normas e contratos "
    "em PDF, muitas vezes digitalizados, com dados estruturados, em ambientes nos quais o sigilo impede o uso de "
    "modelos de linguagem em nuvem. Aplicados de forma ingênua, esses modelos erram contas, perdem o contexto jurídico "
    "ao fatiar o texto, aceitam premissas falsas e não deixam rastro verificável do caminho que levou a cada resposta. "
    "Este trabalho apresenta o Brain-Docs, um sistema de auditoria baseado em geração aumentada por recuperação (RAG) "
    "que roda integralmente na máquina do usuário, com modelos servidos pelo Ollama, backend em FastAPI e aplicativo "
    "desktop em Electron e React. O desenvolvimento seguiu a abordagem da Design Science Research, em ciclos de "
    "construção e avaliação de março a novembro de 2026, e cada etapa só foi dada como concluída depois de executar o "
    "sistema de verdade. O planejamento e o desenvolvimento contaram com o apoio de agentes de inteligência "
    "artificial generativa, sob a direção e a revisão dos autores. As contribuições técnicas são: a indexação pai–filho com cortes em fronteiras normativas e "
    "coordenadas de cada palavra; a recuperação híbrida com limiar de relevância calibrado e abstenção emitida pelo "
    "próprio sistema; guarda-corpos determinísticos que conferem em código o que o modelo não garante; o parecer em "
    "JSON restrito por esquema, cujas citações são conferidas contra os documentos efetivamente lidos; um leitor de PDF "
    "que destaca o trecho citado e o motivo do desvio; e um dossiê probatório selado por SHA-256, com reexecução que "
    "mede o determinismo; análises que percorrem o acervo inteiro (varredura completa de um tema, detecção de "
    "exigências não evidenciadas e reconciliação de planilhas e de documentos), nas quais o código levanta a lista e "
    "confere o resultado e o modelo apenas julga; e controles de governança de dados (pseudonimização de dados "
    "pessoais antes do índice, acesso por perfil, eliminação sob demanda e registro de eventos encadeado por "
    "SHA-256). Em um corpus sintético, com gabarito de 13 perguntas repetidas três vezes, o sistema acertou "
    "39 das 39 respostas e indicou a página correta da evidência nos 30 casos em que ela se aplica; as análises do "
    "acervo inteiro apontaram as lacunas e divergências plantadas no corpus, e o julgamento do modelo sobre 8 "
    "exigências coincidiu com o gabarito. A suíte chegou a 427 testes automatizados aprovados. Os resultados são "
    "indicativos, não conclusivos: o corpus é pequeno e sintético, a medição foi feita em uma única máquina, não "
    "houve avaliação com auditores e as análises do acervo inteiro foram validadas em poucas consultas de resultado "
    "conhecido. Os cinco diferenciais propostos foram implementados; o instalador e a avaliação com auditores reais "
    "seguem como trabalho futuro."
)
PALAVRAS_CHAVE = ("Auditoria. Geração aumentada por recuperação. Modelos de linguagem locais. Rastreabilidade. "
                  "Reprodutibilidade.")

ABSTRACT = (
    "Auditors and compliance teams must cross-check unstructured documents, such as public tenders, regulations and "
    "contracts in PDF format, often scanned, against structured data, in environments where confidentiality rules out "
    "cloud-hosted language models. Used naively, these models make arithmetic mistakes, lose legal context when text "
    "is split, accept false premises and leave no verifiable trail of how each answer was produced. This work presents "
    "Brain-Docs, an audit system based on retrieval-augmented generation (RAG) that runs entirely on the user’s machine, "
    "with models served by Ollama, a FastAPI backend and a desktop application built with Electron and React. "
    "Development followed Design Science Research, in build-and-evaluate cycles from March to November 2026, and each "
    "stage was only considered complete after the system had actually been run. Planning and development were "
    "supported by generative artificial intelligence agents, under the authors’ direction and review. The technical "
    "contributions are: "
    "parent–child indexing with cuts at normative boundaries and the coordinates of every word; hybrid retrieval with a "
    "calibrated relevance threshold and abstention issued by the system itself; deterministic guardrails that check in "
    "code what the model cannot guarantee; an opinion generated as schema-constrained JSON, whose citations are checked "
    "against the documents the model actually read; a PDF reader that highlights the cited passage and the reason for a "
    "deviation; an evidentiary record sealed with SHA-256, with a re-execution that measures determinism; analyses "
    "that go through the whole collection (exhaustive scan of a topic, detection of unmet requirements and "
    "reconciliation of spreadsheets and documents), in which the code builds the list and checks the result while the "
    "model only judges; and data governance controls (pseudonymization of personal data before indexing, "
    "profile-based access, on-demand erasure and an event log chained with SHA-256). On a synthetic corpus, with a "
    "13-question answer key repeated three times, the system answered 39 of 39 correctly and pointed to the correct "
    "evidence page in all 30 applicable cases; the whole-collection analyses flagged the gaps and divergences planted "
    "in the corpus, and the model’s judgment of 8 requirements matched the answer key. The test suite reached 427 "
    "passing automated tests. The results are indicative rather than conclusive: the corpus is small and synthetic, "
    "measurements were made on a single machine, no auditors evaluated the tool and the whole-collection analyses "
    "were validated on a few queries with known results. All five proposed differentiators were implemented; the "
    "installer and an evaluation with real auditors remain future work."
)
KEYWORDS = "Auditing. Retrieval-augmented generation. Local language models. Traceability. Reproducibility."

SIGLAS = [
    ("ABNT", "Associação Brasileira de Normas Técnicas"),
    ("API", "Application Programming Interface (interface de programação de aplicações)"),
    ("BM25", "Best Matching 25 (função de ranqueamento lexical)"),
    ("CFC", "Conselho Federal de Contabilidade"),
    ("CPF", "Cadastro de Pessoas Físicas"),
    ("CSV", "Comma-Separated Values"),
    ("DSR", "Design Science Research"),
    ("GPU", "Graphics Processing Unit (unidade de processamento gráfico)"),
    ("HNSW", "Hierarchical Navigable Small World (índice de vizinhos aproximados)"),
    ("HTTP", "Hypertext Transfer Protocol"),
    ("IA", "Inteligência Artificial"),
    ("IPC", "Inter-Process Communication (comunicação entre processos)"),
    ("JSON", "JavaScript Object Notation"),
    ("LGPD", "Lei Geral de Proteção de Dados Pessoais"),
    ("LLM", "Large Language Model (modelo de linguagem de grande porte)"),
    ("NBC TA", "Norma Brasileira de Contabilidade Técnica de Auditoria"),
    ("NBR", "Norma Brasileira"),
    ("OCR", "Optical Character Recognition (reconhecimento óptico de caracteres)"),
    ("PDF", "Portable Document Format"),
    ("PDR", "Parent Document Retrieval (recuperação de documento-pai)"),
    ("RAG", "Retrieval-Augmented Generation (geração aumentada por recuperação)"),
    ("RBAC", "Role-Based Access Control (controle de acesso por perfil)"),
    ("REST", "Representational State Transfer"),
    ("SHA-256", "Secure Hash Algorithm de 256 bits"),
    ("SSE", "Server-Sent Events"),
    ("TCC", "Trabalho de Conclusão de Curso"),
    ("UML", "Unified Modeling Language"),
    ("VRAM", "Video Random Access Memory (memória da placa gráfica)"),
    ("WCAG", "Web Content Accessibility Guidelines"),
]


def parte_introducao(L):
    L.h1("Introdução", "intro")
    L.h2("Contextualização")
    L.p("O trabalho de auditoria independente e de compliance depende de evidência. A norma brasileira de auditoria "
        "exige que o auditor mantenha ceticismo profissional, isto é, uma atitude que questiona e examina criticamente "
        "a evidência, e que planeje e execute o trabalho reconhecendo que podem existir circunstâncias que tornem as "
        "demonstrações materialmente distorcidas (CONSELHO FEDERAL DE CONTABILIDADE, 2009a). A mesma família de normas "
        "trata, em outro instrumento, da responsabilidade do auditor em relação a fraude (CONSELHO FEDERAL DE "
        "CONTABILIDADE, 2009b). Na prática, isso significa ler muito: editais, contratos, resoluções e relatórios em "
        "PDF, e cruzá-los com dados estruturados, como balancetes, despesas e folhas de pagamento em planilhas.")
    L.p("Nos últimos anos, os modelos de linguagem de grande porte (//Large Language Models//, LLM), baseados na "
        "arquitetura Transformer (VASWANI et al., 2017), passaram a ser oferecidos como assistentes de leitura. A "
        "técnica de geração aumentada por recuperação (//Retrieval-Augmented Generation//, RAG) tornou-se o caminho "
        "mais comum para usá-los sobre documentos próprios: em vez de confiar na memória do modelo, o sistema busca "
        "trechos relevantes em um acervo e os entrega ao modelo como contexto (LEWIS et al., 2020). Há hoje diversos "
        "produtos que oferecem “conversar com o PDF”.")
    L.p("Esse cenário, porém, esbarra no sigilo. Documentos de auditoria costumam conter dados protegidos por contrato "
        "e, quando há dados pessoais, pela Lei Geral de Proteção de Dados Pessoais, a LGPD (BRASIL, 2018). Enviá-los "
        "a um serviço de modelo hospedado em nuvem nem sempre é uma opção. Ao mesmo tempo, modelos abertos de poucos "
        "bilhões de parâmetros, como a família Qwen2.5 (YANG et al., 2024), já podem ser executados em um notebook com "
        "uma placa gráfica de 8 GB quando servidos por ferramentas como o Ollama. Isso torna possível uma ferramenta "
        "em que nada sai da máquina do auditor.")
    L.p("É nesse espaço que se insere o Brain-Docs, objeto deste trabalho: um sistema de auditoria documental que "
        "combina recuperação de trechos, cálculo determinístico sobre planilhas e um modelo de linguagem local, "
        "organizado de modo que cada resposta cite o arquivo e a página de onde veio, possa ser conferida com um "
        "clique no próprio PDF e possa ser reexecutada para provar como foi produzida.")

    L.h2("Motivação e justificativa")
    L.p("A motivação não é construir mais um “chat com PDF”. Um sistema desse tipo já é oferecido por assistentes de "
        "propósito geral, e o que ele entrega por padrão é pouco para auditoria. Os modelos de linguagem produzem, com "
        "frequência, texto fluente que não é sustentado pela fonte, fenômeno estudado na literatura como alucinação "
        "(JI et al., 2023). Quando o contexto é longo, o modelo também tende a usar pior as informações que ficam no "
        "meio dele (LIU et al., 2024). E, como a geração envolve amostragem e depende do estado do ambiente de "
        "execução, a mesma pergunta pode render textos diferentes em ocasiões diferentes, o que é incompatível com a "
        "exigência de que o auditor consiga demonstrar, depois, como chegou a uma conclusão.")
    L.p("A justificativa é, portanto, dupla. Do ponto de vista prático, uma ferramenta que se declare auditável precisa "
        "garantir, por construção e não por promessa, que as citações existem, que as contas estão certas, que o sistema "
        "se abstém quando o acervo não sustenta uma resposta e que o caminho de cada resposta é registrado. Do ponto de "
        "vista acadêmico, o problema reúne, em um mesmo produto, temas de engenharia de software que raramente aparecem "
        "juntos em um trabalho de graduação: reconhecimento óptico de caracteres, recuperação de informação, "
        "engenharia de //prompts//, projeto de interface, empacotamento de um aplicativo desktop e, sobretudo, a "
        "disciplina de validar um sistema probabilístico com medições, e não com impressões.")

    L.h2("Objetivos")
    L.h3("Objetivo geral")
    L.p("Projetar, implementar e avaliar um sistema de auditoria documental assistido por RAG, executado integralmente "
        "em ambiente local, cujas respostas sejam verificáveis visualmente no documento de origem e reproduzíveis "
        "a partir de um registro selado.")
    L.h3("Objetivos específicos")
    L.alineas([
        "levantar o problema real da auditoria com modelos de linguagem e transformá-lo em requisitos e critérios de aceite verificáveis",
        "projetar uma arquitetura local em camadas, com interface desktop, servidor de aplicação e armazenamento em disco, sem dependência de serviços externos",
        "implementar o pipeline de ingestão: extração de texto com OCR condicional, indexação pai–filho em fronteiras normativas, captura de coordenadas e metadados por regras",
        "implementar o pipeline de consulta: roteamento, recuperação híbrida com limiar de relevância, abstenção, guarda-corpos determinísticos e parecer estruturado com citações conferidas",
        "implementar a rastreabilidade visual (leitor de PDF com destaque e motivo) e o registro reprodutível das consultas (dossiê selado, laudo e reexecução)",
        "implementar análises que percorrem o acervo inteiro (varredura completa de um tema, detecção de exigências não evidenciadas e reconciliação de planilhas e de documentos) e controles de governança de dados voltados à LGPD",
        "validar cada etapa com execução real do sistema, medindo precisão, abstenção, estabilidade do índice e desempenho",
        "documentar os artefatos, as decisões e os limites do trabalho, de modo que outra pessoa possa continuá-lo",
    ])

    L.h2("Delimitação do escopo")
    L.p("O trabalho trata de um aplicativo desktop monousuário para Windows, que roda no computador do auditor. "
        "Entram no escopo a ingestão de PDF (nativo e escaneado), TXT, CSV e JSON, a consulta com citação de arquivo e "
        "página, o cálculo sobre planilhas, a conferência visual das citações, o registro reprodutível das respostas, "
        "as análises que percorrem o acervo inteiro e os controles de governança de dados (pseudonimização, acesso "
        "por perfil, eliminação sob demanda e registro encadeado de eventos). Ficam fora, por decisão registrada no "
        "projeto: integração direta com sistemas de gestão, //fine-tuning// de modelo próprio, interface em outros "
        "idiomas, implantação multiusuário ou em nuvem e a autenticação de usuários: o perfil de acesso é escolhido "
        "na própria máquina e não substitui um //login//. O instalador distribuível também não foi implementado, e é "
        "tratado como trabalho futuro na seção {s:conclusao}.")
    L.p("A validação usa um corpus sintético, construído para ter gabarito conhecido, e documentos de material "
        "didático. Nenhum documento real de cliente foi usado. Por isso os resultados descrevem o comportamento do "
        "sistema nesse corpus e não devem ser lidos como estimativa de desempenho em auditorias reais.")

    L.h2("Declaração sobre o uso de inteligência artificial")
    L.p("O planejamento e o desenvolvimento do Brain-Docs, assim como o rascunho deste texto, foram feitos com o apoio "
        "de agentes de inteligência artificial (IA) generativa, o Claude Code e o Antigravity com modelos Gemini, sob "
        "a direção e a revisão dos autores, que respondem pelo conteúdo. A seção {s:uso_ia} detalha o que coube aos "
        "agentes e o que coube aos autores, e a seção {s:limites} trata o fato como limitação do trabalho.")

    L.h2("Estrutura do trabalho")
    L.p("Além desta introdução, o texto se organiza em quatro seções. A seção {s:problema} descreve o problema e "
        "formaliza a questão de pesquisa e os critérios de aceite. A seção {s:desenv} apresenta a metodologia, o "
        "referencial técnico, os requisitos, a arquitetura e a implementação, os resultados das validações, os "
        "defeitos encontrados e as limitações. A seção {s:artefatos} reúne os artefatos e diagramas produzidos ao "
        "longo da jornada, incluindo os diagramas UML, as capturas de tela e o cronograma. A seção {s:conclusao} "
        "retoma os objetivos, discute as contribuições e os limites e aponta trabalhos futuros. A formatação segue a "
        "ABNT NBR 14724 (ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS, 2024), com citações conforme a NBR 10520 "
        "(ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS, 2023) e referências conforme a NBR 6023 (ASSOCIAÇÃO BRASILEIRA "
        "DE NORMAS TÉCNICAS, 2018). A numeração das seções segue a NBR 6024 (ASSOCIAÇÃO BRASILEIRA DE NORMAS "
        "TÉCNICAS, 2012a), o sumário a NBR 6027 (ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS, 2012b) e os resumos a "
        "NBR 6028 (ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS, 2021).")


def parte_problema(L):
    L.h1("O problema", "problema")
    L.h2("A rotina de auditoria e os dois acervos")
    L.p("O auditor trabalha com dois acervos ao mesmo tempo. O primeiro é formado por documentos não estruturados: "
        "editais, normas, contratos, atas e relatórios, quase sempre em PDF, muitas vezes digitalizados com baixa "
        "qualidade óptica e, às vezes, defasados ou revogados. O segundo é formado por dados estruturados, como "
        "balancetes, relações de despesas e folhas de pagamento, em planilhas CSV ou arquivos JSON. O trabalho "
        "consiste em cruzar os dois: comparar o que a regra permite com o que a transação registrou, apontar o que "
        "diverge e, quando a norma exige algo que não está evidenciado, apontar a ausência.")
    L.p("Esse trabalho é lento e repetitivo. Encontrar “todas as cláusulas sobre garantia” em um edital de dezenas de "
        "páginas, confirmar se uma resolução ainda está em vigor ou somar uma coluna de uma planilha e conferir o "
        "total contra um limite contratual são tarefas em que a assistência de um modelo de linguagem pode poupar "
        "horas. Mas são também tarefas em que um erro silencioso custa caro, porque o resultado vira parecer.")

    L.h2("Por que o uso ingênuo de modelos de linguagem falha em auditoria")
    L.p("As falhas observadas nos ensaios iniciais do projeto e na literatura se agrupam em cinco classes, resumidas "
        "no {q:falhas} junto com a resposta que o Brain-Docs dá a cada uma. As ocorrências descritas na coluna do "
        "meio foram observadas durante o desenvolvimento, com o sistema em execução, e não apenas lidas em código; "
        "a primeira, em parte, já era um risco apontado no planejamento.")
    L.quadro("falhas", "Falhas do uso ingênuo de modelos de linguagem e a resposta do projeto",
             ["Falha", "Como se manifestou nos ensaios", "Resposta do projeto"],
             [
                 ["Aritmética pelo modelo", "converter planilha em texto e pedir a soma gera alucinação numérica; no ensaio, o agente de cálculo chegou a reler um CSV do disco e a inventar dados",
                  "a conta é feita por código (Pandas) sobre DataFrames em memória; se o agente não converge, o sistema se abstém em português"],
                 ["Fatiamento que destrói contexto", "o bloco de contexto ficava preso ao tamanho de uma página (mediana de 217 tokens), separando a cláusula da disposição que ela rege",
                  "indexação pai–filho: busca no trecho pequeno, entrega do pai de 1.500 a 2.000 tokens, cortado em fronteiras normativas"],
                 ["Aceitar a premissa falsa", "perguntada sobre uma resolução inexistente, a IA afirmou o que ela determina e ainda inventou um desvio",
                  "guarda-corpo em código confere as normas citadas contra o contexto antes de chamar o modelo; abstenção quando não há evidência"],
                 ["Citação inconferível", "o modelo errava a página (em 6 de 30 respostas da linha de base) ou parafraseava o trecho; a página citada não era onde o texto estava",
                  "saída em JSON restrito por esquema; o código localiza o trecho palavra a palavra e corrige a página, sempre sinalizando a correção"],
                 ["Resposta irreprodutível", "o mesmo prompt, com temperatura zero, rendeu redações diferentes; não havia como provar a origem da resposta",
                  "dossiê selado por SHA-256 com o prompt exato; reexecução que isola caches e mede o determinismo"],
             ], [3.0, 6.6, 6.4], fonte="Elaborado pelo autor (2026), a partir dos ensaios registrados em PROJECT_CONTEXT.md.")
    L.p("A primeira classe, a aritmética, é a mais conhecida: um modelo de linguagem não calcula, ele prevê texto, e "
        "um total errado com aparência confiante é pior que nenhum total. A segunda diz respeito ao fatiamento do "
        "texto antes da busca. O método mais simples, cortar em blocos de tamanho fixo, rompe dependências entre "
        "cláusulas distantes: uma definição no início de um edital pode reger disposições páginas depois, e cortar no "
        "fim da página separa justamente essas duas partes.")
    L.p("A terceira e a quarta são as mais perigosas para quem audita. Um modelo que aceita a premissa de uma "
        "pergunta, mesmo falsa, produz um parecer plausível sobre algo que não existe na base; e um parecer cuja "
        "citação não confere com o documento obriga o auditor a refazer a leitura, anulando o ganho. A quinta é uma "
        "exigência de método: se a resposta não pode ser reproduzida, ela não pode ser defendida diante de quem "
        "revisa o trabalho. Em auditoria, o caminho importa tanto quanto o resultado.")

    L.h2("O que um “chat com PDF” genérico não garante")
    L.p("Em 5 de setembro de 2026, depois de uma auditoria do pipeline que mostrou que a implementação, por si só, não "
        "se distinguia de um RAG genérico, o projeto passou a se organizar em torno de cinco diferenciais. Eles "
        "descrevem o que o sistema deve garantir e um RAG de propósito geral não garante por padrão. O {q:dif} os "
        "apresenta com o estado atual de cada um, conforme o registro de validação do projeto.")
    L.quadro("dif", "Os cinco diferenciais do projeto e seu estado em novembro de 2026",
             ["#", "Diferencial", "O que garante", "Estado"],
             [
                 ["1", "Completude", "busca exaustiva sobre um tema (“todas as cláusulas sobre X”), não só os k trechos mais similares", "concluído e validado ao vivo em 22/11/2026: o sistema lê todo dispositivo de todo documento da auditoria, informa o que procurou e o que leu e destaca cada ocorrência no PDF"],
                 ["2", "Versionamento temporal", "noção de vigência e revogação, aplicando a versão da norma vigente na data da transação", "concluído e validado ao vivo em 17/11/2026: a situação é calculada na consulta contra a data da transação, e a norma revogada vira desvio com o trecho destacado no PDF"],
                 ["3", "Determinismo e reprodutibilidade", "toda resposta registrada, rastreável e reexecutável, com selo de integridade", "concluído e validado ao vivo (backend e tela)"],
                 ["4", "Reconciliação em lote", "checar todas as linhas de uma planilha contra a norma e comparar documento com documento", "concluído e validado ao vivo em 22/11/2026: as regras saem do texto do documento e o código as aplica a todas as linhas; as seções de um relatório são pareadas com as do documento-modelo"],
                 ["5", "Ceticismo ativo", "sinalizar o que a norma exige e não está evidenciado; apontar citação que não existe na base", "concluído: citação inexistente e norma citada fora do acervo detectadas em código (18/11/2026); exigência da norma não evidenciada no documento examinado apontada pelo sistema (validado ao vivo em 22/11/2026)"],
             ], [0.8, 3.4, 7.2, 4.6], fonte="Elaborado pelo autor (2026), com base em PROJECT_CONTEXT.md, seções 2 e 3.")
    L.p("Os cinco diferenciais estão implementados e foram validados ao vivo em corpus sintético. Dois deles, o 3 e "
        "a parte do 5 que trata da citação inexistente, sustentam a contribuição do trabalho, por serem os que mais "
        "diretamente respondem às falhas do {q:falhas}. O 1, o 4 e a detecção de ausência do 5 exigiram engenharia "
        "nova, e não correção do que existia: a leitura do acervo inteiro, e não só dos trechos mais similares. "
        "Entraram por último, em 21 e 22 de novembro de 2026, e foram validados em menos cenários que as etapas "
        "anteriores; os limites decorrentes são discutidos na seção {s:limites}.")

    L.h2("Questão de pesquisa e critérios de aceite")
    L.p("A questão que orienta o trabalho é: //como projetar um sistema de auditoria documental baseado em RAG, "
        "executado localmente, em que o que o modelo de linguagem não faz bem seja feito por código determinístico, "
        "toda citação possa ser verificada em um clique no documento de origem e cada resposta possa ser reexecutada "
        "e comparada com a original?//")
    L.p("Para que a questão seja respondível, ela foi desdobrada em critérios de aceite que podem ser verificados por "
        "medição, e não por opinião:")
    L.alineas([
        "o índice não perde nem corta documentos: todas as páginas de um PDF longo são indexadas, e os trechos mantêm tamanho e fronteira definidos",
        "uma pergunta sem resposta no acervo, ou sobre norma inexistente, produz abstenção e, no segundo caso, o registro de “citação inexistente”",
        "cada trecho citado no parecer é localizado no documento que o modelo efetivamente leu, e a página e as coordenadas vêm do documento, não do que o modelo declarou",
        "ao clicar em uma citação, o leitor abre o arquivo na página certa e destaca o trecho exato, com o motivo do desvio ao lado",
        "uma consulta pode ser reexecutada e o resultado comparado com o original, com desfecho explícito (nada mudou, o parecer mudou, o acervo mudou)",
        "nenhum dado sai da máquina, nenhum recurso externo é carregado e o aplicativo abre sem rede",
    ])

    L.h2("O requisito de rastreabilidade visual")
    L.p("Em 5 de setembro de 2026, a rastreabilidade visual foi elevada, por decisão dos autores, de “parte final do "
        "MVP” para requisito funcional obrigatório. Ela tem duas faces. A primeira é a navegação e o destaque por "
        "citação: ao responder citando um arquivo e uma página, o leitor deve abrir naquele arquivo, ir para a "
        "página e marcar o trecho exato de onde a informação veio. A segunda é o destaque de divergência com "
        "justificativa sobreposta: quando o sistema aponta uma não conformidade, o trecho deve ser marcado no PDF com "
        "uma nota que explica o motivo, para que o auditor não precise voltar ao chat para entender por que aquele "
        "trecho foi sinalizado.")
    L.p("Esse requisito tem consequência técnica ampla. Para destacar um trecho é preciso saber onde, na página, "
        "cada palavra está, e isso exige capturar coordenadas durante a ingestão, informação que o pipeline original "
        "descartava. E para que o destaque seja do trecho certo, a resposta do modelo deixa de poder ser texto livre: "
        "precisa ser estruturada e conferida. Por isso a rastreabilidade visual ordenou a sequência de etapas do "
        "projeto, como se verá na seção {s:metodologia}.")
