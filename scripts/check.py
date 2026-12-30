"""Test de validation de l'étape 1 : uv run python -m scripts.check"""
import sys

import httpx
import redis
from qdrant_client import QdrantClient

from app.config import settings


def ollama_modeles():
    r = httpx.get(f"{settings.ollama_url}/api/tags", timeout=10, trust_env=False)
    r.raise_for_status()
    presents = {m["name"] for m in r.json()["models"]}
    manquants = {settings.llm_model, settings.embed_model} - presents
    if manquants:
        raise RuntimeError(f"modèles manquants : {', '.join(manquants)}")
    return "modèles présents"


def ollama_embedding():
    r = httpx.post(f"{settings.ollama_url}/api/embed", timeout=120, trust_env=False,
                   json={"model": settings.embed_model, "input": "test"})
    r.raise_for_status()
    return f"dimension {len(r.json()['embeddings'][0])}"


def qdrant():
    client = QdrantClient(url=settings.qdrant_url, timeout=10)
    return f"{len(client.get_collections().collections)} collection(s)"


def redis_ecriture():
    client = redis.Redis(host=settings.redis_host, port=settings.redis_port,
                         password=settings.redis_password.get_secret_value(),
                         socket_timeout=5, decode_responses=True)
    client.set("check", "ok", ex=30)
    if client.get("check") != "ok":
        raise RuntimeError("lecture incorrecte")
    return "écriture et lecture réussies"


def main() -> int:
    echecs = 0
    for nom, test in [("Ollama", ollama_modeles), ("Embeddings", ollama_embedding),
                      ("Qdrant", qdrant), ("Redis", redis_ecriture)]:
        try:
            print(f"[OK]    {nom} : {test()}")
        except Exception as e:
            echecs += 1
            print(f"[ÉCHEC] {nom} : {e}")
    print("Étape 1 validée." if not echecs else f"{echecs} test(s) en échec.")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
