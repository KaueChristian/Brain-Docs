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
        
        # ATENÇÃO: Contorno de limites da API Gratuita (Google Generative AI Quotas)
        # O arquivo novo possui 97 páginas densas. Para este protótipo na versão free, isso estoura as
        # requisições (Quota TPM). Vamos processar no máximo as primeiras 3 páginas para prova de conceito.
        if len(docs) > 3:
            print(f"      Status: ATENÇÃO! O documento tem {len(docs)} páginas. Isso excede as quotas gratuitas.")
            print("      Status: Limitando o processamento apenas às primeiras 3 páginas para homologação.")
            docs = docs[:3]
            
        print(f"      Status: Sucesso. Total de páginas extraídas: {len(docs)}")
        
    except FileNotFoundError as e:
        print(f"      ERRO: {e}")
        print("      Por favor, certifique-se de ter um arquivo 'documento.pdf' na pasta 'data/'.")
        return

    # 2. Processamento e Metadados
    print("[2/5] Injetando metadados de auditoria...")
    
    # ATENÇÃO: Filtro contra erros de "Empty Embeddings" no Chroma.
    # PDFs com páginas em branco ou apenas preenchidas com imagens/quebras de linhas
    # resultam em "page_content" vazios que impedem a vetorização.
    docs = [d for d in docs if d.page_content.strip()]
    
    docs_with_metadata = inject_audit_metadata(docs)
    print("      Status: Metadados injetados com sucesso.")

    # 3. Indexação e PDR
    print("[3/5] Inicializando Vector Store e Parent Document Retriever...")
    retriever = get_parent_document_retriever()
    
    collection_count = len(retriever.vectorstore.get()["ids"]) if hasattr(retriever.vectorstore, "get") else 0
    if collection_count == 0:
        print("      Status: Base vetorial vazia. Indexando documentos novos em lotes (isso pode demorar).")
        import time
        batch_size = 2
        total_batches = (len(docs_with_metadata) + batch_size - 1) // batch_size
        
        for i in range(0, len(docs_with_metadata), batch_size):
            batch = docs_with_metadata[i:i + batch_size]
            current_batch_num = (i // batch_size) + 1
            print(f"      Status: Indexando lote {current_batch_num}/{total_batches} ({len(batch)} páginas)...")
            retriever.add_documents(batch)
            if current_batch_num < total_batches:
                print("      Status: Aguardando 30s para evitar Rate Limit (Quota TPM) da API do Google...")
                time.sleep(30)
        print("      Status: Indexação concluída.")
    else:
        # A Base já foi preenchida. 
        # ATENÇÃO: Se as amarras in-memory do ParentDocumentRetriever foram perdidas (ex: reiniciou o main.py),
        # precisaremos reconstruir a varredura vazia.
        print(f"      Status: Base já possui {collection_count} blocos indexados.")
        
        # Recria do Zero (Evitando Rate Limits para o protótipo com Sleep)
        print("      Status: Limpando base anterior para reindexar de forma robusta e garantir as amarras...")
        retriever.vectorstore.delete_collection()
        from database.vector_store import get_vector_store
        retriever.vectorstore = get_vector_store()
        
        import time
        batch_size = 1
        total_batches = (len(docs_with_metadata) + batch_size - 1) // batch_size
        
        for i in range(0, len(docs_with_metadata), batch_size):
            batch = docs_with_metadata[i:i + batch_size]
            current_batch_num = (i // batch_size) + 1
            print(f"      Status: Reindexando lote {current_batch_num}/{total_batches} ({len(batch)} páginas)...")
            try:
                retriever.add_documents(batch)
            except Exception as e:
                print(f"      ERRO de Quota atingido: {e}. Aguardando 60s antes de tentar novamente...")
                time.sleep(60)
                retriever.add_documents(batch)  # Repete uma vez

            if current_batch_num < total_batches:
                print("      Status: Aguardando 45s para evitar Rate Limit (Quota TPM) da API do Google...")
                time.sleep(45)
        
        print("      Status: Indexação concluída.")

    # 4. Conexão LLM e Criação de Chains
    print(f"[4/5] Inicializando conexão com modelo LLM ({settings.GEMINI_MODEL})...")
    llm = get_gemini_llm(temperature=0.0)
    
    prompt = get_rag_prompt()
    
    from langchain_core.prompts import PromptTemplate
    # O LangChain exige que as chaves do template mapeiem EXATAMENTE para as chaves internas do dict doc.metadata
    document_prompt = PromptTemplate.from_template(
        "Jurisdição: {jurisdicao} | Ano Fiscal: {ano_fiscal} | Tipo: {tipo_documento}\nCONTEÚDO: {page_content}"
    )
    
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
    
    print("=" * 60)
    print("                        RESPOSTA                          ")
    print("=" * 60)
    # ==========================
    # WORKAROUND LANGCHAIN VAIO
    # ==========================
    # Langchain's retrieval_chain crashes if the backend retriever returns [] docs. 
    # Because we sliced to 3 pages to bypass quotas, the answer might not be in those 3 pages.
    relevant_docs = retriever.invoke(predefined_question)
    
    try:
        if not relevant_docs:
            print("O Retriever de Documentos Pais não encontrou informações na base (ou de acordo com a restrição de fatias)")
            print("suficientemente relevantes para essa pergunta.")
            print("Isso geralmente acontece em bases RAG quando não há cobertura semântica sobre o assunto ou o corte gratuito foi agressivo.")
        else:
            response = retrieval_chain.invoke({"input": predefined_question})
            print(response.get("answer", "").strip())
    except Exception as e:
            print(f"Falha na inferência LLM: {e}")
            
    print("=" * 60)
    print("Execução finalizada.")

if __name__ == "__main__":
    main()
