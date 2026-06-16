import httpx
import json
from app.core.config import settings

def test_endpoint(model, version):
    url = f"https://generativelanguage.googleapis.com/{version}/models/{model}:generateContent?key={settings.GEMINI_API_KEY}"
    headers = {"Content-Type": "application/json"}
    payload = {
        "contents": [{"parts": [{"text": "Hello, answer in 3 words."}]}]
    }
    
    print(f"Testing {model} on {version}...")
    try:
        response = httpx.post(url, headers=headers, json=payload, timeout=10.0)
        print(f"Status Code: {response.status_code}")
        if response.status_code == 200:
            print("SUCCESS! Output:")
            print(response.json().get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "No text"))
            return True
        else:
            print(f"FAILED: {response.text}")
            return False
    except Exception as e:
        print(f"ERROR: {e}")
        return False

def main():
    if not settings.GEMINI_API_KEY:
        print("Error: GEMINI_API_KEY is empty in .env!")
        return

    # Scrub key in printout for security
    scrubbed_key = settings.GEMINI_API_KEY[:6] + "..." + settings.GEMINI_API_KEY[-4:] if len(settings.GEMINI_API_KEY) > 10 else "invalid"
    print(f"API Key loaded: {scrubbed_key}")
    
    test_cases = [
        ("gemini-2.0-flash", "v1beta"),
        ("gemini-2.0-flash", "v1"),
        ("gemini-1.5-flash", "v1beta"),
        ("gemini-1.5-flash", "v1"),
        ("gemini-1.5-pro", "v1beta"),
        ("gemini-1.5-pro", "v1"),
    ]
    
    successful_cases = []
    for model, version in test_cases:
        if test_endpoint(model, version):
            successful_cases.append((model, version))
            print("-" * 50)
            
    print("\n=== DIAGNOSTIC SUMMARY ===")
    if successful_cases:
        print("Working options found:")
        for m, v in successful_cases:
            print(f" - Model: {m}, API Version: {v}")
    else:
        print("No models are currently accepting requests with this API key. Your key may have exhausted all free-tier quota, or the key belongs to a disabled project.")

if __name__ == "__main__":
    main()
