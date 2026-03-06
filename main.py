import os
from core.config import settings
from ingestion.pdf_loader import load_pdf
from processing.chunker import inject_audit_metadata
from database.vector_store import get_parent_document_retriever
from llm.gemini_client import get_gemini_llm
from llm.prompts import get_rag_prompt

from langchain_classic.chains.combine_documents.stuff import create_stuff_documents_chain
from langchain_classic.chains.retrieval import create_retrieval_chain

def main():
    """
    Ponto de entrada do Brain-Docs (FASE 1 - Auditoria e Compliance com PDR).
    Orquestra as funções dos módulos de Ingestão, Processamento, Indexação e RAG.
    """
    # 0. Validação Inicial
    if not settings.GOOGLE_API_KEY or settings.GOOGLE_API_KEY == "sua_chave_de_api_aqui":
        print("ERRO: GOOGLE_API_KEY não configurada no '.env'.")
        return

    print("Iniciando Brain-Docs 2.0 (Auditoria e PDR)")
    print("-" * 60)
    
    # 1. Ingestão
    print("[1/5] Realizando Ingestão de Documento...")
    target_file = "documento.pdf"
    
    try:
        docs = load_pdf(target_file)
        print(f"      Status: Sucesso. Total de páginas extraídas: {len(docs)}")
    except FileNotFoundError as e:
        print(f"      ERRO: {e}")
        print("      Por favor, certifique-se de ter um arquivo 'documento.pdf' na pasta 'data/'.")
        return

    # 2. Processamento e Metadados
    print("[2/5] Injetando metadados de auditoria...")
    docs_with_metadata = inject_audit_metadata(docs)
    print("      Status: Metadados injetados com sucesso.")

    # 3. Indexação e PDR
    print("[3/5] Inicializando Vector Store e Parent Document Retriever...")
    retriever = get_parent_document_retriever()
    
    # Gerando IDs determinísticos para os documentos pais
    parent_ids = [str(i) for i in range(len(docs_with_metadata))]
    
    collection_count = retriever.vectorstore._collection.count()
    if collection_count == 0:
        print("      Status: Base vetorial vazia. Indexando documentos novos (isso pode demorar).")
        retriever.add_documents(docs_with_metadata, ids=parent_ids)
        print("      Status: Indexação concluída.")
    else:
        print(f"      Status: Base já possui {collection_count} blocos indexados. Pulando extração.")
        print("      Status: Populando MemoryStore do PDR de forma determinística...")
        # Repovoa o docstore em memória manualmente, mapeando os IDs corretos sem invocar embedding de filhos
        retriever.docstore.mset(list(zip(parent_ids, docs_with_metadata)))

    # 4. Conexão LLM e Criação de Chains
    print(f"[4/5] Inicializando conexão com modelo LLM ({settings.GEMINI_MODEL})...")
    llm = get_gemini_llm(temperature=0.0)
    
    prompt = get_rag_prompt()
    
    from langchain_core.prompts import PromptTemplate
    document_prompt = PromptTemplate.from_template("METADADOS: {metadata}\nCONTEÚDO: {page_content}")
    
    # Chain de RAG
    combine_docs_chain = create_stuff_documents_chain(
        llm, 
        prompt,
        document_prompt=document_prompt
    )
    retrieval_chain = create_retrieval_chain(retriever, combine_docs_chain)
    
    print("      Status: Chains LangChain preparadas.")

    # 5. Geração de Resposta
    print("[5/5] Analisando o conhecimento...")
    
    predefined_question = "Qual o assunto principal deste documento e para qual jurisdição e ano fiscal ele se aplica?"
    
    print("\n[PERGUNTA ATUAL]:")
    print(f" > {predefined_question}\n")
    print("Aguardando LLM (Gemini)... (a busca foca em documentos filhos e envia o pai)\n")
    
    response = retrieval_chain.invoke({"input": predefined_question})

    print("=" * 60)
    print("                        RESPOSTA                          ")
    print("=" * 60)
    print(response.get("answer", "").strip())
    print("=" * 60)
    print("Execução finalizada.")

if __name__ == "__main__":
    main()
