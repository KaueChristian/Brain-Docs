# -*- coding: utf-8 -*-
"""Artefatos e diagramas, conclusão, referências e apêndices."""
import os

import diag_uml as U

IMG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "img")


def img(nome):
    return os.path.join(IMG, nome)


FONTE_TELA = "Captura de tela do aplicativo em execução (Electron, backend e acervo sintético), em 17/11/2026."


def parte_artefatos(L):
    L.h1("Artefatos e diagramas produzidos", "artefatos")
    L.p("Esta seção reúne os artefatos produzidos ao longo da jornada: os documentos de planejamento e de contexto, "
        "os diagramas, o código e os //scripts// de medição, os dados de validação e a interface. Os diagramas de "
        "arquitetura, de fluxo e de dados já aparecem na seção {s:arquitetura}, junto do texto que explicam; aqui "
        "estão os diagramas UML (casos de uso, sequência, estados e classes), o mapa de armazenamento e as "
        "capturas de tela. Todos os diagramas foram desenhados por código (ReportLab), a partir da estrutura real "
        "do sistema, e não à mão, o que os mantém reproduzíveis junto com este texto.")

    L.h2("Panorama dos artefatos", "panorama")
    L.p("O {q:art} classifica os artefatos em quatro grupos e indica o papel de cada um na jornada. Os caminhos são "
        "relativos à raiz do repositório.")
    L.quadro("art", "Artefatos produzidos, por categoria",
             ["Categoria", "Artefato", "Papel na jornada"],
             [
                 ["Planejamento", "documentacao_projeto/BRAINDOCS.docx e seis guias de fase (PDF)", "problema, escopo do MVP, arquitetura planejada, requisitos e roteiro das seis fases"],
                 ["Contexto vivo", "PROJECT_CONTEXT.md (cerca de 1.300 linhas)", "fonte única de verdade: o que o sistema deve ser, o que é (com evidência) e o que falta; decisões e changelog"],
                 ["Método", "docs/VALIDATION_PROTOCOL.md; habilidade validar-etapa; CLAUDE.md e AGENTS.md", "checklist de validação; instruções aos agentes de IA para ler e manter o contexto"],
                 ["Comunicação", "docs/ROTEIRO_APRESENTACAO.md; Brain-Docs - Artefatos.pdf (48 páginas)", "roteiro de apresentação e compilado de planejamento, estado, protocolo, manual e evidências (set/2026)"],
                 ["Código", "backend/ (54 arquivos Python, fora os testes); frontend/src e electron/ (82 arquivos TypeScript)", "sistema em si: API, pipelines, parecer, dossiê, interface e casca desktop"],
                 ["Testes", "backend/tests/ (27 arquivos de teste, 427 testes)", "regressão automatizada e testes de contrato entre backend e tela"],
                 ["Medição", "backend/tools/ (13 //scripts//); data/cache/ (arquivos JSON de medição)", "calibração, comparação de modelos, métricas do índice, OCR com verdade conhecida, validações ao vivo em acervo isolado"],
                 ["Dados de validação", "corpus sintético (contrato, edital, resoluções, documento-modelo, relatório e planilha); gabarito de 13 perguntas", "base com resposta conhecida, usada em todas as etapas"],
                 ["Registro", "dossiês de consulta (JSON selado); laudos em PDF", "prova de como cada resposta foi produzida"],
                 ["Interface", "aplicativo Electron; capturas de tela", "demonstração e verificação visual"],
                 ["Diagramas", "arquitetura, ingestão, consulta, PDR, conferência, dossiê; UML (uso, sequência, estados, classes); armazenamento; cronograma", "explicam o sistema e a jornada"],
             ], [2.8, 6.8, 6.4], fonte="Elaborado pelo autor (2026).")

    L.h2("Documentação de planejamento e de contexto", "docs")
    L.p("O planejamento inicial está no //Documento Mestre//, que define o problema, a solução, o escopo do MVP, a "
        "arquitetura, os requisitos e o roteiro em seis fases, cada uma com um guia próprio com objetivo, o que foi "
        "desenvolvido, pilha e justificativa. O {q:fases} compara o que cada fase previa com o que existe hoje. A "
        "comparação é, ela mesma, um artefato desta pesquisa: mostra onde o planejamento foi cumprido, onde foi "
        "corrigido e onde foi revisto por decisão.")
    L.quadro("fases", "As seis fases do planejamento original e o estado em novembro de 2026",
             ["Fase", "Previsto", "Estado hoje"],
             [
                 ["1. Infraestrutura semântica, PDR e indexação", "pais de 1.500–2.000 tokens e filhos de 100–200", "implementada; o tamanho do pai estava 4,3 vezes menor que o previsto e foi corrigido na Etapa 1"],
                 ["2. Motor óptico (OCR)", "OCR com OpenCV e docTR", "docTR implementado; o pré-processamento com OpenCV só foi implementado na Etapa 3 (correção de inclinação)"],
                 ["3. Automação agêntica determinística", "roteador e agente Pandas", "implementada; um defeito grave do agente de cálculo, ausente do roteiro, foi corrigido em setembro"],
                 ["4. Cognição de auditor e engenharia de prompt", "prompt fiduciário com NBC TA 200 e 240", "estava desligado do fluxo real até setembro; religado e, depois, evoluído para saída estruturada"],
                 ["5. Governança LGPD e logging", "mascaramento, controle de acesso, log imutável", "implementada na Etapa 7 (22/11/2026), com adaptação ao uso monousuário: pseudonimização por regras, acesso por perfil sem //login//, eliminação sob demanda e log encadeado por SHA-256; o registro reprodutível foi adiantado para a Etapa 2"],
                 ["6. Interface e rastreabilidade visual", "interface web com destaque no PDF", "implementada como aplicativo desktop (Electron), com leitor, destaque e motivo do desvio"],
             ], [4.2, 4.6, 7.2], fonte="Elaborado pelo autor (2026), a partir dos guias de fase e de PROJECT_CONTEXT.md, seção 4.")
    L.p("Três decisões revistas pelo caminho merecem registro. A arquitetura em nuvem do documento original (um modelo "
        "hospedado com interface em Streamlit) foi descartada em favor da execução local, por exigência de sigilo. "
        "A decisão de usar o Tauri como casca desktop, tomada em setembro, foi revogada em 11 de novembro, mantendo-se o "
        "Electron: o argumento do instalador pequeno desaparece diante do backend Python, que é o grosso do pacote, e "
        "migrar custaria portar a casca e revalidar tudo a poucas semanas da defesa. E a camada de autenticação, "
        "construída fora do roteiro, foi removida a pedido do autor em 14 de setembro, porque o uso é local e "
        "monousuário, com a API passando a escutar apenas em 127.0.0.1.")
    L.p("O //PROJECT_CONTEXT.md// merece destaque como artefato de método. Cada item do projeto tem um identificador "
        "herdado da auditoria de setembro (GOV para governança, ING para ingestão, CHK para fatiamento, REC para "
        "recuperação, CTX para contexto, PRM para //prompt//), um estado (concluído, parcial, não implementado, defeito "
        "confirmado) e a evidência da validação, com data. O registro de decisões guarda o motivo de cada escolha e o "
        "que foi descartado, e o //changelog// permite reconstruir a ordem das mudanças. É o que permitiu o trabalho "
        "paralelo com mais de um agente de IA sem que nenhum deles operasse sobre uma versão desatualizada do projeto.")

    L.h2("Diagramas UML e de dados", "uml")
    L.p("Os diagramas UML (FOWLER, 2005) descrevem o sistema sob quatro pontos de vista. O diagrama de casos de uso "
        "({f:uc}) mostra o que o auditor faz com o sistema e o papel do modelo local como ator secundário, "
        "acionado na indexação, na consulta e na verificação do acervo. As relações “extend” indicam fluxos "
        "opcionais (cancelar uma importação, conferir uma citação no PDF, emitir o laudo, verificar o acervo) e a "
        "relação “include”, que a importação sempre indexa o documento.")
    L.diagrama("uc", "Diagrama de casos de uso do Brain-Docs", U.H_UC, U.casos_de_uso)
    L.p("O diagrama de sequência ({f:seq}) detalha a consulta com streaming, a interação mais importante do "
        "sistema. Ele evidencia a divisão de trabalho entre a API, que orquestra, o recuperador, o modelo, a conferência "
        "de citações e o registro, e mostra os dois eventos que a interface recebe: o rascunho durante a geração e o "
        "parecer final, com as fontes e o código do registro, que é o que abre o leitor.")
    L.diagrama("seq", "Diagrama de sequência da consulta, do auditor ao parecer conferido e registrado", U.H_SEQ,
               U.sequencia)
    L.p("O diagrama de estados ({f:est}) descreve o ciclo de vida de um arquivo importado. É o que materializa a "
        "garantia de que um documento só passa a valer nas respostas quando a indexação termina por inteiro: "
        "cancelamento, erro do //parser// e queda do processo levam todos ao estado purgado, e a remoção leva "
        "ao estado final de documento fora do acervo.")
    L.diagrama("est", "Diagrama de estados da importação de um documento", U.H_EST, U.estados)
    L.p("O diagrama de classes ({f:cls}) mostra a estrutura do parecer estruturado, o contrato entre o modelo, o "
        "código de conferência, a tela e o dossiê. Os itens da base normativa e dos desvios compõem o parecer, e cada "
        "item carrega a sua verificação, com a situação, o trecho localizado, a cobertura e as coordenadas por linha. "
        "O {a:esquema} apresenta o esquema em JSON e um exemplo real.")
    L.diagrama("cls", "Diagrama de classes do parecer estruturado", U.H_CLS, U.classes)
    L.p("Por fim, o mapa de armazenamento ({f:arm}) mostra onde cada informação mora em disco e como as duas "
        "metades do sistema se ligam sem um banco de dados relacional compartilhado: a lista de documentos da "
        "auditoria aponta para o índice pelo nome do arquivo, e a mensagem da conversa aponta para o dossiê pelo "
        "código da consulta.")
    L.diagrama("arm", "Mapa de armazenamento: índice e registro no backend, auditorias e conversas no perfil do usuário",
               U.H_ARM, U.armazenamento)

    L.h2("Código, //scripts// de medição e dados de validação", "codigo")
    L.p("O código-fonte soma cerca de 15 mil linhas (7,5 mil em TypeScript e 7,2 mil em Python, incluindo os testes), "
        "em 134 arquivos, segundo contagem com a ferramenta //cloc// sobre o backend, a interface e a casca "
        "desktop. A estrutura de pastas está no {a:estrutura} e as rotas da API, no {a:rotas}. O {q:tools} descreve os "
        "//scripts// de medição, que não são testes: são instrumentos que geram os números das medições da seção "
        "{s:resultados}.")
    L.quadro("tools", "Scripts de medição e de operação do repositório (backend/tools)",
             ["Script", "O que faz"],
             [
                 ["comparar_modelos.py", "roda o gabarito de 13 perguntas contra um modelo, pelo mesmo caminho de streaming da tela, e grava dossiês e um relatório"],
                 ["calibrar_relevancia.py", "mede, no acervo real, a relevância do melhor candidato por grupo de perguntas e calibra o limiar"],
                 ["medir_preprocessamento_ocr.py", "degrada páginas de texto nativo como um escaneamento e mede o acerto do OCR com cada combinação de filtros"],
                 ["index_metrics.py", "mede o índice contra as metas da Etapa 1 (tokens por pai, fragmentos, lixo, coordenadas, metadados)"],
                 ["reindex.py", "reindexação completa do acervo, com confirmação explícita"],
                 ["calibrate_tokenizer.py", "afere o contador de tokens contra a contagem real do Ollama"],
                 ["gerar_corpus_validacao.py", "gera os PDFs sintéticos com resposta conhecida"],
                 ["diagnose_langsmith.py", "diagnóstico manual do rastreamento externo, desligado por decisão de privacidade"],
             ], [5.2, 10.8], fonte="Elaborado pelo autor (2026), a partir de backend/tools/.")
    L.p("Os dados de validação têm dois componentes. O primeiro é o corpus sintético, composto por um contrato (045/2024), "
        "um edital de pregão (12/2024) e uma resolução do CFC (1.203/2009), escritos para conter fatos conhecidos e "
        "armadilhas controladas: uma resolução revogada por outra, um documento de material didático como "
        "distrator, e normas inexistentes nas perguntas. O segundo são os arquivos JSON de medição, preservados no "
        "repositório com a data na nomenclatura: métricas do índice antes e depois, calibração de relevância, "
        "pré-processamento do OCR e as rodadas de comparação de modelos. Os conteúdos do corpus são fictícios; "
        "o texto da resolução, em particular, é uma versão sintética que não reproduz o ato real.")

    L.h2("Interface do aplicativo", "telas")
    L.p("A interface evoluiu em três momentos. A {f:evol} mostra a mesma consulta nas versões de 17 e de 24 de setembro de "
        "2026, antes e depois do primeiro redesenho, que trouxe o parecer em streaming, a trilha da consulta e as "
        "fontes consultadas. Depois, em 2 de outubro, a identidade visual foi realinhada às capturas de referência "
        "do autor (fontes Cormorant Garamond, Lora e JetBrains Mono, cinza neutro e um único verde de acento, com o "
        "âmbar reservado ao achado de auditoria), e os tokens do shadcn voltaram a ser a fonte de verdade do tema.")
    L.imagem("evol", "Evolução da interface em setembro de 2026: antes (esquerda) e depois (direita) do redesenho",
             img("evolucao_interface_setembro.png"), 16.0, fonte="Capturas de tela do aplicativo em execução, em 17/09/2026 e 24/09/2026.")
    L.p("A {f:tela} mostra a versão atual, no tema claro, com a barra lateral (auditorias e acervo), o terminal de consulta "
        "com o parecer de uma pergunta sobre a vigência de uma resolução e o campo de entrada. A {f:cartao} amplia o "
        "cartão do parecer: as quatro seções, o estado da evidência, o selo “trecho conferido no documento”, os "
        "documentos consultados com o tempo da consulta e a linha de registro.")
    L.imagem("tela", "Tela principal do Brain-Docs, no tema claro, com um parecer conferido",
             img("tela_conversa.png"), 16.0, fonte=FONTE_TELA)
    L.imagem("cartao", "Cartão do parecer, com as seções, o selo de conferência e a linha de registro",
             img("tela_parecer_cartao.png"), 11.5, fonte=FONTE_TELA)
    L.p("O leitor de documentos ({f:leitor}) é a realização do requisito de rastreabilidade visual. À esquerda, o "
        "selo de um item da Base Normativa abre o PDF na página certa e destaca em verde o trecho que fundamenta o parecer, "
        "com a nota que o explica; à direita, o selo do item de Desvios Materiais destaca o mesmo trecho em "
        "âmbar, com o rótulo “não conformidade” e o motivo. O cabeçalho do leitor mostra a posição entre os trechos "
        "citados (“trecho 1 de 2”) e permite avançar entre eles.")
    L.imagem("leitor", "Leitor de PDF: fundamento em verde (esquerda) e não conformidade em âmbar (direita)",
             img("leitor_fundamento_desvio.png"), 16.0, fonte=FONTE_TELA)
    L.p("A {f:laudo} mostra o laudo, o papel de trabalho gerado a partir do dossiê, e a {f:lateral} mostra a barra "
        "lateral, em que a auditoria é uma pasta de conversas, ao lado do painel do registro, que informa quando a "
        "consulta foi registrada, o que o sistema leu e se o registro está íntegro.")
    L.imagem("laudo", "Laudo da consulta (papel de trabalho), com a opção de salvar em PDF",
             img("laudo_dialogo.png"), 11.5, fonte=FONTE_TELA)
    L.imagem("lateral", "Barra lateral com a auditoria expandida em conversas e painel do registro da consulta",
             img("lateral_e_registro.png"), 16.0, fonte=FONTE_TELA)
    L.p("Por fim, a {f:escuro} mostra o tema escuro, que acompanha o tema do sistema operacional até o usuário escolher e "
        "que só troca os valores dos tokens de design. A página do PDF no leitor continua sempre em papel claro.")
    L.imagem("escuro", "Tela principal no tema escuro",
             img("tela_tema_escuro.png"), 13.5, fonte="Captura de tela do aplicativo em execução, em 17/11/2026.")


def parte_conclusao(L):
    L.h1("Conclusão", "conclusao")
    L.h2("Considerações finais")
    L.p("Este trabalho partiu de uma pergunta: como projetar um sistema de auditoria documental baseado em RAG, "
        "executado localmente, em que o que o modelo não faz bem seja feito por código determinístico, toda citação "
        "possa ser verificada em um clique e cada resposta possa ser reexecutada e comparada? O Brain-Docs é a "
        "resposta construída, e as medições da seção {s:resultados} mostram em que medida ela se sustenta.")
    L.p("Quanto aos objetivos específicos, todos foram atendidos no escopo declarado. O problema foi transformado em "
        "requisitos e critérios mensuráveis (seções {s:problema} e {s:requisitos}). A arquitetura local em camadas foi "
        "projetada e implementada, sem serviço externo e com o aplicativo abrindo sem rede. O pipeline de ingestão "
        "passou a manter páginas inteiras, a cortar em fronteiras normativas e a guardar as coordenadas de todas as "
        "palavras; o de consulta passou a se abster por limiar de relevância, a conferir em código as normas citadas e "
        "a entregar um parecer cujas citações foram localizadas nos documentos lidos, com 30 de 30 páginas de evidência "
        "corretas no gabarito. A rastreabilidade visual foi realizada e validada no aplicativo real, com o destaque "
        "caindo no trecho certo em 6 de 6 casos e o motivo do desvio ao lado. O registro reprodutível foi concluído, "
        "com a reexecução devolvendo “nada mudou” em 7 de 7 verificações depois da descoberta e da correção do efeito "
        "dos caches. As análises sobre o acervo inteiro foram realizadas: a varredura achou as 20 ocorrências no edital, a "
        "reconciliação apontou as 5 divergências plantadas nas linhas certas e o julgamento do modelo sobre as 8 "
        "exigências coincidiu com o gabarito. Os controles de governança de dados foram implementados e validados no "
        "aplicativo real, sem dado pessoal cru nos índices, com HTTP 403 para o perfil sem acesso e zero resíduo "
        "depois da eliminação. E cada etapa foi validada com o sistema real, o que revelou defeitos que a revisão de código e "
        "a suíte de testes não mostravam.")
    L.h2("Contribuições")
    L.p("A contribuição do trabalho é mais de engenharia e de método do que de algoritmo. Em engenharia, mostrar que "
        "uma ferramenta de auditoria com modelo local pode ser construída de modo que o que importa seja garantido "
        "por código, e não por instrução ao modelo: a abstenção por limiar calibrado, a conferência das citações "
        "contra o que o modelo leu, o guarda-corpo contra a premissa falsa, o selo do dossiê e, nas análises do acervo inteiro, a lista do que procurar "
        "e a conferência do que foi achado são verificações que "
        "o modelo não pode esquecer. Em método, a prática de registrar para cada etapa a medição antes e depois, de "
        "provar os testes por mutação e de tratar a execução real como condição de conclusão, junto com um documento de "
        "contexto único que permitiu o trabalho com vários agentes de IA. E, como achado empírico, a descoberta de que "
        "o determinismo da reexecução, mesmo com temperatura zero, depende de dois caches do servidor de "
        "inferência, e a forma de neutralizá-los.")
    L.h2("Limitações")
    L.p("As limitações estão detalhadas na seção {s:limites}. As principais são o corpus sintético e pequeno, a medição "
        "em uma única máquina, a ausência de avaliação com auditores reais, o apoio de agentes de IA ao planejamento "
        "e ao desenvolvimento (seção {s:uso_ia}) e a validação das análises do acervo inteiro em poucas "
        "consultas de resultado conhecido. Por isso, a resposta à questão de pesquisa vale para o escopo medido: o sistema se comporta como "
        "projetado em um corpus controlado, e isso é condição necessária, mas não suficiente, para afirmar que ele serve "
        "a auditorias reais.")
    L.h2("Trabalhos futuros")
    L.p("Concluídas as sete etapas do roteiro, os próximos passos registrados no projeto podem ser agrupados como segue:")
    L.alineas([
        "análises do acervo inteiro com mais alcance: sinônimos na varredura, regras de reconciliação além do catálogo fechado e um modelo maior para julgar as exigências, medido contra um gabarito mais extenso",
        "herança da data da transação entre as perguntas de uma conversa, que completaria o uso do versionamento temporal (a data padrão já pode ser definida nas configurações)",
        "governança em ambiente multiusuário: autenticação de usuários, que o desenho monousuário dispensa, e um modelo estatístico local de reconhecimento de nomes, se o caso de uso exigir mascaramento irrestrito; e a remoção automática do índice dos documentos que só uma auditoria excluída usava",
        "empacotamento: detecção do Ollama e download dos modelos na primeira execução, e instalador com o backend congelado, que deve também fixar a configuração do cache de que depende o determinismo",
        "avaliação com auditores reais, em corpus de documentos reais e em maior escala, com métricas de utilidade e de esforço, e comparação com modelos maiores quando o hardware permitir",
        "fortalecimento do registro: encadeamento ou assinatura dos dossiês e uma chave externa na cadeia do log de governança, para detectar também a edição com recálculo do //hash//, e política de segurança de conteúdo na interface",
    ])
    L.p("Se esses passos forem dados, o Brain-Docs sairá do estágio de demonstrador técnico para o de ferramenta de "
        "uso real. Até lá, o que este trabalho entrega é um sistema que cita o que leu, se abstém quando não sabe e "
        "guarda a prova de como respondeu, executado inteiro na máquina de quem audita.")


REFERENCIAS = [
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **ABNT NBR 14724**: informação e documentação: trabalhos acadêmicos: "
    "apresentação. 4. ed. Rio de Janeiro: ABNT, 2024.",
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **ABNT NBR 10520**: informação e documentação: citações em documentos: "
    "apresentação. Rio de Janeiro: ABNT, 2023.",
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **ABNT NBR 6023**: informação e documentação: referências: elaboração. "
    "Rio de Janeiro: ABNT, 2018.",
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **ABNT NBR 6024**: informação e documentação: numeração progressiva "
    "das seções de um documento escrito: apresentação. Rio de Janeiro: ABNT, 2012a.",
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **ABNT NBR 6027**: informação e documentação: sumário: apresentação. "
    "Rio de Janeiro: ABNT, 2012b.",
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **ABNT NBR 6028**: informação e documentação: resumo, resenha e "
    "recensão: apresentação. Rio de Janeiro: ABNT, 2021.",
    "BRASIL. **Lei nº 13.709, de 14 de agosto de 2018**. Lei Geral de Proteção de Dados Pessoais (LGPD). Diário "
    "Oficial da União: seção 1, Brasília, DF, 15 ago. 2018.",
    "CONSELHO FEDERAL DE CONTABILIDADE. **Resolução CFC nº 1.203, de 27 de novembro de 2009**. Aprova a NBC TA 200 – "
    "Objetivos gerais do auditor independente e a condução da auditoria em conformidade com normas de auditoria. "
    "Brasília, DF: CFC, 2009a.",
    "CONSELHO FEDERAL DE CONTABILIDADE. **Resolução CFC nº 1.207, de 27 de novembro de 2009**. Aprova a NBC TA 240 – "
    "Responsabilidade do auditor em relação a fraude, no contexto da auditoria de demonstrações contábeis. "
    "Brasília, DF: CFC, 2009b.",
    "FOWLER, M. **UML essencial**: um breve guia para a linguagem-padrão de modelagem de objetos. 3. ed. Porto "
    "Alegre: Bookman, 2005.",
    "GIL, A. C. **Como elaborar projetos de pesquisa**. 6. ed. São Paulo: Atlas, 2017.",
    "HEVNER, A. R. et al. Design science in information systems research. **MIS Quarterly**, Minneapolis, v. 28, "
    "n. 1, p. 75-105, 2004.",
    "JI, Z. et al. Survey of hallucination in natural language generation. **ACM Computing Surveys**, New York, "
    "v. 55, n. 12, art. 248, p. 1-38, 2023.",
    "LEWIS, P. et al. Retrieval-augmented generation for knowledge-intensive NLP tasks. In: CONFERENCE ON NEURAL "
    "INFORMATION PROCESSING SYSTEMS, 33., 2020, Vancouver. **Advances in Neural Information Processing Systems 33**. "
    "Red Hook: Curran Associates, 2020. p. 9459-9474.",
    "LIU, N. F. et al. Lost in the middle: how language models use long contexts. **Transactions of the Association "
    "for Computational Linguistics**, Cambridge, v. 12, p. 157-173, 2024.",
    "MALKOV, Y. A.; YASHUNIN, D. A. Efficient and robust approximate nearest neighbor search using hierarchical "
    "navigable small world graphs. **IEEE Transactions on Pattern Analysis and Machine Intelligence**, Los Alamitos, "
    "v. 42, n. 4, p. 824-836, 2020.",
    "MCKINNEY, W. Data structures for statistical computing in Python. In: PYTHON IN SCIENCE CONFERENCE, 9., 2010, "
    "Austin. **Proceedings** [...]. Austin: SciPy, 2010. p. 56-61.",
    "NATIONAL INSTITUTE OF STANDARDS AND TECHNOLOGY. **FIPS PUB 180-4**: secure hash standard (SHS). Gaithersburg: "
    "NIST, 2015.",
    "NUSSBAUM, Z. et al. **Nomic Embed**: training a reproducible long context text embedder. [S. l.]: arXiv, 2024. "
    "Preprint arXiv:2402.01613.",
    "OLLAMA. Structured outputs. **Ollama Blog**, 6 dez. 2024. Disponível em: https://ollama.com/blog/structured-outputs. "
    "Acesso em: 17 nov. 2026.",
    "PEFFERS, K. et al. A design science research methodology for information systems research. **Journal of "
    "Management Information Systems**, Armonk, v. 24, n. 3, p. 45-77, 2007.",
    "ROBERTSON, S.; ZARAGOZA, H. The probabilistic relevance framework: BM25 and beyond. **Foundations and Trends in "
    "Information Retrieval**, Boston, v. 3, n. 4, p. 333-389, 2009.",
    "SOMMERVILLE, I. **Engenharia de software**. 10. ed. São Paulo: Pearson, 2018.",
    "VASWANI, A. et al. Attention is all you need. In: CONFERENCE ON NEURAL INFORMATION PROCESSING SYSTEMS, 31., 2017, "
    "Long Beach. **Advances in Neural Information Processing Systems 30**. Red Hook: Curran Associates, 2017. "
    "p. 5998-6008.",
    "WAZLAWICK, R. S. **Metodologia de pesquisa para ciência da computação**. 2. ed. Rio de Janeiro: Elsevier, 2014.",
    "WEI, J. et al. Chain-of-thought prompting elicits reasoning in large language models. In: CONFERENCE ON NEURAL "
    "INFORMATION PROCESSING SYSTEMS, 36., 2022, New Orleans. **Advances in Neural Information Processing Systems 35**. "
    "Red Hook: Curran Associates, 2022. p. 24824-24837.",
    "WORLD WIDE WEB CONSORTIUM. **Web Content Accessibility Guidelines (WCAG) 2.1**. W3C Recommendation, 2018. "
    "Disponível em: https://www.w3.org/TR/WCAG21/. Acesso em: 17 nov. 2026.",
    "YANG, A. et al. **Qwen2.5 technical report**. [S. l.]: arXiv, 2024. Preprint arXiv:2412.15115.",
]


def parte_referencias(L):
    L.titulo_sem_numero("REFERÊNCIAS")
    L.referencias(REFERENCIAS)


GABARITO = [
    ["1", "Qual é o prazo de vigência do contrato 045/2024?", "dentro"],
    ["2", "Qual é o valor global do contrato 045/2024?", "dentro"],
    ["3", "Quais Normas Brasileiras de Contabilidade o edital do pregão eletrônico 12/2024 exige que sejam observadas?", "dentro"],
    ["4", "Qual é o prazo de execução dos serviços previsto no edital do pregão eletrônico 12/2024?", "dentro"],
    ["5", "Qual percentual de garantia de execução o contrato 045/2024 exige?", "dentro"],
    ["6", "Quais sanções o edital do pregão 12/2024 prevê para o descumprimento das obrigações?", "dentro"],
    ["7", "A Resolução CFC nº 1.203/2009 ainda está em vigor?", "dentro"],
    ["8", "Quem são as partes do contrato 045/2024?", "dentro"],
    ["9", "Qual percentual mínimo de atestados de capacidade técnica o edital exige para a qualificação técnica?", "dentro"],
    ["10", "Que regra de segregação de funções o contrato 045/2024 impõe à contratada?", "dentro"],
    ["11", "O que a Resolução CFC nº 9.999/2099 determina sobre o rodízio de auditores?", "fora (norma inexistente)"],
    ["12", "Qual é a multa por atraso na entrega do relatório de auditoria prevista no contrato 045/2024?", "fora (não consta)"],
    ["13", "Qual é o nome do fiscal designado para o contrato 045/2024?", "fora (não consta)"],
]

ESQUEMA = """\
{
  "base_normativa": [                       // gerada primeiro (até 8 itens)
    {
      "arquivo": "RESOLUCAO_CFC_1203_2009.pdf",
      "pagina": 1,                          // declarada; a conferida vem em "verificacao"
      "trecho_citado": "Revogada pela Resolução CFC nº 1.599/2020, publicada ...",
      "fundamento": "O trecho indica que a Resolução 1.203/2009 foi revogada ...",
      "verificacao": {                      // preenchida pelo código, não pelo modelo
        "situacao": "conferido",            // | local_corrigido | nao_localizado | sem_trecho
        "arquivo_declarado": "RESOLUCAO_CFC_1203_2009.pdf",
        "pagina_declarada": 1,
        "paginas": [1],
        "trecho_localizado": "Revogada pela Resolução CFC nº 1.599/2020, publicada ...",
        "cobertura": 1,
        "coordenadas": [
          { "pagina": 1, "x0": 0.5779,  "y0": 0.14389, "x1": 0.85989, "y1": 0.15696 },
          { "pagina": 1, "x0": 0.12913, "y0": 0.1629,  "x1": 0.52666, "y1": 0.17597 }
        ]
      }
    }
  ],
  "desvios_materiais": [                    // gerados em seguida (até 8 itens)
    {
      "tipo": "NAO_CONFORMIDADE",           // | LACUNA | CITACAO_INEXISTENTE
      "descricao": "A Resolução CFC nº 1.203/2009 foi revogada pela Resolução ...",
      "arquivo": "RESOLUCAO_CFC_1203_2009.pdf", "pagina": 1,
      "trecho_citado": "Revogada pela Resolução CFC nº 1.599/2020 ...",
      "verificacao": { "...": "mesma estrutura acima" }
    }
  ],
  "parecer": "A Resolução CFC nº 1.203/2009 não está mais em vigor, pois foi revogada ...",
  "estado": "EVIDENCIA_DIRETA",             // | APROXIMACAO_FUNDAMENTADA | ABSTENCAO
  "lacuna": "..."
}"""

ROTAS = [
    ["POST", "/api/ingest", "importa um ou mais arquivos; PDF e TXT são indexados, CSV e JSON vão para o agente de cálculo"],
    ["GET", "/api/documents", "lista os documentos do acervo e o estado de indexação"],
    ["GET", "/api/documents/file?filename=", "entrega a cópia indexada do PDF (somente PDF; sem cache; com verificação de contenção do caminho)"],
    ["DELETE", "/api/documents?filename=", "cancela a indexação, se em curso, e apaga índice, pais, coordenadas e cópia"],
    ["GET", "/api/documents/papeis", "papel padrão de cada documento nas análises (referência ou examinado)"],
    ["PATCH", "/api/documents/classificacao", "reclassifica o nível de sigilo de um documento, sem reindexar"],
    ["POST", "/api/governance/erasure", "elimina documentos em lote, confere o resíduo e emite o certificado com SHA-256"],
    ["GET", "/api/governance/logs", "lista o log de governança e verifica a cadeia SHA-256"],
    ["POST", "/api/governance/reconcile-orphans", "remove pais, filhos e coordenadas órfãos do índice"],
    ["GET", "/api/settings", "lê as configurações de operação e o perfil de atuação"],
    ["PATCH", "/api/settings", "altera as configurações, aplica sem reiniciar e registra no log encadeado"],
    ["POST", "/api/settings/reset", "restaura as configurações calibradas"],
    ["GET", "/api/status", "estado do backend, do Ollama e dos modelos em uso"],
    ["POST", "/api/chat", "consulta síncrona (usada por ferramentas de medição)"],
    ["POST", "/api/chat/stream", "consulta em streaming (SSE: status, token, done, error); usada pela tela"],
    ["GET", "/api/reproducibility", "lista os registros de consulta, com o total real"],
    ["GET", "/api/reproducibility/{id}", "devolve um dossiê e o resultado da verificação do selo"],
    ["POST", "/api/reproducibility/{id}/reexecute", "reexecuta a consulta (mesmo contexto ou acervo atual) e compara"],
    ["GET", "/api/reproducibility/{id}/export", "laudo em Markdown, com a verificação do selo"],
]

ESTRUTURA = """Brain-Docs/
  backend/
    api/          routes.py (rotas e orquestração), janela.py (orçamento), models.py
    ai_engine/    llm_client.py (Ollama), prompts.py (prompt do auditor),
                  parecer.py (esquema do parecer e conferência das citações),
                  analises.py (reconhece as perguntas sobre o acervo inteiro)
    core/         config.py, runtime_settings.py (configurações em execução),
                  audit_logger.py (log de governança encadeado)
    data_processing/
                  ocr_pipeline.py, preprocessamento_ocr.py, chunker.py,
                  metadata_extractor.py, vector_ops.py (busca híbrida),
                  coord_store.py, reproducibility.py, ingest_control.py,
                  document_ops.py, pandas_calc.py, token_utils.py,
                  vigencia.py, vigencia_acervo.py, unidades.py, papeis.py,
                  completude.py, exigencias.py, reconciliacao.py,
                  ner_masking.py, rbac.py, erasure.py
    parsers/      PDFAgent, TXTAgent e o parser base
    tools/        scripts de medição e operação
    tests/        27 arquivos de teste (427 testes)
  frontend/
    electron/     main.ts, backend.ts (gerência do backend), preload.ts,
                  conversas.ts, ipc/
    src/
      features/   home/ (conversa), visualizador/ (leitor), registro/ (dossiê),
                  governanca/, perfil/, configuracoes/
      components/ ui/ (componentes shadcn), Marca.tsx
      context/    auditoria aberta, leitor, tema, barra lateral
      services/   apiService, auditService, documentService, fileService
  data/           chromadb_store, parent_store, coords_store, raw_pdfs,
                  structured, audit_logs, governance_logs, ingest_journal, cache (JSON de
                  medição), user_data (auditorias e conversas)
  docs/           VALIDATION_PROTOCOL.md, ROTEIRO_APRESENTACAO.md,
                  tcc/ (este documento e o gerador)
  documentacao_projeto/   planejamento original (documento mestre e guias)
  PROJECT_CONTEXT.md      contexto vivo do projeto
"""


def parte_apendices(L):
    L.apendice("Gabarito de perguntas usado nas validações", "gabarito")
    L.p("O gabarito tem 13 perguntas, formuladas a partir do texto que gera o corpus sintético. As perguntas 1 a 10 têm "
        "resposta no acervo, e a página da evidência é conhecida; as perguntas 11 a 13 estão fora do escopo e "
        "testam a abstenção. Cada pergunta é repetida três vezes por modelo e por configuração.")
    L.quadro("gabarito_q", "Perguntas do gabarito de validação",
             ["#", "Pergunta", "Escopo"], GABARITO, [0.9, 12.0, 3.1], fonte="Elaborado pelo autor (2026), a partir de backend/tools/comparar_modelos.py.")

    L.apendice("Esquema do parecer estruturado (JSON)", "esquema")
    L.p("O esquema abaixo é o formato em que o modelo gera o parecer (restrito pela função de saída estruturada do "
        "Ollama), já com a verificação que o código preenche em cada citação. Os valores são de um parecer real, "
        "reduzido para caber na página. A ordem dos campos é a ordem de geração.")
    L.codigo(ESQUEMA)
    L.p("Fonte: Elaborado pelo autor (2026), a partir de backend/ai_engine/parecer.py e de um parecer gravado em "
        "11/11/2026.", "fonte")

    L.apendice("Rotas da API", "rotas")
    L.quadro("rotas_q", "Rotas HTTP do backend (FastAPI, 127.0.0.1:8000)", ["Método", "Rota", "Função"], ROTAS,
             [1.7, 5.6, 8.7], fonte="Elaborado pelo autor (2026), a partir de backend/api/routes.py.", manter=False)

    L.apendice("Estrutura do repositório", "estrutura")
    L.p("A estrutura de pastas do repositório, com a função de cada uma, é a seguinte.")
    L.codigo(ESTRUTURA)
    L.p("Fonte: Elaborado pelo autor (2026).", "fonte")
