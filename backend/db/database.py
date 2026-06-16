from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.exc import OperationalError
from tenacity import retry, stop_after_attempt, wait_fixed
from core.config import DB_settings as settings
import models

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()

def get_db():
    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()

@retry(
    stop=stop_after_attempt(15),
    wait=wait_fixed(2),
    reraise=True
)
def wait_for_db():
    print("Tentando conectar ao PostgreSQL...")
    
    try:
        with engine.connect():
            print("PostgreSQL conectado.")
    except OperationalError as e:
        print(f"Falha ao conectar: {e}")
        raise
    
def create_tables():
    Base.metadata.create_all(bind=engine)