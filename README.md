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

- `frontend/src/pages/App.tsx`: Interface principal de auditoria com upload de múltiplos arquivos simultâneos e terminal de consulta para o agente.
- `frontend/src/components/`: Componentes de UI reutilizáveis.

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

Existem duas formas de rodar o sistema: utilizando **Docker Compose** (altamente recomendado por ser mais simples e isolado) ou configurando **manualmente** em sua máquina física.

Em ambos os casos, o pré-requisito é ter o **Ollama** ativo em segundo plano no host com os modelos necessários baixados:
**https://ollama.com/download/windows**

```bash
ollama pull llama3.1
ollama pull nomic-embed-text
```

---

### 🐳 Opção A: Executando com Docker (Recomendado)

Esta opção instala, orquestra e configura automaticamente o Back-End (FastAPI) e o Front-End (React + Nginx) em um único comando.

#### Passo 1: Iniciar os containers
Abra o terminal na raiz do projeto e execute:
```bash
docker compose up --build -d
```
*(Nota: O build inicial do backend pode demorar alguns minutos para baixar pacotes de Deep Learning e OCR como PyTorch, docTR e OpenCV).*

#### Passo 2: Acessar a aplicação
- O **Front-End** estará disponível em: [http://localhost](http://localhost) (porta padrão `80`).
- O **Back-End** (FastAPI) estará disponível em: [http://localhost:8000](http://localhost:8000).

*Observação sobre o Ollama:* O backend dentro do container se comunicará automaticamente com o Ollama instalado no seu host através de `http://host.docker.internal:11434`, usufruindo da aceleração por GPU da sua máquina local.

Para rodar os testes automatizados diretamente dentro do container do backend:
```bash
docker compose exec backend pytest -v
```

---

### 💻 Opção B: Executando Manualmente (Sem Docker)

Se preferir rodar as frentes localmente na sua máquina física:

#### Passo 1: Preparação
1. Certifique-se de ter **Python 3.10+** e **Node.js** instalados.

#### Passo 2: Executando o Back-End

1. Crie um arquivo `.env` dentro do diretório `backend/` com as seguintes configurações:
   ```env
   # URL do Ollama (Local)
   OLLAMA_BASE_URL=http://localhost:11434

   # Modelos a serem utilizados
   OLLAMA_LLM_MODEL=llama3.1
   OLLAMA_EMBEDDING_MODEL=nomic-embed-text

   # [Opcional] Configurações do LangChain / LangSmith para monitoramento das chamadas da LLM
   LANGCHAIN_TRACING_V2=true
   LANGCHAIN_PROJECT=brain-docs
   LANGCHAIN_API_KEY=sua_api_key_aqui
   ```

2. Crie e ative o ambiente virtual, instale as dependências e rode o servidor:
   ```bash
   # Criar e ativar o ambiente virtual
   python -m venv venv
   venv\Scripts\activate  # Windows

   # Instalar as dependências
   pip install -r backend/requirements.txt

   # Rodar o servidor FastAPI
   cd backend
   uvicorn main:app --host 0.0.0.0 --port 8000 --reload
   ```

### Passo 3: Executando o Front-End

Abra uma **segunda** aba do terminal:

```bash
cd frontend
npm install      # somente na primeira vez
npm run dev
```

O front-end estará disponível em `http://localhost:5173` e se comunicará com o back-end rodando por padrão em `http://localhost:8000`.

---

### ⚙️ Passo 4: Operando o Sistema

1. Acesse o painel em [http://localhost](http://localhost) (se estiver usando a versão **Docker**) ou [http://localhost:5173](http://localhost:5173) (se estiver rodando **manualmente**).
2. Clique em **"Carregar Arquivo"** — é possível selecionar **múltiplos arquivos** de uma vez (PDFs, TXTs, CSVs ou JSONs).
3. Clique em **"Processar Documentos"**. A API roteia automaticamente:
   - **PDF / TXT** → OCR Pipeline → vetorizado no ChromaDB.
   - **CSV / JSON** → salvo em `data/structured/` para o agente Pandas.
4. Após o retorno de sucesso, use o **Terminal de Consulta** para fazer perguntas. O agente ReAct decide automaticamente se busca nos documentos textuais (RAG), executa cálculos com o DataFrame das planilhas, ou se atua em modo híbrido comparando os dois.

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
