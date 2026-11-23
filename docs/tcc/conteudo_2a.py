# -*- coding: utf-8 -*-
"""Desenvolvimento, parte 1: metodologia, referencial técnico e requisitos."""
import diag_graficos as G


def parte_metodologia(L):
    L.h1("Desenvolvimento", "desenv")
    L.p("Esta seção descreve como o Brain-Docs foi construído e avaliado. Ela começa pela metodologia, que explica o "
        "tipo de pesquisa, os ciclos de desenvolvimento e o protocolo de validação; segue com o referencial técnico "
        "e os requisitos; detalha a arquitetura e a implementação; e termina com os resultados medidos, os defeitos "
        "encontrados no caminho e as limitações do trabalho.")

    L.h2("Metodologia", "metodologia")
    L.h3("Natureza da pesquisa")
    L.p("O trabalho é uma pesquisa aplicada, de abordagem mista: quantitativa nas medições de índice, de precisão e de "
        "desempenho, e qualitativa na análise dos defeitos e das decisões de projeto (GIL, 2017). O método adotado é "
        "a //Design Science Research// (DSR), em que um artefato é construído para resolver um problema relevante e "
        "avaliado com rigor contra critérios definidos de antemão (HEVNER et al., 2004). O fio condutor é o processo "
        "de seis atividades proposto por Peffers et al. (2007), mostrado no {q:dsr} com a indicação de onde cada "
        "atividade aparece neste texto.")
    L.quadro("dsr", "Atividades da Design Science Research e sua correspondência neste trabalho",
             ["Atividade (PEFFERS et al., 2007)", "No Brain-Docs", "Onde"],
             [
                 ["1. Identificar o problema e motivar", "falhas do uso ingênuo de LLM em auditoria; sigilo dos dados", "seção {s:problema}"],
                 ["2. Definir os objetivos da solução", "cinco diferenciais, requisito de rastreabilidade visual e critérios de aceite mensuráveis", "seções {s:problema} e {s:requisitos}"],
                 ["3. Projetar e desenvolver", "arquitetura local em camadas; pipelines de ingestão e de consulta; parecer conferido; dossiê; leitor", "seção {s:arquitetura}"],
                 ["4. Demonstrar", "uso do aplicativo real com o acervo sintético; capturas de tela", "seção {s:artefatos}"],
                 ["5. Avaliar", "medições antes e depois de cada etapa, gabarito de perguntas, testes e mutações", "seção {s:resultados}"],
                 ["6. Comunicar", "este trabalho; documento de contexto do projeto; protocolo de validação", "seções {s:artefatos} e {s:conclusao}"],
             ], [5.0, 7.6, 3.4], fonte="Elaborado pelo autor (2026), adaptado de Peffers et al. (2007).")
    L.p("Wazlawick (2014) observa que desenvolver um produto não é, por si, pesquisa: o que a torna pesquisa é a "
        "avaliação explícita do artefato frente a critérios declarados. Essa observação orientou uma decisão "
        "recorrente do projeto: registrar, para cada etapa, o que foi medido antes, o que foi medido depois e como a "
        "medição foi feita, em vez de apenas descrever o que foi implementado.")

    L.h3("Ciclos de desenvolvimento e cronograma", "ciclos")
    L.p("O repositório registra 38 //commits// entre 5 de março e 23 de novembro de 2026. A {f:tempo} agrupa o "
        "trabalho em fases. Entre março e junho foi construído o núcleo: indexação com recuperação de documento-pai, "
        "banco vetorial, //embeddings// locais, agentes separados por responsabilidade, histórico de conversa e "
        "roteamento entre busca documental e cálculo. Em agosto, a execução em contêineres foi arquivada em favor da "
        "execução nativa, e o OCR híbrido por página foi corrigido.")
    L.diagrama("tempo", "Fases do projeto, de março a novembro de 2026, e os 38 commits do repositório", G.H_TEMPO,
               G.linha_do_tempo, fonte="Elaborado pelo autor (2026), a partir do histórico do repositório e de PROJECT_CONTEXT.md, seção 8.")
    L.p("A virada metodológica aconteceu em 4 e 5 de setembro de 2026. Uma auditoria estática do pipeline contra a "
        "documentação de planejamento mostrou que o sistema, como estava, não se distinguia de um RAG genérico, e "
        "que várias garantias do planejamento não existiam no código. Dessa constatação saíram a contenção das falhas "
        "mais graves (a “Onda 0”), os cinco diferenciais do {q:dif} e um roteiro de etapas ordenadas por dependência "
        "técnica, resumido no {q:etapas}. A ordem importa: a rastreabilidade visual depende de coordenadas "
        "capturadas na ingestão e de saída estruturada do modelo, e ambas mudam o formato do índice e do parecer, "
        "então foram agrupadas para que o acervo fosse reindexado uma única vez.")
    L.quadro("etapas", "Roteiro de etapas, datas de validação e evidência principal",
             ["Etapa", "Conteúdo", "Validada em", "Evidência principal"],
             [
                 ["Onda 0", "contenção: tracing externo desligado, segredo fora do código, CORS restrito, truncagem de documentos removida, prompt do auditor ligado ao fluxo", "05/09 e 06/09", "120 de 120 páginas de um PDF sintético indexadas; resposta com as 4 seções"],
                 ["1", "índice: cosseno, pais de 1.500 a 2.000 tokens, cortes normativos, prefixos de embedding, metadados, vigência, coordenadas", "10/09 e 11/09", "mediana de 217 para 1.505 tokens; 47 de 48 pais idênticos ao reindexar sob outra versão do Python"],
                 ["2", "dossiê de reprodutibilidade: selo, laudo, reexecução; tela do registro", "13/10 e 04/11", "“Nada mudou” em 7 de 7 verificações no app real"],
                 ["3", "precisão factual: limiar de relevância, estados da evidência, saída em JSON, orçamento da janela, pré-processamento do OCR", "10/11", "página da evidência certa em 30 de 30; 21 citações corrigidas pelo sistema"],
                 ["4", "rastreabilidade visual: leitor de PDF, destaque e motivo do desvio", "11/11", "destaque certo em 6 de 6 trechos; leitor abre sozinho nas 3 consultas digitadas"],
                 ["REC-9 e pastas", "cada auditoria consulta só o próprio acervo; auditorias como pastas de conversas", "11/11", "contaminação por documentos de fora eliminada; 21 de 21 conferências de interface"],
                 ["Vigência e norma fora do acervo", "diferencial 2: situação de cada norma calculada contra a data da transação, com a norma revogada apontada como desvio; norma citada no fundamento e ausente da auditoria (parte do diferencial 5)", "17/11 e 18/11", "7 de 7 cenários ao vivo em cada um; revogação destacada no PDF com o trecho conferido"],
                 ["5 e 6", "análises do acervo inteiro: completude (varredura), exigências não evidenciadas e reconciliação de planilha e de documento (diferenciais 1, 4 e 5)", "21/11 e 22/11", "estrutura 7 de 7 ao vivo; julgamento do modelo 8 de 8 contra o gabarito; 21 de 21 mutações pegas; 387 testes"],
                 ["7", "governança: pseudonimização, acesso por perfil, eliminação sob demanda, log encadeado, índice em memória, órfãos e higiene da ingestão", "22/11", "nenhum dado pessoal cru nos índices; perfil sem acesso recebe HTTP 403; zero resíduo após eliminar; 9 de 9 mutações pegas; 421 testes"],
                 ["Trilho paralelo", "Electron, backend gerenciado, remoção e cancelamento de importação, tema escuro, importação em lote", "16/09 a 08/10", "sem processo órfão ao fechar; índice sem resíduo após cancelar ou remover"],
             ], [1.9, 6.2, 2.1, 5.8], fonte="Elaborado pelo autor (2026), a partir de PROJECT_CONTEXT.md, seções 3 e 5.")
    L.p("Depois da Etapa 4, o roteiro foi fechado em onze dias. O versionamento temporal e a norma citada fora do "
        "acervo vieram em 17 e 18 de novembro, as análises do acervo inteiro (Etapas 5 e 6) em 21 e 22, e a governança "
        "de dados (Etapa 7) em 22 de novembro. A Etapa 7 era a única que não bloqueava nenhum diferencial nem o "
        "requisito visual, e por isso a primeira a ser cortada se o prazo de novembro apertasse; acabou cabendo no "
        "prazo.")

    L.h3("Protocolo de validação", "protocolo")
    L.p("O princípio central do projeto, escrito em seu protocolo de validação, é que a revisão estática de código "
        "nunca basta para declarar algo concluído. O motivo é documentado: um defeito do agente de cálculo passou por "
        "revisão de código, verificação de sintaxe e pela suíte de testes sem ser detectado, e só apareceu ao rodar o "
        "sistema de ponta a ponta com o modelo real. A suíte mockava exatamente a função que quebrava. Por isso toda "
        "etapa exige pelo menos uma execução real, com o modelo real e dados reais, antes de ser registrada como "
        "concluída.")
    L.p("O protocolo é um //checklist// em seis passos, aplicado conforme o tipo de mudança:")
    L.alineas([
        "verificação estática: o código compila, os tipos conferem e uma busca textual confirma que o comportamento removido de fato saiu",
        "regressão automatizada: a suíte completa roda antes e depois, e toda falha nova é investigada como regressão real ou teste desatualizado",
        "execução real: Ollama ativo, servidor de verdade e o cenário exato que a mudança pretende corrigir, lendo a resposta e as fontes, não só o código de status",
        "caminho feliz e caminho de falha: um sistema de auditoria só está validado se também se comporta bem na ausência de certeza (abstenção, recusa, erro)",
        "limpeza: remover dados de teste e conferir que portas e processos foram liberados",
        "atualização do documento de contexto no mesmo momento em que a etapa é fechada",
    ])
    L.p("Duas técnicas completam o protocolo. A primeira é a //mutação deliberada//: para provar que um teste novo pega "
        "o defeito que deveria pegar, retira-se a correção do código e confere-se que o teste falha. Em um caso (o "
        "selo do dossiê com um campo novo), a mutação escapou na primeira tentativa, e isso revelou que o teste "
        "gravava o registro “antigo” com o código novo; o teste foi refeito. A segunda técnica é a //medição antes e "
        "depois// por //script// sobre o acervo real, com os dados brutos preservados em arquivos JSON, em vez de "
        "conferência “de olho”.")

    L.h3("Uso de inteligência artificial no planejamento e no desenvolvimento", "uso_ia")
    L.p("Em atendimento ao pedido da banca por transparência, declara-se que o trabalho contou com o apoio de agentes "
        "de inteligência artificial (IA) generativa em duas frentes: o planejamento e o desenvolvimento do Brain-Docs. "
        "Foram usados, em paralelo, o Claude Code (Anthropic) e o Antigravity com modelos Gemini (Google). Os agentes "
        "atuaram sob a direção dos autores, que definiram o problema, o escopo e os critérios de aceite, e que "
        "aceitaram, corrigiram ou descartaram o que os agentes propuseram. O {q:uso_ia}, adiante, separa o que "
        "coube a cada parte.")
    L.p("A IA não é autora deste trabalho. Os autores respondem pelo conteúdo, pelas decisões e por eventuais erros, "
        "e os números citados vêm das medições registradas no documento de contexto, e não de estimativas dos "
        "agentes. A declaração trata da IA como ferramenta de construção. O modelo qwen2.5:7b, servido pelo Ollama, é "
        "outra coisa: um componente do produto, descrito na seção {s:arquitetura}, e não um instrumento de elaboração "
        "do trabalho.")
    L.p("Esse modo de trabalho cria um risco específico: agentes diferentes podem operar sobre versões diferentes da "
        "realidade do projeto, ou declarar concluído o que não foi executado. Dois mecanismos mitigam o risco. O "
        "primeiro é um documento de contexto único, o //PROJECT_CONTEXT.md//, que descreve o que o sistema deveria "
        "ser, o que ele é (com evidência de teste real, não suposição) e o que falta, e que deve ser atualizado na "
        "mesma sessão de qualquer mudança relevante. O segundo é o protocolo de validação acima, que torna a "
        "execução real condição para registrar um item como concluído. Os defeitos que só a execução real revelou, "
        "descritos na seção {s:defeitos}, são a evidência de que o segundo mecanismo funcionou.")
    L.quadro("uso_ia", "Uso de IA generativa neste trabalho e responsabilidade dos autores",
             ["Atividade", "Apoio dos agentes de IA", "Papel dos autores"],
             [
                 ["Planejamento", "auditoria estática do pipeline contra a documentação de planejamento; proposta do roteiro de etapas, ordenadas por dependência técnica, e dos cinco diferenciais; organização dos itens por identificador no documento de contexto",
                  "definição do problema, do escopo e dos critérios de aceite; decisão sobre o que entra, o que sai e em que ordem (por exemplo, a remoção da camada de autenticação, pedida pelo autor em 14/09/2026)"],
                 ["Desenvolvimento", "escrita de código do servidor e da interface, de testes automatizados e de //scripts// de validação",
                  "direção técnica, escolha das tecnologias, revisão e aceitação de cada entrega"],
                 ["Validação", "execução dos roteiros de validação em acervo isolado e registro das medições",
                  "elaboração do gabarito, definição de quando uma etapa está concluída e leitura das respostas além do corretor automático"],
                 ["Redação deste texto", "rascunho do texto e do gerador do PDF, a partir do documento de contexto do projeto",
                  "revisão, aprovação e responsabilidade pelo conteúdo"],
             ], [3.0, 6.7, 6.3],
             fonte="Elaborado pelo autor (2026), a partir de PROJECT_CONTEXT.md, seção 8, e de CLAUDE.md e AGENTS.md.")
    L.p("O uso é rastreável no próprio repositório: o //changelog// do documento de contexto registra, por data, o "
        "que cada sessão alterou e como foi validado; os arquivos //CLAUDE.md// e //AGENTS.md// guardam as "
        "instruções dadas aos agentes; e parte dos //commits// traz a coautoria do agente no campo //Co-Authored-By//. "
        "Como o mesmo grupo que dirigiu os agentes avaliou o resultado, o fato é também tratado como limitação, na "
        "seção {s:limites}.")

    L.h3("Ambiente de desenvolvimento e de execução")
    L.p("Todas as medições foram feitas em um único notebook com Windows 11, GPU NVIDIA RTX 5050 Laptop de 8 GB de "
        "VRAM e o autor usando a máquina para outras tarefas, o que influenciou os tempos (seção {s:limites}). O "
        "runtime do backend é o Python 3.12, padronizado em 11 de setembro de 2026 em substituição ao 3.14, que emitia "
        "avisos de incompatibilidade com a camada legada do Pydantic usada por bibliotecas de IA. A interface roda "
        "sobre Node.js e Electron. O modelo de linguagem é o qwen2.5:7b e o modelo de //embeddings// é o "
        "nomic-embed-text, ambos servidos pelo Ollama na própria máquina.")


def parte_referencial(L):
    L.h2("Referencial técnico", "referencial")
    L.p("Esta subseção apresenta, de forma breve, os conceitos que sustentam as decisões de projeto descritas adiante.")
    L.h3("RAG e recuperação de documento-pai")
    L.p("Em um sistema RAG, o texto dos documentos é dividido em trechos, cada trecho é convertido em um vetor "
        "numérico (//embedding//) e armazenado em um índice; dada uma pergunta, o sistema recupera os trechos mais "
        "próximos e os entrega ao modelo como contexto (LEWIS et al., 2020). Em relação a treinar o modelo com os "
        "documentos, a abordagem tem vantagens para auditoria: atualiza-se apenas reindexando, é possível citar o "
        "arquivo e a página e nada exige enviar o acervo a terceiros.")
    L.p("O tamanho do trecho é o ponto delicado. Trechos pequenos geram vetores focados, que a busca encontra melhor, "
        "mas perdem o contexto ao redor; trechos grandes preservam o contexto, mas diluem o vetor. A técnica de "
        "recuperação de documento-pai (//Parent Document Retrieval//, PDR), disponível na biblioteca LangChain, "
        "resolve o dilema indexando dois níveis: os trechos pequenos (filhos) são o que a busca encontra, e o bloco "
        "maior ao qual cada filho pertence (o pai) é o que o modelo lê. A {f:pdr}, adiante, ilustra o mecanismo. "
        "Para documentos jurídicos o ganho é direto, porque uma cláusula costuma só fazer sentido junto da "
        "disposição que a rege.")
    L.h3("Embeddings, cosseno e busca lexical")
    L.p("A proximidade entre vetores pode ser medida por distância euclidiana (L2) ou pelo cosseno do ângulo entre "
        "eles. A L2 depende da magnitude do vetor, que acompanha o tamanho do trecho; o cosseno a ignora e é a "
        "métrica com a qual modelos de //embedding// de texto costumam ser treinados. O nomic-embed-text, usado no "
        "projeto, é um modelo aberto de //embeddings// de contexto longo (NUSSBAUM et al., 2024) que exige prefixos de "
        "tarefa (//search_document:// ao indexar, //search_query:// ao consultar). A busca aproximada de vizinhos no "
        "ChromaDB usa um índice de grafos hierárquicos (HNSW) (MALKOV; YASHUNIN, 2020).")
    L.p("A busca vetorial encontra por sentido, mas é fraca com termos exatos, como números de norma e siglas. A "
        "função de ranqueamento lexical BM25 (ROBERTSON; ZARAGOZA, 2009) complementa: pontua os trechos pela "
        "frequência do termo, ponderada pela raridade dele no acervo. Combinar as duas é a prática comum, e o projeto "
        "a segue, mas com uma particularidade: a combinação não serve apenas para ordenar, ela alimenta uma medida "
        "de relevância com limiar, descrita na seção {s:consulta}.")
    L.h3("OCR e geometria do texto")
    L.p("Páginas digitalizadas não têm texto: o OCR o reconhece a partir da imagem. O projeto usa o docTR, que roda "
        "localmente e devolve, além do texto, a geometria de cada palavra. Para páginas com texto nativo, a "
        "extração com o pdfplumber devolve também a caixa de cada palavra. A geometria é o que permite, mais tarde, "
        "destacar o trecho exato no PDF.")
    L.h3("Saída estruturada e guarda-corpos determinísticos")
    L.p("Instruir o modelo, em prosa, a seguir um formato ou uma regra não garante que ele obedeça. A geração "
        "restrita por esquema, em que o servidor limita os tokens aceitos àqueles que mantêm a saída válida segundo "
        "um esquema JSON (OLLAMA, 2024), torna o formato válido por construção. Já as regras de conteúdo, como “não "
        "afirme o que não está no contexto”, são mais confiáveis quando verificadas por código antes e depois da "
        "chamada ao modelo: é o que o projeto chama de //guarda-corpo determinístico//. O //prompt// do auditor usa, "
        "ainda, a técnica de induzir o raciocínio em etapas (WEI et al., 2022): extrair a regra, contrastar com o "
        "fato e só então concluir.")
    L.h3("Reprodutibilidade e integridade")
    L.p("Com temperatura zero, a geração de um modelo é, em princípio, determinística. Na prática, depende de estado "
        "do ambiente de execução, como caches e divisão do modelo entre GPU e CPU, e esse ponto foi tratado "
        "empiricamente no projeto (seção {s:repro}). Para provar que um registro não foi alterado depois de gravado, "
        "usa-se uma função de //hash// criptográfica, o SHA-256 (NATIONAL INSTITUTE OF STANDARDS AND TECHNOLOGY, "
        "2015), calculada sobre o conteúdo do registro.")
    L.h3("Cálculo determinístico e ceticismo profissional")
    L.p("O cálculo sobre planilhas é delegado a código Pandas (MCKINNEY, 2010), em que o modelo apenas escreve o "
        "comando e o interpretador executa a conta. A postura do auditor, por sua vez, vem da norma de auditoria: "
        "ceticismo profissional, evidência suficiente e apropriada e a proibição de presumir conformidade sem "
        "evidência (CONSELHO FEDERAL DE CONTABILIDADE, 2009a, 2009b). Essa postura é transcrita no //prompt// do "
        "sistema e reforçada por regras em código.")
    L.p("Dois riscos de uso dos modelos orientam o projeto. O primeiro é a alucinação (JI et al., 2023), tratada pela "
        "combinação de abstenção, conferência de citações e guarda-corpos. O segundo é o uso irregular de contextos "
        "longos (LIU et al., 2024), tratado de duas maneiras: o contexto entregue ao modelo contém só os trechos "
        "pertinentes (mediana de 3, nas validações) e o orçamento da janela é contado a cada consulta.")


def parte_requisitos(L):
    L.h2("Requisitos", "requisitos")
    L.p("Os requisitos foram levantados a partir do problema, do planejamento original e das decisões tomadas ao "
        "longo das etapas, e seguem a distinção usual entre funcionais e não funcionais (SOMMERVILLE, 2018). O "
        "{q:rf} lista os requisitos funcionais e o {q:rnf}, os não funcionais, com a seção em que cada grupo é "
        "atendido.")
    L.quadro("rf", "Requisitos funcionais",
             ["ID", "Requisito"],
             [
                 ["RF1", "Importar PDF (nativo e escaneado), TXT, CSV e JSON, em fila, com cancelamento a qualquer momento"],
                 ["RF2", "Indexar PDF e TXT com recuperação de documento-pai, metadados de auditoria e coordenadas das palavras"],
                 ["RF3", "Calcular sobre planilhas por código determinístico, nunca pelo modelo"],
                 ["RF4", "Rotear cada pergunta entre busca documental, cálculo ou ambos"],
                 ["RF5", "Recuperar apenas trechos pertinentes e se abster quando o acervo não sustenta a resposta"],
                 ["RF6", "Responder em quatro seções (Parecer, Base Normativa, Desvios Materiais, Relação de Evidências), com citações conferidas"],
                 ["RF7", "Abrir o PDF na página citada, destacar o trecho exato e mostrar o motivo do desvio ao lado"],
                 ["RF8", "Registrar cada consulta em dossiê selado, emitir laudo em PDF e verificar se o acervo mudou"],
                 ["RF9", "Organizar o trabalho em auditorias e conversas; cada auditoria consulta só o próprio acervo"],
                 ["RF10", "Remover um documento e cancelar uma importação sem deixar resíduo no índice"],
                 ["RF11", "Responder a perguntas que pedem o acervo inteiro: varredura completa de um tema, exigências da norma não evidenciadas no documento examinado e reconciliação de planilhas e de documentos"],
                 ["RF12", "Pseudonimizar dados pessoais antes de indexar, restringir o acesso aos documentos por perfil, eliminar documentos sob demanda com certificado e registrar os eventos em log encadeado"],
                 ["RF13", "Definir o perfil do auditor e os parâmetros de operação (modelo, rigor da relevância, ingestão, interface) sem editar arquivos"],
             ], [1.4, 14.6], fonte="Elaborado pelo autor (2026).")
    L.quadro("rnf", "Requisitos não funcionais",
             ["ID", "Requisito", "Como é atendido"],
             [
                 ["RNF1", "Privacidade: nenhum dado sai da máquina", "modelos locais; API só em 127.0.0.1; fontes e leitor de PDF empacotados, sem requisição externa; dados pessoais pseudonimizados antes do índice"],
                 ["RNF2", "Precisão sobre criatividade", "temperatura zero; abstenção; guarda-corpos em código; teto de geração com aviso de resposta cortada"],
                 ["RNF3", "Desempenho aceitável em GPU de 8 GB", "contexto de 16.384 tokens medido; modelo de 7 bilhões de parâmetros; etapas e tempos visíveis na tela"],
                 ["RNF4", "Integridade do índice", "importação tudo ou nada; diário de indexação; ocultação do arquivo em indexação"],
                 ["RNF5", "Legibilidade e acessibilidade", "contraste de texto de pelo menos 4,5:1 (WORLD WIDE WEB CONSORTIUM, 2018); tema claro e escuro; atalhos de teclado"],
                 ["RNF6", "Testabilidade", "suíte pytest e validação real a cada etapa"],
                 ["RNF7", "Portabilidade", "Windows desktop; instalador ainda não construído"],
             ], [1.5, 5.2, 9.3], fonte="Elaborado pelo autor (2026).")
