"""
Optional semantic similarity with Sentence Transformers.

TF-IDF (the default) only rewards shared WORDS, so a correct paraphrase can score low.
Sentence embeddings compare MEANING. This module is OPTIONAL and OFF by default:

    pip install sentence-transformers          (large: pulls in PyTorch)
    set SEMANTIC_SCORING=on                    (environment variable, or secrets.toml)

The first use downloads the model (all-MiniLM-L6-v2, ~90 MB) from the internet; after that it
runs offline. If the package/model is missing the app silently keeps using TF-IDF only.

    semantic_similarity(a, b) -> float | None   (None = not enabled / not available)
"""

import os
from functools import lru_cache

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
FULL_MARKS_AT = 0.65     # cosine similarity of embeddings counted as full relevance
_MODEL_OVERRIDE = None   # tests inject a fake model here


def _setting():
    val = os.environ.get("SEMANTIC_SCORING", "").strip().lower()
    if not val:
        try:
            import streamlit as st
            val = str(st.secrets.get("SEMANTIC_SCORING", "")).strip().lower()
        except Exception:
            val = ""
    return val in ("on", "1", "true", "yes")


@lru_cache(maxsize=1)
def _load_model():
    try:
        from sentence_transformers import SentenceTransformer   # optional dependency
    except ImportError as e:
        raise RuntimeError("sentence-transformers is not installed") from e
    return SentenceTransformer(MODEL_NAME)


def is_enabled():
    return _MODEL_OVERRIDE is not None or _setting()


def semantic_similarity(text_a, text_b):
    if not (text_a or "").strip() or not (text_b or "").strip() or not is_enabled():
        return None
    try:
        model = _MODEL_OVERRIDE or _load_model()
        emb = model.encode([text_a, text_b], normalize_embeddings=True)
        return float((emb[0] * emb[1]).sum())
    except Exception:
        return None  # package/model unavailable or no internet on first use -> TF-IDF only
