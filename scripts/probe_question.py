#!/usr/bin/env python3
"""One-question probe: Route B retrieval + a private Ollama answer. No RAGAS."""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for path in (str(REPO), str(REPO / "scripts")):
    if path not in sys.path:
        sys.path.insert(0, path)

import src.geo_route as geo  # noqa: E402

QUESTION = os.environ.get(
    "PROBE_QUESTION",
    "¿Es correcta la datación -48200±3300 para Cueva del Mirón como la más "
    "antigua de su yacimiento?",
)
COLLECTION = os.environ.get("PROBE_COLLECTION", "IdearqGTE_800_50_v2")
MODEL = os.environ.get(
    "PROBE_MODEL", "hf.co/unsloth/Qwen3-4B-Instruct-2507-GGUF:Q8_0"
)
OLLAMA = os.environ.get("PROBE_OLLAMA_URL", "http://127.0.0.1:11435")
OUT = REPO / "data" / "results" / "probe_question_20261027.json"


class DummyEmbedding:
    def embed_query(self, _query):
        return [0.0] * 768


def ask(prompt: str, timeout_s: int = 900) -> str:
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {
            "temperature": 0,
            "num_ctx": 32768,
            "num_predict": 700,
        },
    }
    req = urllib.request.Request(
        OLLAMA.rstrip("/") + "/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as response:
        data = json.loads(response.read().decode("utf-8"))
    return (data.get("message") or {}).get("content", "")


def main() -> int:
    try:
        import run_fase as rf

        embedding = rf.load_embeddings("gte-multilingual-base")
        geo.set_embedding(embedding)
        embedding_note = "gte-multilingual-base"
    except Exception as exc:  # probe must still return the structured route
        print("embedding unavailable, using dummy for PDF leg:", exc)
        geo.set_embedding(DummyEmbedding())
        embedding_note = "dummy"

    t0 = time.time()
    result = geo.retrieve_filtered(QUESTION, collection=COLLECTION, top_n=10)
    retrieval_s = time.time() - t0
    if result is None:
        print("retrieve_filtered -> None")
        return 1

    sites = []
    for doc in result.structured_docs:
        meta = dict(getattr(doc, "metadata", {}) or {})
        sites.append(
            {
                "yacimiento_id": meta.get("yacimiento_id"),
                "nombre": meta.get("yacimiento_nombre"),
                "bp_max": meta.get("bp_max"),
                "periodo": meta.get("periodo"),
                "region": meta.get("region"),
            }
        )

    print("QUESTION:", QUESTION)
    print("plan:", json.dumps(result.plan, ensure_ascii=False))
    print("empty:", result.empty, "docs:", len(result.docs), "sites:", result.n_sites)
    print("warnings:", result.warnings)
    print("errors:", result.errors)
    for site in sites:
        print("SITE:", json.dumps(site, ensure_ascii=False))

    prompt = (
        "Answer the question using ONLY the context below. Be concise. "
        "If the stated date is not in the context, say so clearly.\n\n"
        "Context:\n" + result.context + "\n\n"
        "Question: " + QUESTION + "\nAnswer:"
    )
    t1 = time.time()
    answer = ask(prompt)
    generation_s = time.time() - t1

    payload = {
        "question": QUESTION,
        "collection": COLLECTION,
        "model": MODEL,
        "embedding": embedding_note,
        "env": {
            "GEO_WEAVIATE_URL": os.environ.get("GEO_WEAVIATE_URL"),
            "GEO_USE_CITY_COORDS": os.environ.get("GEO_USE_CITY_COORDS"),
            "GEO_CITY_COORDS_FILE": os.environ.get("GEO_CITY_COORDS_FILE"),
        },
        "plan": result.plan,
        "sites": sites,
        "warnings": result.warnings,
        "errors": result.errors,
        "n_candidates": result.n_candidates,
        "n_sites": result.n_sites,
        "n_pdf_docs": result.n_pdf_docs,
        "degraded": result.degraded,
        "context": result.context,
        "answer": answer,
        "timings_s": {
            "retrieval": round(retrieval_s, 2),
            "generation": round(generation_s, 2),
        },
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ANSWER:\n" + answer)
    print("saved:", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
