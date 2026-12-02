"""Tests for src.answer (end-to-end pilot answer). No network, no model load.

Run directly (pytest is not installed in env_rag):

    python tests/test_answer.py
"""
from __future__ import annotations

import json
import os
import sys
import traceback
from types import SimpleNamespace

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import src.answer as answer_mod
from src.answer import AnswerResult, Pipeline, answer
from src.prompts_loader import load_prompt_texts


def _doc(i, filename=None, text=None, score=0.5):
    return SimpleNamespace(
        page_content=text if text is not None else "chunk-%d" % i,
        metadata={"filename": filename or "f%d.pdf" % i,
                  "yacimiento_nombre": "Site %d" % i, "score": score},
    )


class Fakes:
    """Records calls; behaviour is configured per test."""

    def __init__(self, route=None, vector_docs=None):
        self.route = route
        self.vector_docs = vector_docs if vector_docs is not None else []
        self.route_calls = []
        self.vector_calls = []
        self.gen_calls = []

    def pipeline(self):
        def retrieve_filtered(question, collection, top_n):
            self.route_calls.append((question, collection, top_n))
            return self.route

        def vector_search(question, k):
            self.vector_calls.append((question, k))
            return list(self.vector_docs)

        def generate(prompt_text, context, question, temperature, num_predict):
            self.gen_calls.append({
                "prompt_text": prompt_text, "context": context,
                "question": question, "temperature": temperature,
                "num_predict": num_predict,
            })
            return "ANSWER"

        return Pipeline(retrieve_filtered=retrieve_filtered,
                        vector_search=vector_search, generate=generate)


def _route(kind_docs, empty=False, context="GEO-CONTEXT"):
    return SimpleNamespace(docs=kind_docs, empty=empty, context=context,
                           plan={"kind": "superlative_date"})


def test_a_geo_question_takes_route_b():
    f = Fakes(route=_route([_doc(1), _doc(2)]), vector_docs=[_doc(9)])
    res = answer("¿Cuál es el yacimiento más antiguo?", pipeline=f.pipeline())
    assert res.route == "geo:superlative_date", res.route
    assert res.answer == "ANSWER"
    assert f.vector_calls == []
    assert f.route_calls[0][1:] == ("IdearqGTE_800_50_v2", 10), f.route_calls
    assert f.gen_calls[0]["context"] == "GEO-CONTEXT"


def test_b_non_geo_falls_back_to_vector():
    f = Fakes(route=None, vector_docs=[_doc(1), _doc(2)])
    res = answer("¿Qué es la datación por C14?", pipeline=f.pipeline())
    assert res.route == "vector", res.route
    assert f.vector_calls == [("¿Qué es la datación por C14?", 10)]
    assert len(res.sources) == 2


def test_c_empty_geo_filter_is_not_replaced_by_vector():
    note = "NOTE: the geo filter matched 0 records for plan 'period+region'"
    f = Fakes(route=_route([], empty=True, context=note), vector_docs=[_doc(9)])
    res = answer("yacimientos del Neolítico en Atlantis", pipeline=f.pipeline())
    assert res.route == "geo:empty", res.route
    assert f.vector_calls == [], "empty geo filter must not fall back to vector"
    assert res.sources == []
    # geo_route's explicit NOTE must reach the model, as in the grid runner,
    # so it says the filter found nothing instead of answering blind.
    assert f.gen_calls[0]["context"] == note, f.gen_calls[0]["context"]


def test_weaviate_endpoint_keeps_the_port_from_the_url():
    # DRAGO serves Weaviate on 8090 because 8080 is taken on every node;
    # the shared connect_weaviate() hard-codes 8080 and would miss it.
    from src.answer import _weaviate_endpoint

    saved = os.environ.get("WEAVIATE_URL")
    try:
        os.environ["WEAVIATE_URL"] = "http://drago31030081:8090"
        assert _weaviate_endpoint() == ("drago31030081", 8090)
        os.environ["WEAVIATE_URL"] = "http://localhost"
        assert _weaviate_endpoint() == ("localhost", 8080)
    finally:
        if saved is None:
            os.environ.pop("WEAVIATE_URL", None)
        else:
            os.environ["WEAVIATE_URL"] = saved


def test_d_llm_receives_at_most_five_chunks():
    docs = [_doc(i, text="CHUNK%d" % i) for i in range(10)]
    f = Fakes(route=None, vector_docs=docs)
    res = answer("pregunta", pipeline=f.pipeline())
    ctx = f.gen_calls[0]["context"]
    assert sum(("CHUNK%d" % i) in ctx for i in range(10)) == 5, ctx
    assert len(res.sources) == 5


def test_e_generation_params_and_prompt():
    f = Fakes(route=None, vector_docs=[_doc(1)])
    answer("pregunta", pipeline=f.pipeline())
    call = f.gen_calls[0]
    assert call["prompt_text"] == load_prompt_texts()["prompt_one_shot"]
    assert call["temperature"] == 0.5
    assert call["num_predict"] == 1024
    assert call["question"] == "pregunta"


def test_f_to_dict_round_trips_json():
    long_text = "x" * 2000
    f = Fakes(route=None, vector_docs=[_doc(1, text=long_text)])
    res = answer("pregunta", pipeline=f.pipeline())
    assert isinstance(res, AnswerResult)
    d = json.loads(json.dumps(res.to_dict()))
    assert set(d) == {"answer", "sources", "route", "latency_ms"}
    assert isinstance(d["latency_ms"], int) and d["latency_ms"] >= 0
    src = d["sources"][0]
    assert set(src) == {"title", "file", "text", "score"}
    assert len(src["text"]) == 600
    assert src["title"] == "Site 1" and src["file"] == "f1.pdf"


def test_per_file_cap_applies_before_context_cut():
    # 6 chunks from one file: cap_per_file(3) keeps 3, then the other file(s).
    docs = [_doc(i, filename="same.pdf") for i in range(6)] + [_doc(7)]
    f = Fakes(route=None, vector_docs=docs)
    res = answer("pregunta", pipeline=f.pipeline())
    assert len(res.sources) == 4, len(res.sources)


def main() -> int:
    tests = [(n, fn) for n, fn in sorted(globals().items())
             if n.startswith("test_") and callable(fn)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print("PASS", name)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    print("%d/%d passed" % (len(tests) - failed, len(tests)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
