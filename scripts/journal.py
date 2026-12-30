"""Résumé du journal : python -m scripts.journal"""
import json
from pathlib import Path

from app.journal import CHEMIN

if not Path(CHEMIN).exists():
    print("Journal vide : posez d'abord une question dans l'interface.")
else:
    lignes = [json.loads(l) for l in Path(CHEMIN).read_text(encoding="utf-8").splitlines() if l]
    reussies = [l for l in lignes if l["statut"] == 200]
    print(f"Requêtes : {len(lignes)} | erreurs ou refus : {len(lignes) - len(reussies)}")
    if reussies:
        print(f"Durée moyenne d'une réponse : {sum(l['duree_s'] for l in reussies) / len(reussies):.1f} s")
    print("\n5 dernières :")
    for l in lignes[-5:]:
        print(f"  {l['date'][:19]}  {l['statut']}  {l['duree_s']:>6} s  {','.join(l['outils']) or '-':20}  {l['question'][:60]}")
