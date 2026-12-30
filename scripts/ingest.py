"""Indexation des PDF : python -m scripts.ingest"""
from app.rag import indexer

pages, morceaux = indexer()
print(f"Indexation réussie : {pages} page(s), {morceaux} morceau(x).")
