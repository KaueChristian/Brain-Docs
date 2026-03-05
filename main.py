import os
from core.config import settings
from ingestion.pdf_loader import load_pdf
from processing.chunker import split_documents, build_context_string
from llm.gemini_client import get_gemini_llm
from llm.prompts import get_rag_prompt

def main():
    """
    Ponto de entrada do Brain-Docs (FASE 1 - Arquitetura Escalável).
    Orquestra as funções dos módulos de Ingestão, Processamento e LLM.
    """
    # 0. Validação Inicial
    if not settings.GOOGLE_API_KEY or settings.GOOGLE_API_KEY == "sua_chave_de_api_aqui":
        print("ERRO: GOOGLE_API_KEY não configurada no '.env'.")
        return

    print("Iniciando Brain-Docs (FASE 1 - Arquitetura Escalável)")
    print("-" * 60)
    
    # 1. Ingestão
    print("[1/4] Realizando Ingestão de Documento...")
    target_file = "documento.pdf"
    
    try:
        docs = load_pdf(target_file)
        print(f"      Status: Sucesso. Total de páginas extraídas: {len(docs)}")
    except FileNotFoundError as e:
        print(f"      ERRO: {e}")
        print("      Por favor, certifique-se de ter um arquivo 'documento.pdf' na pasta 'data/'.")
        return

    # 2. Processamento
    print("[2/4] Executando Processamento (Chunking)...")
    chunks = split_documents(docs)
    print(f"      Status: Texto fatiado em {len(chunks)} blocos.")
    
    context_text = build_context_string(chunks)

    # 3. Conexão LLM
    print(f"[3/4] Inicializando conexão com modelo LLM ({settings.GEMINI_MODEL})...")
    llm = get_gemini_llm(temperature=0.0)
    print("      Status: LLM pronto.")

    # 4. Geração de Resposta
    print("[4/4] Analisando o conhecimento...")
    prompt = get_rag_prompt()
    chain = prompt | llm
    
    predefined_question = "Qual o assunto principal deste documento? Por favor, resuma os pontos chaves de forma objetiva."
    
    print("\n[PERGUNTA ATUAL]:")
    print(f" > {predefined_question}\n")
    print("Aguardando LLM (Gemini)...\n")
    
    response = chain.invoke({
        "context": context_text,
        "question": predefined_question
    })

    print("=" * 60)
    print("                        RESPOSTA                          ")
    print("=" * 60)
    print(response.content.strip())
    print("=" * 60)
    print("Execução finalizada.")

if __name__ == "__main__":
    main()
