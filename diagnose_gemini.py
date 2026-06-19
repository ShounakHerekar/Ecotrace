"""
Gemini API diagnostic tool for EcoSphere Edge AI.

Tests multiple Gemini model and API version combinations to verify
which endpoints accept the configured API key.
"""

import httpx
import json
from app.core.config import settings


def test_endpoint(model: str, version: str) -> bool:
    """Test a specific Gemini model/version endpoint.

    Args:
        model: Gemini model name (e.g. ``gemini-2.0-flash``).
        version: API version (e.g. ``v1beta``).

    Returns:
        True if the endpoint responds with HTTP 200.
    """
    api_key = settings.GEMINI_API_KEY.get_secret_value()
    url = (
        f"https://generativelanguage.googleapis.com/{version}"
        f"/models/{model}:generateContent?key={api_key}"
    )
    headers = {"Content-Type": "application/json"}
    payload = {
        "contents": [{"parts": [{"text": "Hello, answer in 3 words."}]}]
    }

    print(f"Testing {model} on {version}...")
    try:
        response = httpx.post(url, headers=headers, json=payload, timeout=10.0)
        print(f"Status Code: {response.status_code}")
        if response.status_code == 200:
            text = (
                response.json()
                .get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "No text")
            )
            print(f"SUCCESS! Output: {text}")
            return True
        else:
            print(f"FAILED: {response.text}")
            return False
    except Exception as exc:
        print(f"ERROR: {exc}")
        return False


def main() -> None:
    """Run Gemini API diagnostics."""
    api_key = settings.GEMINI_API_KEY.get_secret_value()
    if not api_key:
        print("Error: GEMINI_API_KEY is empty in .env!")
        return

    scrubbed = (
        api_key[:6] + "..." + api_key[-4:]
        if len(api_key) > 10
        else "invalid"
    )
    print(f"API Key loaded: {scrubbed}")

    test_cases = [
        ("gemini-2.0-flash", "v1beta"),
        ("gemini-2.0-flash", "v1"),
        ("gemini-1.5-flash", "v1beta"),
        ("gemini-1.5-flash", "v1"),
        ("gemini-1.5-pro", "v1beta"),
        ("gemini-1.5-pro", "v1"),
    ]

    successful = []
    for model, version in test_cases:
        if test_endpoint(model, version):
            successful.append((model, version))
        print("-" * 50)

    print("\n=== DIAGNOSTIC SUMMARY ===")
    if successful:
        print("Working options found:")
        for m, v in successful:
            print(f"  - Model: {m}, API Version: {v}")
    else:
        print(
            "No models are currently accepting requests with this API key. "
            "Your key may have exhausted free-tier quota, or the key "
            "belongs to a disabled project."
        )


if __name__ == "__main__":
    main()
