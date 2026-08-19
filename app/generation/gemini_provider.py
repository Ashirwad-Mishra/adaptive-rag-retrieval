import os

from langchain_google_genai import ChatGoogleGenerativeAI

from app.generation.base import LLMProvider


class GeminiProvider(LLMProvider):

    def __init__(self):
        self.model = os.getenv(
            "GEMINI_MODEL",
            "gemini-3.6-flash"
        )

        self.llm = ChatGoogleGenerativeAI(
            model=self.model,
            temperature=0
        )

    def generate(self, prompt: str) -> str:

        response = self.llm.invoke(prompt)

        content = response.content

        if isinstance(content, str):
            return content

        if isinstance(content, list):

            text_parts = []

            for item in content:

                if isinstance(item, dict) and item.get("type") == "text":
                    text_parts.append(item.get("text", ""))

            return "".join(text_parts)

        return str(content)

    def model_name(self) -> str:
        return self.model