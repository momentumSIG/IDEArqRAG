# AGENTS.md — RAG-IDEArq

## Project
RAG system for archaeological research (IDEArq — http://www.idearqueologia.org).
Uses small LLMs (Phi-4-mini, Qwen3-4B, Llama-3.2-3B) + embeddings
(MiniLM-L6-v2, GTE-multilingual-base, E5-large-instruct). Evaluated with RAGAS
using **Qwen3-14B Q6_K** (Ollama local) as judge.

**Langfuse is NOT running** — do not start that stack. Prompts are frozen in
`data/prompts.json` and loaded locally (`PROMPT_SOURCE=local`, the default).

Canonical dataset: **`data/eval_questions.py`** — 34 questions (17 simple +
17 complex; round 3 adds the Q33/Q34 radius questions). The old Langfuse
dataset (`RAG-IDEArq-eval-v3-SIMPLE`, 30 q) is superseded.

## Quick start (cluster: DRAGO)

DRAGO keeps everything in one tree: `$HOME` = `/lustre/home/cchs/eaguayo`,
repo at `$HOME/idearq-rag`, venv at `$HOME/envs/idearq-rag`, services under
`$HOME/services`. There is no Store/Lustre split and no `/mnt/*` mount here.

```bash
# 0. Environment (single tree under $HOME)
source /lustre/home/cchs/eaguayo/envs/idearq-rag/bin/activate

# 1. Persistent services (Weaviate :8090 + Ollama :11434) — ONE job each
sbatch deploy/slurm/rag-services-cpu.sbatch   # Weaviate, apptainer, -p generic
sbatch deploy/slurm/rag-ollama.sbatch         # Ollama, -p gpu
#    → state file: $HOME/services/config/services.env (node, URLs, PIDs). Verify:
#    curl -s $(grep WEAVIATE_URL $HOME/services/config/services.env | cut -d'"' -f2)/v1/.well-known/ready
#    → Weaviate listens on **8090** on DRAGO: port 8080 is already bound on every
#      node by a node-level agent that answers plain Go 404s, so 8080 cannot be used.
#    → each starter keeps its own file (`weaviate.env`, `ollama.env`) and merges
#      its keys into `services.env`, which is the file every repo script sources.
#    → logs: $HOME/services/logs/{weaviate.log,ollama.log}
#    → Weaviate self-chains: each run queues its successor with
#      --dependency=afterany:<job>, so it comes back after the 7-day limit, a
#      crash, or a hang (ready endpoint down ~5 min). afterany means the two
#      never overlap. Successors run the installed copy
#      ~/services/weaviate/rag-services-cpu.sbatch (cp it there after edits).
#      Stop: touch ~/services/config/weaviate.nochain and
#      scancel -n rag-weaviate. Three runs shorter than 10 min in a row stop
#      the chain (counter in ~/services/config/weaviate.chain_fast_failures).
#    → both starters refuse to launch when the node recorded in their .env
#      still answers, so a second instance on the same vectordb is blocked.
#    → unlike NLSAS's start_rag.sh, they do NOT auto-submit the smoke:
#      always launch it explicitly (step 2).
#    → two smoke-notebook jobs at once is still forbidden.

# 2. Smoke the evaluation notebook (3 questions, SMOKE_ONLY=True in cell 1)
sbatch scripts/smoke-notebook.sbatch
#    NOTE: on DRAGO there is a single tree, so the notebook and `src/` always
#    come from the same checkout (the old NLSAS "STORE vs Lustre" split that
#    broke `import src` no longer applies).
#    NOTE: the `--dependency=parallel:<jobid>` restriction was NLSAS-specific;
#    use afterok/afterany here as well.

# 3. Evaluation phases (run_fase.py wrapper; NEVER starts services)
FASE=A SMOKE=1 RESUME=1 sbatch scripts/eval-fase.sbatch

# Indexing / notebooks (manual)
jupyter notebook notebooks/indexing/rag-indexacion-mejorado.ipynb
python src/index_geojson.py
```

- `scripts/run_fase.py --fase {A,B,C,D,G} [--smoke] [--resume] [--workers N]
  [--base-strategy vector|hybrid_0.5] [--graph|--no-graph] [--kill-residual-weaviate]`
- CSV output: `data/results/fase{X}_{smoke|full}_{ts}.csv` (30-column schema,
  see `docs/eval-strategy.md` §8).
- Full phase design, grids, estimations: **`docs/eval-strategy.md`**.

## Architecture
- `src/config.py` — chunking (800/50), embedding registry, reranking config,
  `RAGAS_JUDGE` (Qwen3-14B Q6_K), model registry
- `src/langfuse_monitor.py` — Langfuse callback code (stack currently OFF;
  safe to import only when Langfuse runs)
- `src/prompts_loader.py` — frozen prompts from `data/prompts.json` (single
  source of truth for the three prompts)
- `src/weaviate_conn.py` — host-agnostic Weaviate connection with fallback
- `src/reranker.py` — BAAI/bge-reranker-v2-m3 (disabled by default)
- `src/index_geojson.py` — indexes `c14_v2.geojson` yacimientos
- `data/eval_questions.py` — **32 canonical eval questions** (v4). Every item
  is a 7-tuple: `(id, question, ground_truth, fuente, tipo, idioma, n_articulos)`
- `scripts/run_fase.py` — phase runner (health guard, CSV, token capture)
- `scripts/eval-fase.sbatch` — Slurm template for one phase (no services)
- `scripts/smoke-notebook.sbatch` — executes the eval notebook headless via
  `jupyter nbconvert --execute` (on DRAGO there is one tree, so notebook and
  `src/` always come from the same checkout)
- `deploy/slurm/rag-services-cpu.sbatch` + `~/services/weaviate/start_weaviate.sh`
  — persistent Weaviate via apptainer on `-p generic`
- `deploy/slurm/rag-ollama.sbatch` + `~/services/ollama/start_ollama.sh`
  — persistent Ollama on `-p gpu`; `deploy/slurm/rag-services*.sbatch` and
  `start_rag.sh` are kept only as NLSAS legacy (not runnable on DRAGO)
- `notebooks/evaluation/rag-evaluacion-hibrida-multiquery.ipynb` — **main**
  evaluation notebook (26 cells; cell 17 = graph smoke, `SMOKE_ONLY=True`)
- `notebooks/graph/` — bibliographic graph via Morph-KGC (BIBO → RDF)
- `docs/future-work-hybrid-search.md` — hybrid BM25+vector justification

## Models
- **LLMs (Ollama)**: Phi-4-mini (Q8_0), Qwen3-4B-Instruct-2507 (Q8_0),
  Llama-3.2-3B-Instruct (Q8_0); temps 0.3 / 0.5 / 0.7
- **Phase D large models**: Qwen3-14B Q6_K, Qwen3-30B-A3B Q8_0 (GPU-bound)
- **Embeddings**: all-MiniLM-L6-v2 (384D), gte-multilingual-base (768D,
  `trust_remote_code=True`), e5-large-instruct (1024D, custom
  `E5InstructEmbeddings` class with passage/query prefixes)
- **RAGAS judge**: `hf.co/unsloth/Qwen3-14B-GGUF:Q6_K` (`format="json"`)
- **Multiquery generator**: Qwen3-4B-Instruct-2507 (`MQ_GENERATOR_*`)
- **Reranker**: BAAI/bge-reranker-v2-m3 (off by default; `k=10`, `top_n=5`)

## Dataset
- `data/eval_questions.py` — 32 items, v4 (27/07/26)
- Split: 17 simple + 15 complex; ES 18, EN 6, PT 4, CA 2, FR 2
- Accessors: `get_eval_items()`, `get_metadata()`, `get_questions()`
- Sources: PDF filenames or `geojson` / `varias entradas del geojson`

## Prompts
- Frozen in `data/prompts.json`: `prompt_zero_shot`, `prompt_one_shot`,
  `prompt_few_shot` — loaded via `src/prompts_loader.py`
- To change a prompt: edit `data/prompts.json` (then the notebooks pick it up)
- `PROMPT_SOURCE=langfuse` exists but the stack is off; default `local`

## Evaluation (phased ablation)
Sequential/fractional ablation over the 32-question dataset, ~50–60 combos
total instead of the 486-combo full factorial. Details: `docs/eval-strategy.md`.

| Phase | What varies | Combos |
|-------|-------------|--------|
| A | 3 embeddings × 6 retrieval strategies (LLM/prompt/temp frozen) | 18 |
| B | 3 LLM × 3 prompts × 3 temps (A winner frozen) | 27 |
| C | rerank on/off over A/B finalists | 4 |
| D | large models (14B/30B) on B finalists — **2×A100 candidate** | ≈4 |
| E | multiquery generator ablation (optional, skip if budget tight) | — |
| G | `{vector, hybrid_0.5} × {graph off, on}` — **context-only graph** | 4 |

- **No `graph_only` strategy exists** — the graph only appends RDF docs to the
  retrieval context (`data/biblio-graph/idearq-graph-instances-dedup-v3.nt`).
- Smoke mode (`--smoke` / `SMOKE_ONLY=True`): 3 questions, minutes per phase.

## Slurm rules (DRAGO)
1. **Keep `--mem` explicit** in every submission: the DRAGO defaults are
   small, and the starters rely on their own value (Weaviate 16G, Ollama 64G,
   eval 32-64G).
2. **No QOS derivation** — DRAGO has no `JobSubmitPlugins`, so `--time` does
   not select a partition or QOS. Always set `-p` explicitly and never pass
   `--qos` (the QOS names present are `normal`, `especial`, `build_long`; none
   is needed here).
3. **Partitions in use**: `generic` (15d) for phase and smoke jobs, `long`
   (30d) when a phase must outlive 15 days, `express` (10h) for the 8 h geo
   smoke, `gpu` for Ollama. There is **no `short`, `medium` or `viz`
   partition**: NLSAS submissions using those names fail on DRAGO.
4. **GPUs live only in `gpu`**: `gpu:a100:4` (2 nodes) and `gpu:h200:8`
   (8 nodes). Request with `#SBATCH --gres=gpu:a100:1` (or `gpu:h200:1`).
   `interactive` carries `gpu:l40:2` on a single node.
5. **No `CPUs = nodes × GPUs × 32` rule** on DRAGO — that was NLSAS's lua
   plugin. Arbitrary CPU counts are accepted (services use 4 CPU for Weaviate
   and 16 CPU for Ollama).
6. Monitor: `squeue -u $USER` (job disappears ⇒ finished), `sacct -j <id>`,
   logs under `$HOME/idearq-rag/logs/` for phase/smoke jobs and
   `$HOME/services/logs/` for the services.
7. **Account**: the association is `cchs` with no `GrpTRES` set, so the
   NLSAS-style account ceiling (`csic` cpu=6144 / gres/gpu=32) does not apply
   here. `PrivateData` was also a NLSAS restriction: check `squeue` normally.

## Workspace / Storage Convention (IMPORTANT)
DRAGO uses a **single tree**; the old Store/Lustre split does not exist here
(neither `/mnt/netapp1` nor `/mnt/lustre` is mounted).

- **Repo (code + data + results + docs)**: `/lustre/home/cchs/eaguayo/idearq-rag`
- **Python venv**: `/lustre/home/cchs/eaguayo/envs/idearq-rag`
- **Services state and logs**: `/lustre/home/cchs/eaguayo/services/{config,logs}`
- **Service install dirs**: `~/services/weaviate` (apptainer image) and
  `~/services/ollama` (binary + models)

Everything the jobs need is reachable from `$HOME`; nothing has to be copied
between two trees. The NLSAS rule *"store to save, lustre to run"* is retired:
keep persistence work out of `vectordb/` while Weaviate is up, and that is all.

## Critical Gotchas
1. **Exactly one Weaviate ever** — two instances on the same `vectordb`
   corrupt it. Phase jobs must NOT start Weaviate; only
   `deploy/slurm/rag-services-cpu.sbatch` (via `start_weaviate.sh`) does.
2. **`services.env` is the source of truth** for node/URLs/PIDs. If services
   restart on another node, consumers must re-read it (a smoke job that read
   it before the rewrite waits on a dead host and times out).
3. **Residual Weaviate remediation order**: `scancel` the owning job →
   `pkill -f weaviate` only on the services node with a stale
   `WEAVIATE_PID` → recheck ready endpoint. Never guess.
4. **Dataset tuples are 7 fields** — a missing comma glues the next string
   into the previous one (adjacent literal concatenation) and
   `get_eval_items()` throws `IndexError`. Item 19 had exactly this bug.
5. **GTE** requires `trust_remote_code=True`; **E5** uses the custom
   `E5InstructEmbeddings` class with prefixes.
6. **Phi-4-mini (Q8_0) may generate garbage** — prefer Llama-3.2-3B as
   fallback; Qwen3-4B can loop with long context — keep 10 docs.
7. **Chunking 800/50** — changing it requires a new collection
   (`src/config.py`); collections use the `_v2` suffix.
8. **Do NOT delete Weaviate collections** — all 7 were verified live on
   2026-12-02 through `/v1/schema`: `IdearqMiniLM_800_50_v2`,
   `IdearqGTE_800_50_v2`, `Idearqe5largeinstruct_800_50_v2`, `BgeE5`,
   `BgeE5Chunk1000Sim05`, `IdearqLinq`, `IdearqQwen3`. `vectordb/` is a
   complete copy, so moving nodes needs **no reindex**; check the schema
   rather than the directory listing, which does not show every class.
9. **All notebooks preserved** — do not delete any without confirmation.
10. **morph-kgc downgrades rdflib** 7.6.0 → 7.2.1 (compatible; `rdflib>=7`
    is declared in `requirements.txt` and installed in the venv).
11. **RAGAS v0.4.3**: `evaluate(dataset=...)`, scores in `result.scores[0]`.
12. **Langfuse v4.x imports**: `from langfuse.langchain import CallbackHandler`
    (not `from langfuse import`).
13. **Jupyter kernels** may hold a stale `OLLAMA_HOST` — restart the kernel
    (user action) after `services.env` changes.
14. **`run_fase.py` needs the venv python**
    (`$HOME/envs/idearq-rag/bin/python`; the system python lacks `dotenv`).
15. **Smoke runs from the single DRAGO tree** — cell 1 derives `PROJECT_ROOT`
    from the kernel cwd, and both the notebook and `src/` live in
    `$HOME/idearq-rag`, so the NLSAS "stale copy without `src`" failure cannot
    happen here. `scripts/smoke-notebook.sbatch` points at that notebook.
16. **Port 8080 is unusable on DRAGO** — a node-level agent holds it on every
    node (it answers `404 page not found`), so Weaviate binds 8090 instead and
    records `WEAVIATE_PORT` in `services.env`. Consumers must read
    `WEAVIATE_URL` from that file, never build `host:8080` by hand.

## SDD (Spec-Driven Development)
Gentle AI SDD is available for this project. Artifact store: **openspec**
(under this store copy).

- `openspec/config.yaml` — SDD config: project context, phase rules, strict
  TDD flag, testing capability.
- `.atl/skill-registry.md` — index of available skills by trigger and path.
- SDD phases: `init → explore → research → proposal → spec → design → tasks
  → apply → verify → sync → archive`.
- Launch with `/gentle-sdd-init` or `/gentle-sdd-continue`, or a
  natural-language request.
- **Testing capability:** no automated test runner yet (only
  `lda/scripts/smoke_test.py`). Strict TDD is disabled until a runner exists;
  verification is notebook- or manual-based.
- This store copy is **not a git repository**; delivery/PR policy does not
  apply here directly.
