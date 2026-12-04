# Plan: new generator models with the Qwen3-14B judge

Rerun the complete evaluation grid with three larger generator LLMs and judge
every answer with Qwen3-14B Q6_K. Decided by the user on 2026-12-02.

Status: plan. Nothing here has run yet.

## 1. Decisions

| Decision | Choice |
|---|---|
| New generators | `Nemotron-3.5-Lightning-30B-A3B`, `Qwen3.8-27B`, `Muse-Glimmer-30B`, `Qwen4-35B-A3B`, `gpt-oss-120b`, `gpt-oss-20b`, `Mistral-Small-3.2-24B-Instruct-2506` |
| Scope | the complete grid again, same axes as the 1512-combo run, LLM axis replaced |
| Judge | `hf.co/unsloth/Qwen3-14B-GGUF:Q6_K` |
| Current generators (Qwen3-4B, Llama-3.2-3B, Phi-4-mini) | **not** re-judged |
| Generator reasoning ("thinking") | **off** for the grid (`GEN_THINK=0`, configurable) |
| GPU | H200 (`--gres=gpu:h200:1`, partition `gpu`) |

### Why reasoning is off

- Same conditions for all three models and for the 1512 combos: a model that
  thinks and one that does not would differ in two things at once.
- Budget: reasoning tokens count against `num_predict` 1024 and would truncate
  the answer; raising the cap multiplies the output tokens, and generation
  time is already the main cost (section 4).
- The judge must score the final answer only; reasoning text left in the answer
  would distort faithfulness and answer_correctness.
- Whether reasoning helps is a separate question. It can be answered later with
  a small ablation on the winning model (one combo, 34 questions, `GEN_THINK=0`
  vs `1` with a larger `num_predict`), not by doubling the grid.

### What this design can and cannot conclude

- It ranks the three new generators against each other under one judge.
- It **cannot** compare them with the current generators: those were judged by a
  different (smaller) model, so any difference mixes generator and judge
  effects. Statements like "model X beats Qwen3-4B" are out of scope for this
  run. The user chose this knowingly; a staged alternative (re-judge the current
  answers with the 14B) was offered and declined.
- `Qwen3.8-27B` is judged by a Qwen3 model. The analysis already flags
  self-preference between generator and judge of the same family
  (`docs/analisis-grid-completo-20261122.md` §11.1, 5b); here it may favour
  Qwen3.8-27B over the other two. Report it next to every ranking.
- Retrieval metrics (hit@k, MRR) do not depend on the generator. They will
  reproduce the previous grid and add no information; the new signal is in
  faithfulness, context_precision, context_recall and answer_correctness.

## 2. Grid

Same runner and axes as the final grid (`scripts/run_bridge.py`, `_combos()`):

| Axis | Values | n |
|---|---|---|
| Embedding | `gte-multilingual-base`, `e5-large-instruct` | 2 |
| Generator | the seven models in the decisions table | 7 |
| Prompt | zero_shot, one_shot, few_shot | 3 |
| Temperature | 0.3, 0.5, 0.7 | 3 |
| Strategy | vector, hybrid_0.3, hybrid_0.5, hybrid_0.7, mq_vector, mq_hybrid_0.5, geo_route | 7 |
| Rerank | off, on | 2 |
| Graph context | off, on | 2 |

2 x 7 x 3 x 3 x 7 x 2 x 2 = **3528 combos x 34 questions = 119,952 rows**.
Fixed: candidate_k 10, context_k 5, cap_per_file 3, `num_ctx` 16384,
`num_predict` 1024, chunking 800/50 (current collections).

## 3. Models on DRAGO

All four are already pulled in `~/services/ollama/models`:

| Model | Ollama tag | Size |
|---|---|---|
| Nemotron-3.5-Lightning-30B-A3B (MoE, ~3B active) | `hf.co/unsloth/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF:UD-Q4_K_M` | 25.3 GB |
| Qwen3.8-27B | `hf.co/unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_M` | 17.4 GB |
| Muse-Glimmer-30B | `hf.co/unsloth/Muse-Glimmer-30B-GGUF:UD-Q4_K_XL` | 19.7 GB |
| Judge Qwen3-14B | `hf.co/unsloth/Qwen3-14B-GGUF:Q6_K` | 12.1 GB |
| Qwen4-35B-A3B (MoE, ~3.8B active) | `qwen4:35b-a3b` | 37.0 GB |
| gpt-oss-120b (MoE, ~5.1B active) | `gpt-oss:120b` | 65.4 GB (MXFP4) |
| gpt-oss-20b (MoE, ~3.6B active) | `gpt-oss:20b` | 13.8 GB |
| Mistral-Small-3.2-24B-Instruct-2506 | `mistral-small3.2:24b-instruct-2506-q4_0` | 15.2 GB |

The generator and the judge are resident together
(`OLLAMA_MAX_LOADED_MODELS=2`): 30-38 GB of weights plus KV caches for
`num_ctx` 16384 (generator) and 32768 (judge) per parallel slot.

DRAGO's `gpu` partition has 8 nodes with `gpu:h200:8` and 2 nodes with
`gpu:a100:4`. An H200 carries 141 GB of memory (NVIDIA specification, not yet
measured here), which leaves room for both models and several parallel slots;
the grid targets H200. The fit check (G3) measures the real slot count.

## 4. Cost

Only throughput evidence in the repo: the last repair pass of the previous grid
processed 523 rows in 3 h 44 min, about **140 rows/h**, with a 4B generator,
the judge and `OLLAMA_NUM_PARALLEL=8` on one A100
(`docs/analisis-grid-completo-20261122.md:225`).

- At that rate 119,952 rows take ~857 GPU hours (~36 days on one GPU). That is a
  lower bound: five of the seven generators are 27-120B, so the realistic figure
  is 1,500 GPU hours or more.
- Ordering mitigation (no scope change): emit the production-configuration
  combos first (GTE + geo_route + one_shot + t 0.5, no rerank, no graph) for all
  seven models. The model ranking is then available after the first few hours
  while the rest of the grid keeps filling.
- Parallel slots will be fewer than 8: an OOM with 16 slots and an 8k judge
  context already happened (`:225`), and the new weights are 4-6x larger.
- Plan for sharding across several GPUs with `--combo-offset/--combo-stride`
  (the previous grid used 4 shards) and for weekly resubmission: the `gpu`
  partition ends jobs after 7 days.
- On 2026-12-02 every A100 and H200 on DRAGO was allocated and a GPU job was
  given a start time one week away. Queue time is part of the cost.

## 5. Work packages

### G1. Settle which judge the previous grid used

The analysis says Qwen3-4B Q8_0 (`:234,236`); the repository defaults say
Qwen3-14B Q6_K (`src/config.py:115`, `scripts/run_fase.py:90-91`,
`scripts/eval-bridge.sbatch:58`). Read the `judge=` line in the `.out` logs of
the grid jobs (`eval-bridge.sbatch:77`), which live in the NLSAS logs directory
and are not reachable from DRAGO. Record the answer in the analysis.

### G2. Runner changes (`scripts/run_bridge.py`, `scripts/eval-bridge.sbatch`)

- Make the LLM list configurable (`BRIDGE_LLMS` and the `ONLY_LLM` validation
  are hard-coded to the three current models); add the three new tags to
  `src/config.py` `LLMS`.
- Add `llm_tag`, `judge_model` and `run_started_at` columns: the current CSV
  stores only the display key, no judge and no timestamp, which already caused
  a dedup risk (`:250`).
- Replace the hard-coded model check in `eval-bridge.sbatch` (it greps four
  exact GGUF names and exits 3 when one is missing) with the new list.
- Generator reasoning controlled by `GEN_THINK` (default `0`), passed to
  `ChatOllama` the way the judge already disables it (`think=False`,
  `scripts/run_fase.py:1010`), and recorded in a `gen_think` column. Default
  off keeps the current models' behaviour unchanged.
- `eval-bridge.sbatch` requests `--gres=gpu:h200:1` on `-p gpu`.
- Depends on PR #1: `eval-bridge.sbatch` is retargeted to DRAGO there.

### G3. Fit check (one GPU job, smoke mode)

- `SMOKE=1` (3 questions) for each generator on one combo, on one H200,
  with `nvidia-smi` sampled during the run; try `OLLAMA_NUM_PARALLEL` 4, 8, 16.
- Record: peak memory, rows/hour, `OLLAMA_NUM_PARALLEL` that fits, whether any
  answer is truncated at 1024 tokens or contains reasoning text, judge parse
  failure rate with the 14B.
- Output: the shard plan (number of shards, partition, GPU type, wall time).

### G4. Full grid

- Unique `TAG` per run (`--resume` globs by tag), shards per G3, merge with
  `scripts/merge_bridge_csv.py`.
- Acceptance: 51,408 rows, 0 error rows, retrieval metrics equal to the previous
  grid per (embedding, strategy, rerank, graph) within 0.01 (they do not depend
  on the generator, so a mismatch reveals a retrieval regression).

### G5. Analysis

- New document `docs/analisis-generadores-14b-<date>.md`: ranking of the three
  generators per metric, RAGAS coverage (expected higher than the 72-93 % of the
  4B judge), the limits from §1 next to every table.

## 6. Dependency with the chunking task

A separate next task will test semantic chunking with Chonkie and the current
splitter with a larger chunk size and overlap. Chunking changes the text every
generator receives, and each variant needs new Weaviate collections and a
reindex (`AGENTS.md`, gotcha 7). If this grid runs first on 800/50, its winner
may not hold under the new chunking. The order of the two tasks is an open
decision.

## 7. Open decisions

1. Order: generator grid first, or chunking first.
2. GPU budget: how many shards in parallel and for how long.

### Why not Magistral

`mistralai/Magistral-Small-2509` declares `Mistral-Small-3.2-24B-Instruct-2506` as
its base: it is the same 24B model after reasoning post-training, so it thinks by
default and spends the answer budget on chains of thought. With `GEN_THINK=0`
the grid would suppress exactly what that model was trained for, so the plain
Instruct version is the honest comparison. Magistral would be the right tool for
a dedicated reasoning ablation later.

### Weights to pull

131 GB in total into `~/services/ollama/models`: `qwen4:35b-a3b` 37.0 GB,
`gpt-oss:120b` 65.4 GB, `gpt-oss:20b` 13.8 GB, `mistral-small3.2:latest`
15.2 GB. None of them is in the local store yet.

## 8. Models evaluated and ruled out

Checked on 2026-12-04 against the Hugging Face API (bf16 weight size, and a
Q4 estimate at ~2.6x compression):

| Model | bf16 | Q4 | Verdict |
|---|---|---|---|
| `GLM-5.3-Flash` | 328 GB | ~170 GB | does not fit one H200 (141 GB) |
| `GLM-5.3` (753B) | 755 GB | - | no |
| `DeepSeek-V4.1-Flash` | 510 GB | ~260 GB | no |
| `DeepSeek-V4-Pro` (1.6T) | - | - | no |
| `Mistral-Large-3-675B` | - | - | no |
| `Mistral-Small-4-119B` | 242 GB | ~93 GB | fits, but leaves little room beside the judge |
| `Mistral-Small-3.2-24B-Instruct-2506` | 96 GB | 15.2 GB in Ollama | **chosen**: plain 24B instruct, no reasoning |
| `Muse-Spark-Open-816B-A42B` | - | - | open weights, needs several GPUs per job |
| `Amazon-FMR/Ergo` (1.1T / 55B active) | 2216 GB | ~600 GB | open weights, licence "other"; needs 5-8 H200s per job |

DeepSeek and GLM have no small variant: their smallest open checkpoints are
284B and 328 GB respectively, so they are out of reach for a single-GPU grid
regardless of which quantisation is used. Amazon Ergo (Dec 2026, 1.1T) and
Muse Spark Open (816B) are in the same position.

Route for these if they are ever worth testing: their hosted APIs (Bedrock for
Ergo; DeepSeek-V4-Pro and GLM-5.3-Flash are already in the opencode-go
catalogue). That needs an API generator backend in the runner, which does not
exist yet: the grid calls Ollama only.
