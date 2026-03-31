# Brain-Docs: Sistema de Auditoria RAG v2.0

O **Brain-Docs** é uma ferramenta projetada para ingestão de PDFs e aplicação de técnicas de RAG (Retrieval-Augmented Generation) voltada para auditorias governamentais e compliance. O sistema utiliza LangChain, ChromaDB e modelos locais rodando no **Ollama** (Llama 3), garantindo total privacidade de dados, análise avançada de contexto focado em "Documentos Pais" e extração inteligente de "Documentos Filhos" para otimizar a precisão da IA.

---

## 🏗️ Estrutura do Projeto

O repositório é segmentado em duas principais frentes: **Back-End** (conduzindo as lógicas de IA de forma 100% local) e **Front-End** (uma interface em React).

### 1. Back-End (Python / FastAPI)
A API que orquestra todo o processo de LLMs e Base Vetorial utilizando Ollama local.

- **`backend/main.py`**: O arquivo principal que inicializa o servidor web FastAPI.
- **`backend/api/`**:
  - `routes.py`: Lida com as rotas web (`/api/ingest` para processar PDFs e `/api/chat` para conversar com a Inteligência).
  - `models.py`: Modelos de dados usando Pydantic.
- **`backend/core/`**:
  - `config.py`: Central de parâmetros e configurações do motor Ollama.
- **`backend/data_processing/`**:
  - `pdf_loader.py`: Encontra e carrega múltiplos arquivos PDF do diretório.
  - `chunker.py`: Fragmenta os textos e injeta metadados essenciais para identificação do arquivo.
  - `vector_ops.py`: Inicializa e gerencia a base vetorial do `ChromaDB` (arquitetura Parent Document Retriever).
- **`backend/ai_engine/`**: 
  - `llm_client.py`: Instancia a comunicação direta com os Motores LLM e Embeddings via Ollama.
  - `prompts.py`: Mantém os prompts contextualizados para que a IA atue como auditor.

### 2. Front-End (React / Vite)
A aplicação Single Page Application (SPA).

- **`frontend/`**: Concentra todo o código web do Vite com React e Tailwind CSS.
- **`frontend/src/App.jsx`**: O painel interativo de comunicações (Interface de Chat) com design "Retro-Governamental" focado em alto contraste.

### 3. Diretórios de Dados Locais
- **`data/raw_pdfs/`**: Diretório onde você deve colocar os PDFs (`.pdf`) para serem indexados pela API.
- **`data/chromadb_store/`**: Banco de dados persistido e acessado localmente pelo Chroma.

---

## 🚀 Como Utilizar o Sistema

Para ativar a solução por completo, você vai rodar essas duas frentes de forma paralela, lembrando que precisa ter o motor **Ollama** já ativo operando em plano de fundo no seu sistema.
**https://ollama.com/download/windows**

### Passo 1: Preparação
1. Certifique-se de ter **Python 3.10+**, **Node.js** e o **Ollama** no seu computador.
2. Certifique-se de que o Ollama possui os modelos instalados em sua máquina:
   ```bash
   ollama pull llama3
   ollama pull nomic-embed-text
   ```
3. Coloque os PDFs a serem analisados em `data/raw_pdfs`.

### Passo 2: Executando o Back-End (API Python)
Em um terminal aberto na raiz do projeto (`Brain-Docs`):

```bash
# 1. Criar o ambiente virtual
python -m venv venv

# 2. Ativar ambiente virtual (Para o Windows)
venv\Scripts\activate

# 3. Instalar as bibliotecas
pip install -r backend/requirements.txt

# 4. Mover-se para a pasta backend e rodar o servidor FastAPI
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### Passo 3: Executando o Front-End (Dashboard React)
Abra uma **SEGUNDA** aba ou janela do terminal.

```bash
# 1. Mover-se para a subpasta do Front
cd frontend

# 2. Instalar pacotes de dependências (somente na primeira vez)
npm install

# 3. Ativar servidor web do Vite
npm run dev
```

### Passo 4: Operando o Sistema
1. O Front-End abrirá seu painel no navegador em `http://localhost:5173`.
2. Clique de cara no botão **"Processar Documento"**. Isso fará a API procurar todos os `.pdf` em `data/raw_pdfs`, processar as informações de maneira robusta, e salvar nesse banco vetorial local (você pode acompanhar este processo pelos logs no terminal da sua API).
3. Aguarde o retorno com o aviso de 'Sucesso!'. A partir deste ponto, o chat inferior será ativado e você poderá realizar buscas cruzadas no conteúdo dos PDF's através do motor de respostas!
