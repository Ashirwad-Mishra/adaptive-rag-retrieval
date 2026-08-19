import os

from langchain_openai import ChatOpenAI

from app.generation.base import LLMProvider


class OpenAIProvider(LLMProvider):

    def __init__(self):
        self.model = os.getenv(
            "OPENAI_MODEL",
            "gpt-4.1-mini"
        )

        self.llm = ChatOpenAI(
            model=self.model,
            temperature=0
        )

    def generate(self, prompt: str) -> str:
        response = self.llm.invoke(prompt)
        return response.content

    def model_name(self) -> str:
        return self.model