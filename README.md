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

Você vai rodar duas frentes em paralelo. Pré-requisito: **Ollama** ativo em plano de fundo.
**https://ollama.com/download/windows**

### Passo 1: Preparação
1. Certifique-se de ter **Python 3.10+**, **Node.js** e o **Ollama** instalados.
2. Baixe os modelos necessários:
   ```bash
   ollama pull llama3
   ollama pull nomic-embed-text
   ```

### Passo 2: Executando o Back-End

```bash
# 1. Criar e ativar o ambiente virtual
python -m venv venv
venv\Scripts\activate  # Windows

# 2. Instalar as dependências
pip install -r backend/requirements.txt

# 3. Rodar o servidor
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

### Passo 4: Operando o Sistema

1. Acesse o painel em `http://localhost:5173`.
2. Clique em **"Carregar Arquivo"** — é possível selecionar **múltiplos arquivos** de uma vez (PDFs, TXTs, CSVs ou JSONs).
3. Clique em **"Processar Documentos"**. A API roteia automaticamente:
   - **PDF / TXT** → OCR Pipeline → vetorizado no ChromaDB.
   - **CSV / JSON** → salvo em `data/structured/` para o agente Pandas.
4. Após o retorno de sucesso, use o **Terminal de Consulta** para fazer perguntas. O agente ReAct decide automaticamente se busca nos documentos textuais ou calcula algo nas planilhas.

---

## 🧪 Rodando os Testes

```bash
cd backend
python -m pytest tests/test_ingestion.py -v
```

Testes incluídos:
- Upload de PDF individual
- Upload de CSV individual (verificando rota para Pandas)
- Upload simultâneo de múltiplos arquivos (PDF + CSV na mesma requisição)
- Requisição sem arquivo (validação de erro 422)
