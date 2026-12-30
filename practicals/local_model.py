"""Ask a language model. Practicals 9 and 1 use this file.

On my computer:  a small model in Ollama. It makes all the results in the booklet.
On the website:  Gemini, a free online model. It needs a secret key with the name GEMINI_API_KEY.
"""
import json
import os
import time
import urllib.error
import urllib.request

ADDRESS = "http://127.0.0.1:11434"
GEMINI = "gemini-3.5-flash-lite"
GEMINI_ADDRESS = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI}:generateContent"


def installed():
    """The names of the Ollama models on this computer. The list is empty on the public website."""
    try:
        with urllib.request.urlopen(ADDRESS + "/api/tags", timeout=1) as answer:
            return [model["name"].removesuffix(":latest") for model in json.load(answer)["models"]]
    except OSError:
        return []


def live_model(local):
    """The model that can answer now: the local one, or Gemini if there is a key, or None."""
    if local in installed():
        return local
    return GEMINI if os.environ.get("GEMINI_API_KEY") else None


def ask(model, prompt, schema):
    """Return the answer as a dictionary, and the seconds. The schema forces the model to write this JSON."""
    start = time.time()
    text = ask_gemini(prompt, schema) if model == GEMINI else ask_ollama(model, prompt, schema)
    return json.loads(text), round(time.time() - start, 1)


def post(address, body, headers, seconds):
    request = urllib.request.Request(address, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(request, timeout=seconds) as answer:
        return json.load(answer)


def ask_ollama(model, prompt, schema):
    body = {"model": model, "prompt": prompt, "format": schema, "stream": False,
            "options": {"temperature": 0, "seed": 7, "num_ctx": 4096, "num_predict": 1000}}
    return post(ADDRESS + "/api/generate", body, {}, 300)["response"]


def ask_gemini(prompt, schema):
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": schema}}}}
    try:
        answer = post(GEMINI_ADDRESS, body, {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, 60)
        text = "".join(part.get("text", "") for part in answer["candidates"][0]["content"]["parts"])
        json.loads(text)                            # stop here if the answer is not complete
        return text
    except urllib.error.HTTPError as problem:
        if problem.code == 429:
            raise RuntimeError("The free limit of Gemini is used up for now.") from None
        raise RuntimeError(f"Gemini refused the request (error {problem.code}).") from None
    except (OSError, KeyError, IndexError, ValueError):
        raise RuntimeError("Gemini gave no complete answer.") from None