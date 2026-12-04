"""Tests for the generator-grid runner config (BRIDGE_LLMS, GEN_THINK, CSV columns).

No network, no models: ChatOllama is replaced by a recording fake.

    python tests/test_run_bridge_config.py
"""
from __future__ import annotations

import contextlib
import csv
import os
import sys
import tempfile
import types
from pathlib import Path

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
_SCRIPTS = os.path.join(_REPO_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import run_bridge as rb  # noqa: E402
import run_fase as rf  # noqa: E402
from src.config import LLMS  # noqa: E402

OLD_LLMS = ["Phi-4-mini", "Qwen3-4B-Instruct-2507", "Llama-3.2-3B-Instruct"]
NEW_LLMS = ["Nemotron-3.5-Lightning-30B-A3B", "Qwen3.8-27B", "Muse-Glimmer-30B"]
NEW_TAGS = {
    "Nemotron-3.5-Lightning-30B-A3B":
        "hf.co/unsloth/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF:UD-Q4_K_M",
    "Qwen3.8-27B": "hf.co/unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_M",
    "Muse-Glimmer-30B": "hf.co/unsloth/Muse-Glimmer-30B-GGUF:UD-Q4_K_XL",
    "Qwen4-35B-A3B": "qwen4:35b-a3b",
    "gpt-oss-120b": "gpt-oss:120b",
    "gpt-oss-20b": "gpt-oss:20b",
    "Mistral-Small-3.2-24B": "mistral-small3.2:24b-instruct-2506-q4_0",
}
ENV_KEYS = ("BRIDGE_LLMS", "ONLY_LLM", "ONLY_EMBEDDING", "GEN_THINK", "JUDGE_THINK")


@contextlib.contextmanager
def env(**values):
    saved = {k: os.environ.get(k) for k in ENV_KEYS}
    for k in ENV_KEYS:
        os.environ.pop(k, None)
    for k, v in values.items():
        os.environ[k] = v
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _expected(llms):
    out = []
    for rr in (False, True):
        for g in (False, True):
            for emb in ("gte-multilingual-base", "e5-large-instruct"):
                for llm in llms:
                    for prompt in ("zero_shot", "one_shot", "few_shot"):
                        for t in (0.3, 0.5, 0.7):
                            for s in ("vector", "hybrid_0.3", "hybrid_0.5",
                                      "hybrid_0.7", "mq_vector", "mq_hybrid_0.5",
                                      "geo_route"):
                                out.append("bridge|%s|%s|%s|t%s|%s|rr%d|g%d"
                                           % (emb, llm, prompt, t, s, int(rr), int(g)))
    return out


def test_new_llm_tags():
    for key, tag in NEW_TAGS.items():
        assert LLMS[key] == tag, key
    assert LLMS["Phi-4-mini"] == "hf.co/unsloth/Phi-4-mini-instruct-GGUF:Q8_0"


def test_default_combos_unchanged():
    with env():
        combos = rb._combos("both")
    assert len(combos) == 1512
    assert [c["combo"] for c in combos] == _expected(OLD_LLMS)
    with env(BRIDGE_LLMS=""):
        assert [c["combo"] for c in rb._combos("both")] == _expected(OLD_LLMS)


def test_bridge_llms_new_keys():
    with env(BRIDGE_LLMS=",".join(NEW_LLMS)):
        combos = rb._combos("both")
    assert len(combos) == 1512
    assert {c["llm"] for c in combos} == set(NEW_LLMS)
    assert [c["combo"] for c in combos] == _expected(NEW_LLMS)


def test_bridge_llms_unknown_raises():
    with env(BRIDGE_LLMS="Phi-4-mini,Nope-1B"):
        try:
            rb._combos("both")
        except ValueError as exc:
            assert "Nope-1B" in str(exc)
        else:
            raise AssertionError("expected ValueError")


def test_only_llm_validates_against_effective_list():
    with env(BRIDGE_LLMS="Qwen3.8-27B", ONLY_LLM="Qwen3.8-27B"):
        assert {c["llm"] for c in rb._combos("off")} == {"Qwen3.8-27B"}
    with env(BRIDGE_LLMS="Qwen3.8-27B", ONLY_LLM="Phi-4-mini"):
        try:
            rb._combos("off")
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError")
    with env(ONLY_LLM="Qwen3.8-27B"):  # default list does not include it
        try:
            rb._combos("off")
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError")


def _fake_chat_ollama():
    calls = []

    class FakeChatOllama:
        def __init__(self, **kwargs):
            calls.append(kwargs)
            self.kwargs = kwargs

    mod = types.ModuleType("langchain_ollama")
    mod.ChatOllama = FakeChatOllama
    return mod, calls


@contextlib.contextmanager
def fake_ollama():
    mod, calls = _fake_chat_ollama()
    saved = sys.modules.get("langchain_ollama")
    sys.modules["langchain_ollama"] = mod
    rf._LLM_CACHE.clear()
    try:
        yield calls
    finally:
        rf._LLM_CACHE.clear()
        if saved is None:
            sys.modules.pop("langchain_ollama", None)
        else:
            sys.modules["langchain_ollama"] = saved


def test_gen_think_unset_passes_no_reasoning():
    with env(), fake_ollama() as calls:
        rf.get_gen_llm("Phi-4-mini", 0.3, "http://x")
    assert len(calls) == 1
    assert calls[0] == dict(
        model=LLMS["Phi-4-mini"], temperature=0.3, num_ctx=16384,
        num_predict=rf.GEN_NUM_PREDICT, base_url="http://x",
    )


def test_gen_think_zero_and_one():
    with env(GEN_THINK="0"), fake_ollama() as calls:
        rf.get_gen_llm("Qwen3.8-27B", 0.3, "http://x")
    assert calls[0]["reasoning"] is False
    with env(GEN_THINK="1"), fake_ollama() as calls:
        rf.get_gen_llm("Qwen3.8-27B", 0.3, "http://x")
    assert calls[0]["reasoning"] is True


def test_judge_kwargs_unset_are_unchanged():
    # Unset JUDGE_THINK keeps the judge call exactly as before this change,
    # including the legacy think=False that langchain_ollama 0.3.4 ignores.
    with env():
        kw = rf.judge_llm_kwargs("http://x")
    assert kw == dict(
        model=rf.RAGAS_JUDGE, temperature=0.1, format="json",
        num_ctx=rf.RAGAS_JUDGE_NUM_CTX, num_predict=rf.RAGAS_JUDGE_NUM_PREDICT,
        think=False, base_url="http://x",
    ), kw
    assert "reasoning" not in kw


def test_judge_think_zero_and_one_set_reasoning():
    with env(JUDGE_THINK="0"):
        assert rf.judge_llm_kwargs("http://x")["reasoning"] is False
    with env(JUDGE_THINK="1"):
        assert rf.judge_llm_kwargs("http://x")["reasoning"] is True


def test_judge_think_invalid_raises():
    with env(JUDGE_THINK="yes"):
        try:
            rf.judge_llm_kwargs("http://x")
        except ValueError:
            return
    raise AssertionError("JUDGE_THINK=yes must raise")


def test_gen_think_in_cache_key():
    with fake_ollama() as calls:
        with env():
            a = rf.get_gen_llm("Phi-4-mini", 0.3, "http://x")
        with env(GEN_THINK="0"):
            b = rf.get_gen_llm("Phi-4-mini", 0.3, "http://x")
            b2 = rf.get_gen_llm("Phi-4-mini", 0.3, "http://x")
        with env(GEN_THINK="1"):
            c = rf.get_gen_llm("Phi-4-mini", 0.3, "http://x")
    assert len(calls) == 3
    assert a is not b and b is b2 and b is not c


def _row(llm="Phi-4-mini"):
    combo = rb._combos("off")[0]
    combo = dict(combo, llm=llm)
    item = {"qid": 1, "question": "q?", "ground_truth": "gt", "tipo": "s", "idioma": "es"}
    return rb._build_row(combo, item, "ans", [], [], "", 0.1, 0.2, (1, 2), None, "")


def test_row_has_new_columns():
    assert rb.CSV_COLUMNS[-3:] == ["llm_tag", "judge_model", "gen_think"]
    with env():
        row = _row("Qwen3.8-27B")
    assert row["llm_tag"] == NEW_TAGS["Qwen3.8-27B"]
    assert row["judge_model"] == rf.RAGAS_JUDGE
    assert row["gen_think"] == ""
    with env(GEN_THINK="0"):
        assert _row()["gen_think"] == "0"
    with env(GEN_THINK="1"):
        assert _row()["gen_think"] == "1"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "new.csv"
        with env(GEN_THINK="0"):
            rb._write_rows(path, [_row()])
        with path.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert list(rows[0].keys()) == rb.CSV_COLUMNS
        assert rows[0]["gen_think"] == "0"
        assert rows[0]["llm_tag"] == LLMS["Phi-4-mini"]


def test_resume_old_header_appends_under_old_header():
    old_cols = rb.CSV_COLUMNS[:-3]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "old.csv"
        with path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=old_cols, extrasaction="ignore")
            w.writeheader()
            w.writerow(dict(_row(), question="old q?"))
        with env(GEN_THINK="0"):
            rb._write_rows(path, [_row()])
        with path.open(encoding="utf-8", newline="") as fh:
            lines = fh.read().splitlines()
        assert lines[0].split(",") == old_cols
        assert len(lines) == 3
        with path.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert [r["question"] for r in rows] == ["old q?", "q?"]
        assert all(None not in r and len(r) == len(old_cols) for r in rows)
        assert ("bridge|gte-multilingual-base|Phi-4-mini|zero_shot|t0.3|vector|rr0|g0",
                "q?") in rb._done_keys(path)


def test_merge_old_and_new_files():
    import subprocess
    old_cols = rb.CSV_COLUMNS[:-3]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        a, b = tmp / "a.csv", tmp / "b.csv"
        with a.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=old_cols, extrasaction="ignore")
            w.writeheader()
            w.writerow(dict(_row(), question="old q?"))
        with env(GEN_THINK="0"):
            rb._write_rows(b, [dict(_row(), combo="other")])
        out, summ = tmp / "m.csv", tmp / "s.csv"
        for order in ((a, b), (b, a)):
            proc = subprocess.run(
                [sys.executable, os.path.join(_SCRIPTS, "merge_bridge_csv.py"),
                 str(order[0]), str(order[1]), "--out", str(out), "--summary", str(summ)],
                capture_output=True, text=True)
            assert proc.returncode == 0, proc.stderr
            with out.open(encoding="utf-8", newline="") as fh:
                reader = csv.DictReader(fh)
                rows = list(reader)
                fields = reader.fieldnames
            assert fields == rb.CSV_COLUMNS, fields
            assert len(rows) == 2
            by = {r["combo"]: r for r in rows}
            old = [r for r in rows if r["question"] == "old q?"][0]
            assert old["gen_think"] == "" and old["llm_tag"] == ""
            assert by["other"]["gen_think"] == "0"


def _run_all() -> int:
    tests = [obj for name, obj in sorted(globals().items())
             if name.startswith("test_") and callable(obj)]
    failures = []
    for test in tests:
        try:
            test()
            print(f"PASS {test.__name__}")
        except Exception as exc:  # noqa: BLE001 - plain runner
            print(f"FAIL {test.__name__} -> {exc!r}")
            failures.append(test.__name__)
    print(f"\n{len(tests) - len(failures)}/{len(tests)} tests passed")
    if failures:
        print("failures:", ", ".join(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(_run_all())
