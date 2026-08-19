from dotenv import load_dotenv

from app.generation.factory import get_llm_provider


load_dotenv()


providers = [
    "openai",
    "gemini",
    "mistral"
]


for provider_name in providers:

    print(f"\n===== {provider_name.upper()} =====")

    try:

        provider = get_llm_provider(provider_name)

        response = provider.generate(
            "In one sentence, explain what RAG is."
        )

        print("Model:", provider.model_name())
        print("Response:", response)

    except Exception as e:

        print("ERROR:", e)