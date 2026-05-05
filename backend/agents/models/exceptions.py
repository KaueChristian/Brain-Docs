from .base_agent import BaseAgent

class InvalidAgentError(Exception):
    def __init__(self, agent: BaseAgent, file_extension: str):
        super().__init__(f"Invalid agent chosen for file extension: {agent.__repr__()}, {file_extension}")