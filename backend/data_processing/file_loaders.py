from langchain_community.docstore.document import Document


def ler_texto(file_like) -> str:
    """
    Texto cru do arquivo TXT.

    O fatiamento saiu daqui: quem corta e o `construir_documentos_pai_de_texto`,
    com contagem em tokens e separadores normativos (CHK-1/CHK-2). Este loader
    cortava em 1.000 caracteres com separadores default, o que impunha ao TXT o
    mesmo teto de tamanho que a pagina impunha ao PDF.
    """
    content = file_like.read()
    if isinstance(content, bytes):
        content = content.decode("utf-8", errors="ignore")
    return content or ""

def load_json(file_like):
    content = file_like.read()
    
    docs = []

    def recurse(obj, path=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                recurse(v, f"{path}.{k}" if path else k)

        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                recurse(item, f"{path}[{i}]")

        else:
            content = f"{path}: {obj}"
            docs.append(
                Document(
                    page_content=content,
                    metadata={"path": path}
                )
            )

    recurse(content)
    return docs