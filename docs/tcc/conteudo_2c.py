# -*- coding: utf-8 -*-
"""Desenvolvimento, parte 3: validação e resultados, defeitos e lições, limitações."""
import diag_graficos as G

FONTE_PC = "Elaborado pelo autor (2026), com dados de PROJECT_CONTEXT.md e dos arquivos de medição em data/cache/."


def parte_resultados(L):
    L.h2("Validação e resultados", "resultados")
    L.p("Esta subseção reúne as medições feitas ao longo das etapas. Todas foram executadas com o sistema real "
        "(Ollama, servidor e, quando pertinente, o aplicativo Electron dirigido por script), em um acervo sintético "
        "com gabarito conhecido e em material didático. Os dados brutos ficaram preservados em arquivos JSON no "
        "repositório. Onde a medição tem uma ressalva, a ressalva vem junto do número.")

    L.h3("Índice: tamanho dos trechos, qualidade e estabilidade", "indice")
    L.p("A migração do índice (Etapa 1) foi medida antes e depois com um //script// próprio, conforme o protocolo. A "
        "{t:ind} e o {g:ind} mostram o resultado. A mediana do bloco-pai passou de 217 para 1.505 tokens, e os "
        "fragmentos degenerados (restos como “FIM” ou “REFERÊNCIAS” indexados como documentos) caíram de 14,1% a zero. O "
        "lixo tipográfico desapareceu por outra via: a troca da extração nativa do //pypdf// para o pdfplumber, que "
        "decodifica corretamente glifos que o primeiro devolvia como nomes internos de fonte. E todas as páginas "
        "passaram a ter as caixas de suas palavras capturadas, pré-requisito do leitor.")
    L.tabela("ind", "Índice antes e depois da Etapa 1 (reindexação completa)",
             ["Métrica", "Antes", "Depois"],
             [
                 ["Métrica de similaridade do índice", "L2 (padrão)", "cosseno"],
                 ["Documentos-pai", "327", "48"],
                 ["Tokens por pai (mediana)", "217", "1.505"],
                 ["Tokens por pai (máximo)", "1.010", "1.927"],
                 ["Pais dentro da faixa de 1.500 a 2.000 tokens", "0 de 327", "25 de 48"],
                 ["Fragmentos degenerados", "14,1%", "0,0%"],
                 ["Documentos com lixo tipográfico (> 2%)", "13,8%", "0,0%"],
                 ["Pais com coordenadas capturadas", "0,0%", "100,0%"],
                 ["Valores distintos de tipo de documento / jurisdição", "1 / 1 (constantes)", "4 / 3"],
             ], [8.4, 3.8, 3.8], alinhar=["l", "c", "c"], fonte=FONTE_PC,
             nota="o índice cobre 4 documentos de referência, 48 pais e 107 páginas.")
    L.diagrama("ind", "Principais medidas do índice antes e depois da reindexação", G.H_GIND, G.g_indice, tipo="g",
               fonte=FONTE_PC)
    L.p("O resultado “25 de 48 pais na faixa-alvo”, e não 48 de 48, é um limite do material: as páginas são blocos "
        "inteiros que nem sempre cabem na faixa, mas nenhum pai ficou acima do limite superior. A estabilidade do "
        "pipeline foi testada quando o runtime mudou do Python 3.14 para o 3.12: o acervo foi reindexado do zero e os "
        "pais comparados byte a byte. 47 dos 48 saíram idênticos; o 48º difere em dois caracteres e é justamente o que "
        "contém as duas páginas que passam pelo OCR. Essa medição foi o que deu garantia real, porque a suíte de testes "
        "passou igual antes e depois e não detectou nem a ausência de uma dependência (seção {s:defeitos}).")

    L.h3("Escolha do modelo de linguagem", "modelo")
    L.p("A troca do //llama3.1:8b// pelo //qwen2.5:7b// foi decidida por medição no pipeline real, pelo mesmo caminho de "
        "streaming que a tela usa. O gabarito tem 13 perguntas com resposta conhecida, extraídas do texto que gera o "
        "corpus sintético: 10 dentro do escopo e 3 fora (para testar a abstenção), cada uma repetida três vezes por "
        "modelo, totalizando 39 respostas ({a:gabarito}). A página verdadeira de cada fato foi extraída dos PDFs, e as "
        "respostas foram lidas além do corretor automático. O {g:mod} resume o resultado.")
    L.diagrama("mod", "Comparação de modelos no gabarito de 13 perguntas × 3 repetições", G.H_GMOD, G.g_modelos,
               tipo="g", fonte=FONTE_PC,
               nota="a configuração final do qwen2.5:7b inclui as correções de roteamento e o teto de geração; o acerto do gemma3:4b está inflado, porque ele inventou o conteúdo de uma norma inexistente, erro que o corretor por palavra-chave não detecta.")
    L.p("O llama3.1:8b entrou em laço de repetição reproduzível na pergunta sobre sanções, e uma resposta durou 28 "
        "minutos até ser interrompida, o que levou ao teto de tokens por resposta. O gemma3:4b foi o mais rápido, mas "
        "trocou nomes e artigos e produziu o parecer com as quatro seções em apenas 6 das 39 respostas. O qwen2.5:7b "
        "teve o melhor acerto e a melhor velocidade na mesma GPU: a consulta mediana caiu de 47 s para 28 s, porque o "
        "cache de contexto do modelo é 2,3 vezes menor e cabe melhor nos 8 GB. Convém repetir a ressalva do "
        "próprio projeto: o corpus é sintético e pequeno, então a comparação é indicativa, não uma prova estatística.")
    L.p("A diferença de desempenho tem uma causa física, mostrada na {t:desemp}: quando o modelo e o contexto não cabem "
        "na memória da GPU, parte do modelo roda na CPU e a velocidade de geração cai de forma desproporcional. Um "
        "contexto de 16.384 tokens com a configuração padrão do Ollama colocou 48% do modelo na CPU e gerou 3,8 "
        "tokens por segundo; com atenção otimizada e cache de contexto em 8 bits, a geração subiu para 6,9 "
        "tokens por segundo, sem mudar uma linha de código. Esse efeito reapareceu em novembro: com outros programas "
        "ocupando a VRAM (7,8 de 8,1 GB), a geração caiu a 1,4 token por segundo, e uma consulta que levava 22 s passou a "
        "levar 507 s. Não é defeito do sistema, é o limite do hardware, e por isso toda medição de tempo vem com o "
        "estado da GPU.")
    L.tabela("desemp", "Efeito da memória da GPU sobre a velocidade de geração (llama3.1:8b, contexto real de 12.521 tokens)",
             ["Configuração", "Modelo na CPU / GPU", "Geração (tokens/s)"],
             [
                 ["Contexto de 16.384 tokens, configuração padrão", "48% / 52%", "3,8"],
                 ["Contexto de 4.096 tokens", "23% / 77%", "14,7"],
                 ["Contexto de 16.384 com atenção otimizada e cache de 8 bits", "26% / 74%", "6,9"],
                 ["Referência: contexto de 2.048, modelo quase todo na GPU", "8% / 92%", "35,4"],
             ], [8.6, 4.0, 3.4], alinhar=["l", "c", "c"], fonte="Elaborado pelo autor (2026), medição direta no Ollama em 24/09/2026.",
             nota="notebook com GPU RTX 5050 Laptop de 8 GB.")

    L.h3("Relevância e abstenção", "relevancia")
    L.p("O sistema original era estruturalmente incapaz de se abster: a busca sempre devolvia os 10 melhores trechos, "
        "mesmo irrelevantes. O limiar de relevância foi calibrado no acervo real com um //script// próprio, medindo a "
        "relevância do melhor candidato em três grupos de perguntas. O {g:rel} mostra o que a medição revelou: só o "
        "cosseno não separa os grupos, porque as perguntas fora do acervo chegam a 0,753 e o pai que contém o fato "
        "começa em 0,713; a combinação com a cobertura lexical abre uma faixa vazia entre 0,848 e 0,897, e o limiar "
        "de 0,87 foi posto nela.")
    L.diagrama("rel", "Relevância do melhor candidato por grupo de perguntas e o limiar de 0,87", G.H_GREL,
               G.g_relevancia, tipo="g", fonte=FONTE_PC,
               nota="as extremidades esmaecidas indicam que o valor do outro lado não foi registrado como limite do grupo.")
    L.p("O limiar ficou no meio da faixa vazia porque errar para cima custa mais: uma abstenção indevida recusa o que o "
        "acervo sabe, ao passo que uma passagem indevida apenas devolve ao modelo a decisão de se abster. Nas "
        "perguntas sobre o corpus, o efeito colateral foi benéfico: o contexto caiu de 7 a 10 trechos (muitos cortados "
        "pelo orçamento) para 2 a 6, com mediana de 3, só os pertinentes. A calibração foi refeita depois de se "
        "descobrir, na tela, que perguntas em tom de conversa (“explica pra mim...”) eram abstidas por engano, porque "
        "verbos de pedido pesavam como termos raros; com eles tratados como palavras vazias, 9 de 9 perguntas "
        "legítimas passaram, 8 de 8 fora do acervo se abstiveram e os 10 fatos do gabarito continuaram passando. "
        "A abstenção emitida pelo sistema leva de 0,6 s (auditoria sem documentos) a cerca de 5 s, sem chamar o modelo.")

    L.h3("Pré-processamento do OCR", "ocr")
    L.p("O pré-processamento por OpenCV foi avaliado com verdade conhecida: sete páginas de texto nativo foram "
        "renderizadas como o docTR as renderiza e degradadas para simular um escaneamento, em dois níveis, tendo o "
        "texto e as caixas do pdfplumber como gabarito. O {g:ocr} mostra que, sem pré-processamento, o escaneamento "
        "forte derruba o acerto de palavras de 97,2% (nível leve) para 55,8%; com a correção de inclinação, o nível "
        "forte sobe para 98,2%. O ângulo estimado foi exatamente o simulado nas 14 páginas degradadas. "
        "Remover ruído não trouxe ganho com a inclinação corrigida (e custou 0,25 s por página), e a binarização "
        "piorou cerca de dois pontos; por isso só a correção de inclinação ficou ligada.")
    L.diagrama("ocr", "Acerto de palavras do OCR conforme o pré-processamento e a intensidade da degradação", G.H_GOCR,
               G.g_ocr, tipo="g", fonte=FONTE_PC)
    L.p("Essa foi a segunda medição. Na primeira, a correção de inclinação convertia toda página para tons de cinza "
        "mesmo sem girá-la, o que alterou o resultado do OCR da capa real do documento de material didático, e uma "
        "capa seguinte “media” uma inclinação de 0,30° em uma página de uma linha de texto. A rotina foi corrigida "
        "(página sem inclinação a corrigir segue intacta, rotação feita na imagem colorida, ângulo mínimo de "
        "0,5°) e medida de novo; as duas páginas reais que passam pelo OCR saem idênticas às de antes. O erro de posição "
        "das caixas, de cerca de 0,1% da largura da página, é a prova de que o destaque cai no lugar certo mesmo em "
        "páginas escaneadas.")

    L.h3("Precisão do parecer conferido", "precisao")
    L.p("A Etapa 3 foi medida repetindo o gabarito completo antes e depois, pelo mesmo gerador usado pela tela. A "
        "{t:prec} mostra que o acerto já era 39 de 39 e não mudou; o que a etapa mudou é que o acerto passou a ser "
        "conferível. A página da evidência correta subiu de 24 para 30 de 30, e das 69 citações do gabarito o sistema "
        "confirmou 48 no lugar declarado e corrigiu 21 em que o modelo errou a página, sem nenhuma não localizada. "
        "Sem a conferência, esses 21 erros teriam chegado à tela.")
    L.tabela("prec", "Gabarito de 13 perguntas × 3, antes e depois da Etapa 3 (parecer estruturado e conferido)",
             ["Medida", "Antes", "Depois"],
             [
                 ["Acerto", "39/39", "39/39"],
                 ["Abstenção correta fora do escopo", "9/9", "9/9"],
                 ["Página da evidência certa", "24/30", "30/30"],
                 ["Citações conferidas pelo sistema", "nenhuma conferência", "48 no lugar; 21 corrigidas; 0 não localizadas"],
                 ["Respostas com desvio registrado pelo modelo", "12/39 (todos legítimos)", "18/39 (15 legítimos, 3 espúrios)"],
                 ["Trechos no contexto (mediana)", "7 a 10, cortados pelo orçamento", "3 (de 2 a 6), só os pertinentes"],
                 ["Maior prompt (tokens)", "13.849", "10.262"],
                 ["Tokens gerados (mediana / máximo)", "~300 / 353", "350 / 1.224"],
                 ["Tempo por consulta (mediana)", "16,6 s", "19,8 s"],
                 ["Parecer com as 4 seções", "39/39", "39/39 (garantido pelo código)"],
             ], [6.2, 4.4, 5.4], alinhar=["l", "c", "c"], fonte=FONTE_PC,
             nota="os tempos dependem do estado da GPU no dia da medição.")
    L.p("O custo da etapa também foi medido: a resposta ficou mais longa (o modelo lista os trechos antes de concluir) e "
        "apareceram três desvios espúrios, todos na pergunta sobre as partes do contrato e todos apoiados em um "
        "documento que, na época, ainda entrava no contexto de outras auditorias; eles saíram com o recorte por "
        "auditoria, descrito adiante. Duas outras ordens do esquema foram medidas e descartadas (36 de 39 cada): em "
        "uma, o modelo cravava a resposta antes de olhar os trechos e depois procurava um que a justificasse, e "
        "acabou afirmando que uma resolução revogada “ainda está em vigor”; em outra, encheu a lista com artigos "
        "repetidos do edital e concluiu que as sanções não existiam. Em ambas, o corretor por padrões teria "
        "tolerado parte do problema; foi a leitura das respostas que o pegou.")
    L.p("A correção de escopo por auditoria (REC-9) foi medida contra o mesmo gabarito, com o recorte da auditoria de "
        "teste: 39 de 39, página certa em 30 de 30, citações corrigidas de 21 para 0 e prompt mediano de 5.844 para "
        "2.402 tokens. O ponto principal é a contaminação eliminada: sem recorte, a pergunta “por que o projeto trocou "
        "o llama3.1 pelo qwen2.5?” era respondida citando um documento que não pertencia à auditoria; com o recorte, o "
        "sistema se absteve em 2,4 s. Nas 39 respostas, os trechos da própria auditoria saíram idênticos e na mesma "
        "ordem, ou seja, o recorte só retirou o que vinha de fora. Três desvios espúrios novos apareceram em "
        "uma pergunta de prazo (o parecer acerta os 180 dias, e o desvio diz que o edital não fixa o prazo); como as "
        "três repetições saem idênticas, a amostra efetiva é de 13 perguntas.")

    L.h3("Rastreabilidade visual", "rastro")
    L.p("A Etapa 4 foi validada no aplicativo empacotado, com o servidor e o Ollama reais. A {t:leitor} resume os "
        "resultados. A conferência mais importante é a de que o destaque cai no trecho certo: as palavras do PDF sob "
        "cada faixa foram comparadas com o trecho que o parecer conferiu, e a cobertura e a precisão foram de 1,000 em "
        "6 de 6 trechos. Na tela, o texto que o pdf.js desenhou sob as faixas ativas foi o trecho conferido (32 de 32 "
        "palavras na pergunta sobre vigência, também com zoom de 150%). Nas três consultas digitadas, o leitor "
        "permaneceu fechado durante a redação e abriu sozinho quando o parecer final chegou.")
    L.tabela("leitor", "Resultados da validação do leitor de documentos (Etapa 4)",
             ["Cenário", "Resultado observado"],
             [
                 ["Destaque × texto do PDF (pdfplumber)", "cobertura e precisão de 1,000 em 6 de 6 trechos"],
                 ["Destaque × texto desenhado na tela", "32/32 palavras (vigência); 15/15 (desvio da revogação); 134 palavras no caso de referência corrigida (0,985 pela ligadura “fi”, que o pdf.js desenha à parte)"],
                 ["Abertura automática com o parecer final", "3 de 3 consultas digitadas; leitor fechado durante a redação"],
                 ["Referência corrigida", "o modelo citou a página 54; o sistema achou o trecho na 53 e a nota disse isso"],
                 ["Tempo do atalho até o destaque desenhado", "405 a 644 ms"],
                 ["Documento grande (97 páginas, 8,3 MB)", "primeira página em 909 ms; ir ao fim em 175 ms; 3 páginas desenhadas por vez"],
                 ["Falhas tratadas", "documento fora do acervo, servidor fora do ar (com “tentar de novo”) e PDF protegido, cada um com mensagem própria; TXT não abre no leitor"],
                 ["Rede", "nenhuma requisição externa; o leitor e seus arquivos auxiliares são servidos pelo aplicativo"],
             ], [6.0, 10.0], fonte=FONTE_PC)
    L.p("A validação também achou defeitos, descritos na seção {s:defeitos}. Um deles ilustra o valor da medição: a "
        "posição de leitura escorregava, de 22% para até 57% da altura da vista, a cada mudança de tamanho da "
        "janela, e só foi percebida ao medir o trecho em várias larguras e alturas.")

    L.h3("Reprodutibilidade", "repro")
    L.p("A primeira reexecução real do dossiê deu um resultado inesperado: com o //prompt// idêntico (mesmo //hash//) e "
        "temperatura zero, o parecer saiu com redação diferente em 3 de 3 tentativas. O modelo não era a causa: "
        "refazendo o pipeline inteiro a partir do Ollama vazio, o parecer saiu idêntico ao gravado, byte a byte, 2 de 2 "
        "vezes. A causa era o estado do Ollama antes da síntese, medido com o registro de depuração do servidor. Dois "
        "caches mudavam a conta. O primeiro é o cache do //slot// (o estado de atenção na GPU): a síntese reaproveitava três "
        "tokens do //template// de conversa que ficaram da chamada anterior, e o valor deles depende do lote em que "
        "foram calculados. O segundo é o cache de //prompts// em RAM do servidor de inferência, que restaurou 14.468 dos "
        "14.468 tokens da consulta original e recalculou só o último, em um lote de tamanho 1.")
    L.p("A correção foi feita em duas camadas. No código, uma chamada crua de um token, //isolar_sintese()//, roda antes "
        "de toda síntese (consulta, streaming e reexecução) e não começa pelo //template//, de modo que nada do //slot// "
        "é reaproveitado. Na configuração do Ollama, uma variável de ambiente desliga o cache de //prompts// em RAM, ao "
        "custo de cerca de 0,5 s por consulta. Depois da correção, a verificação do acervo deu “Nada mudou” em 7 de 7 "
        "vezes no aplicativo real, inclusive depois de outra pergunta no meio e com o modelo descarregado e "
        "recarregado a frio. A adulteração de um dossiê (resposta trocada no arquivo) foi detectada nos três pontos: o "
        "selo mostra “registro não confere”, o laudo avisa e a verificação responde com conflito.")
    L.p("Os limites são os do registro: a medição vale para a mesma máquina, GPU e versão do Ollama, sem outro "
        "programa disputando a VRAM a ponto de mudar a divisão entre GPU e CPU; dossiês gravados antes da "
        "correção, ou com o cache de RAM ligado, podem não se reproduzir; e, enquanto o Ollama for iniciado à mão, o "
        "código não consegue garantir a configuração do cache.")

    L.h3("Vigência das normas e normas fora do acervo", "res_vig")
    L.p("As duas funções foram validadas em um corpus sintético de resultado conhecido: a Resolução CFC nº 1.203/2009, "
        "revogada em 15 de março de 2020 pela 1.599/2020 (em vigor desde 1º de abril), o contrato com vigência até "
        "31 de dezembro de 2025 e o edital, em um acervo isolado, com o Ollama e o qwen2.5:7b reais. A primeira rodada "
        "ao vivo passou em 4 de 7 cenários e trouxe três achados que a suíte não via: o desvio saía sem o trecho, "
        "porque o PDF quebra a frase da revogação no meio; uma pergunta sobre norma inexistente ganhava um desvio de "
        "vigência sobre uma resolução que só entrou no contexto por acaso; e o modelo respondia que a resolução "
        "“exigia” algo depois de ler o alerta de que ela estava revogada. Depois das correções, os 7 cenários "
        "passaram na estrutura (desvio, trecho conferido e destaque no PDF), e a reexecução deu determinismo estrito. "
        "A norma citada fora do acervo teve 7 de 7 cenários em outra rodada, e um defeito de localização: o destaque "
        "caía na primeira ocorrência da lei, no cabeçalho do contrato, e não na cláusula da garantia em que o parecer "
        "se apoiava; passou a ser localizado dentro do fundamento.")
    L.p("Uma ressalva ficou sem solução por código: em um cenário, a conclusão em prosa do modelo continuou aplicando a "
        "norma revogada, sem falar da revogação, mesmo com o alerta no //prompt// e o aviso colado ao documento. O que "
        "garante o registro é o código (o desvio do sistema, a ressalva sob a conclusão e a marcação no PDF), e só um "
        "modelo maior ou a reescrita da conclusão pelo sistema, que o projeto não faz, reduziriam o risco.")

    L.h3("Análises sobre o acervo inteiro", "res_analises")
    L.p("As análises foram validadas com um corpus ampliado para ter resultado conhecido: um documento-modelo "
        "prescritivo de relatório (8 exigências e 6 seções), um relatório com 3 lacunas plantadas (independência, "
        "principais assuntos de auditoria e registro no CRC), com uma seção a menos e uma a mais, e uma planilha de "
        "pagamentos do contrato 045/2024 com 5 divergências plantadas e uma linha de outro contrato. A validação rodou "
        "em um acervo isolado, com as pastas de dados em um diretório temporário (o roteiro se recusa a rodar sobre o "
        "//data// do repositório), com o Ollama e o qwen2.5:7b reais e pelo mesmo gerador de eventos que a tela consome. "
        "A {t:anares} reúne os resultados.")
    L.tabela("anares", "Resultados da validação das análises sobre o acervo inteiro (diferenciais 1, 4 e 5)",
             ["Cenário", "Resultado observado"],
             [
                 ["Regressão automatizada", "387 testes aprovados (eram 310): 77 novos, nos módulos de completude, exigências e reconciliação"],
                 ["Mutação deliberada", "21 de 21 mutações pegas pelos testes; duas escaparam na primeira rodada e os testes foram reforçados (uma pareava seções pela semelhança do restante do título)"],
                 ["Remontagem das páginas", "17 de 17 páginas do corpus idênticas ao texto extraído do PDF, inclusive um edital guardado em 4 pais sobrepostos"],
                 ["Varredura completa", "20 ocorrências, dos artigos 6º a 25º do edital, todas destacáveis (a busca comum devolve no máximo 10); a Lei 14.133/2021 achada em 5 dispositivos de 2 documentos, inclusive na forma “Lei nº 14.133, de 1º de abril de 2021”"],
                 ["Planilha contra documento", "7 de 8 linhas conferidas (a de outro contrato fica de fora); as 5 divergências plantadas nas linhas certas; 5 desvios do sistema, 4 com a cláusula destacável; nenhum desvio repetido pelo modelo"],
                 ["Limite dado na pergunta", "o limite de R$ 42.000,00 informado na pergunta pega somente a linha 4"],
                 ["Documento contra documento-modelo", "5 pares de seções; a seção 3 ausente e a seção 5 adicional apontadas"],
                 ["Exigências não evidenciadas", "as 8 exigências levantadas; julgamento do modelo 8 de 8 contra o gabarito; toda “evidenciada” com trecho localizado no relatório; as 3 não evidenciadas destacáveis no documento de referência"],
                 ["Pergunta que não é análise", "uma pergunta comum não vira análise e segue o pipeline de sempre"],
                 ["Reexecução", "determinismo estrito (similaridade 1,0) nas três análises reexecutadas"],
                 ["Leitor de PDF", "26 marcações nos 4 pareceres, todas com destaque e com atalho na linha certa; a duplicidade, que só existe na planilha, fica fora do PDF, como deve"],
             ], [4.4, 11.6], alinhar=["l", "l"], fonte=FONTE_PC,
             nota="18 a 62 s por consulta, com a memória da GPU parcialmente ocupada.")
    L.p("A primeira rodada ao vivo, interrompida a pedido do autor ao fim, deu a estrutura certa em 6 de 6 consultas e "
        "três achados que a suíte não via: o modelo repetia como “não conformidade” o que o sistema já registrava (as "
        "regras divergentes com o trecho da cláusula, as exigências sem trecho, a seção ausente e a adicional), e a "
        "conclusão de uma avaliação contava “quatro das oito” exigências com uma quinta evidenciada na própria "
        "avaliação. A correção foi a deduplicação contra os achados do sistema e a contagem conferida, colada à "
        "conclusão; reprocessadas offline as saídas reais já gravadas, os desvios repetidos saíram e ficaram só os do "
        "sistema.")
    L.p("Dois pontos continuam como limite medido. O primeiro é que a conclusão em prosa do modelo repetiu, nas duas "
        "rodadas e com temperatura zero, o mesmo texto: na planilha omitiu a duplicidade da nota fiscal, e nas "
        "exigências contou “quatro das oito”. A estrutura é do código e está certa, a prosa do modelo pode divergir "
        "dela, e é por isso que a contagem apurada fica logo sob a conclusão. O segundo é o alcance da validação: "
        "nada foi medido no acervo real do autor nem em documentos reais longos ou escaneados, e as consultas de "
        "resultado conhecido são poucas, longe do gabarito de 13 perguntas das etapas anteriores.")

    L.h3("Governança de dados e escala", "res_gov")
    L.p("A Etapa 7 foi validada com o roteiro //validar_etapa7//, em um diretório temporário com todas as pastas de dados "
        "redirecionadas (o //data// do repositório não foi tocado), com o servidor e o Ollama reais, e depois no "
        "aplicativo empacotado, dirigido por script. A {t:govres} resume os resultados.")
    L.tabela("govres", "Resultados da validação da governança de dados e da escala (Etapa 7)",
             ["Cenário", "Resultado observado"],
             [
                 ["Regressão automatizada", "421 testes aprovados (eram 387): 34 novos, em pseudonimização, acesso por perfil e escala e higiene"],
                 ["Dossiês anteriores", "16 de 16 dossiês de 9 a 18/11 seguem íntegros depois da mudança do formato"],
                 ["Mutação deliberada", "9 de 9 mutações pegas (entre elas, o CPF formatado, a política de documento sem classificação, o bloqueio 403 no leitor, a eliminação dos dossiês e a conferência do //hash// do log)"],
                 ["Pseudonimização ao vivo", "documento confidencial sintético classificado automaticamente; 5 entidades únicas e 7 ocorrências mascaradas; nenhum dado pessoal cru nos pais, nas coordenadas nem no log; o CPF sem pontuação da página 2 reaproveitou o pseudônimo; o modelo respondeu corretamente os valores e citou os marcadores, com 2 de 2 citações localizadas; reexecução com determinismo estrito"],
                 ["Acesso por perfil", "leitor e auditor júnior recebem 403 ao abrir o PDF confidencial e o auditor sênior recebe 200; no //chat//, o leitor é bloqueado sem vazar fonte; reclassificar para público libera o leitor sem reindexar, e reverter volta ao 403"],
                 ["Eliminação sob demanda", "3 fatias, 1 pai, 1 arquivo original e 2 dossiês removidos; zero resíduo conferido; certificado com SHA-256 emitido; documento vizinho intacto; documento eliminado devolve 404 e nenhuma fonte"],
                 ["Log encadeado", "21 eventos, cadeia íntegra, os 6 tipos de evento presentes e nenhum dado pessoal cru; a adulteração da linha 2 de uma cópia foi detectada de imediato"],
                 ["Escala (índice em memória)", "com 500 pais em 25 arquivos de 20 páginas, listar os arquivos caiu de 31,98 ms para 0,0174 ms (1.836 vezes) e buscar por página, de 32,22 ms para 0,0835 ms (386 vezes)"],
                 ["Órfãos e higiene", "pai órfão ignorado pela busca lexical e removido pela reconciliação; TXT com quebra de página reconhecido em 3 páginas e pergunta sobre a página 2 respondida; nome de arquivo com “../../” contido na pasta de dados"],
                 ["Tela", "painel de governança com as 3 abas; troca de perfil persistida; o PDF confidencial exibe “Acesso restrito pelo perfil atual”; nenhum erro no console"],
             ], [4.4, 11.6], alinhar=["l", "l"], fonte=FONTE_PC,
             nota="o índice real do autor não foi modificado nem reindexado.")
    L.p("Dois limites desta validação merecem registro. O índice real do autor não foi tocado, e os documentos "
        "anteriores à Etapa 7, sem classificação de sigilo, passam a exigir a classificação por um administrador para "
        "serem vistos pelos perfis abaixo dele. E os números de escala vêm de um índice sintético de 500 pais, não de "
        "um acervo real.")

    L.h3("Testes automatizados", "testes")
    L.p("A suíte //pytest// cresceu junto com o sistema ({g:tes}) e chegou a 427 testes aprovados ao fim de 22 de "
        "novembro de 2026, em 27 arquivos de teste. As duas falhas “conhecidas” que existiam desde antes eram de testes "
        "cujo //mock// não interceptava mais o caminho de código real; foram corrigidas na Etapa 3, e a suíte deixou de ter "
        "falhas esperadas: qualquer falha passou a ser regressão. Em termos de tamanho, o repositório tem cerca de 26 "
        "mil linhas de código (10,1 mil em TypeScript e 16,0 mil em Python, incluindo testes), segundo contagem com a "
        "ferramenta //cloc//.")
    L.diagrama("tes", "Evolução da suíte de testes automatizados ao longo das etapas", G.H_GTES, G.g_testes, tipo="g",
               fonte=FONTE_PC)
    L.p("Os números da suíte, porém, não bastam, e o projeto os trata assim: a suíte passou igual antes e depois da "
        "migração de runtime e não detectou os defeitos mais sérios da seção seguinte. O que dá confiança nos testes "
        "novos é a mutação deliberada, que se mostrou eficaz: 9 de 9 mutações da Etapa 3 foram pegas, 6 de 6 na "
        "Etapa 4, 11 de 12 no REC-9, 10 de 10 na vigência temporal, 7 de 7 na norma citada fora do acervo, 21 de 21 "
        "nas análises do acervo inteiro e 9 de 9 na Etapa 7; a que escapou no REC-9 é equivalente (tirar o filtro feito depois da busca densa não muda nada "
        "enquanto o filtro na consulta ao ChromaDB estiver lá, é uma redundância de segurança).")


def parte_defeitos(L):
    L.h2("Defeitos encontrados e lições", "defeitos")
    L.p("A validação com o sistema real encontrou defeitos que nem a revisão de código nem a suíte de testes pegavam. "
        "O {q:bugs} reúne os que mais ensinaram, com a causa e a correção. Em todos, o defeito só apareceu ao "
        "rodar o sistema de verdade, com o modelo real, procurando especificamente erros de precisão.")
    L.quadro("bugs", "Defeitos relevantes encontrados na validação real e suas correções",
             ["Defeito", "O que acontecia", "Correção"],
             [
                 ["Filtro de arquivo guiado pela reescrita do modelo", "“o que diz a página 45?” era reescrita com a palavra “documento”, que casava com um arquivo de nome documento.pdf; a página 45 de outro arquivo sumia do contexto", "os filtros determinísticos obedecem à pergunta original"],
                 ["Tokenização do BM25 com pontuação grudada", "um termo no fim de uma frase (“ING3MARCADOR0115.”) ficava inencontrável; a busca por um termo literal único devolvia 10 documentos sem o termo", "normalização de acento e caixa, tokenização alfanumérica, códigos preservados e fatiados"],
                 ["Aceitar a premissa falsa", "sobre uma resolução inexistente, o modelo afirmava seu conteúdo e inventava desvio; a instrução em prosa foi obedecida numa seção e ignorada em outra", "guarda-corpo determinístico que confere as normas citadas antes da chamada"],
                 ["Dependência não declarada", "o rank_bm25 funcionava por acaso no ambiente antigo; ao recriar o ambiente, a busca caiu em silêncio para vetorial pura", "toda dependência de execução declarada; falha de uma das buscas vira registro no dossiê"],
                 ["Contexto truncado em silêncio", "10 pais somavam 14.487 tokens e a janela era de 8.192; o contrato pedido foi cortado e o modelo disse que ele não existia, com o contrato listado como fonte", "janela de 16.384 tokens; orçamento contado por consulta; só o que entrou é citado"],
                 ["Cache do Ollama quebrando o determinismo", "mesma entrada, temperatura zero, redação diferente", "isolar_sintese() e cache de prompts em RAM desligado"],
                 ["Gravação truncando o próprio arquivo", "ao reprocessar um arquivo que já estava na pasta de dados, o destino era aberto para escrita antes de ler a origem; três PDFs do acervo foram destruídos", "gravação por arquivo temporário e troca atômica; nome sanitizado"],
                 ["Modelo repetindo ou contando diferente do sistema", "nas análises do acervo inteiro, o modelo repetia como não conformidade o que o sistema já registrava, e a conclusão de uma avaliação contava “quatro das oito” exigências com uma quinta evidenciada na própria avaliação", "deduplicação contra os achados do sistema; contagem e lista apuradas pelo código coladas sob a conclusão; a prosa do modelo não é reescrita"],
                 ["Pseudônimo lido como lacuna", "com o CPF mascarado, o modelo de 7 bilhões de parâmetros tratou o marcador como dado omitido pelo documento, e não como pseudônimo", "nota no //prompt//, incluída só quando há pseudônimo no contexto; depois dela, o modelo citou os marcadores literalmente"],
                 ["Estado da tela perdido entre dois cliques", "no painel de configurações, dois controles alterados no mesmo ciclo de renderização perdiam a primeira alteração, porque o estado era copiado em vez de atualizado por função", "atualização funcional do estado"],
                 ["Tela de erro no registro de consultas", "com o painel aberto, uma consulta nova lia um campo ainda indefinido e derrubava o aplicativo", "estado de carregamento até a releitura"],
             ], [3.6, 7.2, 5.2], fonte=FONTE_PC)
    L.p("Há quatro lições transversais. A primeira é que um LLM não deve ser o único guardião de uma regra crítica: "
        "sempre que o comportamento do modelo era crítico para a precisão, a verificação em código resolveu de "
        "imediato o que o //prompt// não resolvia, e o padrão foi repetido nas etapas seguintes. A segunda é que o "
        "diagnóstico registrado pode estar incompleto, como no caso do tamanho do bloco-pai: medir antes de corrigir "
        "evitou uma correção que não mudaria nada. A terceira é que a degradação silenciosa é a pior falha em auditoria: a "
        "dependência ausente, o contexto truncado e a página citada sem ter sido lida eram erros que não produziam "
        "mensagem alguma. A quarta é que os testes só valem se falham quando devem: a mutação deliberada é o que "
        "diferencia um teste que protege de um teste que apenas passa.")


def parte_limites(L):
    L.h2("Limitações e ameaças à validade", "limites")
    L.p("Os resultados devem ser lidos com as limitações a seguir, todas registradas no próprio projeto.")
    L.alineas([
        "o corpus é sintético e pequeno: quatro documentos de referência e um gabarito de 13 perguntas, acrescidos, para as análises do acervo inteiro, de um documento-modelo, um relatório e uma planilha com falhas plantadas; como as três repetições de cada pergunta saem idênticas (o sistema é determinístico), a amostra efetiva é de 13 perguntas, o que torna os resultados indicativos e não estatisticamente conclusivos",
        "o gabarito foi elaborado pelos próprios autores, e o corretor automático por padrões pode tolerar erros que a leitura humana pega; por isso as respostas foram lidas além do corretor",
        "todas as medições vieram de uma única máquina, com a GPU sob influência de outros programas; os tempos, em particular, não generalizam",
        "o planejamento e o desenvolvimento foram apoiados por agentes de IA (seção {s:uso_ia}) e conduzidos pelos mesmos autores que avaliaram o resultado; não houve avaliação independente nem estudo com auditores reais, de modo que a utilidade percebida não foi medida",
        "a conferência das citações pega citação inventada e página errada, mas não uma conclusão errada apoiada em um trecho verdadeiro; o modelo de 7 bilhões de parâmetros ainda produz desvios espúrios (3 de 39 respostas)",
        "o selo do dossiê detecta edição acidental ou ingênua, mas não quem edita e recalcula o //hash//; o determinismo da reexecução depende da configuração do Ollama, que o aplicativo ainda não gerencia",
        "nas análises do acervo inteiro, a varredura é léxica por radical e não acha o sinônimo que a pergunta não traz (“caução” não acha “garantia”); o julgamento “evidenciada” ou “não evidenciada” é do modelo de 7 bilhões de parâmetros, e o código garante que “evidenciada” tem trecho, mas não que um “não evidenciada” esteja certo; as regras da reconciliação vêm de um catálogo fechado; a conclusão em prosa pode divergir da estrutura apurada pelo código; e a validação foi feita em sete consultas de resultado conhecido, em corpus sintético",
        "no versionamento temporal, a data da transação entra pela pergunta, pelo campo da API ou pela data padrão das configurações, e uma pergunta de acompanhamento sem data não herda a anterior; a conclusão em prosa do modelo pode ainda aplicar a norma revogada (o desvio do sistema registra a revogação de qualquer forma)",
        "na governança de dados, o perfil de acesso é escolhido na própria máquina e segrega a visualização, mas não substitui a autenticação em ambiente multiusuário; a pseudonimização é por regras e deixa passar um nome próprio solto, sem qualificação civil nem CPF ou RG por perto; o PDF original continua no disco, protegido pelo controle de acesso e apagado pela eliminação sob demanda; e a cadeia SHA-256 do log, como o selo dos dossiês, não impede quem reescreve o arquivo inteiro recalculando os //hashes//",
        "o aplicativo não tem instalador; a interface não define política de segurança de conteúdo; excluir uma auditoria não remove do índice os documentos que só ela usava (o recorte por auditoria impede que eles contaminem outras auditorias; continuam ocupando espaço até que o auditor os elimine sob demanda)",
    ])
    L.p("Como ameaça à validade interna, a validação ao vivo pode ser afetada pelo estado do Ollama e da GPU no dia, "
        "como ocorreu em novembro; o projeto respondeu medindo o estado da GPU antes dos tempos e rodando menos "
        "perguntas quando a máquina estava ocupada. Como ameaça à validade externa, o desempenho em documentos "
        "reais, maiores e mais ruidosos, é desconhecido (o maior PDF ensaiado tem 150 páginas).")
