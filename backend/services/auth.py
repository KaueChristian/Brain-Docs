import uuid
from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyCookie
from jose import jwt, JWTError
# Importamos as configurações que você definiu no seu security.py
from services.security import SECRET_KEY, ALGORITHM

# Configura o FastAPI para buscar automaticamente um cookie com este nome
# O parâmetro auto_error=False evita que o FastAPI trave a requisição com 403 
# se o cookie não existir, permitindo que a gente trate o erro com um 401 customizado.
oauth2_scheme = APIKeyCookie(name="access_token_cookie", auto_error=False)

async def get_current_user_uuid(token: str = Depends(oauth2_scheme)) -> str:
    """
    Dependência para validar o JWT extraído do cookie HttpOnly.
    Retorna o UUID (string) do usuário se o token for válido.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Não autorizado. Faça login para acessar este recurso.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    if not token:
        raise credentials_exception

    try:
        # Decodifica o token usando a chave secreta e o algoritmo
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        
        # Lembra que no login salvamos o UUID na chave "sub"? Extraímos ela aqui:
        user_uuid: str = payload.get("sub")
        
        if user_uuid is None:
            raise credentials_exception
            
        # Opcional: Validar se a string extraída é realmente um UUID válido
        uuid.UUID(user_uuid)
        
        return user_uuid

    except (JWTError, ValueError):
        # Se o token estiver expirado, adulterado ou o UUID for inválido, cai aqui
        raise credentials_exception