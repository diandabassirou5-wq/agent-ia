"""Voix en local : transcription (Whisper) et synthèse vocale (Piper)."""
import io
import re
import wave

import numpy as np
import streamlit as st
from faster_whisper import WhisperModel
from piper_tts import PiperVoice


@st.cache_resource
def modele_ecoute() -> WhisperModel:
    return WhisperModel("small", device="cpu", compute_type="int8")


@st.cache_resource
def modele_voix() -> PiperVoice:
    return PiperVoice.load("/voix/fr_FR-siwis-medium.onnx")


def lire_wav(audio: bytes) -> np.ndarray:
    """WAV du micro -> signal mono à 16 kHz, sans passer par la bibliothèque av."""
    with wave.open(io.BytesIO(audio), "rb") as w:
        frequence, canaux, largeur = w.getframerate(), w.getnchannels(), w.getsampwidth()
        brut = w.readframes(w.getnframes())
    if largeur != 2:
        raise ValueError("format audio non pris en charge (16 bits attendu)")
    signal = np.frombuffer(brut, dtype=np.int16).astype(np.float32) / 32768.0
    signal = signal.reshape(-1, canaux).mean(axis=1)
    if frequence != 16000 and len(signal):
        n = int(len(signal) * 16000 / frequence)
        signal = np.interp(np.linspace(0, len(signal) - 1, n), np.arange(len(signal)), signal)
    return signal.astype(np.float32)


def transcrire(audio: bytes) -> str:
    segments, _ = modele_ecoute().transcribe(lire_wav(audio), language="fr", vad_filter=True)
    return " ".join(s.text.strip() for s in segments).strip()


def parler(texte: str) -> bytes:
    propre = re.sub(r"[*_#`>|]", "", texte)        # pas de symboles lus à voix haute
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as wav:
        modele_voix().synthesize_wav(propre, wav)
    return tampon.getvalue()
