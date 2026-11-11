# Roteiro de apresentação — Brain-Docs

Apresentação Projeto 4 · 2026 · Kaue Christian & João Antônio Lopes Araújo

Este arquivo é **base de leitura**, não um texto para decorar. Cada bloco tem:

- **Fala sugerida**: o que dizer, no tempo do bloco, em linguagem de fala.
- **Base técnica**: tudo o que você precisa saber sobre aquele ponto, do mais simples ao mais complexo. Use para responder perguntas ou para aprofundar se sobrar tempo.

Marcações: **[ESSENCIAL]** não pode faltar · **[SE SOBRAR TEMPO]** · **[SÓ SE PERGUNTAREM]**.

---

## 0. Plano de tempo

Limite: **10 minutos de fala**, o resto para perguntas. Ritmo de referência: ~130 palavras por minuto. A soma abaixo dá **8min15**, deixando ~1min45 de folga para o ritmo real, que costuma ser mais lento que o ensaiado.

| Bloco | Slide | Tempo |
|---|---|---|
| Abertura (capa + "o que é") | 1–2 | 1:00 |
| **Backend** 1 · Arquitetura, ferramentas e as duas esteiras | 3 | 1:10 |
| **Backend** 2 · RAG e PDR (chunking pai–filho) | 4 | 1:10 |
| **Backend** 3 · Busca híbrida e contexto | 5 | 0:50 |
| **Backend** 4 · Resposta e guarda-corpos | 6 | 0:55 |
| **Backend** 5 · Paridade entre arquivos e índice | 7 | 0:40 |
| **Frontend** 1 · Arquitetura | 8 | 0:50 |
| **Frontend** 2 · Componentes, shadcn e experiência | 9 | 0:45 |
| **Frontend** 3 · Empacotamento | 10 | 0:45 |
| Fecho | 11 | 0:10 |
| **Total** | | **8:15** |

> As notas do apresentador dentro do deck dividem o backend de outro jeito (50 s no slide 3, 1 min no slide 4). Este roteiro redistribui para dar ao slide 3 o tempo de explicar arquitetura e ferramentas, que você pediu. Vale ajustar as notas dos slides depois.

**Abertura (1:00).** Cumprimente, diga o nome do projeto e as três partes: o que é, backend, frontend. No slide 2: o auditor cruza documentos e dados sob sigilo; um "chat com PDF" genérico inventa números, corta cláusulas e aceita premissa falsa; a proposta é uma IA **local**, **rastreável** e **determinística**, que cita a fonte e se abstém quando não há evidência.

---

# PARTE 1 — BACKEND

## Bloco 1 · Arquitetura, ferramentas e as duas esteiras (slide 3 · 1:10)

### Fala sugerida

> O backend é um servidor local em Python, que o aplicativo desktop consome por uma API REST. Ele segue uma **arquitetura em camadas**: uma camada de API que orquestra, uma de IA com o modelo e os prompts, uma de processamento de dados, e a persistência em disco. Não há banco de servidor nem nuvem.
>
> Ele faz dois trabalhos separados, as **duas esteiras** do slide. A primeira roda uma vez, quando um documento entra: extrai o texto, com OCR nas páginas ilegíveis, corta em trechos, extrai metadados por regras e grava no índice. A segunda roda a cada pergunta: roteia, busca, confere e só então chama o modelo. As duas só se encontram no índice.
>
> As ferramentas: Python 3.12 com FastAPI; LangChain para a orquestração; Ollama para rodar o modelo e os embeddings na própria máquina; ChromaDB como banco vetorial; BM25 para busca por palavra exata; pdfplumber e docTR para ler PDFs; e Pandas para as contas.

### Base técnica (do mais simples ao mais complexo)

**1. O que é, em uma frase.** Um servidor FastAPI em `127.0.0.1:8000`, 100% local. O app Electron o sobe e o consome por HTTP e SSE.

**2. Padrão de arquitetura.**
- **Arquitetura em camadas, em um monólito modular.** Um único processo Python, dividido por responsabilidade. Não é microsserviço: o uso é desktop e monousuário, então um monólito é mais simples de empacotar e de operar offline.
- **Dois pipelines independentes** (ingestão e consulta) que compartilham apenas o índice.
- **Padrão Parent Document Retriever** (do LangChain) no coração da recuperação. Detalhe no Bloco 2.
- **Roteador**: um passo que decide qual ferramenta atende a pergunta (texto, tabela ou ambos).
- Sem autenticação: removida de propósito, porque o uso é local e monousuário; por isso a API só escuta em `127.0.0.1`.

**3. Como o código é dividido** (pasta `backend/`):

| Pasta | Responsabilidade |
|---|---|
| `api/routes.py` | Rotas HTTP (`/api/ingest`, `/api/chat/stream`, `/api/documents`, `/api/status`), o roteador e a orquestração |
| `ai_engine/` | `llm_client.py` (Ollama: LLM e embeddings) e `prompts.py` (prompt do auditor e guarda-corpo) |
| `data_processing/` | Os pipelines: `ocr_pipeline`, `chunker`, `metadata_extractor`, `vector_ops` (Chroma + BM25 + busca híbrida), `pandas_calc`, `coord_store`, `token_utils`, `ingest_control`, `document_ops` |
| `parsers/` | Um agente por tipo de arquivo (`PDFAgent`, `TXTAgent`) com a mesma interface base |
| `core/config.py` | Configuração por variáveis de ambiente (`.env`) |
| `tools/` e `tests/` | Scripts de medição do índice e 76 testes automatizados |

Em disco (`data/`): `chromadb_store/` (vetores), `parent_store/` (documentos-pai em JSON), `coords_store/` (coordenadas das palavras), `structured/` (CSV/JSON para o Pandas) e `raw_pdfs/` (cópias dos arquivos).

**4. Linguagens e ferramentas** (diga o nome e o "para quê"; o "por quê" é para pergunta):

| Ferramenta | Para quê | Por que essa |
|---|---|---|
| **Python 3.12** | Linguagem do backend | `torch`, `chromadb` e `docTR` são homologados nela; no 3.14 o Pydantic v1 do LangChain emitia aviso |
| **FastAPI + Uvicorn** | API REST e streaming (SSE) | Rápido de escrever, validação com Pydantic, suporte nativo a streaming |
| **LangChain** | Orquestração: retriever, agente Pandas, integrações | Traz o `ParentDocumentRetriever` e o `EnsembleRetriever` prontos |
| **Ollama** | Roda o LLM e os embeddings localmente | Nada sai da máquina |
| **qwen2.5:7b** | O modelo que escreve o parecer | Melhor acerto e velocidade na nossa comparação (Bloco 4) |
| **nomic-embed-text** | Transforma texto em vetor (768 dimensões) | Leve, bom em português, exige prefixos de tarefa |
| **ChromaDB** | Banco vetorial persistente | Local, sem servidor, métrica de cosseno |
| **rank_bm25** | Busca lexical (palavra exata) | Complementa o vetorial em número de norma e sigla |
| **pdfplumber** | Texto nativo do PDF **e a caixa de cada palavra** | Dá as coordenadas; licença MIT (o PyMuPDF é AGPL) |
| **python-doctr** (sobre PyTorch) | OCR de páginas escaneadas | Roda local, devolve também a geometria das palavras |
| **tiktoken** | Contar tokens de verdade | O chunking e o orçamento da janela são medidos em tokens, não em caracteres |
| **Pandas** | Contas sobre planilhas CSV/JSON | Aritmética em código, não no LLM |
| **pytest** | Testes automatizados | 74 passam; 2 falhas antigas e documentadas |

**5. As duas esteiras, passo a passo.**

*Ingestão (uma vez por documento):*
1. **Extração.** O `pdfplumber` lê o texto nativo e a caixa de cada palavra, página a página.
2. **Legibilidade.** Cada página passa por uma avaliação (volume de texto, lixo tipográfico, codificação quebrada). Se reprova, vai ao OCR.
3. **OCR (docTR).** Em lotes de 4 páginas, para dar para cancelar no meio. Devolve texto e geometria.
4. **Coordenadas.** Normalizadas de 0 a 1 e gravadas por arquivo e página (base do destaque visual futuro).
5. **Chunking.** Pai–filho, no Bloco 2.
6. **Metadados por regras, sem LLM.** Tipo de documento, jurisdição, data de publicação e **vigência** (vigente, revogado ou indeterminado, com "revogado por"). Exemplo real: a Resolução CFC 1.203/2009 sai marcada como revogada pela 1.599/2020. Não usamos LLM aqui para não alucinar uma data.
7. **Índice.** Embeddings dos filhos no ChromaDB; pais em `parent_store`; coordenadas em `coords_store`.

*Pergunta (a cada consulta):* condensação da pergunta → roteador → busca → montagem do contexto → guarda-corpo → modelo → streaming. Detalhe nos Blocos 3 e 4.

---

## Bloco 2 · RAG e PDR: o chunking pai–filho (slide 4 · 1:10) — **o mais importante**

### Fala sugerida

> RAG significa **geração aumentada por recuperação**. Em vez de esperar que o modelo se lembre do documento, o sistema primeiro **busca** os trechos relevantes no acervo e entrega ao modelo como contexto, para ele responder só com base neles e citar a fonte. Em auditoria isso importa porque o acervo muda, tem norma revogada, e a resposta precisa ser verificável.
>
> O ponto delicado é o **tamanho do trecho**. Pequeno demais, perde contexto: a cláusula se separa da disposição que ela rege. Grande demais, o vetor fica diluído e a busca erra. A solução é o **PDR, Parent Document Retriever**: indexamos pedaços pequenos, os **filhos**, de 180 tokens, para a busca ser precisa; mas, quando achamos um filho, entregamos ao modelo o **pai** inteiro, de 1.500 a 2.000 tokens, cortado em fronteiras da própria norma: capítulo, artigo, parágrafo.
>
> O impacto foi medido: a mediana do pai foi de 217 para 1.505 tokens, os fragmentos inúteis caíram de 14% a zero, e todas as páginas passaram a guardar a coordenada de cada palavra.

### Base técnica (do mais simples ao mais complexo)

**1. O que é RAG, em três passos.** (1) *Indexar*: transformar os documentos em trechos e vetores. (2) *Recuperar*: dada a pergunta, achar os trechos mais próximos. (3) *Gerar*: entregar esses trechos ao modelo e pedir a resposta.

**2. Por que RAG e não outra coisa.**
- *Treinar o modelo (fine-tuning)* com os documentos: caro, não atualiza quando uma norma é revogada e não aponta a fonte.
- *Colar tudo no prompt*: a janela é limitada (16.384 tokens no nosso caso) e o acervo é muito maior.
- *RAG*: atualiza só reindexando, cita arquivo e página, e roda local.

**3. O que é um embedding.** Um texto vira um vetor de números (768 no `nomic-embed-text`); textos de sentido parecido ficam próximos. A busca vetorial é "achar os vetores mais próximos do vetor da pergunta".

**4. Cosseno em vez de L2.** O ChromaDB usava distância L2 por padrão, que depende da *magnitude* do vetor, e a magnitude acompanha o tamanho do trecho: o índice premiava trechos de tamanho parecido com o da pergunta, não de sentido mais próximo. Trocamos para **cosseno**, que é a métrica com a qual o modelo foi treinado. Só vale em índice criado do zero, por isso foi preciso reindexar.

**5. Prefixos do nomic.** O `nomic-embed-text` pede `search_document:` ao indexar e `search_query:` ao consultar. Sem isso a qualidade cai.

**6. O dilema do tamanho do trecho** (a razão de existir do PDR).

| | Trecho pequeno | Trecho grande |
|---|---|---|
| Busca | Vetor focado, **acha melhor** | Vetor "diluído", acha pior |
| Contexto para o modelo | **Perde** (a cláusula se separa do que ela rege) | Preserva |

**7. O PDR resolve os dois lados.**
- **Filho** (180 tokens, sobreposição de 36): é o que vira vetor e é encontrado pela busca.
- **Pai** (1.500–2.000 tokens, sobreposição de 200): é o que o modelo lê.
- O elo é um identificador (`doc_id`) gravado no metadado de cada filho. A busca acha filhos, resolve o `doc_id`, remove duplicatas e devolve os pais.
- Onde ficam: filhos no ChromaDB; pais em JSON em disco (`parent_store`).

**8. Por que isso "impacta tanto".** Três efeitos:
1. *Precisão da busca*: o vetor é de um fato, não de uma página inteira.
2. *Qualidade da resposta*: o modelo recebe a cláusula **junto** do que ela rege, o que um corte por tamanho fixo separava.
3. *Citação*: o pai carrega marcadores de página, então a fonte aponta a página certa.

**9. Cortes em fronteiras normativas.** O divisor tenta cortar, nesta ordem: Capítulo › Título › Seção › Subseção › Cláusula › Artigo › Parágrafo (§) › Anexo › inciso › alínea › fronteira de página › parágrafo. Só cai no corte "cego" se nenhuma fronteira da norma couber. Medido: 3 de 3 cortes do edital caíram em fronteira normativa (CAPÍTULO III, Art. 14º, Art. 23º).

**10. Tokens de verdade, não caracteres.** O tamanho é medido com `tiktoken` (cl100k). O modelo `qwen` tokeniza dígitos um a um, então esse contador subestima texto com muitos números em até ~18%. Por isso a reserva da janela subiu de 3.000 para 4.000 tokens.

**11. O marcador de página.** O texto de cada página é concatenado ao do arquivo com um marcador `--- [Documento: X | Página: N] ---`. Se um pai começa no meio de uma página, o marcador da página corrente é reemitido no topo dele. Assim o modelo sempre sabe de qual página está lendo.

**12. Fragmentos degenerados.** Antes, 14,1% dos pais eram lixo ("FIM", "REFERÊNCIAS"). Agora o resto pequeno (abaixo de 120 caracteres) é **fundido ao anterior**, nunca descartado; um documento legitimamente curto continua indexado.

**13. A descoberta que explica o resultado** **[SE SOBRAR TEMPO / SÓ SE PERGUNTAREM]**. O pai estava 4,3× menor que a especificação, e a causa registrada na auditoria (medir em caracteres em vez de tokens) estava incompleta. O gargalo real: cada **página** do PDF era um documento separado, e o divisor corta *por documento*, então nenhum pai podia passar do tamanho de uma página (mediana de uma página: 776 caracteres, igual à mediana dos pais). A correção foi **concatenar as páginas do arquivo antes de cortar**. É a mesma razão pela qual o projeto usa PDR.

**14. Números** (medidos por script no índice real, antes e depois da reindexação):

| Métrica | Antes | Depois |
|---|---|---|
| Mediana de tokens por pai | 217 | **1.505** |
| Pais dentro de 1.500–2.000 tokens | 0 de 327 | 25 de 48 |
| Fragmentos degenerados | 14,1% | **0%** |
| Páginas com coordenadas | 0% | **100%** |
| Documentos-pai | 327 | 48 |

Sobre o "25 de 48 e não 100%": é limite do material (as páginas são blocos inteiros que não cabem sempre na faixa), nenhum pai ficou *acima* do limite. **[SÓ SE PERGUNTAREM]**

---

## Bloco 3 · Busca híbrida e montagem do contexto (slide 5 · 0:50)

### Fala sugerida

> Na pergunta, a busca combina **dois métodos**, porque cada um erra onde o outro acerta. A vetorial encontra pelo sentido, mesmo com outras palavras, mas é fraca com número de norma e sigla. O **BM25** completa: acha o termo exato, ignora acento e caixa e preserva códigos como 1.203/2019. As duas listas são combinadas com peso igual.
>
> Depois vêm **filtros em código**: se a pergunta cita "página 45" ou um arquivo, o filtro é determinístico, e ele usa a pergunta **original**, não a reescrita do modelo, porque essa reescrita já inventou palavras que travaram a busca no arquivo errado.
>
> Por fim, o contexto respeita a janela de 16 mil tokens menos 4 mil de reserva. Se não cabe, saem os trechos menos relevantes, e só o que o modelo leu é citado como fonte.

### Base técnica

**1. Reescrita da pergunta.** Em conversa com histórico, o LLM reescreve a pergunta para ficar independente ("e o prazo?" → "qual o prazo do contrato 045/2024?"). A saída passa por um **saneador**: remove preâmbulo ("Pergunta independente:"), comentários do modelo sobre a própria tarefa, aspas, e descarta paráfrase longa demais (sinal de que explicou em vez de reformular). Sem histórico, a pergunta segue como está.

**2. Busca vetorial.** Acha os **filhos** mais próximos no ChromaDB e traz os **pais**.

**3. Busca lexical (BM25).** Roda sobre os **pais**. Tokenização própria: sem acento, sem caixa, alfanumérica; códigos compostos saem inteiros **e** em partes (`1.203/2019`, `1203`, `2019`). A tokenização padrão da biblioteca (`split()`) deixava a pontuação grudada, e qualquer termo no fim de uma frase ficava inencontrável.

**4. Combinação.** `EnsembleRetriever` do LangChain, pesos 0,5 e 0,5, até 10 resultados.

**5. Filtros determinísticos.** Detectam "página N" e nome (ou parte do nome) de arquivo na pergunta e buscam diretamente nos pais. Os resultados desse filtro ficam no topo do contexto. **O filtro usa a pergunta original.** Bug real que motivou isso: "o que diz a página 45?" foi reescrita como "...do documento..." e a palavra "documento" casou com `documento.pdf`, escondendo a página 45 de outro arquivo.

**6. Orçamento de tokens.** Janela do modelo (16.384) menos a reserva de resposta (4.000) = cerca de 12.400 tokens de contexto. Os pais entram em ordem de relevância até estourar; **os menos relevantes saem** e **só os que entraram viram fonte citada**. Medido em execução real, na época em que a janela era de 8.192 tokens: 10 pais somaram 14.487 tokens, o contrato pedido foi cortado em silêncio e o modelo respondeu que ele não existia, enquanto a API o listava como fonte. Citar o que o modelo não leu é pior do que citar menos.

**7. Cada bloco leva o cabeçalho** `[Arquivo: X, Páginas: a–b]` e os marcadores internos de página.

**8. A degradação silenciosa** **[SÓ SE PERGUNTAREM]**. Ao recriar o ambiente em Python 3.12, o `rank_bm25` não estava declarado nas dependências. Nada quebrou: a busca caiu em silêncio para vetorial pura, sem a metade lexical, em todas as perguntas. Foi detectado ao rodar o sistema de verdade; a dependência passou a ser declarada.

---

## Bloco 4 · Resposta e guarda-corpos (slide 6 · 0:55)

### Fala sugerida

> A ideia central do projeto está neste slide: **o que o modelo não faz bem, o código faz.**
>
> O **roteador** classifica a pergunta em texto, tabela ou os dois. As contas rodam em **Pandas**, não no modelo, e se o agente não converge o sistema se abstém.
>
> E o **guarda-corpo**. No exemplo, perguntamos sobre a Resolução CFC 9.999/2099, que não existe na base. O modelo sozinho tratou a norma como real e ainda inventou um desvio. Escrever uma instrução no prompt não resolveu. A solução foi em código: antes de chamar o modelo, o sistema confere as normas citadas contra o contexto e injeta um alerta. Resultado: o modelo diz que não é possível verificar e aponta como desvio uma citação inexistente na base.
>
> O parecer sai em quatro seções, escrito pelo qwen2.5 de 7 bilhões de parâmetros, com temperatura zero.

### Base técnica

**1. Roteador.** O LLM recebe a pergunta e o histórico e devolve um destino com **saída estruturada** (um modelo Pydantic): `SEMANTIC`, `TABULAR` ou `HYBRID`, com uma justificativa. Se a saída estruturada falha, há um *parser* de reserva e, por último, o padrão é `SEMANTIC`. **Fallback:** se escolhe `TABULAR` mas não há planilha carregada, a pergunta é reclassificada para `SEMANTIC`.

**2. Cálculo (TABULAR).** Um agente Pandas do LangChain lê todos os CSV e JSON de `data/structured/` e escreve código Pandas que roda sobre os DataFrames em memória. **A aritmética é do Python, não do modelo.** Se o agente estoura o limite de iterações, o sistema devolve uma abstenção em português, em vez da mensagem técnica do LangChain. **Limite conhecido:** um erro de *parsing* do agente (o modelo responde fora do formato esperado) ainda pode vazar em inglês; é um bug registrado e não corrigido. **[SÓ SE PERGUNTAREM]**

**3. HYBRID.** Roda a busca documental e o Pandas, e entrega os dois ao modelo no mesmo prompt (regra no texto, dado na tabela).

**4. Guarda-corpo determinístico** (`detectar_referencias_nao_evidenciadas`). Uma expressão regular encontra, na **pergunta**, referências normativas (resolução, lei, decreto, portaria, NBC...) com número de pelo menos 3 dígitos. Para cada uma, o código procura o número no **contexto recuperado**. As que não aparecem entram no prompt como um bloco "ALERTA DE PREMISSA" **imperativo**: é proibido afirmar qualquer coisa sobre o conteúdo delas; o parecer deve dizer que a referência não consta na base; e o desvio é registrado como "citação inexistente na base documental fornecida". Por que em código: instrução em prosa não bastou (o modelo obedecia numa seção e ignorava em outra).

**5. Prompt do auditor.** Persona de auditor independente com ceticismo profissional (NBC TA 200), proibido de presumir conformidade sem evidência textual, e saída fixa em quatro seções: **Parecer · Base Normativa · Desvios Materiais · Relação de Evidências**.

**6. Parâmetros do modelo.** `qwen2.5:7b` via Ollama; temperatura 0; janela de 16.384 tokens; teto de 1.536 tokens de resposta. Se a resposta bate no teto, a tela mostra um aviso explícito de "parecer interrompido", em vez de passar texto cortado por completo.

**7. Streaming.** A rota `/api/chat/stream` usa SSE: eventos `status` (cada etapa), `token` (pedaços do texto), `done` (com as fontes) e `error`.

**8. Por que o qwen2.5:7b.** Comparação no pipeline real, 13 perguntas × 3 repetições (10 dentro do escopo, 3 fora, para testar abstenção): **qwen 36/39, llama3.1 27/39, gemma3 30/39 (inflado)**. O gemma inventou o conteúdo de uma norma inexistente; o llama entrou em laço de repetição reproduzível (uma resposta durou 28 min). Com a configuração final, o qwen chegou a **39/39**. Ressalva honesta: corpus sintético pequeno, é indicativo, não prova estatística.

**9. Limites que a banca pode tocar** **[SÓ SE PERGUNTAREM]**:
- A busca **sempre** devolve os 10 melhores, mesmo se irrelevantes: ainda não há limiar de relevância. A abstenção vem do guarda-corpo e do prompt, não de um corte por similaridade (próxima etapa).
- O prompt prevê três estados de evidência (direta, aproximada, abstenção), mas o modelo ainda não os declara de forma confiável.
- Em perguntas sobre uma página intermediária de um pai multipágina, o modelo às vezes diz que a página não está no contexto, mesmo estando.
- A saída é markdown, não JSON tipado; isso é pré-requisito do destaque visual no PDF.

---

## Bloco 5 · Paridade entre arquivos e índice (slide 7 · 0:40)

### Fala sugerida

> Um índice só é confiável se sempre reflete os arquivos que o usuário vê. Por isso a importação é **tudo ou nada**: se falha ou é cancelada no meio, apagamos o que já entrou. Enquanto um arquivo está sendo indexado, ele fica **invisível** para a busca. A remoção é **completa**: tira o documento do índice, das auditorias e do histórico enviado ao modelo, para ele não lembrar de algo que o usuário apagou. E há um **diário**: se o app cair no meio, o arquivo incompleto é descartado na próxima abertura.
>
> Isso foi medido: ao reindexar tudo do zero, 47 dos 48 documentos-pai saíram idênticos byte a byte; os metadados bateram 15 de 15; e depois de cancelar ou remover não sobrou nada no disco.

### Base técnica

**1. O problema.** O índice é gravado em lotes. Uma falha ou parada no meio deixava fatias de um arquivo incompleto, que a busca passava a usar, e o modelo respondia com segurança sobre um documento que só conhecia em parte.

**2. Tudo ou nada.** Qualquer saída que não seja "indexou por inteiro" apaga, antes de soltar a trava do arquivo: vetores, pais, coordenadas e a cópia do upload. Isso vale para cancelamento, exceção e erro do parser.

**3. Invisível até terminar.** O arquivo em indexação é filtrado da recuperação. Teste real: uma pergunta feita no meio de uma importação, com 4 pais já no índice, voltou com **0 fontes**.

**4. Remoção completa.** `DELETE /api/documents`: cancela a indexação se estiver em curso, espera parar e apaga de todos os lugares onde o documento deixa rastro. Na interface, também sai de todas as auditorias que o listavam, e os pareceres que o citaram ficam marcados como "fonte removida" e **deixam de ser enviados ao modelo como histórico** (o texto deles carrega fatos do documento removido).

**5. Cancelamento cooperativo.** Não se mata a thread (uma chamada ao Chroma interrompida no meio é exatamente o que corrompe). O pipeline checa o cancelamento entre páginas, entre lotes de OCR e entre lotes de indexação.

**6. Diário de indexação.** Uma marca é gravada ao começar e só apagada quando o índice do arquivo está consistente. Se o processo morre no meio, a marca sobrevive e, na subida, o backend purga o que ela aponta. Testado matando o `uvicorn` no meio de uma indexação.

**7. Os números** (medidos):
- **47 de 48** pais idênticos byte a byte ao reindexar do zero em Python 3.12 (o 48º difere em 2 caracteres, na parte que passa pelo OCR).
- **15 de 15** campos de metadados corretos contra um gabarito declarado de antemão (3 documentos sintéticos).
- **0** resquícios no disco após cancelar ou remover (lido direto do SQLite do Chroma e das pastas).

**8. Como validamos** **[SÓ SE PERGUNTAREM]**. Os testes unitários passavam e **não** pegaram nenhum dos bugs mais sérios. O que pegou foi rodar o sistema de verdade: Ollama real, `uvicorn` real, PDFs reais, e o app Electron real dirigido por script. Exemplos de achados só assim: o BM25 perdendo termo no fim de frase; a reescrita da pergunta travando o filtro no arquivo errado; o `rank_bm25` ausente degradando a busca em silêncio; o sistema citando como fonte um trecho que o modelo nunca leu.

---

# PARTE 2 — FRONTEND

## Bloco 6 · Arquitetura (slide 8 · 0:50)

### Fala sugerida

> O frontend é um aplicativo desktop em **Electron**, dividido em **três camadas**. O **processo principal** é a casca: abre a janela, serve a interface por um protocolo próprio, o `app://brain-docs`, expõe arquivos e pastas por IPC e sobe o backend. O **preload** é a fronteira de segurança: pelo contextBridge, a interface só enxerga um objeto, `window.electron`, sem acesso ao Node. E a **interface** é uma aplicação **React 19** com **TypeScript**, empacotada pelo **Vite**, estilizada com **Tailwind 4** e componentes do **shadcn**.
>
> Os dados do usuário ficam em JSON no perfil do Windows: uma pasta por auditoria, com metadados, documentos e conversa. O índice, esse sim, fica no backend.

### Base técnica (do mais simples ao mais complexo)

**1. O que é o Electron, e por que ele.** Um aplicativo web (HTML, CSS, JS) rodando dentro de um Chromium embutido, com um processo Node por trás. Escolhemos por três motivos: o app precisa **acessar arquivos do disco** (importar PDFs), **subir e controlar o backend** como processo filho, e funcionar **100% local**. Um site no navegador não faria nenhum dos três. (Nota: o planejamento original previa Tauri; a implementação foi em Electron, e essa troca ainda não foi registrada como decisão formal.)

**2. As três camadas.**

| Camada | Arquivos | Faz |
|---|---|---|
| **Processo principal** (Node) | `electron/main.ts`, `backend.ts`, `ipc/files.ts`, `ipc/dirs.ts` | Janela, protocolo `app://`, IPC de arquivos e pastas, gerencia o backend |
| **Preload** | `electron/preload.ts` | Expõe `window.electron` (`files`, `dirs`, `backend`) via `contextBridge` |
| **Renderer** (a página) | `src/` | A interface React |

**3. Segurança do Electron.** `contextIsolation` ligado e `nodeIntegration` desligado: a página não toca o Node nem o sistema de arquivos diretamente, só chama as funções que o preload expõe. O objeto exposto é congelado.

**4. O protocolo `app://brain-docs`.** Em produção, o processo principal serve a pasta `dist/` por um esquema próprio, só de dentro dela (com checagem contra sair do diretório). Isso dá à página uma **origem estável**, que o CORS do backend consegue liberar sem abrir a API para qualquer página: o backend aceita só `app://brain-docs` e `http://localhost:5173` (modo de desenvolvimento).

**5. Estrutura do renderer** (`frontend/src/`):

| Pasta | Conteúdo |
|---|---|
| `pages/`, `layouts/` | A página e o layout do app |
| `features/` | Funcionalidades: `SideBar`, `useImportacao` (fila), e `home/` (conversa) |
| `features/home/` | `QueryTerminal`, `MensagensChat`, `Composer`, `TrilhaAuditoria`, `AnswerMarkdown`, `NewAuditDialog`, `ConversaVazia` |
| `components/ui/` | Os componentes do shadcn |
| `context/` | Estado compartilhado (React Context): auditoria aberta, lista de auditorias, documentos, barra lateral, tema |
| `hooks/` | `useStatusBackend`, `useTextoSuave`, `useUsuario` |
| `services/` | Camada que fala com o mundo: `apiService` (HTTP/SSE), `fileService` e `dirService` (IPC), `auditService`, `documentService` |
| `types/` | Tipos TypeScript, inclusive o contrato do `window.electron` |

**6. Estado.** React Context e hooks, sem biblioteca de estado global: o app é pequeno e o estado é local. As **rotas** são por *hash* (`#/app/:audit`), que não dependem de um servidor reescrever URLs.

**7. Comunicação com o backend.** HTTP/JSON para as rotas comuns; **SSE** para o parecer em streaming (`fetch` + leitura do fluxo, com `AbortController` para o botão de parar). O upload de arquivo vai como `multipart`: o processo principal lê os bytes do disco e a página os envia.

**8. Persistência local.** Em `<perfil do usuário>/data/user_data/audits/`: um `general.json` (usuário e lista de auditorias) e uma pasta por auditoria com `meta.json`, `docs.json` e `cont.json` (conversa, com a trilha e as fontes de cada parecer). Tudo por IPC.

**9. Build.** O Vite gera o renderer (`dist/`) e também o processo principal e o preload (`dist-electron/`). `npm run dev` sobe Vite + Electron; `npm start` roda a versão de produção.

---

## Bloco 7 · Componentes, shadcn e experiência (slide 9 · 0:45)

### Fala sugerida

> Para os componentes usamos o **shadcn**. Ele não é uma biblioteca instalada: é um conjunto de componentes acessíveis cujo **código é copiado para o nosso projeto** por uma ferramenta de linha de comando, então o código é nosso e podemos adaptar. Eles se apoiam em primitivos acessíveis e em Tailwind, e todas as cores vêm de **variáveis de design**: background, primary, border. Por isso o tema escuro foi só trocar os valores dessas variáveis, com um fade de 320 milissegundos.
>
> Em cima disso, a experiência: o parecer chega em **streaming**, com cada etapa e seu tempo; cada resposta mostra as **fontes** consultadas; a importação é uma **fila** cancelável; e o app mostra se o backend está iniciando, online ou offline.

### Base técnica

**1. O que é o shadcn/ui** (a pergunta mais provável do bloco).
- **Não é uma dependência.** Rodamos `npx shadcn add button` e o **arquivo-fonte** do componente é copiado para `src/components/ui/`. A partir daí é código do projeto.
- **Vantagens:** controle total (sem brigar com uma biblioteca fechada), acessibilidade herdada dos primitivos, consistência visual e nenhum *lock-in*.
- **Do que é feito:** primitivos acessíveis sem estilo (aqui o **Base UI**, `@base-ui/react`, no estilo `base-vega`), **Tailwind CSS** para o visual e **variáveis CSS** para as cores.
- **Tokens de design:** nomes como `--background`, `--primary`, `--border`, `--muted-foreground` são o contrato; o visual da marca entra mudando os **valores**. Por isso o tema escuro é um bloco `.dark` que só troca valores, sem alterar nenhum componente.
- **No projeto:** 11 componentes (`button`, `dialog`, `card`, `badge`, `input`, `textarea`, `label`, `separator`, `tooltip`, `collapsible`, `progress`), ícones da `lucide-react`.

**2. Tailwind 4.** Configuração direta no CSS (`@theme`), sem arquivo de configuração separado. O mesmo arquivo (`App.css`) guarda os tokens, as fontes e as animações.

**3. Identidade visual.** Cinza neutro com um único verde de acento e um âmbar só para "achado de auditoria". Três fontes empacotadas no app (Cormorant Garamond nos títulos, Lora no texto, JetBrains Mono nos rótulos): nada é carregado da internet.

**4. Componentes do app** (os próprios, em cima do shadcn): barra lateral com auditorias e documentos; terminal de consulta; mensagem do parecer com selos "Consultados"; campo da pergunta; trilha da consulta; diálogo de nova auditoria; item de documento com confirmação de remoção; item da fila de importação.

**5. Parecer em streaming.** O serviço lê o fluxo SSE e entrega os eventos à tela: etapas (`roteando`, `buscando`, `calculando`, `gerando`) com o tempo de cada uma e o texto. Um hook (`useTextoSuave`) revela o texto em ritmo contínuo, porque o Ollama entrega em rajadas. O parecer é renderizado em markdown (`react-markdown`), com as quatro seções como etiquetas.

**6. Fontes e trilha.** Os arquivos e páginas consultados e a trilha de etapas ficam gravados no `cont.json`, junto do parecer: é o embrião do log de reprodutibilidade.

**7. Importação em fila.** Vários arquivos de uma vez, **indexados um por vez** (o gargalo é OCR e Ollama, que não ganham em paralelo); cada item pode ser cancelado, e um nome repetido na fila é recusado.

**8. Tema claro/escuro.** Acompanha o tema do Windows até o usuário escolher (a escolha fica salva). A troca é um **fade** de 320 ms (View Transitions API), e é instantânea se o usuário pediu movimento reduzido. Contraste conferido (texto ≥ 9,7:1).

**9. Selo de status.** A tela combina o `/api/status` do backend com o estado que o processo principal conhece (por IPC), para mostrar **Iniciando**, **Online** ou **Offline** e o motivo.

---

## Bloco 8 · Empacotamento (slide 10 · 0:45)

### Fala sugerida

> Sobre o empacotamento: hoje o Brain-Docs abre como um **aplicativo desktop de um clique**, porque o Electron **sobe o próprio backend**. O app procura um Brain-Docs já rodando; se há um, adota; senão, lança o servidor do ambiente virtual e espera ele responder, mostrando o selo Iniciando, que vira Online. Ao fechar, encerra tudo.
>
> E, com honestidade, o que **falta**: o Ollama ainda é um pré-requisito manual, e ainda **não existe o instalador `.exe`**. Os dois são o próximo passo do empacotamento.

### Base técnica

**1. O que "empacotado" significa hoje.** O app roda em modo produção (`npm start`), servindo a interface por `app://`, com o backend gerenciado pelo processo principal. **Não há instalador**: o usuário ainda precisa do repositório, do ambiente virtual Python e do Ollama.

**2. Backend gerenciado** (`electron/backend.ts`):
1. A janela abre **sem esperar** o backend.
2. Se já responde um Brain-Docs na porta 8000, **adota** (e não o encerra ao sair; útil para quem desenvolve o backend em outro terminal).
3. Se a porta estiver ocupada por **outro programa**, não adota nem mata: mostra a causa no selo.
4. Senão, lança `venv\Scripts\python.exe -m uvicorn` em `127.0.0.1:8000` e espera `/api/status` por até 180 s.
5. Se o processo cai, o estado vai a "falha" com a causa extraída do log (`userData/logs/backend.log`).
6. Ao fechar o app, **derruba a árvore de processos** (nenhum órfão; testado).

**2. Tempos medidos.** Primeira inicialização a frio: **~57 s** (o backend importa torch, chromadb e docTR). Com cache quente: ~6 s.

**3. Variáveis de ambiente.** `BRAIN_DOCS_PYTHON` (outro interpretador) e `BRAIN_DOCS_NO_BACKEND=true` (o app não gerencia o backend).

**4. O que falta, em ordem**:
- **Ollama**: detectar, avisar e baixar os modelos na primeira execução (~1 dia estimado).
- **Instalador**: congelar o backend com **PyInstaller** (`--onedir`, não `--onefile`) e empacotar com **electron-builder**, movendo os dados do backend para o perfil do usuário (2 a 4 dias estimados). **O risco técnico está no `torch`, no `chromadb` e no `docTR` sob o PyInstaller.**
- O ícone do app (`frontend/build/icon.ico`) e o ponto de entrada para o electron-builder já estão prontos.

**5. Como foi desenvolvido e validado.** O projeto é desenvolvido em paralelo por mais de um agente de IA; um documento único (`PROJECT_CONTEXT.md`) registra o estado real, as decisões e a evidência de cada item. Nenhuma etapa é dada como concluída sem rodar o sistema de verdade. Resultado atual: **74 testes automatizados passando** (2 falhas antigas e documentadas, de testes com *mock* desatualizado) e fluxos conferidos no Electron real, com `uvicorn` e Ollama reais, dirigido por script.

---

# Fecho (slide 11 · 0:10)

> O Brain-Docs é uma IA de auditoria local que cita a fonte e se abstém quando não há evidência. No backend, os trechos são cortados em fronteiras normativas, a busca combina sentido e termo exato, e o código decide o que o modelo não deve decidir. No frontend, um app Electron com React sobe o próprio backend e mostra ao auditor cada etapa. O próximo passo é a rastreabilidade visual: clicar na citação e ver o trecho destacado no PDF. Obrigado; ficamos à disposição para as perguntas.

---

# Perguntas prováveis e respostas curtas

**Por que rodar local, e não na nuvem?** Os documentos de auditoria são sigilosos; enviá-los a um serviço externo não é uma opção. Tudo (modelo, embeddings, índice) roda na máquina.

**Qual a diferença para o ChatGPT com um PDF anexado?** Um chat genérico responde ao que é perguntado e aceita a premissa da pergunta. Aqui o código confere as normas citadas antes do modelo, as contas rodam em Pandas, o texto é cortado em fronteiras normativas, a busca é híbrida, e a resposta cita arquivo e página. E nada sai da máquina.

**Como evitam alucinação?** Não eliminamos; **reduzimos e tornamos verificável**. Contas em código; guarda-corpo contra norma inexistente; só se cita o que o modelo leu; prompt com seções fixas; temperatura 0. Limite: o modelo ainda pode errar a página de uma citação em alguns casos.

**O que é um embedding? E por que cosseno?** Texto vira vetor; textos de sentido parecido ficam próximos. Cosseno mede o ângulo entre vetores e ignora a magnitude, que acompanha o tamanho do trecho e distorcia a busca.

**Por que não usar só busca vetorial?** Ela é ruim com número de norma e sigla. O BM25 completa com o termo exato.

**O que é PDR e por que não cortar por tamanho fixo?** Busca em trechos pequenos (precisão) e entrega do bloco grande (contexto). Corte fixo separa a cláusula da disposição que ela rege.

**E PDF escaneado?** A página é avaliada; se ilegível, vai ao OCR (docTR), que também devolve a posição de cada palavra.

**Como sabem que funciona?** Rodamos o sistema de verdade e medimos por script: mediana de 217 para 1.505 tokens, 0% de fragmentos degenerados, 47/48 pais idênticos ao reindexar, 15/15 metadados, 39/39 no gabarito de perguntas. Ressalva: o gabarito é sintético e pequeno.

**Por que o qwen2.5 de 7B?** Cabe em uma GPU de 8 GB, e na nossa comparação teve o melhor acerto e a melhor velocidade.

**Quanto tempo leva uma resposta?** De uns 30 segundos a 2 minutos, porque o modelo roda localmente; por isso a interface mostra cada etapa. A primeira inicialização leva cerca de 1 minuto.

**Por que Electron?** Precisamos acessar arquivos do disco, subir o backend como processo filho e rodar offline; um site no navegador não faz isso.

**O que é o shadcn?** Componentes cujo código é copiado para o projeto (não é uma dependência), baseados em primitivos acessíveis, Tailwind e variáveis de design.

**Já tem instalador?** Não. O app já abre como um aplicativo de um clique e sobe o próprio backend; o instalador (PyInstaller + electron-builder) e a detecção do Ollama são o próximo passo.

**E a segurança e a LGPD?** Tudo local, a API escuta só em `127.0.0.1` e não há envio a terceiros. Controle de acesso por perfil, mascaramento de CPF e rotina de exclusão de dados pessoais **não estão implementados**: fazem parte das etapas futuras.

**Quais as limitações?** (1) Ainda não há limiar de relevância: a busca devolve sempre 10 trechos. (2) O modelo às vezes erra a página de uma citação. (3) A saída é texto, não estruturada, o que impede, por ora, o destaque no PDF. (4) Não há comparação em lote entre planilha e norma nem entre documentos. (5) Sem instalador. (6) O agente de cálculo pode, em alguns casos, devolver um erro técnico em inglês em vez de se abster.

**Qual o próximo passo?** Rastreabilidade visual: clicar na citação e ver o trecho destacado no PDF. A base já existe, porque as coordenadas de cada palavra são guardadas na indexação.

---

# Glossário de bolso

| Termo | Em uma frase |
|---|---|
| **RAG** | Buscar trechos relevantes e dá-los ao modelo como contexto, em vez de confiar na memória dele |
| **PDR** | Parent Document Retriever: busca em trechos pequenos, entrega o bloco grande |
| **Embedding** | Texto transformado em vetor numérico; sentido parecido, vetor próximo |
| **Cosseno** | Medida de proximidade entre vetores pelo ângulo, ignorando o tamanho |
| **BM25** | Busca por palavra exata, com ponderação de raridade do termo |
| **Token** | Pedaço de texto que o modelo conta (mais ou menos uma sílaba a uma palavra curta) |
| **Janela de contexto** | O máximo de tokens que o modelo lê de uma vez (16.384 aqui) |
| **OCR** | Reconhecimento de texto em imagem (páginas escaneadas) |
| **SSE** | Server-Sent Events: o servidor envia o texto aos poucos, por uma conexão aberta |
| **IPC** | Comunicação entre processos do Electron (a página pede, o processo principal faz) |
| **contextBridge** | A ponte segura que expõe só funções escolhidas à página |
| **Tokens de design** | Variáveis (`--primary`, `--border`...) que definem as cores; trocar o valor troca o tema |
| **Guarda-corpo** | Regra em código que roda antes do modelo, em vez de depender do prompt |
