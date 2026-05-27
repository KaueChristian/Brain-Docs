from .base_parser import BaseParser

class InvalidAgentError(Exception):
    def __init__(self, agent: BaseParser, file_extension: str):
        super().__init__(f"Invalid agent chosen for file extension: {agent.__repr__()}, {file_extension}")
