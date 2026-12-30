# agent-ia - Assistant documentaire


# Assistant documentaire local

Toutes les commandes se tapent dans le dossier agent-ia. Docker Desktop et Ollama doivent être lancés.

| Besoin | Commande |
|---|---|
| Démarrer | `docker compose up -d` |
| Arrêter (données conservées) | `docker compose stop` |
| Indexer après ajout de documents | `docker compose run --rm app python -m scripts.ingest` |
| Discuter dans le terminal (avec mémoire) | `docker compose run --rm app python -m scripts.agent` |
| Évaluer | `docker compose run --rm app python -m scripts.evaluer` |
| Tester le code | `docker compose run --rm app python -m unittest -v` |
| Journal de l'API | `docker compose logs api --tail 30` |
| Après une modification de requirements | `docker compose build app` puis `docker compose up -d` |

- Interface : http://localhost:8501
- API : http://localhost:8000/docs
- Documents : PDF dans data/ ; texte, CSV, JSON et liens.txt dans data/sources/

Ne partagez jamais .env. N'utilisez pas `docker compose down -v` : cela efface l'index et la mémoire.

Limites : usage local uniquement (pas de HTTPS ni de comptes), filtre anti-détournement élémentaire,
évaluation à refaire après tout changement de modèle ou de documents.
