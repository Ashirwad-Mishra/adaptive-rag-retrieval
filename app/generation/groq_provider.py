import os

from langchain_groq import ChatGroq

from app.generation.base import LLMProvider


class GroqProvider(LLMProvider):

    def __init__(self):

        self.model = os.getenv(
            "GROQ_MODEL",
            "llama-3.3-70b-versatile"
        )

        self.llm = ChatGroq(
            model=self.model,
            temperature=0,
            api_key=os.getenv("GROQ_API_KEY")
        )

    def generate(self, prompt: str) -> str:

        response = self.llm.invoke(prompt)

        content = response.content

        if isinstance(content, str):
            return content

        if isinstance(content, list):

            text_parts = []

            for item in content:

                if (
                    isinstance(item, dict)
                    and item.get("type") == "text"
                ):
                    text_parts.append(
                        item.get("text", "")
                    )

            return "".join(text_parts)

        return str(content)

    def model_name(self) -> str:
        return self.model