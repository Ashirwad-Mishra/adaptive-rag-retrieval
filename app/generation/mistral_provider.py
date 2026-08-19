import os

from langchain_mistralai import ChatMistralAI

from app.generation.base import LLMProvider


class MistralProvider(LLMProvider):

    def __init__(self):
        self.model = os.getenv(
            "MISTRAL_MODEL",
            "mistral-small-latest"
        )

        self.llm = ChatMistralAI(
            model=self.model,
            temperature=0
        )

    def generate(self, prompt: str) -> str:
        response = self.llm.invoke(prompt)
        return response.content

    def model_name(self) -> str:
        return self.model