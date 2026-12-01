# Brain-Docs

**Auditoria de documentos com IA 100% local, em que cada resposta se confere no próprio PDF.**

Trabalho de Conclusão de Curso de Engenharia de Software (Unigoiás, 2026), de Kaue Christian. O Brain-Docs foi pensado para auditores e times de compliance que não podem mandar contratos, editais e balancetes para um serviço em nuvem: o modelo de linguagem, os embeddings e o índice rodam na máquina do usuário, via [Ollama](https://ollama.com).

![Terminal de consulta do Brain-Docs com um parecer e o selo "trecho conferido no documento"](docs/img/01_capa_linkedin.png)

## Por que não é só "chat com PDF"

Qualquer assistente de IA conversa com um PDF. O que importa em auditoria é o que um RAG genérico não garante, e é nisso que o projeto se concentra:

| | O que o sistema faz |
|---|---|
| **Rastreabilidade visual** | Toda citação abre no trecho exato do PDF, destacado. Verde é o fundamento; âmbar é o desvio, com o motivo escrito ao lado. |
| **Vigência temporal** | Sabe que uma norma estava em vigor numa data e não está em outra, mostra a frase do próprio documento de onde tirou isso e, quando a norma substituta está no acervo, usa a vigente. |
| **Completude** | "Todas as cláusulas sobre X" é uma varredura de toda unidade de todo documento, não um top-k por similaridade. Lista cada ocorrência e o que não foi varrido. |
| **Reconciliação em lote** | As regras saem do texto da norma e o código as aplica a todas as linhas de uma planilha; também compara um documento com um documento-modelo, seção a seção. |
| **Ceticismo ativo** | Aponta norma citada que não existe no acervo e exigência da referência que o examinado não evidencia. Pergunta sobre norma inexistente recebe abstenção, não invenção. |
| **Reprodutibilidade** | Cada consulta grava um dossiê com o prompt exato, o hash SHA-256 de cada trecho consultado e um selo do conjunto. A reexecução mede o determinismo. |

A ideia que costura tudo: **o que o modelo não faz bem, o código faz.** Aritmética, conferência de citação, vigência, varredura exaustiva, anonimização e controle de acesso são código determinístico. O modelo só redige o parecer, e o que ele cita é conferido depois contra o texto lido.

![Leitor de PDF com o trecho de fundamento em verde e o desvio em âmbar](docs/img/02_leitor_destaque.png)

![Tema escuro: pergunta sobre norma inexistente termina em abstenção](docs/img/03_ceticismo_escuro.png)

## Arquitetura

```
Electron (casca desktop)
 └─ Renderer: React 19 + TypeScript + Vite + Tailwind + shadcn
        │  HTTP/JSON + SSE (127.0.0.1:8000)
        ▼
FastAPI (Python 3.12)
 ├─ api/              rotas, roteador, controle de acesso
 ├─ ai_engine/        prompts, parecer, análises
 ├─ data_processing/  OCR, chunker, busca híbrida, Pandas, LGPD, vigência
 └─ core/             configuração, log encadeado
        │
        ├─ Ollama local (qwen2.5:7b + nomic-embed-text)
        └─ Disco: ChromaDB (cosseno) · BM25 · parent store · coords store
```

- **Busca híbrida** (vetorial + BM25) com o padrão *Parent Document Retriever* e fatiamento que respeita a estrutura normativa (Capítulo, Artigo, §, inciso).
- **PDF nativo e escaneado**: `pdfplumber` quando há texto, docTR/PyTorch + OpenCV quando não há. A caixa de cada palavra é guardada, e é isso que permite destacar o trecho exato.
- **Cálculo em Pandas**, nunca no modelo.
- **LGPD**: mascaramento de dados pessoais, controle de acesso por papel, trilha de governança e eliminação de dados.

## Como rodar

Pré-requisitos (testado em **Windows**): **Python 3.11 ou 3.12**, **Node.js**, [**Ollama**](https://ollama.com/download/windows) e o [Poppler](https://github.com/oschwartz10612/poppler-windows/releases) no PATH (usado pelo OCR).

```powershell
ollama pull qwen2.5:7b
ollama pull nomic-embed-text

python -m venv venv
venv\Scripts\activate
pip install -r backend/requirements-light.txt
pip install -r backend/requirements-heavy.txt

cd frontend
npm install
npm run build
npm run dev
```

O app Electron abre a janela e sobe o backend sozinho. Para importar documentos, clique em **Importar** na barra lateral. Configuração, variáveis de ambiente, ajustes de GPU e o funcionamento de cada tela estão no [guia técnico](docs/GUIA_TECNICO.md).

## Testes e validação

```powershell
cd backend
python -m pytest -v
```

A suíte tem mais de 450 testes. Como testes sozinhos não pegaram vários bugs de precisão que apareceram ao rodar o sistema de verdade, cada etapa também é validada ao vivo (Ollama e backend reais), conforme o [protocolo de validação](docs/VALIDATION_PROTOCOL.md). O estado de cada item, com a evidência, está no [contexto do projeto](PROJECT_CONTEXT.md).

## Documentação

- [TCC completo (PDF)](docs/TCC_Brain-Docs.pdf)
- [Guia técnico](docs/GUIA_TECNICO.md): arquitetura por pasta, configuração e operação
- [Contexto do projeto](PROJECT_CONTEXT.md): estado atual, decisões de arquitetura e limites conhecidos
- [Roteiro por tela](docs/ROTEIRO_TELAS.md)

## Sobre os dados de exemplo

Os documentos usados nas capturas e na validação são **sintéticos** (um edital, um contrato e uma resolução geradas por `backend/tools/gerar_corpus_validacao.py`). Nenhum dado real de auditoria faz parte do repositório.

## Licença

[MIT](LICENSE).
