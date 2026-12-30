"""Dépôt de PDF : ajout à la bibliothèque, ou lecture temporaire sans conservation."""
import re
import threading
import uuid
from collections import OrderedDict

import pymupdf
from llama_index.core import Document, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.vector_stores.qdrant import QdrantVectorStore
from qdrant_client import models

from app import rag

TAILLE_MAX = 20_000_000       # 20 Mo
PAGES_MAX = 300
TEMPORAIRES_MAX = 5

temporaires: OrderedDict = OrderedDict()    # en mémoire vive seulement
verrou = threading.Lock()


def nom_sur(nom: str) -> str:
    """Retire tout chemin et les caractères spéciaux du nom de fichier."""
    base = re.split(r"[\\/]", nom)[-1]
    base = re.sub(r"[^\w .()\-]", "_", base).strip(" .")[:100]
    if base.lower().endswith(".pdf"):
        base = base[:-4]
    return (base or "document") + ".pdf"


def decouper(contenu: bytes, nom: str) -> list:
    if len(contenu) > TAILLE_MAX:
        raise ValueError("PDF trop volumineux (20 Mo maximum).")
    if not contenu.startswith(b"%PDF"):
        raise ValueError("Ce fichier n'est pas un PDF.")
    try:
        with pymupdf.open(stream=contenu, filetype="pdf") as pdf:
            if len(pdf) > PAGES_MAX:
                raise ValueError(f"PDF trop long ({PAGES_MAX} pages maximum).")
            documents = [Document(text=t, metadata={"fichier": nom, "page": n})
                         for n, page in enumerate(pdf, 1) if (t := page.get_text().strip())]
    except ValueError:
        raise
    except Exception:
        raise ValueError("PDF illisible ou protégé.")
    if not documents:
        raise ValueError("Aucun texte trouvé (PDF scanné ?).")
    return SentenceSplitter(chunk_size=512, chunk_overlap=64).get_nodes_from_documents(documents)


def ajouter(contenu: bytes, nom: str) -> tuple[str, int]:
    """Conserve le PDF dans data/ et l'indexe dans Qdrant (remplace un fichier de même nom)."""
    nom = nom_sur(nom)
    morceaux = decouper(contenu, nom)
    with verrou:
        client = rag.client_qdrant()
        if client.collection_exists(rag.COLLECTION):
            client.delete(rag.COLLECTION, points_selector=models.FilterSelector(filter=models.Filter(
                must=[models.FieldCondition(key="fichier", match=models.MatchValue(value=nom))])))
        stock = QdrantVectorStore(client=client, collection_name=rag.COLLECTION)
        VectorStoreIndex.from_vector_store(stock, embed_model=rag.modele_embedding()).insert_nodes(morceaux)
        (rag.DOSSIER / nom).write_bytes(contenu)
    return nom, len(morceaux)


def preparer(contenu: bytes, nom: str) -> tuple[str, str, int]:
    """Index en mémoire vive : rien n'est écrit sur le disque ni dans Qdrant."""
    nom = nom_sur(nom)
    morceaux = decouper(contenu, nom)
    identifiant = uuid.uuid4().hex
    temporaires[identifiant] = VectorStoreIndex(morceaux, embed_model=rag.modele_embedding())
    while len(temporaires) > TEMPORAIRES_MAX:
        temporaires.popitem(last=False)
    return identifiant, nom, len(morceaux)


def interroger_temporaire(identifiant: str, question: str, historique: list) -> tuple[str, list[str]]:
    passages = temporaires[identifiant].as_retriever(similarity_top_k=4).retrieve(question)
    contexte = "\n\n".join(f"[page {p.metadata['page']}] {p.get_content()}" for p in passages)
    avant = "".join(f"Question précédente : {e.question}\nRéponse : {e.reponse}\n" for e in historique)
    reponse = rag.modele_llm().complete(
        rag.PROMPT.format(context_str=contexte, query_str=f"{avant}{question}"))
    pages = sorted({(p.metadata["fichier"], p.metadata["page"]) for p in passages})
    extraits = [{"source": f"{p.metadata['fichier']}, page {p.metadata['page']}", "texte": p.get_content()}
                for p in passages]
    return str(reponse), [f"{f}, page {n}" for f, n in pages], extraits


def lister() -> list[dict]:
    """Documents indexés ; seuls les PDF de data/ peuvent être retirés depuis l'interface."""
    client, noms, suite = rag.client_qdrant(), set(), None
    if not client.collection_exists(rag.COLLECTION):
        return []
    while True:
        points, suite = client.scroll(rag.COLLECTION, limit=256, offset=suite,
                                      with_payload=["fichier"], with_vectors=False)
        noms.update(p.payload["fichier"] for p in points)
        if suite is None:
            break
    pdfs = {p.name for p in rag.DOSSIER.glob("*.pdf")}
    return [{"nom": n, "supprimable": n in pdfs} for n in sorted(noms)]


def retirer(nom: str) -> None:
    """Retire un PDF de l'index et déplace le fichier dans data/corbeille (récupérable)."""
    with verrou:
        if nom not in {p.name for p in rag.DOSSIER.glob("*.pdf")}:
            raise ValueError("Document introuvable dans data/.")
        rag.client_qdrant().delete(rag.COLLECTION, points_selector=models.FilterSelector(filter=models.Filter(
            must=[models.FieldCondition(key="fichier", match=models.MatchValue(value=nom))])))
        corbeille = rag.DOSSIER / "corbeille"
        corbeille.mkdir(exist_ok=True)
        (rag.DOSSIER / nom).replace(corbeille / nom)
