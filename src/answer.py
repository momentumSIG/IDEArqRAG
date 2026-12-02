"""End-to-end RAG answer for the Vercel pilot chat.

Serves the winning evaluation configuration (docs/plan-vercel-chat-pilot.md §1):
GTE-multilingual embeddings, collection ``IdearqGTE_800_50_v2``, ``geo_route``
retrieval with vector fallback, Qwen3-4B-Instruct via Ollama, ``prompt_one_shot``,
temperature 0.5, ``num_predict`` 1024. No reranker, graph or multiquery.

Routing mirrors ``scripts/run_bridge.py::_retrieve_for_combo`` (strategy
``geo_route``) with one deliberate difference (spec S4): when Route B matched but
its filter is empty the grid runner silently falls back to vector search; here
the empty result stays visible and maps to ``route == "geo:empty"``.

Heavy objects (embedding model, Weaviate client, LLM) are created lazily and
cached at module level. Tests inject a :class:`Pipeline` of fakes.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

EMBEDDING_KEY = "gte-multilingual-base"
COLLECTION = "IdearqGTE_800_50_v2"
LLM_KEY = "Qwen3-4B-Instruct-2507"
PROMPT_KEY = "prompt_one_shot"
CANDIDATE_K = 10
CONTEXT_K = 5
CAP_PER_FILE = 3
TEMPERATURE = 0.5
NUM_PREDICT = 1024
NUM_CTX = 16384
SOURCE_TEXT_MAX = 600

_DRAGO_SERVICES_ENV = os.path.expanduser("~/services/config/services.env")
RETURN_PROPS = [
    "content", "filename", "doc_type", "yacimiento_nombre",
    "tipologia_crono", "unidad_territorial", "year", "language", "chunk_index",
    "yacimiento_id", "lat", "lon",
]


@dataclass
class AnswerResult:
    answer: str
    sources: List[Dict[str, Any]] = field(default_factory=list)
    route: str = "vector"
    latency_ms: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "answer": self.answer,
            "sources": [dict(s) for s in self.sources],
            "route": self.route,
            "latency_ms": int(self.latency_ms),
        }


@dataclass
class Pipeline:
    """Injectable dependencies.

    retrieve_filtered(question, collection, top_n) -> RouteResult | None
    vector_search(question, k) -> list of docs (page_content + metadata)
    generate(prompt_text, context, question, temperature, num_predict) -> str
    """

    retrieve_filtered: Callable[[str, str, int], Any]
    vector_search: Callable[[str, int], List[Any]]
    generate: Callable[[str, str, str, float, int], str]


# ── Host resolution ──────────────────────────────────────────────────────────
def _ollama_url() -> str:
    url = os.environ.get("OLLAMA_URL")
    if not url:
        from src import geo_route

        for path in (geo_route.SERVICES_ENV, _DRAGO_SERVICES_ENV):
            url = geo_route._services_env_value("OLLAMA_URL", path)
            if url:
                break
    if not url:
        raise RuntimeError("OLLAMA_URL not set (env or services.env)")
    return url.rstrip("/")


# ── Lazy, cached heavy objects ───────────────────────────────────────────────
_CACHE: Dict[str, Any] = {}


def _embedding() -> Any:
    if "embedding" not in _CACHE:
        from langchain_huggingface import HuggingFaceEmbeddings

        from src.config import EMBEDDINGS

        cfg = EMBEDDINGS[EMBEDDING_KEY]
        try:
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
        except ImportError:
            device = "cpu"
        _CACHE["embedding"] = HuggingFaceEmbeddings(
            model_name=cfg["model_name"],
            model_kwargs={"device": device,
                          "trust_remote_code": bool(cfg.get("trust_remote_code"))},
            encode_kwargs={"device": device},
        )
    return _CACHE["embedding"]


def _weaviate_endpoint() -> Tuple[str, int]:
    """Host and HTTP port of Weaviate, keeping the port from WEAVIATE_URL.

    The shared ``src.weaviate_conn.connect_weaviate`` hard-codes port 8080,
    but DRAGO serves Weaviate on 8090 (8080 is taken by a node agent), so the
    pilot reads the full URL: environment first, then DRAGO's services.env.
    """
    from urllib.parse import urlparse

    from src.geo_route import _services_env_value

    url = os.environ.get("WEAVIATE_URL") or _services_env_value(
        "WEAVIATE_URL", os.path.expanduser("~/services/config/services.env")) or ""
    if not url:
        raise RuntimeError("WEAVIATE_URL is not set and services.env has none")
    parsed = urlparse(url if "://" in url else "http://" + url)
    return parsed.hostname or "localhost", parsed.port or 8080


def _collection() -> Any:
    if "collection" not in _CACHE:
        import weaviate

        host, port = _weaviate_endpoint()
        _CACHE["client"] = weaviate.connect_to_local(
            host=host, port=port, grpc_port=50051)
        _CACHE["collection"] = _CACHE["client"].collections.get(COLLECTION)
    return _CACHE["collection"]


def _llm(temperature: float, num_predict: int) -> Any:
    key = "llm:%s:%s" % (temperature, num_predict)
    if key not in _CACHE:
        from langchain_ollama import ChatOllama

        from src.config import LLMS

        _CACHE[key] = ChatOllama(
            model=LLMS[LLM_KEY], temperature=float(temperature),
            num_ctx=NUM_CTX, num_predict=int(num_predict), base_url=_ollama_url(),
        )
    return _CACHE[key]


def _to_docs(objects: List[Any]) -> List[Any]:
    from langchain_core.documents import Document

    out = []
    for o in objects:
        props = dict(o.properties)
        content = props.pop("content", "") or ""
        md = {k: v for k, v in props.items() if v is not None}
        md["uuid"] = str(o.uuid)
        md["score"] = getattr(o.metadata, "score", None)
        out.append(Document(page_content=content, metadata=md))
    return out


def default_pipeline() -> Pipeline:
    """Real pipeline; nothing heavy is touched until the first call needs it."""

    def retrieve_filtered(question: str, collection: str, top_n: int) -> Any:
        from src import geo_route

        geo_route.set_embedding(_embedding())
        return geo_route.retrieve_filtered(question, collection, top_n=top_n)

    def vector_search(question: str, k: int) -> List[Any]:
        vec = _embedding().embed_query(question)
        res = _collection().query.near_vector(
            near_vector=vec, limit=k, return_metadata=["score"],
            return_properties=RETURN_PROPS,
        )
        return _to_docs(res.objects)

    def generate(prompt_text: str, context: str, question: str,
                 temperature: float, num_predict: int) -> str:
        from langchain_core.prompts import ChatPromptTemplate

        messages = ChatPromptTemplate.from_template(prompt_text).format_messages(
            context=context, question=question)
        out = _llm(temperature, num_predict).invoke(messages)
        return out.content if hasattr(out, "content") else str(out)

    return Pipeline(retrieve_filtered, vector_search, generate)


def _get_pipeline() -> Pipeline:
    if "pipeline" not in _CACHE:
        _CACHE["pipeline"] = default_pipeline()
    return _CACHE["pipeline"]


# ── Public API ───────────────────────────────────────────────────────────────
def _source(doc: Any) -> Dict[str, Any]:
    md = getattr(doc, "metadata", None) or {}
    file = md.get("filename") or md.get("title") or ""
    score = md.get("score")
    return {
        "title": str(md.get("yacimiento_nombre") or md.get("title") or file),
        "file": str(file),
        "text": (getattr(doc, "page_content", "") or "")[:SOURCE_TEXT_MAX],
        "score": float(score) if isinstance(score, (int, float)) else None,
    }


def answer(question: str, pipeline: Optional[Pipeline] = None) -> AnswerResult:
    """Answer ``question`` with the pilot configuration (spec S2-S4)."""
    from src.geo_route import cap_per_file
    from src.prompts_loader import load_prompt_texts

    t0 = time.perf_counter()
    pipe = pipeline or _get_pipeline()

    result = pipe.retrieve_filtered(question, COLLECTION, CANDIDATE_K)
    if result is not None and getattr(result, "empty", False):
        # Keep geo_route's explicit NOTE as the context, as the grid runner
        # does, so the model reports that the filter found nothing.
        route, docs, context = "geo:empty", [], getattr(result, "context", "") or ""
    elif result is not None and getattr(result, "docs", None):
        kind = (getattr(result, "plan", None) or {}).get("kind") or "route"
        route = "geo:%s" % kind
        docs = cap_per_file(list(result.docs), CAP_PER_FILE)[:CONTEXT_K]
        context = result.context
    else:
        route = "vector"
        candidates = pipe.vector_search(question, CANDIDATE_K)
        docs = cap_per_file(list(candidates), CAP_PER_FILE)[:CONTEXT_K]
        context = "\n\n".join(d.page_content for d in docs)

    text = pipe.generate(load_prompt_texts()[PROMPT_KEY], context, question,
                         TEMPERATURE, NUM_PREDICT)
    return AnswerResult(
        answer=text,
        sources=[_source(d) for d in docs],
        route=route,
        latency_ms=int((time.perf_counter() - t0) * 1000),
    )
