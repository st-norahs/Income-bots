import json, urllib.request, urllib.error

class FetchError(Exception):
    pass

def fetch(url, headers=None, data=None, method=None, timeout=20, as_json=True):
    h = {"User-Agent": "income-bots/1.0"}
    h.update(headers or {})
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        raise FetchError(f"HTTP {e.code} from {url}: {e.read()[:200]!r}")
    except Exception as e:
        raise FetchError(f"Cannot reach {url}: {e}")
    return json.loads(raw) if as_json else raw.decode("utf-8", "replace")
