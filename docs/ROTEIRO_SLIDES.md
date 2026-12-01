# Roteiro por slide — Brain-Docs (TCC)

Segue o deck **"Brain-Docs — Apresentação do TCC"** (17 slides, versão de 24/11/2026), na ordem dele. Cada slide tem:

- **Fala**: o que dizer, em linguagem de fala (cabe no tempo indicado, ~130 palavras por minuto).
- **Por baixo**: a camada técnica (stack, divisão do código, arquitetura) para aprofundar ou responder pergunta.
- **Se perguntarem**: respostas curtas.

Os tempos são os das notas do apresentador do próprio deck. Somam **cerca de 14 min**; se o limite for 10, veja "Como cortar" no fim.

> O `docs/ROTEIRO_TELAS.md` tem o passo a passo de **demonstração ao vivo** do app (use no slide 10). O `docs/ROTEIRO_APRESENTACAO.md` é de uma versão anterior do deck e está desatualizado.

---

## Bloco 1 — O problema e a proposta

### Slide 1 · Capa (0:30)

**Fala**
> Boa tarde. Somos Kauê e João, e este é o **Brain-Docs**: uma IA de auditoria que roda inteira na máquina do auditor, cita o que leu e guarda a prova de como respondeu. Vou mostrar o problema, como o sistema é construído, o que o auditor vê, os resultados e, com honestidade, os limites.

**Por baixo:** nada a aprofundar. Orientador: Prof. Marcio de Souza Ballian. Trabalho desenvolvido de março a novembro de 2026.

---

### Slide 2 · O problema — "Dois acervos para cruzar, sob sigilo" (1:00)

**Fala**
> O auditor trabalha com dois acervos ao mesmo tempo: documentos não estruturados, como editais, normas e contratos em PDF, muitos escaneados e alguns já revogados; e dados estruturados, como balancetes e folhas em planilha. Auditar é cruzar os dois. Um "chat com PDF" comum falha em quatro pontos: **erra conta**, porque a faz de cabeça; **corta o contexto**, separando a cláusula do que ela rege; **aceita premissa falsa**, citando uma norma que não existe; e **não deixa rastro**. E, com sigilo contratual e LGPD, enviar tudo a um modelo em nuvem muitas vezes nem é opção.

**Por baixo**
- Os quatro pontos viram quatro decisões de projeto: aritmética em **Pandas**; chunking pai–filho em fronteiras normativas; **guarda-corpo** em código contra norma inexistente; **dossiê selado** por consulta.
- "Ceticismo profissional" vem da norma de auditoria (NBC TA 200) e está no prompt do auditor.
- Execução 100% local: Ollama para modelo e embeddings, índice em disco, API só em `127.0.0.1`.

**Se perguntarem**
- *Por que não nuvem?* Sigilo e LGPD. Uma proposta em nuvem (Gemini + Streamlit) foi avaliada e descartada no início.

---

### Slide 3 · A proposta — "O modelo julga, o código garante" (1:00)

**Fala**
> A ideia central do trabalho cabe numa frase: **o que o modelo não faz bem, o código faz**. Daí três propriedades. **Local**: nada sai da máquina e o app abre sem rede. **Verificável**: toda citação abre no PDF, no trecho exato, com o motivo do desvio ao lado. **Reproduzível**: cada resposta vira um dossiê selado por SHA-256 e pode ser reexecutada. A questão de pesquisa é: como projetar um sistema de auditoria baseado em RAG, executado localmente, em que isso seja garantido por código determinístico? O resto da apresentação mostra como cada parte foi construída e medida.

**Por baixo**
- **RAG** (*Retrieval-Augmented Generation*): em vez de confiar na memória do modelo, o sistema busca trechos no acervo e os entrega como contexto. Escolhido sobre *fine-tuning* (caro, não atualiza quando uma norma é revogada, não cita fonte) e sobre "colar tudo no prompt" (a janela é de 16.384 tokens).
- Divisão de trabalho: o **modelo** redige e julga; o **código** acha, calcula, confere, filtra e registra.

**Se perguntarem**
- *Isso elimina alucinação?* Não. **Reduz e torna verificável**: o que o modelo cita é conferido contra o que ele leu.

---

### Slide 4 · Cinco diferenciais (1:00)

**Fala**
> Um chat com PDF já existe; o que o projeto precisa provar é o que garante além disso. Definimos cinco diferenciais e **os cinco foram implementados e validados ao vivo**. Um, **completude**: "todas as cláusulas sobre X", não só as dez mais parecidas. Dois, **vigência**: o sistema sabe que a Resolução CFC 1.203/2009 valia em 2015 e não vale em 2021. Três, **reprodutibilidade**: grava a prova de cada resposta e mede o determinismo ao reexecutar. Quatro, **reconciliação em lote**: confere todas as linhas da planilha e compara documento com documento-modelo. Cinco, **ceticismo ativo**: aponta a norma citada que não existe e a exigência não evidenciada.

**Por baixo**
- Cada um tem módulo próprio: #1 `completude.py`; #2 `vigencia.py` e `vigencia_acervo.py`; #3 `reproducibility.py`; #4 `reconciliacao.py`; #5 `ceticismo.py` e `exigencias.py`. O reconhecimento da análise na pergunta e a conferência da saída ficam em `ai_engine/analises.py`.
- Por que uma IA genérica não faz: busca vetorial otimiza **relevância**, não **cobertura**; ausência não se recupera por similaridade; o chat não prova depois como respondeu.

**Se perguntarem**
- *Qual é o mais difícil?* O #5: a ausência não tem trecho no documento, então não dá para destacar no PDF.

---

## Bloco 2 — Como o sistema é construído

### Slide 5 · Arquitetura — "Tudo roda na máquina do auditor" (1:15)

**Fala**
> A arquitetura é em camadas, num **monólito modular**: aplicativo Electron com React na frente, servidor FastAPI local por trás e persistência em disco. Não há banco de servidor nem nuvem. O backend faz **dois trabalhos separados**, as duas esteiras. A de **ingestão** roda uma vez por documento: extrai o texto, faz OCR só nas páginas ilegíveis, corta em pais e filhos nas fronteiras da norma, extrai metadados por regras, sem LLM, e grava vetores, pais e as coordenadas das palavras. A de **consulta** roda a cada pergunta: roteia, faz a busca híbrida com limiar de relevância, aplica os guarda-corpos em código e só então o qwen2.5 redige, e o código confere. As duas só se encontram no índice.

**Por baixo**
- **Por que monólito:** desktop monousuário; um processo é simples de empacotar e de rodar offline. Não é microsserviço.
- **Pastas do backend:** `api/` (rotas, roteador, RBAC), `ai_engine/` (prompts, parecer, análises, cliente Ollama), `data_processing/` (OCR, chunker, busca, Pandas, LGPD, vigência), `core/` (configuração, log encadeado).
- **Frontend (Electron em 3 camadas):** processo principal (janela, protocolo `app://brain-docs`, sobe o `uvicorn`, IPC de arquivos), **preload** (`contextBridge` expõe só `window.electron`; `contextIsolation` ligado, `nodeIntegration` desligado) e **renderer** (React 19 + TypeScript + Vite + Tailwind 4 + shadcn).
- **Comunicação:** HTTP/JSON, e **SSE** para o parecer em streaming (`fetch` + `AbortController`). O CORS do backend aceita só `app://brain-docs` e o servidor de desenvolvimento.
- **Dados em disco:** `chromadb_store` (vetores), `parent_store` (pais em JSON), `coords_store` (caixa de cada palavra), `raw_pdfs`, `structured` (CSV/JSON), `audit_logs` (dossiês), `governance_logs`.
- **Ferramentas e o porquê:** Python 3.12 (torch, chromadb e docTR são homologados nele); FastAPI (validação com Pydantic, streaming nativo); LangChain (traz `ParentDocumentRetriever` e `EnsembleRetriever`); Ollama (modelo local); ChromaDB (vetorial local, sem servidor, métrica cosseno); BM25 (termo exato); pdfplumber (texto **e coordenadas**, licença MIT; o PyMuPDF é AGPL); docTR (OCR local); Pandas.
- **Por que Electron e não Tauri:** o plano previa Tauri; o Electron ficou porque o grosso do pacote é o backend Python, e o leitor de PDF roda igual nas duas.

**Se perguntarem**
- *O app já tem instalador?* Não. Abre de um clique e sobe o próprio backend; o Ollama ainda é pré-requisito manual. Está nos trabalhos futuros.

---

### Slide 6 · Ingestão — "Acha no pequeno, lê no grande" (1:15)

**Fala**
> Este é o coração da ingestão. Existe um dilema: trecho pequeno **acha melhor**, mas perde o contexto; trecho grande preserva o contexto, mas **dilui o vetor**. O **Parent Document Retriever** resolve os dois lados. Indexamos **filhos** de 180 tokens, que é o que vira vetor e torna a busca precisa. Quando a busca acha um filho, entregamos ao modelo o **pai** inteiro, de 1.500 a 2.000 tokens, cortado em capítulo, artigo e parágrafo. Medimos antes e depois da reindexação: a mediana do pai foi de **217 para 1.505 tokens**; fragmentos inúteis, de **14,1% para zero**; e todas as páginas passaram a guardar a caixa de cada palavra, que é o que permite destacar o trecho no PDF depois.

**Por baixo**
- **Elo pai–filho:** um `doc_id` no metadado do filho; a busca acha filhos, resolve o `doc_id`, remove duplicatas e devolve os pais. Filhos no ChromaDB; pais em JSON no disco.
- **Cortes em fronteira normativa**, nesta ordem: Capítulo › Título › Seção › Cláusula › Artigo › Parágrafo (§) › Anexo › inciso › alínea › página. Só cai no corte cego se nada couber.
- **Tokens de verdade:** medido com `tiktoken`, não em caracteres. O qwen tokeniza dígitos um a um, então o contador subestima texto numérico em até ~18%; por isso a reserva da janela é de 4.000 tokens.
- **Causa-raiz achada na medição:** o pai estava 4,3× menor que o especificado porque cada **página** era um documento e o divisor corta por documento. A correção foi concatenar as páginas do arquivo antes de cortar, com marcador `[Documento | Página]` reemitido no topo de cada pai.
- **Leitura de página:** `pdfplumber` extrai texto nativo e coordenadas; a página que reprova na avaliação de legibilidade vai ao **docTR** (OCR) em lotes de 4 páginas, para poder cancelar; antes, o OpenCV corrige a inclinação. Coordenadas normalizadas de 0 a 1.
- **Metadados por regras, sem LLM** (tipo, data, vigência): para não alucinar uma data.
- **Embeddings:** `nomic-embed-text` (768 dimensões), com prefixos `search_document:` e `search_query:`; métrica **cosseno**, porque a L2 padrão dependia da magnitude do vetor e premiava trechos de tamanho parecido com o da pergunta.
- **Tudo ou nada:** importação cancelada ou falha apaga o que já entrou; o arquivo fica invisível à busca enquanto indexa; um diário purga o incompleto se o app cair.

**Se perguntarem**
- *Por que só 25 de 48 pais na faixa?* As páginas são blocos inteiros que nem sempre cabem; nenhum pai passou do limite.
- *E PDF protegido ou muito grande?* O leitor trata PDF protegido com mensagem própria; um de 97 páginas abre a primeira em ~0,9 s.

---

### Slide 7 · Consulta — "Busca híbrida e abstenção calibrada" (1:00)

**Fala**
> O sistema original era incapaz de se abster: a busca sempre devolvia os dez melhores, mesmo irrelevantes. Hoje a busca é **híbrida** porque cada método erra onde o outro acerta: o vetor acha pelo sentido, mas é fraco com número de norma; o **BM25** acha o termo exato, como 1.203/2019. Filtros em código tratam "página 45" e nome de arquivo, usando a **pergunta original** e não a reescrita do modelo, porque a reescrita já inventou palavras que travaram a busca no arquivo errado. Depois, a relevância de cada pai é o cosseno mais 0,3 vezes a cobertura lexical, e **abaixo de 0,87 o sistema se abstém sem nem chamar o modelo**. Esse limiar veio de calibração no acervo real: fora do acervo o máximo foi 0,848, os fatos do gabarito ficaram acima de 0,897, e há uma faixa vazia entre os dois. Resultado: 8 de 8 perguntas fora do acervo se abstiveram e 9 de 9 legítimas passaram.

**Por baixo**
- **Fluxo (`api/routes.py`):** condensação da pergunta com histórico (saída saneada) → **roteador** com saída estruturada Pydantic (`SEMANTIC`, `TABULAR`, `HYBRID`; sem planilha, cai em `SEMANTIC`) → recuperação → orçamento de tokens → guarda-corpos → síntese.
- **Combinação:** `EnsembleRetriever` com pesos 0,5/0,5, até 10 resultados. BM25 com tokenização própria (sem acento, sem caixa, código composto saído inteiro e em partes); a padrão deixava a pontuação colada.
- **Calibração:** `tools/calibrar_relevancia.py`. Só o cosseno não separava os grupos; combinado com a cobertura lexical abre-se a faixa vazia e o limiar fica no meio. É configurável (Rigoroso 0,92 · Calibrado 0,87 · Abrangente 0,78).
- **Orçamento de tokens:** 16.384 menos reserva de resposta; os pais menos relevantes saem e **só o que entrou vira fonte citada**. Bug real: 10 pais somaram 14.487 tokens numa janela de 8.192; o contrato pedido foi cortado em silêncio e o modelo disse que ele não existia, enquanto a API o listava como fonte.
- **TABULAR:** agente Pandas sobre as planilhas da auditoria; a conta é do Python. **HYBRID:** os dois no mesmo prompt.
- **Streaming:** eventos `status`, `token`, `parecer`, `done`, `error`.

**Se perguntarem**
- *Por que 0,3?* Foi o peso que abriu a faixa vazia na calibração; ressalva: acervo pequeno, vale rever em acervo real maior.
- *A dependência ausente?* O `rank_bm25` não estava declarado e a busca caiu para vetorial pura sem erro; só a execução real revelou. Hoje está declarado.

---

### Slide 8 · Guarda-corpos — "O parecer só cita o que o modelo leu" (1:00)

**Fala**
> Aqui está o princípio do projeto em ação. Primeiro, a **premissa falsa**: perguntamos sobre a Resolução CFC 9.999/2099, que não existe. O modelo sozinho tratou a norma como real, e escrever uma instrução no prompt não resolveu. A solução foi em código: antes de chamar o modelo, o sistema confere as normas citadas na pergunta contra o contexto recuperado e injeta um alerta; o parecer registra "citação inexistente na base documental". Segundo, o parecer é um **JSON restrito por esquema**, e o código localiza cada trecho citado no documento que o modelo efetivamente leu. Das 69 citações do gabarito, 48 estavam no lugar declarado e **21 o modelo errou a página; o sistema corrigiu todas**. Sem essa conferência, esses 21 erros teriam chegado à tela. As páginas de evidência certas foram de 24/30 para **30/30**, e o gabarito deu 39/39. Ressalva: o corpus é sintético e pequeno.

**Por baixo**
- **Guarda-corpo** (`detectar_referencias_nao_evidenciadas`): regex acha referências normativas na **pergunta** (resolução, lei, decreto, portaria, NBC, com número de ao menos 3 dígitos), procura o número no contexto, e as ausentes entram no prompt como bloco imperativo "ALERTA DE PREMISSA".
- **Parecer estruturado (`ai_engine/parecer.py`):** esquema com as 4 seções (Parecer · Base Normativa · Desvios Materiais · Relação de Evidências), três **estados de evidência** (direta, aproximada, abstenção) com regras em código. A conferência normaliza o texto, localiza o trecho no contexto lido, **corrige página e arquivo**, anexa as coordenadas (`verificacao.coordenadas`) e marca "conferido" ou "não localizado". O markdown da tela é gerado a partir do JSON.
- **Modelo:** `qwen2.5:7b`, temperatura 0, janela de 16.384, teto de 2.048 tokens de resposta; resposta cortada gera aviso explícito. Escolha por comparação no pipeline real: **36/39** contra 27 do llama3.1 e 30 do gemma3 (que inventou o conteúdo de uma norma inexistente; o llama entrou em laço de repetição). Cabe em GPU de 8 GB.
- **LGPD no prompt:** se há pseudônimos, um bloco condicional diz ao modelo para citar `[CPF_OCULTO_1]` literalmente em vez de ler como "dado omitido".

**Se perguntarem**
- *E se o modelo errar e a conferência não achar o trecho?* Marca "não localizado" e o leitor abre a página indicada **sem destaque**, avisando. Não afirma o que não sabe.

---

## Bloco 3 — O que o auditor vê e o que fica provado

### Slide 9 · Leitor de PDF — "Citação que se confere com um clique" (1:00)

**Fala**
> Isso foi elevado a requisito obrigatório: toda citação precisa ser verificável visualmente. Na imagem, a pergunta era se a Resolução 1.203/2009 ainda está em vigor. O trecho que fundamenta a resposta aparece em **verde**; o mesmo trecho como **não conformidade** aparece em **âmbar**, com o motivo sobreposto, sem voltar ao chat. O leitor abre sozinho quando o parecer final chega. Isso só é possível porque a ingestão guarda a coordenada de cada palavra e porque o parecer é estruturado e conferido. Validamos comparando as palavras do PDF sob cada faixa com o trecho conferido: cobertura e precisão de **1,000 em 6 de 6 trechos**. O limite assumido: só tem lugar no PDF o que tem trecho localizado; uma lacuna continua só no parecer.

**Por baixo**
- **Frontend:** `layouts/DualPaneLayout.tsx` (conversa e leitor lado a lado; abaixo de 880 px o leitor cobre a conversa) e `features/visualizador/`: `PaginasPdf.tsx` (**react-pdf 11 / pdf.js**, rolagem contínua, só as páginas perto da vista são desenhadas), `MarcasPagina.tsx` (faixas e nota), `marcacoes.ts` (parecer → marcações, ligadas ao item certo do markdown; fecha na dúvida).
- **Backend:** `GET /api/documents/file` entrega a **mesma cópia** de onde saíram o texto e as coordenadas; checagem de contenção de caminho, só PDF, `no-store`, suporte a `Range`.
- **Como o destaque nasce:** `localizar_trecho` casa a citação com a sequência de palavras de `coords_store` e devolve as caixas por linha; a tela as desenha em percentual sobre a página, então sobrevivem a zoom e redimensionamento. A linha de leitura (22% da altura) é preservada.
- **Contrato testado:** `test_contrato_leitor.py` protege a ligação entre o markdown e a tela.
- **Defeito real achado ao vivo:** a posição de leitura escorregava a cada redimensionamento; corrigido tratando a rolagem do usuário como âncora.

**Se perguntarem**
- *O destaque pode errar?* O teste achou um caso em que caía no cabeçalho do contrato (primeira ocorrência da lei); corrigido. Medido em 6 de 6; é indicativo, não prova estatística.

---

### Slide 10 · O aplicativo — "Parecer em quatro seções, com as fontes" (0:45) — **momento de demonstração**

**Fala**
> Esta é a tela real. À esquerda, as auditorias como pastas, cada uma com o próprio acervo; no centro, o terminal de consulta, com cada etapa e seu tempo visível enquanto o modelo redige, porque ele roda local e leva de dezenas de segundos a minutos; e o parecer em quatro seções fixas, com o link "trecho conferido no documento". Cada auditoria consulta **só o próprio acervo**, o que eliminou a contaminação por documentos de outras auditorias. O app tem tema claro e escuro e não carrega nenhum recurso externo.

**Por baixo**
- **Auditoria = pasta de conversas** (`SideBar.tsx`, `PastaAuditoria.tsx`); dados do usuário em JSON em `data/user_data/audits/<id>/`, lidos por IPC.
- **REC-9:** toda consulta envia a lista de documentos da auditoria; o backend recupera só deles.
- **Trilha** (`TrilhaAuditoria.tsx`): etapas e tempos vindos dos eventos SSE; `useTextoSuave` suaviza as rajadas do Ollama.
- **shadcn:** componentes **copiados** para o projeto (`npx shadcn add`), sobre Base UI + Tailwind; cores por tokens de design (`--primary`, `--border`), então o tema escuro é só um bloco `.dark` que troca valores, com *fade* de 320 ms (View Transitions API). Três fontes empacotadas.
- **Selo de status:** combina `/api/status` com o estado do processo principal (Iniciando, Online, Offline).
- **Demonstração:** roteiro clique a clique em `docs/ROTEIRO_TELAS.md`. Faça a pergunta **antes** de falar; o tempo varia com a GPU.

**Se perguntarem**
- *Quanto tempo leva?* 10 s a 2 min com GPU livre. Já vimos 507 s quando outros programas ocupavam a VRAM.

---

### Slide 11 · Reprodutibilidade — "Cada resposta vira prova" (1:00)

**Fala**
> Para cada consulta o sistema grava um **dossiê** somente leitura: o prompt exato entregue ao modelo, o hash SHA-256 de cada trecho consultado, os parâmetros, inclusive o digest do modelo, e um selo SHA-256 do conjunto, conferido a cada leitura. A reexecução refaz a consulta e diz: nada mudou, o parecer mudou ou o acervo mudou. E há um achado empírico: com prompt idêntico e temperatura zero, o parecer saiu diferente em **3 de 3** tentativas. O modelo não era a causa: refazendo o pipeline a partir do Ollama vazio, o resultado saiu idêntico. A causa eram **dois caches do servidor de inferência**, o do slot na GPU e o de prompts em RAM. Corrigimos em duas camadas, e depois a verificação deu "Nada mudou" em **7 de 7**. A adulteração de um dossiê foi detectada nos três pontos. Limite: vale para a mesma máquina, GPU e versão do Ollama.

**Por baixo**
- **Dossiê:** `data/audit_logs/<uuid>.json` (+ índice SQLite), criação **exclusiva** (`"x"`) e arquivo **somente leitura**; o selo cobre **todos** os campos (a primeira versão cobria só 7). `query_id` só aceita UUID, o que bloqueia *path traversal*.
- **Endpoints:** `GET /api/reproducibility`, `GET .../{id}` (com `integridade_ok`), `GET .../export` (laudo), `POST .../reexecute` (`mesmo_contexto` ou `acervo_atual`). Dossiê adulterado → **409**.
- **As duas correções:** uma chamada de isolamento antes de cada reexecução (descarta o cache) e uma variável de ambiente do Ollama.
- **Tela:** selo sob cada parecer ("Registrado · íntegro" / "Registro não confere"), **laudo** em PDF (`webContents.printToPDF`), registro de consultas e "Verificar acervo" com comparação palavra a palavra só nas seções que mudaram (`features/registro/`).
- **Honestidade:** o determinismo é "estrito" no texto; na rota tabular é "aproximado" (o agente redige diferente, o número é o mesmo). Medido numa pergunta, numa máquina.

**Se perguntarem**
- *O que muda se trocarem o modelo?* O **digest** do modelo vai no dossiê; a verificação acusa.

---

### Slide 12 · Análises do acervo — "O código lista, o modelo só julga" (1:00)

**Fala**
> Busca vetorial otimiza relevância, não cobertura, e auditoria exige "todas, sem exceção". Nas análises do acervo inteiro, o **código levanta a lista e confere**, e o modelo apenas julga. **Completude**: "todas as cláusulas sobre X" lê toda unidade de todos os documentos; no edital foram **20 ocorrências, dos artigos 6º ao 25º**, enquanto a busca comum devolve no máximo 10. **Reconciliação**: as regras saem do texto do documento e o código as aplica a todas as linhas da planilha; as **5 divergências plantadas** foram achadas nas linhas certas e a linha de outro contrato ficou de fora. **Ausência**: o código levanta as 8 exigências do modelo de relatório e o modelo julga cada uma, **8 de 8** contra o gabarito. **Vigência**: a situação de cada norma é calculada contra a data de referência, em 7 de 7 cenários. Ressalva: validado em poucas consultas de resultado conhecido.

**Por baixo**
- **Base comum (`unidades.py`):** o documento inteiro remontado em unidades (artigo, cláusula, seção) a partir dos pais do índice; `papeis.py` define referência × examinado.
- **#1:** `completude.py` reconhece o pedido, tira o tema em radicais e varre toda unidade; entrega também os documentos **sem** ocorrência e o que **não foi varrido**.
- **#4:** `reconciliacao.py`; o modelo **extrai a regra** do texto, o **Pandas aplica** a todas as linhas. Comparação documento × documento-modelo pareia as seções. Benchmark pesado: PDF de 58 páginas × CSV de 25.000 linhas.
- **#5:** `exigencias.py` levanta frases de obrigação da referência e monta o esquema de avaliações; o julgamento do modelo é conferido por `aplicar_analise`.
- **#2:** a vigência é calculada **na consulta**, não na ingestão; se a norma substituta está no acervo, entra no contexto no lugar da revogada. Evidência da revogação é a frase do próprio documento.
- **Testes:** 21 de 21 mutações deliberadas nas análises foram pegas.

**Se perguntarem**
- *Por que o modelo não compara direto?* Cobertura exaustiva e aritmética são onde LLM falha; em código fica repetível e conferível.

---

### Slide 13 · Governança e LGPD — "Dado pessoal protegido antes do índice" (0:45)

**Fala**
> Tudo é local e a API só escuta em 127.0.0.1, e a Etapa 7 acrescentou controles de LGPD. **Pseudonimização**: CPF e outros dados pessoais são trocados por marcadores antes de indexar, então não há dado cru nos pais, nas coordenadas nem no log, e o modelo ainda responde os valores corretamente citando os marcadores. **Acesso por perfil**: o PDF confidencial devolve 403 para leitor e auditor júnior e 200 para o sênior. **Eliminação sob demanda**: apaga o documento de todos os lugares, confere zero resíduo e emite certificado com hash. **Log encadeado**: 21 eventos com a cadeia íntegra; adulterar uma linha foi detectado de imediato. Limite honesto: o desenho é monousuário, então autenticação fica como trabalho futuro.

**Por baixo**
- **`ner_masking.py`:** determinístico, 100% local, **sem spaCy**. CPF formatado e de 11 dígitos sob o mesmo pseudônimo, RG, e-mail, telefone e nomes em contexto de qualificação civil; **preserva** CNPJ, normas, valores, datas e órgãos (0 falso positivo no corpus). Também mascara os tokens em `coords_store`, preservando as caixas para o destaque continuar funcionando. Custo: só mascara nome em contexto qualificado.
- **`rbac.py`:** níveis `publico` < `interno` < `confidencial` < `restrito`; perfis leitor, auditor júnior, auditor sênior, administrador. **Fail-closed** (sem classificação, é `restrito`). O filtro é **nativo** no ChromaDB (`where nivel_acesso $in`), no BM25, no Pandas, nas análises e no leitor (403 + evento). Reclassificar não reindexa.
- **`erasure.py`:** Art. 18, VI da LGPD; purga ChromaDB, `parent_store`, `coords_store`, arquivos, diário e, opcionalmente, dossiês; verifica zero resíduo.
- **`core/audit_logger.py`:** JSON Lines com `seq`, `prev_hash`, `entry_hash`; detecta edição, exclusão ou reordenação.
- **Escala:** índice em memória sincronizado por `st_mtime_ns`: listar arquivos de 32 ms para 0,017 ms (1.836×). Medido num índice **sintético de 500 pais**.
- **Decisão:** sem login nem JWT (removidos em 14/09 por serem um app monousuário); o "perfil" é o papel ativo.

**Se perguntarem**
- *RBAC é segurança de verdade?* É controle de **visibilidade** dentro do app, no modelo de ameaça "máquina do auditor". Não substitui criptografia em repouso nem login.

---

## Bloco 4 — Resultados, método, limites

### Slide 14 · Resultados — "O que foi medido" (1:00)

**Fala**
> Os números principais, todos medidos com o sistema real: Ollama, servidor e aplicativo Electron dirigido por script. **39 de 39** no gabarito de 13 perguntas repetidas 3 vezes, sendo 10 dentro do escopo e 3 fora, para testar a abstenção. **30 de 30** páginas de evidência corretas. Destaque no trecho exato em **6 de 6**. **"Nada mudou"** em 7 de 7 reexecuções. **20** ocorrências na varredura, contra 10 da busca comum. E **427** testes automatizados aprovados. A ressalva, dita em voz alta: o corpus é **sintético e pequeno**, a medição foi em **uma única máquina**, e os resultados são **indicativos, não conclusivos**.

**Por baixo**
- **Gabarito:** `tools/comparar_modelos.py` roda 13 perguntas no pipeline real, 3 repetições; as 3 fora do escopo testam abstenção. Corpus gerado por `tools/gerar_corpus_validacao.py`, com resposta conhecida.
- **Validação:** cada etapa só é dada como concluída rodando Ollama, `uvicorn` e o Electron empacotado dirigido por CDP, em pastas isoladas (`docs/VALIDATION_PROTOCOL.md`).
- **Modelo:** qwen 36/39 (depois 39/39 com a configuração final), llama3.1 27/39, gemma3 30/39 inflado.
- **Atenção:** o slide diz **427** testes; o contexto do projeto registra **457** em 24/11 (depois do benchmark de estresse). Decida qual falar e **ajuste o slide** ou a fala para não divergirem.

**Se perguntarem**
- *Por que não testaram com auditores?* Está nos limites: nenhuma avaliação com auditores reais; é o primeiro trabalho futuro.

---

### Slide 15 · Método — "Executar de verdade achou os defeitos" (0:45)

**Fala**
> A metodologia foi **Design Science Research**: ciclos de construção e avaliação, de março a novembro de 2026, em sete etapas, cada uma medida antes e depois. E uma regra: nenhuma etapa é dada como concluída sem rodar o sistema de verdade. Os testes novos são validados por **mutação deliberada**: quebramos o código de propósito para ver se o teste falha. Os testes unitários passavam e **não pegaram os defeitos mais sérios**; quem pegou foi executar com Ollama, servidor e PDFs reais. A busca por termo perdia a palavra no fim da frase; uma dependência ausente degradava a busca em silêncio; o sistema citava um trecho que o modelo nunca leu; e o destaque caía no cabeçalho, não na cláusula. Também registramos com transparência que o planejamento e o desenvolvimento contaram com **agentes de IA generativa**, sob direção e revisão dos autores, declarado na seção 1.5 do TCC.

**Por baixo**
- **Coordenação:** um documento único, `PROJECT_CONTEXT.md`, mantido na mesma sessão de cada mudança, para que dois agentes de IA em paralelo (Claude Code e Antigravity/Gemini) não trabalhem com contexto desatualizado.
- **Mutação:** Etapa 4, 6 de 6 mutações pegas; Etapa 7, 9 de 9; análises do acervo, 21 de 21.
- **Bateria de estresse:** `tools/validar_estresse.py` e `validar_riscos_tcc.py` (12 riscos de apresentação) rodaram contra PDF de 58 páginas × CSV de 25.000 linhas.

**Se perguntarem**
- *Qual foi a contribuição de vocês, e qual a da IA?* Direção, decisões de arquitetura, critério de aceite e revisão são dos autores; a IA acelerou implementação e testes. Responda com a seção 1.5 do TCC à mão.

---

### Slide 16 · Limites e próximos passos — "O que ainda não está provado" (0:45)

**Fala**
> Dizemos os limites antes que perguntem. O corpus é sintético e pequeno, então os resultados são indicativos. Tudo foi medido numa única máquina, com GPU de 8 GB, e o tempo depende do estado da GPU: com outros programas ocupando a VRAM, uma consulta de 22 segundos chegou a 507. Não houve avaliação com auditores reais, as análises do acervo foram validadas em poucas consultas e ainda não há instalador. Os próximos passos: avaliação com auditores em documentos reais, instalador com detecção do Ollama, herança da data da transação entre perguntas e autenticação para uso multiusuário.

**Por baixo**
- **Instalador:** PyInstaller em `--onedir` + electron-builder; o risco técnico está em `torch`, `chromadb` e `docTR` congelados.
- **Modelo e vigência:** o modelo às vezes ainda aplica em prosa uma norma revogada; o que garante o registro do desvio é o código, não a conclusão do modelo.
- **Lacunas no PDF:** ausência e citação inexistente acrescentada pelo sistema não têm trecho, então ficam só no parecer.
- **NER por regras** perde nome fora de contexto qualificado; é o preço de ser determinístico.

**Se perguntarem**
- *Qual o maior risco para uso real?* Escala e GPU: o acervo real é maior e a latência depende de hardware.

---

### Slide 17 · Conclusão (0:30)

**Fala**
> Retomando a questão de pesquisa: foi possível construir uma ferramenta de auditoria com modelo local em que o que importa é garantido por **código**, e não por instrução ao modelo: abstenção por limiar calibrado, citações conferidas contra o que o modelo leu, guarda-corpo contra premissa falsa, dossiê selado e análises que percorrem o acervo inteiro. Os cinco diferenciais foram implementados. O trabalho ainda é um **demonstrador técnico**, com resultados indicativos; o próximo passo é avaliá-lo com auditores reais. Obrigado à banca; ficamos à disposição para as perguntas.

---

## Como cortar para 10 minutos

Tempo total das notas: ~14 min. Ordem de corte, do que menos prejudica:

1. Slide 1 e 17: falas de 20 s cada (−20 s).
2. Slide 4 (diferenciais): 40 s, lendo só o nome de cada um (−20 s).
3. Slide 13 (governança): 30 s, só as quatro palavras-chave (−15 s).
4. Slide 15 (método): 30 s, cite só "executar de verdade" e dois defeitos (−15 s).
5. Slide 12 (análises): 45 s, só completude e reconciliação em detalhe (−15 s).
6. **Não corte:** slides 3, 5, 6, 7, 8, 9, 11, 14. Eles são o argumento.

---

## Perguntas transversais

| Pergunta | Resposta curta |
|---|---|
| Diferença para o ChatGPT com PDF? | Completude, vigência, reconciliação, ceticismo ativo, dossiê selado e destaque no PDF; um chat genérico não garante nenhum. Além disso, nada sai da máquina. |
| Como evitam alucinação? | Não eliminamos; **reduzimos e tornamos verificável**. Conta em código, guarda-corpo, citação conferida contra o que o modelo leu, abstenção por limiar, temperatura 0. |
| Por que RAG e não fine-tuning? | Fine-tuning é caro, não atualiza quando uma norma é revogada e não cita fonte. RAG atualiza só reindexando. |
| Por que busca híbrida? | Vetorial acha sentido; BM25 acha número de norma e sigla. |
| Por que PDR? | Busca em trecho pequeno (precisão), entrega do bloco grande (contexto). Mediana do pai de 217 para 1.505 tokens. |
| Por que cosseno? | Ignora a magnitude do vetor, que acompanhava o tamanho do trecho e distorcia a busca em L2. |
| Por que qwen2.5:7b? | Melhor acerto e velocidade na comparação (36/39 contra 27 e 30) e cabe numa GPU de 8 GB. |
| Os resultados valem para documentos reais? | Não necessariamente: corpus sintético, uma máquina. São indicativos; a avaliação com auditores é o trabalho futuro. |
| Por que Electron? | Precisa ler arquivos do disco, subir o backend como processo filho e rodar offline; um site não faz isso. |
