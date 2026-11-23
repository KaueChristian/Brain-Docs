# -*- coding: utf-8 -*-
"""Desenvolvimento, parte 2: arquitetura e implementação."""
import diag_sistema as S


def parte_arquitetura(L):
    L.h2("Arquitetura e implementação", "arquitetura")
    L.h3("Visão geral")
    L.p("O Brain-Docs é um monólito modular, dividido em camadas, que roda inteiro no computador do auditor "
        "({f:arq}). Não é um conjunto de microsserviços: o uso é desktop e monousuário, e um único processo Python "
        "é mais simples de empacotar e de operar sem rede. O aplicativo desktop, construído com Electron, abre a "
        "janela, serve a interface e sobe o servidor de aplicação; o servidor, em FastAPI, expõe uma API REST e "
        "um canal de eventos (//Server-Sent Events//, SSE) para o parecer em streaming; o modelo de linguagem e o "
        "de //embeddings// são servidos pelo Ollama; e tudo o que persiste fica em arquivos locais.")
    L.diagrama("arq", "Arquitetura em camadas do Brain-Docs, toda executada no computador do auditor", S.H_ARQ,
               S.arquitetura)
    L.p("As responsabilidades do backend se dividem em cinco pastas. A camada de API (//routes.py//) orquestra os "
        "pipelines e as rotas de ingestão, consulta, documentos, registro, governança e configurações. A camada de IA "
        "contém o cliente do Ollama, o //prompt// do auditor, o módulo //parecer.py//, que define o esquema do parecer "
        "e confere as citações, e o //analises.py//, que reconhece as perguntas sobre o acervo inteiro. A camada de "
        "processamento de dados reúne o OCR, o fatiador pai–filho, o extrator de metadados, a busca híbrida, o "
        "armazenamento das coordenadas, o agente de cálculo, a vigência das normas, as análises do acervo, a "
        "pseudonimização, o controle de acesso e a eliminação de documentos. A pasta de núcleo (//core//) guarda a "
        "configuração e o log encadeado de governança. Por fim, os //parsers// seguem uma interface comum por tipo de "
        "arquivo. O {q:pilha} resume as tecnologias e o motivo de cada escolha.")
    L.quadro("pilha", "Tecnologias do Brain-Docs e motivo da escolha",
             ["Tecnologia", "Papel", "Por que esta"],
             [
                 ["Python 3.12; FastAPI e Uvicorn", "backend, API REST e SSE", "validação com Pydantic e streaming nativo; bibliotecas de IA homologadas na versão 3.12"],
                 ["LangChain", "orquestração: recuperador pai–filho, agente de cálculo", "traz o padrão de recuperação de documento-pai pronto"],
                 ["Ollama; qwen2.5:7b; nomic-embed-text", "LLM e //embeddings// locais", "nada sai da máquina; o 7B cabe em GPU de 8 GB"],
                 ["ChromaDB; rank_bm25", "índice vetorial (cosseno) e busca lexical", "local, sem servidor; o BM25 cobre número de norma e sigla"],
                 ["pdfplumber; docTR (PyTorch); OpenCV", "texto nativo com caixas; OCR; correção de inclinação", "geometria de cada palavra nas duas vias; licença MIT"],
                 ["tiktoken", "contagem de tokens", "o fatiamento e o orçamento da janela são medidos em tokens, não em caracteres"],
                 ["Pandas", "cálculo sobre planilhas", "a aritmética é do interpretador, não do modelo"],
                 ["Electron; React 19; TypeScript; Vite", "aplicativo desktop e interface", "acesso a arquivos, processo filho e execução offline que uma página web não tem"],
                 ["Tailwind 4; shadcn (Base UI); react-pdf", "estilo, componentes e leitor de PDF", "tokens de design como contrato; código dos componentes no projeto; pdf.js empacotado"],
                 ["pytest", "testes automatizados", "427 testes ao fim de 22/11/2026"],
             ], [4.4, 4.8, 6.8], fonte="Elaborado pelo autor (2026).")

    L.h3("Pipeline de ingestão", "ingestao")
    L.p("A ingestão roda uma vez por documento e termina em três armazenamentos: o índice vetorial dos trechos "
        "pequenos, os blocos grandes em JSON e as coordenadas das palavras ({f:ing}). Planilhas CSV e JSON não passam "
        "por ela: seguem direto para a pasta lida pelo agente de cálculo.")
    L.diagrama("ing", "Pipeline de ingestão de um documento", S.H_ING, S.ingestao)
    L.p("A extração é feita página a página. O texto nativo é lido pelo pdfplumber, junto com a caixa de cada "
        "palavra. Cada página passa por uma avaliação de legibilidade que reprova por volume de texto insuficiente, "
        "por lixo tipográfico e por codificação quebrada, e não apenas por volume, como na versão original. As "
        "páginas reprovadas vão ao OCR do docTR, em lotes de quatro páginas, o que permite cancelar no meio. Antes do "
        "reconhecimento, uma etapa de OpenCV corrige a inclinação da página (//deskew//); as caixas que o docTR devolve "
        "são então reconduzidas ao enquadramento da página original, para que o destaque posterior caia no lugar certo.")
    L.p("O fatiamento foi o ponto em que a investigação mais mudou o diagnóstico. A auditoria de setembro registrava "
        "que o bloco-pai era 4,3 vezes menor que o especificado e atribuía a causa à contagem por caracteres. A "
        "medição mostrou que a causa estava incompleta: cada página do PDF virava um documento separado, e o "
        "fatiador corta por documento, de modo que nenhum pai podia passar do tamanho de uma página, "
        "qualquer que fosse a configuração. A correção foi concatenar as páginas do arquivo, com um marcador de página "
        "embutido, antes de fatiar. Só então a contagem em tokens passou a fazer diferença.")
    L.p("Com as páginas concatenadas, o texto é cortado em pais de 1.500 a 2.000 tokens, com sobreposição de 200, "
        "tentando as fronteiras da própria norma, da mais ampla à mais fina (Capítulo, Título, Seção, Cláusula, Artigo, "
        "parágrafo, inciso, alínea, entre outras), e só caindo no corte cego se nenhuma delas couber. Cada pai é subdividido em filhos de 180 tokens, "
        "com sobreposição de 36, que são os únicos que viram vetor ({f:pdr}). O elo é um identificador gravado no "
        "metadado de cada filho: a busca encontra filhos, resolve o identificador, remove duplicatas e devolve os pais. "
        "Os restos pequenos (menos de 120 caracteres) são fundidos ao trecho anterior, nunca descartados, e um "
        "documento legitimamente curto continua indexado.")
    L.diagrama("pdr", "Recuperação de documento-pai: a busca acha o filho, o modelo lê o pai", S.H_PDR, S.pdr)
    L.p("Os metadados de auditoria (tipo de documento, jurisdição, data de publicação e vigência, com indicação do ato "
        "que revogou, quando houver) são extraídos por regras, sem uso de modelo, para não correr o risco de o "
        "modelo inventar uma data. Quando o texto não permite decidir, o valor é //indeterminado//: trocar uma "
        "constante falsa por outra constante falsa não corrigiria o defeito original, em que toda a base era "
        "carimbada com a mesma jurisdição.")
    L.p("A ingestão é tudo ou nada. O índice é gravado em lotes de dois a quatro pais; uma falha ou parada no meio "
        "deixava fatias de um arquivo incompleto, e o modelo passava a responder com segurança sobre um documento que "
        "só conhecia em parte. Agora qualquer saída que não seja “indexou por inteiro” apaga, antes de soltar a "
        "trava do arquivo, vetores, pais, coordenadas e a cópia do upload; enquanto o arquivo é indexado, ele fica "
        "oculto da busca; e um diário de indexação, gravado ao começar e apagado só no fim, permite que o servidor "
        "purgue, ao subir, o resto de uma queda. A {f:est}, na seção {s:artefatos}, mostra os estados dessa importação.")

    L.h3("Pipeline de consulta", "consulta")
    L.p("A consulta roda a cada pergunta e é onde as decisões de “o que o código decide e o modelo não” ficam mais "
        "visíveis ({f:con}). A tela envia a pergunta, o histórico e a lista de documentos da auditoria; o servidor "
        "primeiro verifica se a auditoria tem documentos, e se não tiver se abstém na hora, sem rotear nem buscar.")
    L.diagrama("con", "Pipeline de consulta, da pergunta ao parecer conferido", S.H_CON, S.consulta)
    L.p("Em conversa, o modelo reescreve a pergunta para que ela fique independente do histórico (“e o prazo?” vira "
        "“qual o prazo do contrato 045/2024?”). A reescrita passa por um saneador que remove preâmbulos, aspas e "
        "comentários do modelo sobre a própria tarefa e descarta paráfrases desproporcionalmente longas. Um roteador, "
        "que devolve saída estruturada, classifica a pergunta como documental, tabular ou híbrida; se escolhe tabular "
        "e não há planilha, a pergunta é reclassificada como documental.")
    L.p("Na recuperação, a busca densa consulta os filhos no ChromaDB já com o filtro do acervo da auditoria, e o BM25, "
        "com tokenização própria (sem acento e sem caixa, preservando códigos como 1.203/2019), pontua os pais. "
        "A relevância de cada pai é medida como o cosseno do seu melhor filho mais 0,3 vezes a cobertura lexical, "
        "ponderada pela raridade de cada termo; um pai só entra se a relevância for de pelo menos 0,87. Se nenhum "
        "pai alcança o limiar, o próprio sistema emite a abstenção, sem chamar o modelo. Filtros determinísticos "
        "tratam pedidos como “a página 45” ou o nome de um arquivo, e obedecem à pergunta //original// do usuário, "
        "nunca à reescrita, porque a reescrita já introduziu palavras que levaram o filtro ao arquivo errado.")
    L.p("Antes da síntese, o contexto é montado dentro de um orçamento contado a cada consulta: a janela do modelo "
        "(16.384 tokens), menos a reserva de resposta (2.048) e uma margem, dividida por um viés medido do tokenizador, "
        "menos instruções, histórico e pergunta. O histórico é limitado a seis mensagens e 1.200 tokens e a resposta "
        "anterior é reduzida à conclusão. Um guarda-corpo determinístico extrai da pergunta as referências "
        "normativas (resolução, lei, decreto, portaria, NBC) e confere se o número aparece no contexto recuperado; "
        "as ausentes entram no //prompt// como um alerta imperativo, que proíbe afirmar qualquer coisa sobre o "
        "conteúdo delas. Por fim, uma chamada mínima de um token, //isolar_sintese()//, descarta o estado do cache "
        "do Ollama antes da síntese, e a geração roda com temperatura zero e formato restrito ao esquema JSON do "
        "parecer.")

    L.h3("Parecer estruturado e conferência das citações", "parecer")
    L.p("O parecer é gerado como JSON restrito por esquema, e é o código que o confere. O esquema tem cinco campos, "
        "na ordem em que o modelo os gera: a base normativa (os trechos que fundamentam), os desvios materiais, "
        "o parecer, o estado da evidência (evidência direta, aproximação fundamentada ou abstenção) e a lacuna. "
        "A ordem foi escolhida por medição e não por gosto: três ordens foram comparadas no gabarito completo, e "
        "só a que pede os trechos, depois os desvios e só então a conclusão acertou todas as respostas (seção "
        "{s:precisao}). A {f:cls}, na seção {s:artefatos}, mostra a estrutura completa.")
    L.diagrama("conf", "Conferência das citações do parecer contra os documentos que o modelo leu", S.H_CONF,
               S.conferencia)
    L.p("A conferência ({f:conf}) localiza cada trecho citado, palavra a palavra, nos documentos que //entraram// no "
        "contexto, e não em todo o acervo: citar o que o modelo não leu é exatamente o que se quer detectar. A "
        "cobertura mínima para considerar o trecho localizado é de 75% das palavras, em ordem. A página vem do "
        "marcador que precede o trecho no texto lido, não do que o modelo declarou; o texto mostrado é o do "
        "documento, não a cópia do modelo; e as coordenadas vêm do armazenamento de caixas. Cada citação recebe "
        "uma situação: conferida, local corrigido (o modelo errou a página e o sistema achou a certa), não localizada "
        "ou sem trecho. Toda correção aparece, em texto, numa linha de “Verificação automática” no próprio parecer: "
        "nada é corrigido em silêncio.")
    L.p("Três regras em código completam o contrato. Evidência direta sem nenhum trecho localizado é rebaixada a "
        "aproximação fundamentada. Um desvio do tipo “citação inexistente” só fica se o detector determinístico da "
        "pergunta achou uma norma ausente do contexto, porque o modelo chegou a apontar como inexistentes normas "
        "que a pergunta nem cita. E, se a norma da pergunta está ausente do contexto, o desvio é registrado mesmo que o "
        "modelo o esqueça. O limite assumido é que a conferência pega citação inventada e página errada, mas não "
        "pega uma conclusão errada apoiada em um trecho verdadeiro; isso continua sendo do modelo, e é por isso que o "
        "gabarito continua sendo a medida.")

    L.h3("Vigência das normas e normas fora do acervo", "vigencia")
    L.p("Até 17 de novembro o índice guardava, para cada documento, a situação de vigência e o ato que o revogou, e "
        "nada na consulta os lia. A situação passou a ser calculada na consulta, contra uma data de referência: "
        "vigente, revogado, encerrado, ainda não vigente ou indeterminado, que é resposta válida (uma transação do "
        "mesmo ano da norma revogadora, sem a data exata, não é decidida). A data vem de um campo da requisição, de "
        "uma data que a própria pergunta ancora (“em 10/05/2019”), de uma data padrão definida nas configurações ou, "
        "na falta delas, de hoje, e o parecer diz qual foi usada e de onde veio.")
    L.p("A norma revogada vira um desvio emitido só pelo sistema, fora do esquema do modelo, com a frase do próprio "
        "documento que registra a revogação, conferida e destacada em âmbar no leitor. Prazo encerrado e norma ainda "
        "não vigente só são desvio quando a data foi informada; sem ela, são aviso na verificação automática. Quando "
        "a norma revogada e a que a revogou estão na auditoria, a busca é refeita na sucessora e a versão em vigor "
        "entra na frente do contexto. O modelo pode ignorar tudo isso, e o de 7 bilhões de parâmetros ignorou em um "
        "cenário: concluiu que a resolução “exigia” algo sem falar da revogação. Por isso o registro não depende "
        "dele: o desvio, a ressalva sob a conclusão e a marcação no PDF são do código.")
    L.p("O guarda-corpo contra a premissa falsa cobria a norma citada na pergunta e ausente do contexto. O outro lado "
        "é o fundamento do parecer ser um trecho verdadeiro que remete a uma norma cujo texto o sistema nunca leu: um "
        "contrato que cita a Lei nº 14.133/2021, por exemplo, sem que ela esteja na auditoria. O código procura, nos "
        "trechos da Base Normativa que conferiu, as normas citadas que a auditoria não tem (uma vez por norma, sem "
        "repetir o que outro guarda-corpo já apontou) e emite o desvio “norma citada fora do acervo”, com a citação "
        "localizada dentro do fundamento e destacada em âmbar.")

    L.h3("Análises sobre o acervo inteiro", "analises")
    L.p("A busca por similaridade devolve os trechos mais próximos da pergunta. Ela não responde “todas as cláusulas "
        "sobre garantia”, “o relatório atende ao que a norma exige?” nem “todas as linhas da planilha respeitam o "
        "contrato?”. Essas perguntas exigem ler o acervo inteiro, e a falha que importa nelas é o silêncio: o trecho "
        "que a busca não trouxe, a exigência que o modelo esqueceu, a linha que ninguém conferiu. Por isso os "
        "diferenciais 1, 4 e 5 foram construídos como //análises//, em que o código faz a leitura exaustiva e o "
        "modelo só julga o que o código pôs na mesa ({f:ana}).")
    L.diagrama("ana", "Análises sobre o acervo inteiro: o que é do código e o que é do modelo", S.H_ANA, S.analises)
    L.p("A análise é reconhecida por código na pergunta //original// do usuário, e não pelo roteador, e passa à "
        "frente dele: o que decide se a resposta é exaustiva não pode depender de o modelo classificar bem a "
        "pergunta, pela mesma razão que os filtros de arquivo obedecem à pergunta original. Depois do "
        "reconhecimento, ela usa o pipeline de sempre: uma chamada ao modelo com saída restrita ao esquema do parecer, "
        "conferência das citações, dossiê selado e reexecução. O {q:anaq} resume o que cada análise faz.")
    L.quadro("anaq", "Análises sobre o acervo inteiro: divisão entre o código e o modelo",
             ["Análise", "O que o código faz", "O que o modelo faz", "O que o sistema entrega"],
             [
                 ["Diferencial 1: varredura completa", "lê toda unidade de todo documento da auditoria, sem o corte dos k trechos mais similares; o tema vira expressões de radicais e a norma citada na pergunta é comparada pela identidade",
                  "redige o parecer só sobre os dispositivos achados", "seção “Varredura completa” com os termos procurados, os dispositivos lidos e cada ocorrência, com página e destaque no PDF; sem ocorrência, abstenção sem chamar o modelo"],
                 ["Diferencial 5: exigências não evidenciadas", "levanta toda frase de obrigação dos documentos de referência, uma por frase, até 8 por consulta",
                  "avalia cada exigência, pelo identificador", "“evidenciada” só com trecho localizado no documento examinado; cada exigência não evidenciada é um desvio, destacado no documento de referência"],
                 ["Diferencial 4: planilha contra documento", "extrai as regras do texto por um catálogo fechado (valor global, parcelas, vigência, valor máximo por pagamento) e as aplica a todas as linhas; confere a duplicidade; não usa o agente de cálculo",
                  "redige o parecer sobre os achados", "um desvio por regra violada, com a cláusula destacada e as linhas da planilha"],
                 ["Diferencial 4: documento contra o modelo", "pareia as seções pelo título, sem o número de ordem",
                  "redige o parecer sobre os achados", "desvio para a seção ausente e para o número do modelo que o par não traz"],
             ], [2.9, 5.6, 2.8, 4.7], fonte="Elaborado pelo autor (2026), a partir de PROJECT_CONTEXT.md, seções 3 e 7.")
    L.p("Duas peças são comuns às análises. A primeira são as //unidades//: cada página é remontada a partir dos "
        "documentos-pai do próprio índice, desfazendo a sobreposição entre eles, e o texto é cortado em dispositivos "
        "(artigo, parágrafo, cláusula, seção numerada); um artigo que passa de uma página para a outra vira uma "
        "unidade só, com as duas páginas. A segunda é o //papel// de cada documento na auditoria, referência (norma, "
        "edital, documento-modelo) ou examinado (contrato, relatório, planilha). O padrão sai do tipo e do título, e "
        "o auditor pode trocá-lo com um clique na lista do acervo, porque só ele sabe, por exemplo, que um contrato "
        "é a régua de um relatório.")
    L.p("Três decisões atravessam as análises. A primeira é que a lista é do código: se o modelo levantasse as "
        "exigências, a que ele esquecesse sumiria sem aviso, e esse é justamente o defeito que o diferencial 5 existe "
        "para pegar. A segunda é que o julgamento é do modelo, porque decidir se um trecho evidencia uma exigência é "
        "leitura, mas a conferência é do código, que só aceita “evidenciada” com um trecho localizado no documento "
        "examinado, e não na cópia da exigência, que é a primeira coisa que um parecer descuidado cita. A terceira é "
        "que os achados são desvios que só o sistema emite, fora do esquema do modelo: o desvio que o modelo repete é "
        "descartado, e a falha de uma análise não vira uma consulta comum em silêncio, pois o parecer diz, no topo, "
        "que a resposta não é exaustiva.")
    L.p("No leitor, cada achado tem destaque: a ocorrência da varredura em verde, a exigência não evidenciada em "
        "âmbar no documento de referência, a divergência da reconciliação na cláusula que a gerou e a seção ausente "
        "no documento-modelo. A duplicidade de um identificador na planilha só existe na planilha e fica no parecer, "
        "sem lugar no PDF. Resta o limite que o próprio projeto mediu: a conclusão em prosa do modelo pode divergir "
        "da estrutura (contar “quatro das oito” exigências quando a avaliação marcava mais uma como evidenciada). O "
        "sistema não reescreve o que o modelo disse; em vez disso, a contagem e a lista apuradas pelo código vão "
        "coladas à conclusão, na verificação automática, com a marca “vale esta contagem”.")

    L.h3("Registro reprodutível das consultas", "registro")
    L.p("Toda consulta grava um dossiê em um arquivo JSON, somente para leitura, com pergunta e histórico, rota e "
        "justificativa do roteador, o //prompt// de sistema exato entregue ao modelo, os trechos consultados com o "
        "SHA-256 de cada um, os parâmetros técnicos (modelo, //digest// do modelo no Ollama, temperatura, tamanho de "
        "contexto), a resposta, o parecer estruturado, os tempos por etapa e o escopo da consulta ({f:dos}). Um selo "
        "SHA-256, calculado sobre todos os campos, é conferido em toda leitura. A gravação é exclusiva: o sistema "
        "recusa regravar um mesmo identificador, e o arquivo é marcado como somente leitura. Se a gravação falhar, o "
        "parecer ainda é entregue e a tela mostra “falha ao registrar”; perder uma resposta de um a dois minutos por "
        "uma falha de disco seria pior para o usuário do que uma consulta sem registro.")
    L.diagrama("dos", "Dossiê de reprodutibilidade, verificação do selo e reexecução", S.H_DOS, S.dossie)
    L.p("A reexecução reenvia o prompt gravado e compara o novo resultado com o original, com quatro desfechos "
        "explícitos: nada mudou; o parecer mudou (mesmo texto lido, redação diferente); o acervo mudou (o prompt "
        "difere); e o sistema mudou (o formato de saída difere). Dossiê adulterado dá erro de conflito na "
        "reexecução. O limite assumido, registrado como decisão, é que o selo detecta edição acidental ou ingênua, "
        "mas não impede quem edita o conteúdo e recalcula o //hash//: não há chave nem encadeamento entre dossiês.")
    L.p("A tela traduz esses dados em linguagem de auditor. Sob cada parecer há uma linha “Registro”, com o selo "
        "(registrado e íntegro, registro não confere, falha ao registrar, sem registro) e o botão do laudo. O laudo é "
        "um papel de trabalho, com pergunta, procedimento em prosa, documentos examinados, conclusão e código de "
        "verificação, que pode ser salvo em PDF; a verificação do acervo refaz a consulta e mostra, lado a lado e "
        "palavra a palavra, apenas as seções que mudaram.")

    L.h3("Escopo por auditoria e conversas", "escopo")
    L.p("Cada auditoria consulta só o próprio acervo. O defeito que levou a isso foi achado pelo autor: a auditoria "
        "de teste listava três documentos e as respostas citavam um quarto, importado por uma auditoria já excluída. "
        "O índice é global e por nome de arquivo, e a busca consultava todo ele. A correção envia, a cada consulta, a "
        "lista de documentos da auditoria e aplica o filtro na própria consulta ao ChromaDB, e não depois, porque os "
        "documentos de fora ocupavam a maior parte do índice e os 40 filhos mais próximos seriam quase todos "
        "deles. O recorte vale para a busca densa, o BM25, o filtro de página, a menção a arquivo e o cálculo sobre "
        "planilhas; vai selado no dossiê; e é reaplicado na verificação do acervo.")
    L.p("A auditoria também é uma pasta de conversas, como os projetos de um assistente de conversa: várias conversas "
        "compartilham o mesmo acervo importado, mas cada uma envia ao modelo apenas o próprio histórico. A memória "
        "compartilhada entre conversas foi descartada por decisão do autor, o que evita três problemas: parecer apoiado "
        "no texto que o modelo escreveu antes, em vez do documento; contexto não selado no dossiê; e janela de 16 mil "
        "tokens já próxima do limite.")

    L.h3("Governança de dados e LGPD", "governanca")
    L.p("A Fase 5 do planejamento previa mascaramento de dados pessoais, controle de acesso e registro imutável. Ela "
        "só foi implementada na Etapa 7, e com uma adaptação deliberada: como o uso é local e monousuário, e a camada "
        "de autenticação foi removida em 14 de setembro, os controles não dependem de //login//. O {q:gov} resume o "
        "que cada controle faz e onde fica o seu limite.")
    L.quadro("gov", "Controles de governança de dados e seus limites",
             ["Controle", "O que faz", "Limite assumido"],
             [
                 ["Pseudonimização por regras", "antes da vetorização e da gravação das coordenadas, troca CPF (formatado ou sem pontuação, sob o mesmo pseudônimo), RG, e-mail, telefone e nomes de pessoas físicas em contexto de qualificação civil por marcadores como [CPF_OCULTO_1]; preserva pessoas jurídicas, órgãos, normas, valores e datas",
                  "um nome solto, sem qualificação civil nem CPF ou RG por perto, não é mascarado (escolha por precisão); o PDF original continua no disco, protegido pelo controle de acesso e apagado pela eliminação"],
                 ["Acesso por perfil (RBAC)", "quatro níveis de sigilo e quatro perfis; classificação automática na ingestão; o filtro vale no índice vetorial, na busca lexical, nas análises, no cálculo sobre planilhas e no leitor (HTTP 403); documento sem classificação é tratado como restrito; reclassifica sem reindexar",
                  "o perfil é escolhido na própria máquina e enviado na requisição: segrega a visualização, mas não substitui autenticação em ambiente multiusuário"],
                 ["Eliminação sob demanda (art. 18, VI, da LGPD)", "remove, em lote, vetores, pais, coordenadas, cópia do arquivo e registros auxiliares e, se o auditor pedir, os dossiês; confere que não restou resíduo e emite um certificado com SHA-256",
                  "os dossiês só saem a pedido, por serem o registro da consulta"],
                 ["Log encadeado de governança", "grava em JSON Lines os eventos de ingestão, negação de acesso, reclassificação, reconciliação, eliminação e mudança de configuração, cada um com o //hash// da entrada anterior; nunca guarda dado pessoal cru; a cadeia é verificada na tela",
                  "detecta edição, remoção e troca de ordem das linhas, mas não impede quem reescreve o arquivo inteiro recalculando os //hashes//"],
             ], [3.0, 7.4, 5.6], fonte="Elaborado pelo autor (2026), a partir de PROJECT_CONTEXT.md, seções 3 e 6.")
    L.p("A pseudonimização muda o que o modelo lê, e o de 7 bilhões de parâmetros reagiu mal na primeira rodada: tratou "
        "o marcador de CPF como dado omitido pelo documento, e não como pseudônimo. A correção foi uma nota no //prompt//, "
        "incluída só quando há pseudônimo no contexto, de modo que o //prompt// calibrado fica intacto nos demais casos. "
        "Como as caixas das palavras mascaradas são fundidas, e não descartadas, o destaque no PDF continua caindo sobre "
        "o trecho citado.")
    L.p("A mesma etapa tratou três débitos de escala e de higiene. A leitura de todos os arquivos de pais em disco, a "
        "cada pergunta, foi trocada por um índice em memória que percebe a mudança externa pela data de modificação do "
        "diretório. Os pais sem fatia ativa no índice vetorial, deixados por uma purga parcial, passaram a ser "
        "ignorados pela busca lexical e a ser removidos por uma rotina de reconciliação. E a ingestão ganhou páginas "
        "lógicas em arquivos TXT (por quebra de página), perdeu uma espera artificial e uma limpeza destrutiva da "
        "coleção no //parser// de JSON, e passou a conter nomes de arquivo que tentavam sair da pasta de dados.")

    L.h3("Interface e rastreabilidade visual", "interface")
    L.p("A interface é uma aplicação React 19 com TypeScript, empacotada pelo Vite, estilizada com Tailwind 4 e "
        "componentes do shadcn. O shadcn não é uma dependência instalada: uma ferramenta de linha de comando copia "
        "o código-fonte do componente para o projeto, que passa a ser do projeto. A identidade visual é "
        "definida por //tokens// de design (variáveis como --background, --primary e --border); o tema escuro é um "
        "bloco que só troca os valores desses tokens, sem mexer em componente algum, com uma transição de 320 ms e "
        "respeito à preferência do sistema por menos movimento. As fontes são empacotadas no aplicativo, para que "
        "ele abra sem rede, e o contraste dos elementos reais foi medido (texto do parecer 9,7:1; rótulos 6,1:1), "
        "acima dos 4,5:1 recomendados pela diretriz de acessibilidade (WORLD WIDE WEB CONSORTIUM, 2018).")
    L.p("O leitor de documentos é o componente que realiza o requisito de rastreabilidade visual. Ele desenha o PDF do "
        "acervo com o pdf.js, em rolagem contínua, com zoom, página atual e navegação entre os trechos citados, "
        "inclusive de um documento para outro. O destaque é HTML posicionado em fração da página, a partir das "
        "coordenadas de 0 a 1 gravadas na ingestão, com mistura multiplicativa para manter a tinta do texto "
        "preta sob a cor; assim, zoom e largura do painel não exigem recalcular nada. O verde marca o fundamento (Base "
        "Normativa) e o âmbar marca o achado (Desvios Materiais). Colada ao trecho em foco, uma nota diz o tipo "
        "(fundamento, não conformidade, lacuna, citação inexistente), o motivo e o que o sistema apurou sobre o "
        "lugar (“trecho conferido · página 1”; “referência corrigida · o modelo indicou a página 54”).")
    L.p("Quatro decisões de projeto merecem registro. O leitor abre sozinho apenas com o parecer final, nunca com o "
        "rascunho do streaming, porque a página que o modelo declara durante a geração pode ser corrigida na "
        "conferência (21 de 69 citações do gabarito foram), e destacar o rascunho marcaria a página errada e depois "
        "pularia para outra. O leitor mostra a cópia indexada do arquivo, entregue pelo backend, e não o original do "
        "usuário, porque só nela o destaque é verdadeiro: é dela que saíram o texto lido pelo modelo e as coordenadas. "
        "O papel do PDF é sempre claro, também no tema escuro, porque inverter as cores do documento mudaria o que o "
        "auditor confere. E a ligação entre a citação e o trecho é feita pela linha do item no parecer, com a tela "
        "“fechando na dúvida”: um atalho no item errado levaria o auditor a conferir o trecho de outra citação, o que é "
        "pior do que não ter atalho.")
    L.p("Um trecho que o sistema não localizou abre a página que o modelo indicou, sem destaque, com um aviso de que "
        "ela não foi conferida. Um desvio sem trecho, como uma lacuna ou uma citação inexistente, não tem lugar no "
        "PDF e fica só no parecer. O sistema não afirma o que não sabe: esse é o limite assumido do requisito.")
    L.p("Em 22 de novembro, os botões de perfil e de configurações da barra lateral ganharam função real. O perfil do "
        "auditor (nome, cargo, registro profissional, organização, área de atuação e foco) alimenta o cabeçalho do "
        "laudo e as sugestões da tela inicial. As configurações de operação (o modelo, entre os instalados no Ollama; "
        "o rigor da relevância, em três modos; o contexto; a ingestão e a privacidade; o tema; a abertura automática "
        "do leitor; e a data de referência padrão) são gravadas em arquivo, aplicadas sem reiniciar o servidor e "
        "registradas no log encadeado. O perfil e o estilo de redação chegam ao //prompt// por um bloco condicional: "
        "no padrão ele é vazio, e o //prompt// continua byte a byte igual ao calibrado; quando preenchido, declara "
        "que nunca se sobrepõe às regras de evidência e vai selado no dossiê, o que preserva a reprodutibilidade.")

    L.h3("Execução local e empacotamento", "empacotamento")
    L.p("Antes, o usuário precisava subir o servidor à mão. Hoje, o processo principal do Electron inicia, vigia e "
        "encerra o backend. Ele procura um Brain-Docs já respondendo na porta 8000 e, se encontra, o adota (e não o "
        "encerra ao sair, o que preserva o fluxo de quem desenvolve o servidor em outro terminal); se a porta estiver "
        "ocupada por outro programa, não adota nem mata, e mostra a causa no selo de status; caso contrário, lança o "
        "servidor do ambiente virtual e espera a resposta por até 180 s. Ao fechar o aplicativo, derruba a árvore de "
        "processos. A primeira inicialização a frio leva cerca de 57 s, porque o servidor importa PyTorch, ChromaDB e "
        "docTR; com cache quente, cerca de 6 s. A interface mostra o estado (iniciando, online, offline) e o motivo.")
    L.p("A comunicação entre a interface e o sistema de arquivos passa por uma ponte segura: a página roda com "
        "isolamento de contexto e sem acesso ao Node, e só enxerga as funções que o //preload// expõe. No modo de "
        "produção, a interface é servida por um protocolo próprio, //app://brain-docs//, que dá à página uma origem "
        "estável, e o CORS do backend libera apenas essa origem e a do modo de desenvolvimento. O que ainda falta "
        "para distribuir o programa é o instalador: a detecção do Ollama e o download dos modelos na primeira "
        "execução, e o congelamento do backend com um empacotador. Esse é o risco técnico mais provável do "
        "empacotamento, por causa do PyTorch, do ChromaDB e do docTR, e permanece como trabalho futuro.")
