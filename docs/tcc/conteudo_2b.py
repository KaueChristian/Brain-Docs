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
    L.p("As responsabilidades do backend se dividem em quatro pastas. A camada de API (//routes.py//) orquestra os dois "
        "pipelines e as rotas de ingestão, consulta, documentos e registro. A camada de IA contém o cliente do "
        "Ollama, o //prompt// do auditor e o módulo //parecer.py//, que define o esquema do parecer e confere as "
        "citações. A camada de processamento de dados reúne o OCR, o fatiador pai–filho, o extrator de metadados, "
        "a busca híbrida, o armazenamento das coordenadas e o agente de cálculo. Por fim, os //parsers// seguem uma "
        "interface comum por tipo de arquivo. O {q:pilha} resume as tecnologias e o motivo de cada escolha.")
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
                 ["pytest", "testes automatizados", "209 testes ao fim de 11/11/2026"],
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
