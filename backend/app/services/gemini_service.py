
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types, errors


# --------------------------------------------------
# ENVIRONMENT CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(ENV_FILE)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

GEMINI_MODEL = (
    os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    .strip()
    .rstrip(",")
)

# Four total attempts: initial request + three retries.
MAX_ATTEMPTS = 4

# Retry only temporary API errors.
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


# --------------------------------------------------
# GEMINI RESPONSE GENERATION
# --------------------------------------------------

def generate_gemini_response(
    prompt: str,
    system_instruction: str = (
        "You are an AI research assistant. "
        "Provide accurate, clear, evidence-based explanations. "
        "Never invent financial data or sources."
    ),
    response_mime_type: str | None = None,
) -> str:

    if not GEMINI_API_KEY:
        raise RuntimeError(
            "GEMINI_API_KEY is missing. "
            "Check the project root .env file."
        )

    if not prompt or not prompt.strip():
        raise ValueError("Prompt cannot be empty.")

    if not GEMINI_MODEL:
        raise RuntimeError("GEMINI_MODEL is missing in .env.")

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=0.2,
        max_output_tokens=3000,
        response_mime_type=response_mime_type,
    )

    for attempt in range(1, MAX_ATTEMPTS + 1):

        try:
            print(
                f"Gemini request: model={GEMINI_MODEL}, "
                f"attempt={attempt}/{MAX_ATTEMPTS}"
            )

            with genai.Client(api_key=GEMINI_API_KEY,
                              http_options=types.HttpOptions(timeout=60000)) as client:
                response = client.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=prompt,
                    config=config,
                )

            if not response.text:
                raise RuntimeError(
                    "Gemini returned an empty response."
                )

            print("Gemini response generated successfully.")

            return response.text.strip()

        except errors.APIError as exc:

            status_code = getattr(exc, "code", None)

            if (
                status_code in RETRYABLE_STATUS_CODES
                and attempt < MAX_ATTEMPTS
            ):
                wait_seconds = 2 ** attempt

                print(
                    f"Gemini temporary error {status_code}. "
                    f"Retrying in {wait_seconds} seconds..."
                )

                time.sleep(wait_seconds)
                continue

            raise RuntimeError(
                f"Gemini API failed. "
                f"Status: {status_code}."
            ) from exc

        except Exception:
            raise

    raise RuntimeError(
        "Gemini request failed after all retry attempts."
    )
