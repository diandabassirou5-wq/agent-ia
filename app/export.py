"""Export de la conversation en Word ou PDF."""
import io
import re
from xml.sax.saxutils import escape

from docx import Document
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def propre(texte: str) -> str:
    texte = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", texte)
    return re.sub(r"\*\*|__|^#+\s*", "", texte, flags=re.M)     # retire la mise en forme Markdown


def en_word(echanges: list) -> bytes:
    doc = Document()
    doc.add_heading("Conversation avec l'assistant documentaire", 1)
    for question, reponse, sources, *_ in echanges:
        doc.add_heading(propre(question), 2)
        doc.add_paragraph(propre(reponse))
        if sources:
            doc.add_paragraph("Sources : " + " ; ".join(sources)).italic = True
    tampon = io.BytesIO()
    doc.save(tampon)
    return tampon.getvalue()


def en_pdf(echanges: list) -> bytes:
    s = getSampleStyleSheet()

    def para(texte, style):
        return Paragraph(escape(propre(texte)).replace("\n", "<br/>"), s[style])

    blocs = [para("Conversation avec l'assistant documentaire", "Title")]
    for question, reponse, sources, *_ in echanges:
        blocs += [para(question, "Heading2"), para(reponse, "BodyText")]
        if sources:
            blocs.append(para("Sources : " + " ; ".join(sources), "Italic"))
        blocs.append(Spacer(1, 8))
    tampon = io.BytesIO()
    SimpleDocTemplate(tampon).build(blocs)
    return tampon.getvalue()
