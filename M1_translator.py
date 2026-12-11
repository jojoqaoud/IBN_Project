import os
from pathlib import Path

import requests
from dotenv import load_dotenv
from openai import OpenAI

from intent_schema import NetworkIntent


def prepare_for_backend(input_data: dict) -> dict:
    intent = NetworkIntent.model_validate(input_data)
    return intent.model_dump(mode="json", exclude_none=True)


def translate_intent(user_text: str) -> dict:
    load_dotenv(Path(__file__).resolve().parent / ".env")

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY not found")

    client = OpenAI(
        api_key=api_key,
        base_url="https://api.groq.com/openai/v1"
    )

    prompt = f"""
You are an SDN network intent translator.
Convert the user's command into one valid JSON object only.
Do not include markdown or explanations.

Supported intent types:
block, allow, isolate, route_via, limit_bandwidth.

Use only these field names:
id, type, src, dst, target, via, mbps, explicit.

Rules:
- For block and allow, provide type, src, and dst.
- For isolate, provide type and target.
- For route_via, provide type, src, dst, and via.
- For limit_bandwidth, provide type, src, dst, and mbps.
- mbps must be a positive number.
- id, if provided, must be a positive integer.
- explicit, if provided, must be a boolean.
- Do not add fields that are not needed.
- Do not use old field names such as host, switch, bandwidth_mbps,
  intent_type, source, or destination.

User command: {user_text}
"""

    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=500
    )

    raw_text = response.choices[0].message.content
    if not raw_text:
        raise ValueError("Groq returned an empty response")

    intent = NetworkIntent.model_validate_json(raw_text)
    return intent.model_dump(mode="json", exclude_none=True)


def send_intent_to_ryu(intent: dict) -> dict:
    url = "http://127.0.0.1:8080/intent"

    response = requests.post(
        url,
        json=intent,
        timeout=10
    )

    response.raise_for_status()
    return response.json()


if __name__ == "__main__":
    user_text = input("Enter your network intent: ")

    try:
        intent = translate_intent(user_text)

        print("\nTranslated Intent:")
        print(intent)

        response = send_intent_to_ryu(intent)

        print("\nRyu Response:")
        print(response)

    except Exception as e:
        print("Error:", e)
