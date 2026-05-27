from fastapi import UploadFile, File
from abc import ABC, abstractmethod
from core.config import settings
import shutil
import os

class BaseParser(ABC):
    def __init__(self, file: UploadFile):
        super().__init__()
        dest_path = os.path.join(settings.DATA_DIR, file.filename)
        with open(dest_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

    def __repr__(self):
        return "Agent"
    
    @abstractmethod
    def process(): ...
