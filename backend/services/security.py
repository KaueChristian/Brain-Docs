import os
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from jose import jwt
from passlib.context import CryptContext

load_dotenv()

SECRET_KEY = os.getenv("JWT_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError(
        "JWT_SECRET_KEY não definida. Configure uma chave secreta forte em "
        "backend/.env (ex.: `openssl rand -hex 32`) antes de iniciar o servidor. "
        "GOV-3: a chave não pode mais ficar fixa no código-fonte."
    )
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_DAYS = 7

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:
    return pwd_context.verify(
        plain_password,
        hashed_password
    )

def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """
    Gera um token JWT assinado.
    Recebe um dicionário 'data' (ex: {"sub": str(user.uuid)}) e retorna a string do token.
    """
    to_encode = data.copy()
    
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)
        
    # Adiciona o timestamp de expiração ('exp') ao payload do token
    to_encode.update({"exp": expire})
    
    # Codifica e assina o token com a chave secreta e o algoritmo definido
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    
    return encoded_jwt