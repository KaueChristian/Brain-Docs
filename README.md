# Brain-Docs: Sistema de Auditoria RAG

O **Brain-Docs** é uma ferramenta de auditoria híbrida que combina busca semântica por RAG (Retrieval-Augmented Generation) com análise de planilhas estruturadas via Pandas, orquestradas por um agente LangChain. O sistema processa PDFs nativos e escaneados, arquivos de texto, CSVs e JSONs, garantindo privacidade total ao operar 100% localmente com modelos via **Ollama**.

---

## 🏗️ Arquitetura do Projeto

O repositório é dividido em **Back-End** (FastAPI + IA local) e **Front-End** (React + Vite).

### 1. Back-End (Python / FastAPI)

#### `backend/api/`
- `routes.py`: Rotas da API. `/api/ingest` roteia cada tipo de arquivo para o processador correto; `/api/chat` despacha a pergunta para o Agente ReAct.
- `models.py`: Modelos de dados Pydantic para request/response.

#### `backend/parsers/`
Parsers responsáveis por preparar os documentos para vetorização no ChromaDB:
- `pdf_parser.py` → Usa o pipeline OCR em `data_processing/ocr_pipeline.py`.
- `txt_parser.py` → Carrega e fragmenta arquivos de texto simples.
- `models/base_agent.py` → Classe base compartilhada pelos parsers.

> **Nota:** JSONs e CSVs **não** passam pelos parsers — eles vão direto para o módulo Pandas.

#### `backend/data_processing/`
- `ocr_pipeline.py`: Pipeline condicional. Tenta extração de texto nativo (PyPDF); se a página for escaneada, aplica OCR via **docTR + OpenCV**.
- `file_loaders.py`: Delega a leitura de PDFs para o `ocr_pipeline`. Carrega TXTs diretamente.
- `chunker.py`: Fragmenta os documentos e injeta metadados (nome do arquivo, página, jurisdição).
- `vector_ops.py`: Gerencia o **ChromaDB** com arquitetura Parent Document Retriever.
- `pandas_calc.py`: Salva arquivos estruturados (CSV/JSON) em `data/structured/` e cria um agente Pandas capaz de executar cálculos financeiros.

#### `backend/ai_engine/`
- `llm_client.py`: Instancia LLM e Embeddings via Ollama.
- `prompts.py`: Prompts do sistema de auditoria.

#### `backend/core/`
- `config.py`: Centraliza variáveis de configuração (diretórios, parâmetros de chunking).

#### `backend/tests/`
- `test_ingestion.py`: Suíte de testes automatizados com `pytest` cobrindo upload individual e simultâneo de múltiplos arquivos.

---

### 2. Front-End (React / Vite / TypeScript)

- `frontend/electron/`: processo principal do Electron. `main.ts` abre a janela; `backend.ts` sobe, vigia e encerra o uvicorn (ver §8 do `PROJECT_CONTEXT.md`, 02/10/2026).
- `frontend/src/`: Código fonte da aplicação.
- `frontend/src/components`: Componentes de UI reutilizáveis. `components/ui/` guarda os componentes do **shadcn** (estilo `base-vega`, sobre o Base UI); o que não é shadcn (ex.: `Marca.tsx`) fica fora dessa pasta.
- `frontend/src/context`: Contextos, Providers e Hooks de informações globais.
- `frontend/src/features`: Seções de UI separadas para legibilidade.
- `frontend/src/features/visualizador`: o **leitor de documentos** (Etapa 4, rastreabilidade visual): o PDF do acervo ao lado da conversa (`react-pdf`), aberto na página citada, com o trecho destacado e a justificativa sobre ele. `marcacoes.ts` liga cada citação do parecer ao trecho no PDF.
- `frontend/src/layouts`: Layouts de UI. `DualPaneLayout.tsx` põe a conversa e o leitor lado a lado.
- `frontend/src/mock`: Mock de dados para testes.
- `frontend/src/pages`: Páginas da Aplicação.
- `frontend/src/types`: Serviços auxiliares limitadas por regras de negócio.
- `frontend/src/types`: Tipos usados pelo frontend.
- `frontend/src/utils`: Arquivos utilitários de UI.
- `frontend/vite.config.ts`: Configurações gerais do Vite
- `frontend/vite.electron.config.ts`: Configurações para comunicação e geração de arquivos entre Vite e Electron.
- `frontend/vite.preload.config.ts`: Configurações para integração de "preload.cjs".

#### Tema e componentes (shadcn)

- **O tema é o bloco `:root` de `frontend/src/App.css`**, no vocabulário do shadcn (`--background`, `--primary`, `--border`, `--muted-foreground`...). A identidade visual muda os *valores* desses tokens; nunca crie nomes de cor paralelos, porque componentes gerados pelo CLI só entendem os nomes do shadcn. A única cor extra é `--achado` (âmbar, só para desvio material), declarada do mesmo jeito.
- **Para adicionar um componente:** `cd frontend && npx shadcn@latest add <nome>`. O CLI atual importa o `cn` do pacote `cn` (já é dependência do projeto), então nada precisa ser ajustado depois.
- **Fontes** (Cormorant Garamond, Lora, JetBrains Mono) vêm empacotadas pelo `@fontsource`, nunca de CDN: o app precisa abrir sem rede. Pelo mesmo motivo, os arquivos auxiliares do pdf.js (worker, mapas de caracteres, fontes-padrão, WebAssembly) são copiados para o build (`vite.config.ts`).
- O tema escuro é o bloco `.dark` de `App.css`, que só troca os valores dos mesmos tokens. As páginas do PDF no leitor ficam sempre em papel claro.

---

### 3. Diretórios de Dados (Locais — não versionados)

| Diretório | Conteúdo |
|---|---|
| `data/raw_pdfs/` | PDFs e TXTs a serem ingeridos |
| `data/structured/` | CSVs e JSONs salvos para o agente Pandas |
| `data/chromadb_store/` | Banco vetorial persistido do ChromaDB |
| `data/parent_store/` | Documentos pais do Parent Document Retriever |

> ⚠️ **Todos esses diretórios estão no `.gitignore`** para evitar vazar dados sensíveis de auditoria.

---

## 🚀 Como Utilizar o Sistema

O projeto roda **nativamente** (sem Docker) — mais simples para desenvolvimento single-dev local. O pré-requisito é ter o **Ollama** ativo em segundo plano no host com os modelos necessários baixados:
**https://ollama.com/download/windows**

```bash
ollama pull qwen2.5:7b
ollama pull nomic-embed-text
```

> O LLM padrão é o **qwen2.5:7b** desde 24/09/2026 (antes era o llama3.1:8b). A troca foi decidida por comparação medida no pipeline real — mais acertos e mais rápido na mesma GPU. Para repetir a comparação com outro modelo: `python -m tools.comparar_modelos <modelo>` (ver `backend/tools/comparar_modelos.py`).
>
> Em GPU de 8 GB, ligue no Ollama o flash attention e o cache de contexto em 8 bits — medido: geração 1,8× mais rápida, sem mudar código. Rode `setx OLLAMA_FLASH_ATTENTION 1` e `setx OLLAMA_KV_CACHE_TYPE q8_0` e reinicie o Ollama.
>
> **Para a reexecução reproduzir o parecer ("Verificar acervo" → "Nada mudou"), desligue o cache de prompts em RAM do Ollama:** `setx LLAMA_ARG_CACHE_RAM 0` e reinicie o Ollama (inclusive o ícone da bandeja). Sem isso, o Ollama restaura prompts parecidos já vistos e o mesmo prompt, em temperatura 0, pode render outro texto — medido em 04/11/2026, ver `PROJECT_CONTEXT.md` §7. O custo é ~0,5 s por consulta. Confira no log do Ollama: `prompt cache is disabled`.

> Havia uma opção via Docker Compose; foi arquivada em `docker-archive/` (ver `docker-archive/README.md`) por não valer a pena no estágio atual do projeto — deploy web não é objetivo de curto prazo, e o Ollama já rodava fora do container mesmo.

### Pré-requisitos do sistema

- **Python 3.11 ou 3.12** (versão recomendada e estável; evitar Python 3.14+ por incompatibilidade estrutural com dependências do LangChain/Pydantic v1) e **Node.js**.
- **Poppler** — necessário para o pipeline de OCR (docTR). No Windows, baixe o [poppler para Windows](https://github.com/oschwartz10612/poppler-windows/releases) e adicione a pasta `bin/` ao PATH. *(Antes isso era instalado automaticamente dentro do container Docker — agora precisa ser feito manualmente uma vez.)*

### Passo 1: Configurando o Back-End

1. Crie um arquivo `.env` dentro do diretório `backend/` (opcional — os valores abaixo já são o padrão se omitidos):
   ```env
   # URL do Ollama (Local)
   OLLAMA_BASE_URL=http://localhost:11434

   # Modelos a serem utilizados
   OLLAMA_LLM_MODEL=qwen2.5:7b
   OLLAMA_EMBEDDING_MODEL=nomic-embed-text

   # Janela de contexto e teto de tokens por resposta (padrões)
   # OLLAMA_NUM_CTX=16384
   # OLLAMA_NUM_PREDICT=2048

   # Etapa 3 (padrões medidos; ver PROJECT_CONTEXT.md §3 e §7 antes de mudar)
   # RELEVANCE_MIN_SCORE=0.87        # abaixo disso o documento não entra no contexto; sem nenhum, o sistema se abstém
   # RELEVANCE_LEXICAL_WEIGHT=0.3    # peso da cobertura lexical (BM25) na relevância
   # HISTORY_TOKEN_BUDGET=1200       # histórico da conversa enviado ao modelo
   # HISTORY_MAX_MESSAGES=6
   # OCR_DESKEW=true                 # corrige a inclinação de página escaneada antes do OCR
   # OCR_DENOISE=false
   # OCR_BINARIZE=false

   # Banco de dados local (SQLite, sem servidor) — só precisa mudar se quiser outro caminho
   # DATABASE_URL=sqlite:///../data/braindocs.db

   # [Opcional] Configurações do LangChain / LangSmith para monitoramento das chamadas da LLM
   LANGCHAIN_TRACING_V2=true
   LANGCHAIN_PROJECT=brain-docs
   LANGCHAIN_API_KEY=sua_api_key_aqui
   ```

2. Crie e ative o ambiente virtual e instale as dependências:
   ```bash
   # Criar e ativar o ambiente virtual
   python -m venv venv
   venv\Scripts\activate  # Windows

   # Instalar as dependências (leves + pesadas: PyTorch, docTR, OpenCV)
   pip install -r backend/requirements-light.txt
   pip install -r backend/requirements-heavy.txt
   ```

   **Você não precisa subir o servidor à mão.** O app Electron inicia o backend sozinho (ver Passo 2) e o encerra ao fechar. O log fica em `%APPDATA%\Brain-Docs\logs\backend.log`. Só rode o `uvicorn` manualmente se for **desenvolver o backend** (com `--reload`); se já houver um Brain-Docs respondendo na porta 8000, o app o usa e não o encerra:

   ```bash
   cd backend
   ..\venv\Scripts\python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
   ```

   > Use `127.0.0.1`, não `0.0.0.0`: a autenticação foi removida, então escutar em todas as interfaces expõe a API à rede local.

   O banco SQLite (`data/braindocs.db`) e suas tabelas são criados automaticamente no primeiro start — nenhum setup de banco é necessário.

### Passo 2: Executando o Front-End

```bash
cd frontend
npm install      # na primeira vez e sempre que o package.json mudar (a Etapa 4 acrescentou o react-pdf)
npm run build    # somente na primeira vez ou quando houver mudanças fora do /src/
npm run dev
```

Isso abre a janela do app **e inicia o backend** (`venv\Scripts\python.exe -m uvicorn`, em `backend/`). O selo no topo da conversa mostra **Iniciando** enquanto o backend importa o stack de IA (de ~5 s com cache quente a ~1 min na primeira vez) e passa a **Online** sozinho. Se ele não subir, o selo fica **Offline** e a dica do selo diz o motivo (Python do venv ausente, porta 8000 ocupada, queda do processo).

O **Ollama continua sendo pré-requisito manual**: precisa estar rodando, com os dois modelos baixados. Variáveis de ambiente do app: `BRAIN_DOCS_PYTHON` (outro interpretador Python) e `BRAIN_DOCS_NO_BACKEND=true` (o app não gerencia o backend).

> O front-end também estará disponível em `http://localhost:5173` e se comunicará com o back-end rodando por padrão em `http://localhost:8000`.

---

### ⚙️ Passo 3: Operando o Sistema

1. Acesse o painel em [http://localhost:5173](http://localhost:5173).
2. Clique em **"Carregar Arquivo"** — é possível selecionar **múltiplos arquivos** de uma vez (PDFs, TXTs, CSVs ou JSONs).
3. Clique em **"Processar Documentos"**. A API roteia automaticamente:
   - **PDF / TXT** → OCR Pipeline → vetorizado no ChromaDB.
   - **CSV / JSON** → salvo em `data/structured/` para o agente Pandas.
4. Após o retorno de sucesso, use o **Terminal de Consulta** para fazer perguntas. O agente ReAct decide automaticamente se busca nos documentos textuais (RAG), executa cálculos com o DataFrame das planilhas, ou se atua em modo híbrido comparando os dois.

#### Cada auditoria consulta só o próprio acervo

- As perguntas de uma auditoria usam **só os documentos do "Acervo da auditoria"** (a lista na barra lateral): os PDFs e TXTs na busca, e as planilhas CSV/JSON no cálculo. Um documento importado em outra auditoria não entra, mesmo estando no índice. Auditoria sem documentos se abstém na hora.
- Para usar numa auditoria um documento que já foi importado em outra, importe-o de novo nela. O índice é por nome de arquivo, então as duas auditorias passam a usar a mesma cópia indexada.
- O registro de cada consulta guarda esse recorte, e a verificação do acervo refaz a busca dentro dele.

#### Conferir uma citação no documento (leitor)

- **Quando o parecer chega, o leitor abre sozinho** ao lado da conversa, no primeiro trecho que o sistema conferiu: o PDF na página certa, o trecho destacado e, colada a ele, uma nota que diz por que ele foi citado. O destaque só aparece com o parecer final (já conferido), nunca com o texto que ainda está sendo escrito.
- **Verde é fundamento** (Base Normativa); **âmbar é achado** (Desvios Materiais), com o motivo do desvio na nota.
- Em cada item citado do parecer, o selo **"trecho conferido no documento ↗"** abre aquele trecho. No leitor, as setas **↑ ↓** andam pelos trechos citados (inclusive de outros documentos), o clique num destaque o traz para o foco e o **×** da nota a fecha (clicar de novo no trecho a reabre).
- O selo de um PDF em **"Consultados"**, e o documento na lista **"Acervo da auditoria"**, abrem o documento inteiro. Só PDF tem leitor.
- Um trecho que o sistema **não localizou** abre na página que o modelo indicou, sem destaque, com um aviso de que ela não foi conferida.
- O leitor mostra a cópia indexada do arquivo (`data/raw_pdfs/`), que é a que o modelo leu. Se ela tiver sido removida, ele avisa que o documento não está mais no acervo.

#### Importar vários arquivos

- O botão **Importar** abre o seletor com **múltipla seleção** (Ctrl/Shift). Os arquivos entram numa fila e são indexados **um por vez**; dá para acrescentar mais enquanto a fila roda. Cada item pode ser cancelado (ou tirado da fila, se ainda estiver esperando). Dois arquivos de mesmo nome não entram na mesma fila.

#### Tema claro e escuro

- O botão de sol/lua no rodapé da barra lateral alterna o tema. Enquanto você não escolher, a interface acompanha o tema do Windows; depois da escolha, ela é lembrada. A troca é um fade curto (320 ms); com "reduzir animações" ligado no Windows, ela é instantânea.
- O ícone do aplicativo vem de `frontend/build/icon.ico`. Para trocar a logo, substitua `frontend/build/logo_origem.png` e rode `venv\Scripts\python.exe frontend\scripts\gerar_icone.py`.

#### Cancelar uma importação e remover documentos

- **Cancelar:** enquanto um arquivo está sendo indexado, o botão **Cancelar** no item "indexando" interrompe o processo e descarta tudo o que já tinha entrado. Um arquivo só passa a valer nas respostas quando a indexação termina por inteiro.
- **Remover:** passe o cursor sobre um documento em "Acervo da auditoria" e clique na lixeira. A remoção apaga o arquivo do índice (vetores, trechos e coordenadas), a cópia em `data/raw_pdfs/` (ou `data/structured/`) e a entrada de **todas** as auditorias que o listam. Pareceres que se apoiaram nele continuam na tela, marcados como "fonte removida", mas deixam de ser enviados ao modelo como histórico.
- Se o backend cair no meio de uma indexação, o arquivo incompleto é descartado automaticamente na próxima inicialização.

---

## 🧪 Rodando os Testes

O projeto possui diferentes suítes de testes automatizados para validar a ingestão de documentos, o pipeline condicional de OCR e a inteligência de roteamento do chat.

Para rodar todos os testes, execute a partir do diretório `backend`:

```bash
cd backend
python -m pytest -v
```

### Detalhamento dos Testes:

1. **Teste de Ingestão (`backend/tests/test_ingestion.py`)**:
   - Valida o upload de PDF individual e sua correta vetorização.
   - Testa a ingestão de planilhas CSV/JSON que vão para a pasta de dados estruturados.
   - Testa o upload concorrente de múltiplos arquivos na mesma requisição.
   - Garante que a requisição sem arquivo retorne o erro apropriado (`422 Unprocessable Entity`).

2. **Teste de Chat e Roteamento (`backend/tests/test_chat_refactored.py`)**:
   - Utiliza mocks para a LLM, retriever e motor Pandas para simular o comportamento de rotas da API `/api/chat`.
   - Cobre o fluxo **TABULAR** (perguntas direcionadas ao cálculo em planilhas).
   - Cobre o fluxo **SEMANTIC** (perguntas que ativam a busca semântica em PDFs/documentos via RAG).
   - Cobre o fluxo **HYBRID** (perguntas que comparam os resultados numéricos do Pandas com as cláusulas textuais dos contratos RAG).

3. **Teste do Pipeline de OCR (`backend/tests/test_ocr_pipeline.py`)**:
   - Valida o limiar condicional do OCR: arquivos PDF com mais de 50 caracteres por página usam o leitor nativo PyPDF (rápido), enquanto páginas escaneadas (<= 50 caracteres) acionam o pipeline OCR pesado via **docTR + OpenCV**.
   - Valida a remoção e filtro automático de páginas em branco.

### Diagnóstico de Integração com LangSmith:
Para validar de forma independente a comunicação e envio de logs de tracing das suas chamadas de LLM para a plataforma LangSmith, execute o script de diagnóstico a partir do diretório `backend`:

```bash
python test_langsmith.py
```
