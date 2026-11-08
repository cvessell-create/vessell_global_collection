# Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE.
"""Local Hugging Face models for link digests: summary plus a reading-priority hint.

Models run on this machine; no page text is sent to any service. Weights are
downloaded once from the Hugging Face Hub (public model files only). The models
are text-in/text-out with no tools, so page text cannot make them act, but their
output is still untrusted: it is MODEL-GENERATED, unverified, scanned for
instruction-like text, and only enters a markdown file through the owner's review
and approve step. Relevance is embedding similarity between the page and the
file's own text. It is a reading hint, not a measure of accuracy or quality.
Requires the optional ``local-llm`` extra (transformers, torch).
"""

from __future__ import annotations

from vessell.link_digest import Enricher

SUMMARY_MODEL = "sshleifer/distilbart-cnn-6-6"
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
MAX_INPUT_CHARS = 3000


def load_local_enricher(
    summary_model: str = SUMMARY_MODEL, embed_model: str = EMBED_MODEL
) -> Enricher:
    try:
        import torch
        from transformers import AutoModel, AutoModelForSeq2SeqLM, AutoTokenizer
    except ImportError as exc:  # pragma: no cover
        raise SystemExit("Install the extra first: pip install -e '.[local-llm]'") from exc

    sum_tok = AutoTokenizer.from_pretrained(summary_model)
    sum_model = AutoModelForSeq2SeqLM.from_pretrained(summary_model).eval()
    emb_tok = AutoTokenizer.from_pretrained(embed_model)
    emb_model = AutoModel.from_pretrained(embed_model).eval()

    def embed(text: str) -> torch.Tensor:
        batch = emb_tok(text, truncation=True, max_length=256, return_tensors="pt")
        with torch.no_grad():
            hidden = emb_model(**batch).last_hidden_state
        mask = batch["attention_mask"].unsqueeze(-1)
        vec = (hidden * mask).sum(1) / mask.sum(1)
        return torch.nn.functional.normalize(vec, dim=-1)[0]

    def enrich(page_text: str, context: str) -> tuple[str, float]:
        page = page_text[:MAX_INPUT_CHARS]
        batch = sum_tok(page, truncation=True, max_length=512, return_tensors="pt")
        with torch.no_grad():
            ids = sum_model.generate(**batch, max_length=90, min_length=20, num_beams=2)
        summary = str(sum_tok.decode(ids[0], skip_special_tokens=True))
        relevance = float(embed(page) @ embed(context)) if context.strip() else 0.0
        return summary, relevance

    return enrich
