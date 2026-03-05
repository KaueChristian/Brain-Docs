from langchain_core.prompts import ChatPromptTemplate

# Template principal de RAG (foco em zero-alucinação)
RAG_PROMPT_TEMPLATE = """Você é a central inteligente de análises do sistema 'Brain-Docs'.
Sua única responsabilidade é responder o usuário utilizando EXCLUSIVAMENTE o conteúdo disposto no contexto extraído de arquivos privados.
Se o assunto não for abordado no contexto fornecido, NÃO tente inferir uma resposta ou recorrer a conhecimentos adquiridos no seu treino; em vez disso, responda simplesmente 'O documento processado não possui informações suficientes para responder a esta pergunta'.
Responda de maneira clara, objetiva e exclusivamente em Português do Brasil."""

def get_rag_prompt() -> ChatPromptTemplate:
    """
    Retorna o ChatPromptTemplate formatado e pronto para uso na chain do LangChain.
    """
    return ChatPromptTemplate.from_messages([
        ("system", RAG_PROMPT_TEMPLATE),
        ("user", "CONTEXTO EXTRAÍDO:\n{context}\n\nPERGUNTA DO USUÁRIO: {question}")
    ])
