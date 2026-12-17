import config
from core.http import fetch

class NotConfigured(Exception):
    pass

def chat(system, user, max_tokens=1800, temperature=0.4):
    if not (config.LLM_BASE_URL and config.LLM_API_KEY and config.LLM_MODEL):
        raise NotConfigured("Set LLM_BASE_URL, LLM_API_KEY, LLM_MODEL (any OpenAI-compatible provider; start on a free tier)")
    r = fetch(config.LLM_BASE_URL.rstrip("/") + "/chat/completions",
              headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
              data={"model": config.LLM_MODEL, "max_tokens": max_tokens, "temperature": temperature,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
              timeout=90)
    return r["choices"][0]["message"]["content"].strip()
