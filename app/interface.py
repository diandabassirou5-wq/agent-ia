"""Interface de discussion : http://localhost:8501"""
import html
import json
import os

import httpx
import streamlit as st

import export
import voix

API_URL = os.getenv("API_URL", "http://localhost:8000")
EXEMPLES = ["Quels documents sont disponibles ?",
            "Résume les points principaux du document.",
            "Quelles dates importantes sont mentionnées ?"]

st.set_page_config(page_title="Assistant documentaire", page_icon="📚", layout="centered")
st.markdown("""<style>
html,body,.stApp,button,input,textarea{font-family:'Segoe UI Variable','Segoe UI',system-ui,sans-serif}
.stApp{background:
  radial-gradient(1100px 520px at 85% -10%,rgba(56,120,190,.20),transparent 60%),
  radial-gradient(800px 500px at 0% 105%,rgba(15,130,125,.14),transparent 60%),
  linear-gradient(180deg,#F4F7FB,#E9EEF5)}
header[data-testid="stHeader"],[data-testid="stBottom"],[data-testid="stBottom"]>div{background:transparent}
.block-container{padding:2.5rem 2.5rem 11rem;max-width:860px}
.bandeau{background:linear-gradient(120deg,#0B1F36,#153B5E);color:#fff;border-radius:18px;padding:1rem 1.4rem;
  margin-bottom:1rem;box-shadow:0 14px 34px rgba(11,31,54,.22)}
.bandeau h1{color:#fff;font-size:1.35rem;font-weight:600;letter-spacing:-.01em;margin:0;padding:0}
.bandeau p{margin:.4rem 0 0;color:#BFD3E8;font-size:.95rem}
.point{display:inline-block;width:.55rem;height:.55rem;border-radius:50%;background:#3DD6A0;margin-right:.5rem}
[data-testid="stChatMessage"]{background:rgba(255,255,255,.92);border:1px solid #DCE4EE;border-radius:16px;
  padding:1rem 1.2rem;box-shadow:0 4px 16px rgba(20,45,75,.06)}
[data-testid="stChatInput"]>div{background:#fff;border-radius:16px;box-shadow:0 8px 28px rgba(20,45,75,.12)}
.block-container .stButton button{background:#fff;border:1px solid #D3DEEA;border-radius:12px;padding:.7rem 1rem;
  justify-content:flex-start;text-align:left}
.block-container .stButton button:hover{border-color:#1C6FB8;color:#1C6FB8}
.source{display:inline-block;background:#EEF4FA;border:1px solid #CFDDEC;border-radius:999px;padding:.15rem .7rem;
  margin:.25rem .3rem 0 0;font-size:.78rem;color:#2C4A6B;overflow-wrap:anywhere}
[data-testid="stSidebar"] h3{font-size:1rem;margin-top:.8rem}
/* fenêtre de retrait : fond blanc, texte foncé, contour visible */
[data-testid="stPopoverBody"]{background:#fff !important;border:2px solid #C0392B !important;border-radius:12px}
[data-testid="stPopoverBody"] p,[data-testid="stPopoverBody"] [data-testid="stText"]{color:#14263D !important;opacity:1 !important}
[data-testid="stPopoverBody"] button{background:#C0392B !important;border:1px solid #C0392B !important}
[data-testid="stPopoverBody"] button p{color:#fff !important;font-weight:600}
/* questions en bleu clair, réponses en blanc */
[class*="st-key-question"] [data-testid="stChatMessage"]{background:#D6E8FB !important;border:1px solid #9FC3EC !important}
[data-testid="stChatMessage"]{background:#FFFFFF}
</style>""", unsafe_allow_html=True)

echanges = st.session_state.setdefault("echanges", [])
temporaire = st.session_state.get("temporaire")

with st.sidebar:
    cle = st.text_input("Clé d'accès", type="password", help="La valeur API_KEY de votre fichier .env")
    if st.button("Nouvelle conversation", icon=":material/add_comment:", use_container_width=True):
        echanges.clear()
        st.rerun()

    if st.session_state.get("echanges"):
        word, pdf_col = st.columns(2)
        word.download_button("Word", export.en_word(st.session_state.echanges), "conversation.docx",
                             icon=":material/download:", use_container_width=True)
        pdf_col.download_button("PDF", export.en_pdf(st.session_state.echanges), "conversation.pdf",
                                icon=":material/download:", use_container_width=True)

    st.subheader("Documents")
    pdf = st.file_uploader("Déposer un PDF", type="pdf", max_upload_size=20)
    mode = st.radio("Utilisation", ["Lire sans conserver", "Ajouter à la bibliothèque"])
    charger_pdf = st.button("Charger le document", type="primary", use_container_width=True, disabled=not pdf)
    if "confirmation" in st.session_state:
        st.success(st.session_state.pop("confirmation"))

    if cle:
        try:
            r = httpx.get(f"{API_URL}/documents", headers={"X-API-Key": cle}, timeout=20, trust_env=False)
            liste = r.json() if r.status_code == 200 else []
        except (httpx.HTTPError, ValueError):
            liste = []
        with st.expander(f"Ma bibliothèque ({len(liste)})"):
            for i, doc in enumerate(liste):
                nom_col, action = st.columns([5, 1])
                nom_col.text(doc["nom"])
                if doc["supprimable"]:
                    with action.popover(":material/delete:"):
                        st.text(f"Retirer {doc['nom']} ?")
                        st.caption("Le fichier sera déplacé dans data/corbeille.")
                        if st.button("Confirmer le retrait", key=f"retirer{i}"):
                            r = httpx.delete(f"{API_URL}/documents", params={"nom": doc["nom"]},
                                             headers={"X-API-Key": cle}, timeout=60, trust_env=False)
                            if r.status_code == 200:
                                st.rerun()
                            st.error(f"Erreur {r.status_code}")

    st.subheader("Voix")
    lire = st.toggle("Lire les réponses à voix haute", value=True)


def charger(pdf, conserver: bool) -> dict | None:
    """Envoie le PDF à l'API ; renvoie le document temporaire, ou None s'il rejoint la bibliothèque."""
    try:
        with st.spinner("Lecture du document..."):
            r = httpx.post(f"{API_URL}/documents" + ("" if conserver else "/temporaire"),
                           files={"fichier": (pdf.name, pdf.getvalue(), "application/pdf")},
                           headers={"X-API-Key": cle}, timeout=1800, trust_env=False)
        d = r.json()
        if r.status_code != 200:
            st.error(f"Erreur {r.status_code} : {d.get('detail', 'inattendue')}")
            st.stop()
    except (httpx.HTTPError, ValueError) as e:
        st.error(f"API injoignable : {e}")
        st.stop()
    st.session_state.confirmation = f"Document chargé : {d['nom']}"
    return None if conserver else {"id": d["document_id"], "nom": d["nom"]}


if charger_pdf:
    if not cle:
        st.sidebar.warning("Saisissez d'abord votre clé d'accès.")
    else:
        st.session_state.temporaire = charger(pdf, mode.startswith("Ajouter"))
        echanges.clear()                            # ne pas mélanger les conversations
        st.rerun()

# barre unique : texte et micro
saisie = st.chat_input("Écrivez un message...", max_chars=1000, accept_audio=True, audio_sample_rate=16000)
question = saisie.text.strip() if saisie else ""
if saisie and saisie.audio and not cle:
    st.warning("Saisissez d'abord votre clé d'accès dans le volet de gauche.")
    st.stop()
if saisie and saisie.audio and not question:
    with st.spinner("Transcription..."):
        question = voix.transcrire(saisie.audio.getvalue())[:1000]
    if not question:
        st.warning("Je n'ai rien entendu. Réessayez plus près du micro.")

portee = (f"Lecture de {html.escape(temporaire['nom'])}, non conservé" if temporaire
          else "Recherche dans toute votre bibliothèque")
st.markdown(f'<div class="bandeau"><h1>Assistant documentaire</h1><p><span class="point"></span>{portee}. '
            'Traitement sur votre ordinateur.</p></div>', unsafe_allow_html=True)
if temporaire and st.button("Revenir à la bibliothèque", icon=":material/arrow_back:"):
    st.session_state.temporaire = None
    echanges.clear()
    st.rerun()


def afficher(numero: int, question: str, reponse: str, sources: list[str], passages: list[dict]) -> None:
    with st.container(key=f"question_{numero}"):
        with st.chat_message("user", avatar=":material/person:"):
            st.write(question)
    with st.chat_message("assistant", avatar=":material/menu_book:"):
        st.write(reponse)
        if sources:          # noms de fichiers échappés avant insertion en HTML
            st.markdown("".join(f'<span class="source">{html.escape(s)}</span>' for s in sources),
                        unsafe_allow_html=True)
        if passages:
            with st.expander("Voir les passages utilisés"):
                for x in passages:
                    st.caption(x["source"].replace("_", "\\_"))
                    st.text(x["texte"])


for i, e in enumerate(echanges):
    afficher(i, *e)

question = question or st.session_state.pop("exemple", "")
if not echanges and not question:        # les exemples disparaissent dès la première question
    st.write("Posez une question, ou commencez par un exemple :")
    for exemple in EXEMPLES:
        st.button(exemple, use_container_width=True,
                  on_click=st.session_state.__setitem__, args=("exemple", exemple))

if "audio" in st.session_state:
    st.audio(st.session_state.pop("audio"), format="audio/wav", autoplay=True)

if question:
    if not cle:
        st.warning("Saisissez d'abord votre clé d'accès dans le volet de gauche.")
        st.stop()
    fin = {}

    def morceaux(r):
        for brut in r.iter_lines():
            d = json.loads(brut)
            if "t" in d:
                yield d["t"]
            else:
                fin.update(d)

    demande = {"question": question, "document_id": temporaire["id"] if temporaire else None,
               "historique": [{"question": q, "reponse": rep[:4000]} for q, rep, *_ in echanges[-3:]]}
    try:
        with httpx.Client(timeout=600, trust_env=False) as client:
            with client.stream("POST", f"{API_URL}/ask/stream", headers={"X-API-Key": cle}, json=demande) as r:
                if r.status_code != 200:
                    r.read()
                    st.error(f"Erreur {r.status_code} : {r.json().get('detail', 'réponse inattendue')}")
                    st.stop()
                with st.container(key="question_en_cours"):
                    with st.chat_message("user", avatar=":material/person:"):
                        st.write(question)
                with st.chat_message("assistant", avatar=":material/menu_book:"):
                    with st.spinner("Recherche..."):
                        reponse = st.write_stream(morceaux(r))
    except (httpx.HTTPError, ValueError) as e:
        st.error(f"API injoignable : {e}")
        st.stop()
    if "fin" not in fin:
        st.error(fin.get("erreur", "Réponse interrompue."))
        st.stop()
    sources = fin["fin"]["sources"] if fin["fin"]["consulte"] else ["Réponse donnée sans consulter les documents"]
    echanges.append((question, reponse, sources, fin["fin"]["passages"]))
    if lire:
        st.session_state.audio = voix.parler(reponse)
    st.rerun()
