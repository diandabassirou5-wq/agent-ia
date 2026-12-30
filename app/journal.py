"""Journal local des requêtes : data/journal.jsonl (reste sur votre machine)."""
import json
from datetime import datetime, timezone

CHEMIN = "data/journal.jsonl"


def noter(**champs) -> None:
    ligne = {"date": datetime.now(timezone.utc).isoformat(timespec="seconds"), **champs}
    try:
        with open(CHEMIN, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    except OSError:
        pass          # le journal ne doit jamais bloquer une réponse
