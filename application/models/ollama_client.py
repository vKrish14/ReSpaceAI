import requests

def ollama_status():
    try:
        r=requests.get('http://127.0.0.1:11434/api/tags',timeout=1); r.raise_for_status(); return r.json().get('models',[])
    except Exception:return None
