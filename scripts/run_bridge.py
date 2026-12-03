#!/usr/bin/env python3
"""Bridge evaluation: the historical generation grid on the current dataset.

Grid: 3 embeddings x 3 LLMs x 3 prompts x 3 temperatures x 2 rerank modes.
Retrieval is vector-only, no graph, no per-file cap and no Route B. This is a
bridge to the July full grid, not the round-3 strategy comparison.

Retrieval metrics:
  * hit_at_k / reciprocal_rank: the 10 retrieved candidates (hit@10 / MRR@10).
  * hit_at_5 / mrr_at_5: the 5 documents passed to the generator.

RAGAS judge is mandatory. The job fails before writing rows when the judge or
the three collections are unavailable or have different object counts.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
from urllib.request import urlopen
from urllib.error import URLError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from dotenv import load_dotenv

load_dotenv(PROJECT_ROOT / ".env", override=True)

import run_fase as rf  # noqa: E402
from data.eval_gold_labels import GOLD_LABELS, gold_docs  # noqa: E402
from src.config import LLMS, collection_name  # noqa: E402

BRIDGE_EMBEDDINGS = [
    "gte-multilingual-base",
    "e5-large-instruct",
]
BRIDGE_LLMS = [
    "Phi-4-mini",
    "Qwen3-4B-Instruct-2507",
    "Llama-3.2-3B-Instruct",
]
BRIDGE_PROMPTS = ["zero_shot", "one_shot", "few_shot"]
BRIDGE_TEMPERATURES = [0.3, 0.5, 0.7]
BRIDGE_STRATEGIES = [
    "vector",
    "hybrid_0.3",
    "hybrid_0.5",
    "hybrid_0.7",
    "mq_vector",
    "mq_hybrid_0.5",
    "geo_route",
]
CANDIDATE_K = 10
CONTEXT_K = 5
CAP_PER_FILE = 3
SMOKE_N = int(os.environ.get("SMOKE_N", "3"))

RESULTS_DIR = PROJECT_ROOT / "data" / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

CSV_COLUMNS = [
    "fase", "combo", "embedding", "llm", "prompt", "temperature", "strategy",
    "use_rerank", "graph_context", "route_b", "question_id", "question", "ground_truth", "tipo", "idioma",
    "answer", "n_docs", "n_candidates", "filenames", "candidate_filenames",
    "yacimiento_ids", "context_yacimiento_ids", "context_chars",
    "latency_retrieval_s", "latency_gen_s", "latency_judge_s",
    "prompt_tokens_gen", "completion_tokens_gen", "prompt_tokens_judge",
    "completion_tokens_judge", "total_tokens", "faithfulness",
    "context_precision", "context_recall", "answer_correctness",
    "hit_at_k", "reciprocal_rank", "hit_at_5", "mrr_at_5", "labelled", "error",
    "llm_tag", "judge_model", "gen_think",
]


def _log(message: str) -> None:
    print("[%s] %s" % (datetime.now().isoformat(timespec="seconds"), message), flush=True)


def _norm_filename(name: Any) -> str:
    text = unicodedata.normalize("NFKD", str(name or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("\xad", "").strip().lower()
    return text[:-4] if text.endswith(".pdf") else text


def _gold_keys(question: str) -> Optional[set]:
    idx = next(
        (
            i
            for i, label in GOLD_LABELS.items()
            if label.get("question", "").strip() == (question or "").strip()
        ),
        None,
    )
    if idx is None:
        return None
    keys = set()
    for doc in gold_docs(idx):
        if doc.get("yacimiento_id") is not None:
            keys.add(("id", str(doc["yacimiento_id"])))
        if doc.get("yacimiento_nombre"):
            keys.add(("name", doc["yacimiento_nombre"].strip().lower()))
        if doc.get("filename") and doc.get("yacimiento_id") is None:
            keys.add(("file", _norm_filename(doc["filename"])))
    return keys or None


def _rank_of(docs: List[Any], keys: set, k: int) -> Optional[int]:
    for pos, doc in enumerate(docs[:k]):
        md = getattr(doc, "metadata", None) or {}
        sid = md.get("yacimiento_id")
        if sid is not None and ("id", str(sid)) in keys:
            return pos + 1
        name = md.get("yacimiento_nombre")
        if name and ("name", str(name).strip().lower()) in keys:
            return pos + 1
        filename = md.get("filename")
        if filename and ("file", _norm_filename(filename)) in keys:
            return pos + 1
    return None


def _retrieval_metrics(
    question: str, candidates: List[Any], context_docs: List[Any]
) -> Dict[str, Any]:
    keys = _gold_keys(question)
    out: Dict[str, Any] = {
        "hit_at_k": None,
        "reciprocal_rank": None,
        "hit_at_5": None,
        "mrr_at_5": None,
        "labelled": False,
    }
    if not keys:
        return out
    out["labelled"] = True
    rank10 = _rank_of(candidates, keys, CANDIDATE_K)
    out["hit_at_k"] = 1.0 if rank10 else 0.0
    out["reciprocal_rank"] = round(1.0 / rank10, 4) if rank10 else 0.0
    rank5 = _rank_of(context_docs, keys, CONTEXT_K)
    out["hit_at_5"] = 1.0 if rank5 else 0.0
    out["mrr_at_5"] = round(1.0 / rank5, 4) if rank5 else 0.0
    return out


def _connect(weaviate_url: str):
    import weaviate

    parsed = urlparse(weaviate_url if "://" in weaviate_url else "http://" + weaviate_url)
    host = parsed.hostname or "localhost"
    port = parsed.port or 8080
    return weaviate.connect_to_local(host=host, port=port, grpc_port=50051)


def _ready(weaviate_url: str) -> bool:
    try:
        with urlopen(weaviate_url.rstrip("/") + "/v1/.well-known/ready", timeout=5) as resp:
            return 200 <= resp.status < 300
    except (URLError, OSError, ValueError):
        return False


def _count_collections(client) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for embedding in BRIDGE_EMBEDDINGS:
        name = collection_name(embedding)
        if not client.collections.exists(name):
            raise RuntimeError("collection missing: " + name)
        col = client.collections.get(name)
        result = col.aggregate.over_all(total_count=True)
        counts[name] = int(result.total_count)
    return counts


def _check_collections(client) -> Dict[str, int]:
    counts = _count_collections(client)
    unique = set(counts.values())
    if len(unique) != 1:
        raise RuntimeError(
            "collection object counts differ: "
            + json.dumps(counts, ensure_ascii=False, sort_keys=True)
        )
    return counts


def _effective_llms() -> List[str]:
    """BRIDGE_LLMS (comma-separated LLMS keys); unset/empty -> the default three."""
    raw = os.environ.get("BRIDGE_LLMS", "").strip()
    if not raw:
        return list(BRIDGE_LLMS)
    keys = [k.strip() for k in raw.split(",") if k.strip()]
    unknown = [k for k in keys if k not in LLMS]
    if unknown or not keys:
        raise ValueError(
            "BRIDGE_LLMS has keys not in src.config.LLMS: %s (known: %s)"
            % (", ".join(unknown) or raw, ", ".join(sorted(LLMS)))
        )
    return keys


def _combos(rerank_mode: str) -> List[Dict[str, Any]]:
    modes = {
        "both": [False, True],
        "off": [False],
        "on": [True],
    }[rerank_mode]
    only_embedding = os.environ.get("ONLY_EMBEDDING", "").strip()
    only_llm = os.environ.get("ONLY_LLM", "").strip()
    effective_llms = _effective_llms()
    embeddings = [only_embedding] if only_embedding else BRIDGE_EMBEDDINGS
    llms = [only_llm] if only_llm else effective_llms
    if only_embedding and only_embedding not in BRIDGE_EMBEDDINGS:
        raise ValueError("ONLY_EMBEDDING is not in the bridge grid: " + only_embedding)
    if only_llm and only_llm not in effective_llms:
        raise ValueError("ONLY_LLM is not in the bridge grid: " + only_llm)

    combos: List[Dict[str, Any]] = []
    for use_rerank in modes:
        for graph_context in (False, True):
            for embedding in embeddings:
                for llm in llms:
                    for prompt in BRIDGE_PROMPTS:
                        for temperature in BRIDGE_TEMPERATURES:
                            for strategy in BRIDGE_STRATEGIES:
                                combo = "bridge|%s|%s|%s|t%s|%s|rr%d|g%d" % (
                                    embedding,
                                    llm,
                                    prompt,
                                    temperature,
                                    strategy,
                                    int(use_rerank),
                                    int(graph_context),
                                )
                                combos.append(
                                    {
                                        "combo": combo,
                                        "embedding": embedding,
                                        "llm": llm,
                                        "prompt": prompt,
                                        "temperature": temperature,
                                        "strategy": strategy,
                                        "use_rerank": use_rerank,
                                        "graph_context": graph_context,
                                    }
                                )
    return combos


def _latest_csv(mode: str, tag: str = "") -> Optional[Path]:
    suffix = ("_" + tag) if tag else ""
    files = [
        path
        for path in RESULTS_DIR.glob("bridge_3emb_" + mode + suffix + "_*.csv")
        if not path.stem.endswith("_deduped")
    ]
    files = sorted(files)
    return files[-1] if files else None


def _done_keys(path: Optional[Path]) -> set:
    if path is None or not path.is_file():
        return set()
    done = set()
    with path.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            answer = str(row.get("answer") or "")
            if row.get("error"):
                continue
            if answer.startswith("Error:"):
                continue
            done.add((row.get("combo") or "", row.get("question") or ""))
    return done


def _write_rows(path: Path, rows: List[Dict[str, Any]]) -> None:
    new_file = not path.is_file() or path.stat().st_size == 0
    fieldnames = CSV_COLUMNS
    if not new_file:
        # Resume onto an existing file: keep that file's header (new columns dropped).
        with path.open("r", encoding="utf-8", newline="") as fh:
            header = next(csv.reader(fh), None)
        if header:
            fieldnames = header
    with path.open("a", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _build_row(
    combo: Dict[str, Any],
    item: Dict[str, Any],
    answer: str,
    candidates: List[Any],
    context_docs: List[Any],
    context: str,
    t_ret: float,
    t_gen: float,
    gen_usage: Tuple[Optional[int], Optional[int]],
    metrics: Optional[Dict[str, float]],
    error: str,
    route_b: bool = False,
) -> Dict[str, Any]:
    metrics = metrics or {}
    p_gen, c_gen = gen_usage
    row: Dict[str, Any] = {
        "fase": "bridge",
        "combo": combo["combo"],
        "embedding": combo["embedding"],
        "llm": combo["llm"],
        "prompt": combo["prompt"],
        "temperature": combo["temperature"],
        "strategy": combo["strategy"],
        "use_rerank": combo["use_rerank"],
        "graph_context": bool(combo.get("graph_context")),
        "route_b": route_b,
        "question_id": item.get("qid"),
        "question": item.get("question"),
        "ground_truth": item.get("ground_truth"),
        "tipo": item.get("tipo"),
        "idioma": item.get("idioma"),
        "answer": answer,
        "n_docs": len(context_docs),
        "n_candidates": len(candidates),
        "filenames": ";".join(
            str(d.metadata.get("filename") or d.metadata.get("title") or "N/A")
            for d in context_docs
        ),
        "candidate_filenames": ";".join(
            str(d.metadata.get("filename") or d.metadata.get("title") or "N/A")
            for d in candidates
        ),
        "yacimiento_ids": ";".join(
            str(d.metadata.get("yacimiento_id"))
            for d in candidates
            if d.metadata.get("yacimiento_id") is not None
        ),
        "context_yacimiento_ids": ";".join(
            str(d.metadata.get("yacimiento_id"))
            for d in context_docs
            if d.metadata.get("yacimiento_id") is not None
        ),
        "context_chars": len(context),
        "latency_retrieval_s": round(t_ret, 4),
        "latency_gen_s": round(t_gen, 4),
        "latency_judge_s": None,
        "prompt_tokens_gen": p_gen,
        "completion_tokens_gen": c_gen,
        "prompt_tokens_judge": None,
        "completion_tokens_judge": None,
        "total_tokens": None,
        "faithfulness": metrics.get("faithfulness"),
        "context_precision": metrics.get("context_precision"),
        "context_recall": metrics.get("context_recall"),
        "answer_correctness": metrics.get("answer_correctness"),
        "error": error,
        "llm_tag": LLMS.get(combo["llm"], combo["llm"]),
        "judge_model": rf.RAGAS_JUDGE,
        "gen_think": {None: "", False: "0", True: "1"}[rf.gen_think_setting()],
    }
    row.update(_retrieval_metrics(row["question"], candidates, context_docs))
    return row


def _retrieve_for_combo(
    combo: Dict[str, Any],
    question: str,
    collection: str,
    col,
    embedding,
    mq_llm,
) -> Tuple[List[Any], bool, str]:
    """Return (capped candidates, route_b_used, route_b_context)."""
    from src.geo_route import cap_per_file, retrieve_filtered, set_embedding

    strategy = combo["strategy"]
    route_b = False
    route_context = ""

    if strategy == "geo_route":
        set_embedding(embedding)
        result = retrieve_filtered(question, collection, top_n=CANDIDATE_K)
        if result is not None and result.docs and not result.empty:
            candidates = result.docs
            route_context = result.context
            route_b = True
        else:
            candidates = rf.vector_search(col, embedding, question, CANDIDATE_K)
    elif strategy == "vector":
        candidates = rf.vector_search(col, embedding, question, CANDIDATE_K)
    elif strategy.startswith("hybrid_"):
        alpha = float(strategy.split("_")[1])
        candidates = rf.hybrid_search(col, embedding, question, alpha, CANDIDATE_K)
    elif strategy in ("mq_vector", "mq_hybrid_0.5"):
        variants = [question] + rf.generate_query_variants(mq_llm, question)
        lists = []
        for variant in variants:
            if strategy == "mq_vector":
                lists.append(rf.vector_search(col, embedding, variant, CANDIDATE_K))
            else:
                lists.append(
                    rf.hybrid_search(col, embedding, variant, 0.5, CANDIDATE_K)
                )
        candidates = rf.rrf_fuse(lists, top_k=CANDIDATE_K)
    else:
        raise ValueError("Unknown strategy: " + strategy)

    return cap_per_file(candidates, CAP_PER_FILE), route_b, route_context


def _run_combo(
    client,
    combo: Dict[str, Any],
    items: List[Dict[str, Any]],
    ollama_base: str,
    judge_bundle,
) -> List[Dict[str, Any]]:
    from langchain_core.documents import Document  # noqa: F401
    from ragas.dataset_schema import SingleTurnSample

    from src.langfuse_monitor import get_prompt

    collection = collection_name(combo["embedding"])
    col = client.collections.get(collection)
    embedding = rf.load_embeddings(combo["embedding"])
    prompt_template = get_prompt(combo["prompt"])
    gen_llm = rf.get_gen_llm(combo["llm"], combo["temperature"], ollama_base)
    mq_llm = (
        rf.get_mq_llm(ollama_base)
        if combo["strategy"] in ("mq_vector", "mq_hybrid_0.5")
        else None
    )

    rows: List[Dict[str, Any]] = []
    samples: List[Any] = []
    sample_row_indices: List[int] = []

    for item in items:
        question = item.get("question") or ""
        answer = ""
        candidates: List[Any] = []
        context_docs: List[Any] = []
        context = ""
        graph_docs: List[Any] = []
        route_b = False
        t_ret = 0.0
        t_gen = 0.0
        usage: Tuple[Optional[int], Optional[int]] = (None, None)
        error = ""
        try:
            t0 = time.time()
            candidates, route_b, route_context = _retrieve_for_combo(
                combo, question, collection, col, embedding, mq_llm
            )
            if combo["use_rerank"]:
                context_docs = rf.apply_rerank(question, candidates, True)
            else:
                context_docs = candidates[:CONTEXT_K]
            if route_b and route_context and not combo["use_rerank"]:
                context = route_context
            else:
                context = "\n\n".join(d.page_content for d in context_docs)
            if combo.get("graph_context"):
                graph_docs, _graph_ms = rf.sparql_biblio(question)
                if graph_docs:
                    context += "\n\n" + "\n\n".join(
                        d.page_content for d in graph_docs
                    )
            t_ret = time.time() - t0
            messages = prompt_template.format_messages(context=context, question=question)
            t1 = time.time()
            out = gen_llm.invoke(messages)
            t_gen = time.time() - t1
            answer = out.content if hasattr(out, "content") else str(out)
            usage = rf.extract_usage(out)
            if usage == (None, None):
                usage = rf.extract_usage(getattr(out, "response_metadata", None))
        except Exception as exc:
            error = str(exc)
            _log("ERROR %s / %s: %s" % (combo["combo"], question[:70], error))

        row = _build_row(
            combo,
            item,
            answer,
            candidates,
            context_docs,
            context,
            t_ret,
            t_gen,
            usage,
            None,
            error,
            route_b=route_b,
        )
        rows.append(row)
        if not error:
            try:
                samples.append(
                    SingleTurnSample(
                        user_input=question,
                        response=answer,
                        reference=item.get("ground_truth"),
                        retrieved_contexts=[
                            d.page_content[:800]
                            for d in (context_docs[:CONTEXT_K] + graph_docs)
                        ],
                    )
                )
                sample_row_indices.append(len(rows) - 1)
            except Exception as exc:
                row["error"] = "sample: " + str(exc)

    if samples:
        metrics_list, t_judge, p_judge, c_judge = rf.run_judge_batch(samples, judge_bundle)
        per_sample = t_judge / max(len(samples), 1)
        for idx, metric_dict in zip(sample_row_indices, metrics_list):
            row = rows[idx]
            row.update(metric_dict)
            row["latency_judge_s"] = round(per_sample, 4)
            row["prompt_tokens_judge"] = p_judge
            row["completion_tokens_judge"] = c_judge
            known = [
                row.get("prompt_tokens_gen"),
                row.get("completion_tokens_gen"),
                p_judge,
                c_judge,
            ]
            known = [v for v in known if v is not None]
            row["total_tokens"] = sum(known) if known else None
    return rows


def _summary(rows: List[Dict[str, Any]]) -> None:
    def mean(values):
        vals = [float(v) for v in values if v not in (None, "")]
        return round(sum(vals) / len(vals), 4) if vals else None

    for rr in (False, True):
        group = [r for r in rows if bool(r.get("use_rerank")) == rr]
        if not group:
            continue
        _log(
            "SUMMARY rerank=%s rows=%d hit@10=%s mrr@10=%s hit@5=%s mrr@5=%s "
            "faith=%s ctx_p=%s ctx_r=%s ans_c=%s errors=%d"
            % (
                rr,
                len(group),
                mean(r.get("hit_at_k") for r in group),
                mean(r.get("reciprocal_rank") for r in group),
                mean(r.get("hit_at_5") for r in group),
                mean(r.get("mrr_at_5") for r in group),
                mean(r.get("faithfulness") for r in group),
                mean(r.get("context_precision") for r in group),
                mean(r.get("context_recall") for r in group),
                mean(r.get("answer_correctness") for r in group),
                sum(1 for r in group if r.get("error")),
            )
        )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weaviate-url", default=os.environ.get("WEAVIATE_URL"))
    parser.add_argument("--ollama-url", default=os.environ.get("OLLAMA_URL"))
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--rerank", choices=["both", "off", "on"], default="both")
    parser.add_argument("--limit-questions", type=int, default=0)
    parser.add_argument("--limit-combos", type=int, default=0)
    parser.add_argument("--combo-offset", type=int, default=0)
    parser.add_argument("--combo-stride", type=int, default=1)
    parser.add_argument("--tag", default="")
    parser.add_argument("--check-only", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if not args.weaviate_url:
        _log("ERROR: --weaviate-url or WEAVIATE_URL is required")
        return 2
    if not args.ollama_url:
        _log("ERROR: --ollama-url or OLLAMA_URL is required")
        return 2
    if not _ready(args.weaviate_url):
        _log("ERROR: Weaviate not ready at " + args.weaviate_url)
        return 3

    client = _connect(args.weaviate_url)
    try:
        counts = _check_collections(client)
        counts_path = RESULTS_DIR / (
            "bridge_collection_counts_%s.json" % datetime.now().strftime("%Y%m%d_%H%M%S")
        )
        counts_path.write_text(json.dumps(counts, indent=2, sort_keys=True) + "\n")
        _log("collection counts OK: " + json.dumps(counts, sort_keys=True))
        _log("counts file: " + str(counts_path))
        if args.check_only:
            return 0

        judge_bundle = rf.build_judge(args.ollama_url)
        if judge_bundle is None:
            _log("ERROR: RAGAS judge could not be built; refusing to run without a judge")
            return 4

        # Fail before any row is written if the judge model cannot answer.
        from ragas.dataset_schema import SingleTurnSample

        probe = SingleTurnSample(
            user_input="What is the capital of France?",
            response="Paris.",
            reference="Paris.",
            retrieved_contexts=["Paris is the capital of France."],
        )
        probe_metrics, probe_seconds, _, _ = rf.run_judge_batch([probe], judge_bundle)
        if not probe_metrics or not probe_metrics[0]:
            _log(
                "ERROR: judge preflight returned no metrics after %.1fs; "
                "refusing to run without a working judge" % probe_seconds
            )
            return 5
        _log(
            "judge preflight OK in %.1fs: %s"
            % (probe_seconds, json.dumps(probe_metrics[0], sort_keys=True))
        )

        items = rf.load_items(smoke=args.smoke)
        if args.limit_questions:
            items = items[: args.limit_questions]
        combos = _combos(args.rerank)
        if args.combo_stride < 1:
            _log("ERROR: --combo-stride must be >= 1")
            return 2
        if args.combo_stride > 1 or args.combo_offset:
            combos = combos[args.combo_offset :: args.combo_stride]
        if args.limit_combos:
            combos = combos[: args.limit_combos]
        mode = "smoke" if args.smoke else "full"
        out_path = _latest_csv(mode, args.tag) if args.resume else None
        if out_path is None:
            suffix = ("_" + args.tag) if args.tag else ""
            out_path = RESULTS_DIR / (
                "bridge_3emb_%s%s_%s.csv"
                % (mode, suffix, datetime.now().strftime("%Y%m%d_%H%M%S"))
            )
        done = _done_keys(out_path) if args.resume else set()
        _log(
            "bridge start: questions=%d combos=%d rows=%d out=%s resume=%s"
            % (len(items), len(combos), len(items) * len(combos), out_path, args.resume)
        )
        _log("judge model: " + rf.RAGAS_JUDGE)

        written = 0
        for index, combo in enumerate(combos, 1):
            _log("combo %d/%d: %s" % (index, len(combos), combo["combo"]))
            if done:
                pending = [
                    item
                    for item in items
                    if (combo["combo"], item.get("question") or "") not in done
                ]
            else:
                pending = items
            if not pending:
                _log("  skipped (all rows already present)")
                continue
            rows = _run_combo(client, combo, pending, args.ollama_url, judge_bundle)
            _write_rows(out_path, rows)
            written += len(rows)
            ok = sum(1 for r in rows if not r.get("error"))
            _log("  wrote %d rows (%d ok, %d errors)" % (len(rows), ok, len(rows) - ok))

        _log("bridge done: written=%d out=%s" % (written, out_path))
        return 0
    finally:
        try:
            client.close()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
