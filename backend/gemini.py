import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError

load_dotenv(Path(__file__).resolve().parent / ".env")

DEFAULT_MODEL = "gemini-flash-lite-latest"


class GeminiConfigurationError(Exception):
    """Raised when Gemini is missing required configuration."""


class GeminiRequestError(Exception):
    """Raised when Gemini cannot complete a request."""


def generate_response(prompt: str, system_instruction: str | None = None) -> str:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise GeminiConfigurationError("GEMINI_API_KEY is required to answer questions.")

    config_options: dict[str, object] = {"temperature": 0}
    if system_instruction:
        config_options["system_instruction"] = system_instruction

    try:
        with genai.Client(api_key=api_key) as client:
            response = client.models.generate_content(
                model=os.getenv("GEMINI_MODEL", DEFAULT_MODEL),
                contents=prompt,
                config=types.GenerateContentConfig(**config_options),
            )
    except (APIError, RuntimeError) as exc:
        raise GeminiRequestError(
            "The Gemini service could not answer the prompt."
        ) from exc

    answer = response.text
    if not answer or not answer.strip():
        raise GeminiRequestError("The Gemini service returned an empty response.")
    return answer.strip()
