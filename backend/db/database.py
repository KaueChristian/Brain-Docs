import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from core.config import DB_settings as settings

_is_sqlite = settings.database_url.startswith("sqlite:")

if _is_sqlite:
    # Garante que o diretório do arquivo .db existe antes do SQLite tentar criá-lo
    db_path = settings.database_url.replace("sqlite:///", "", 1)
    db_dir = os.path.dirname(db_path)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False} if _is_sqlite else {}
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()
import models  # noqa: E402, F401 (garante o registro dos modelos no Base.metadata)

def get_db():
    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()

def create_tables():
    Base.metadata.create_all(bind=engine)