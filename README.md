# Brain-Docs: Sistema de Auditoria RAG v2.0

O **Brain-Docs** é uma ferramenta projetada para ingestão de PDFs e aplicação de técnicas de RAG (Retrieval-Augmented Generation) voltada para auditorias governamentais e compliance. O sistema utiliza LangChain, ChromaDB e o modelo Gemini da Google, garantindo análise avançada de contexto focado em "Documentos Pais" e extração inteligente de "Documentos Filhos" para otimizar a precisão da IA.

---

## 🏗️ Estrutura do Projeto

O repositório é segmentado em duas principais frentes: **Back-End** (conduzindo as lógicas de IA) e **Front-End** (uma interface em React).

### 1. Back-End (Python / FastAPI)
A API que orquestra todo o processo de LLMs e Base Vetorial.

- **`api.py`**: O arquivo principal que inicializa o servidor web FastAPI (substituindo o antigo CLI `main.py`). Provê as portas de entrada (`/api/ingest` para processar o PDF e `/api/chat` para conversar com a Inteligência).
- **`core/`**:
  - `config.py`: Central de configurações e chaves de API, carregadas via variáveis de ambiente.
- **`ingestion/`**: Onde o fluxo começa.
  - `pdf_loader.py`: Encontra e carrega o arquivo `data/documento.pdf`, segmentando o conteúdo textual das páginas.
- **`processing/`**: Manipulação e sanitização.
  - `chunker.py`: Injeta metadados essenciais nos documentos extraídos baseados na regra de negócios da auditoria.
- **`database/`**: Comunicações com vector databases.
  - `vector_store.py`: Inicializa e gerencia a base vetorial do `ChromaDB`, configurando o esquema PDR (Parent Document Retriever) usando embeddings do Google.
- **`llm/`**: Geração baseada em IA generativa (LangChain).
  - `gemini_client.py`: Instancia o motor do Gemini.
  - `prompts.py`: Mantém as rédeas de comportamento para o LLM não alucinar e atuar como um auditor.
- **`data/`**: Pasta reservada para os arquivos PDFs (`documento.pdf` a ser lido fica aqui).
- **`chroma_db/` e `local_store/`**: Bancos de dados persistidos localmente (gerados automaticamente).

### 2. Front-End (React / Vite)
A aplicação Single Page Application (SPA).

- **`frontend/`**: Concentra todo o código web do Vite com React e Tailwind CSS.
- **`frontend/src/App.jsx`**: O painel interativo de comunicações (Interface de Chat) que segue uma estética brutalista "Retro-Governamental", focada em alto contraste.
- **`frontend/tailwind.config.js` e `src/index.css`**: Determinam as regras visuais que dão o aspecto e padronização (como as sombras sólidas e uso das cores `stone` / dark blue).

---

## 🚀 Como Utilizar o Sistema

Para ativar a solução por completo, deve-se inicializar essas **duas frentes de forma paralela**.

### Passo 1: Preparação
1. Certifique-se de ter **Python 3.10+** e **Node.js** no seu computador.
2. Na pasta raiz (`E:\Brain-doc`), assegure-se de que o arquivo `.env` tenha a chave correta:
   ```env
   GOOGLE_API_KEY=Sua_Chave_De_API_Aqui
   GEMINI_MODEL=gemini-1.5-pro-latest
   ```
3. Garanta que o documento a ser analisado exista em `data/documento.pdf`.

### Passo 2: Executando o Back-End (API Python)
Em um terminal aberto na RAIZ do ambiente (pasta onde está o arquivo `api.py`):

```bash
# 1. Ativar ambiente virtual (se em Windows, opcional mas recomendado)
venv\Scripts\activate

# 2. Instalar as atualizações / bibliotecas
pip install -r requirements.txt

# 3. Rodar o servidor FastAPI
python api.py
```
> O terminal exibirá que o "Uvicorn running on http://0.0.0.0:8000".

### Passo 3: Executando o Front-End (Dashboard React)
Abra uma **SEGUNDA** aba ou janela do terminal. Este terminal não deve matar o passo anterior.

```bash
# 1. Mover-se para a subpasta do Front
cd frontend

# 2. Instalar pacotes de dependências (somente na primeira vez)
npm install

# 3. Ativar servidor web do Vite
npm run dev
```

### Passo 4: Usando
1. O Front-End abrirá o monitor em `http://localhost:5173`. Acesse em seu navegador via Browser.
2. Com o navegador aberto, pressione primeiramente o botão **"Processar Documento"**. Isso fará o back-end ler o arquivo `data/documento.pdf` e salvar a memória RAG. (Aviso: para respeitar a cota grátis do Google Gemini de Requisições por Minuto, o sistema faz pausas inteligentes entre os lotes se houver muitas páginas).
3. Após o encerramento do processamento com a mensagem de `Sucesso`, você estará habilitado a conversar pelo painel inferior perguntando com relação aos dados!
