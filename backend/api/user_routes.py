import uuid
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from schemas.user import UserResponse, UserCreate
from sqlalchemy.orm import Session
from models.user import User
from db.database import get_db
from services.security import hash_password, verify_password, create_access_token
from services.auth import get_current_user_uuid

router = APIRouter(
    prefix="/users",
    tags=["Users"]
)

COOKIE_NAME = "access_token_cookie"
COOKIE_EXPIRE_SECONDS = 7 * 24 * 60 * 60

@router.get("/",response_model=list[UserResponse])
def list_users(db: Session = Depends(get_db)):
    stmt = select(User)
    users = db.scalars(stmt).all()
    return users

@router.post("/")
def create_user(payload: UserCreate, response: Response,db: Session = Depends(get_db)):
    stmt = select(User).where(
        User.email == payload.email
    )

    existing_user = db.scalar(stmt)

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="E-mail já cadastrado."
        )

    hashed_password = hash_password(
        payload.password
    )

    user = User(
        email=payload.email,
        password_hash=hashed_password
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    access_token = create_access_token(data={"sub": str(user.uuid)})

    response.set_cookie(
        key=COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=True,
        samesite="none",
        max_age=COOKIE_EXPIRE_SECONDS,
        path="/"
    )

    return {
        "msg": "Conta criada.",
        "id": user.id,
        "email": user.email,
        "uuid": str(user.uuid)
    }


@router.post("/login")
def login(payload: UserCreate, response: Response, db: Session = Depends(get_db)):
    stmt = select(User).where(
        User.email == payload.email
    )

    user = db.scalar(stmt)

    if not user:
        raise HTTPException(
            status_code=404,
            detail="E-mail não cadastrado."
        )

    if not verify_password(
        payload.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=401,
            detail="Senha incorreta."
        )

    access_token = create_access_token(data={"sub": str(user.uuid)})

    response.set_cookie(
        key=COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=True,
        samesite="none",
        max_age=COOKIE_EXPIRE_SECONDS,
        path="/"
    )

    return {
        "msg": "success",
        "uuid": str(user.uuid),
        "email": user.email
    }

@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        samesite="none",
        secure=True,
        httponly=True
    )
    return {"msg": "logout"}

@router.get("/me")
def get_me(
    current_user_uuid: str = Depends(get_current_user_uuid), 
    db: Session = Depends(get_db)
):
    try:
        user_uuid_obj = uuid.UUID(current_user_uuid) if isinstance(current_user_uuid, str) else current_user_uuid
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="UUID inválido.")

    stmt = select(User).where(User.uuid == user_uuid_obj)
    user = db.scalar(stmt)
    
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado.")
        
    return {
        "uuid": str(user.uuid),
        "email": user.email
    }