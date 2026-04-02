"""
LLM wrapper — uses Ollama (local, no API key required).
"""

import requests

OLLAMA_URL = "http://localhost:11434/api/chat"
DEFAULT_MODEL = "llama3.1:8b"


def chat(
    system: str,
    messages: list[dict],
    model: str = DEFAULT_MODEL,
    max_tokens: int = 1024,
) -> str:
    payload = {
        "model": model,
        "stream": False,
        "options": {
            "num_predict": max_tokens,
            "temperature": 0.9,
            "top_p": 0.9,
            "repeat_penalty": 1.3,  # penaliza repetir las mismas frases
        },
        "messages": [{"role": "system", "content": system}] + messages,
    }
    response = requests.post(OLLAMA_URL, json=payload, timeout=120)
    response.raise_for_status()
    return response.json()["message"]["content"]


def think(prompt: str, max_tokens: int = 512) -> str:
    return chat(
        system="Estás pensando para vos mismo. Sé honesto, breve e introspectivo. Pensá en español.",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
    )
