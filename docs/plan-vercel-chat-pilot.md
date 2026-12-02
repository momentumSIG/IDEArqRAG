# Plan: pilot chat interface on Vercel

Deploy a password-protected chat that answers with the best configuration from
the complete grid analysis (`docs/analisis-grid-completo-20261122.md`). Vercel
hosts the interface only; the RAG runs on a VM with Docker.

Status: plan. Nothing here is deployed yet.

## 1. Configuration served

Source: `docs/analisis-grid-completo-20261122.md` §12 (recommended composite).

| Piece | Value | Evidence |
|---|---|---|
| Embedding | `Alibaba-NLP/gte-multilingual-base` (768 d, `trust_remote_code=True`) | `src/config.py`, EMBEDDINGS |
| Collection | `IdearqGTE_800_50_v2` (chunk 800/50, 516 MB on disk) | `src/config.py:39-50` |
| Retrieval | `geo_route`, falling back to vector search when Route B does not apply | §6, `scripts/run_bridge.py:350-395` |
| Retrieval sizes | k = 10, 5 chunks passed to the LLM | `src/config.py:119-124`, §14 |
| LLM | `hf.co/unsloth/Qwen3-4B-Instruct-2507-GGUF:Q8_0` (4.28 GB) | `src/config.py`, LLMS |
| Prompt | `prompt_one_shot` from `data/prompts.json` | §5: one_shot 0.389, zero_shot 0.382 (GTE) |
| Temperature | 0.5 | §12: temperature makes no measurable difference |
| Reranker, graph, multiquery | off | §3, §12 |

Expected quality, from the grid: hit@10 0.882 with `geo_route` (0.647 with
vector alone), answer_correctness around 0.39.

Caveats the analysis itself states, which the pilot must not hide:

- This exact composite (GTE + geo_route + Qwen + one_shot) has no measured row
  of its own; its parts were measured. The best measured cell uses `few_shot`,
  which §7 calls a hypothesis and §12 advises against for production.
- The RAGAS judge is the same GGUF family as the generator, so Qwen's lead over
  Llama-3.2-3B may be self-preference (§11.1, 5b).
- n = 34 questions and no significance test; differences under 5 points are
  not robust (§11.1, 1).
- Four questions (q21, q24, q25, q29) are never retrieved by any combination
  (§9). Geography outside the Route B rules falls back to vector search.

## 2. Architecture

```
browser
  |  HTTPS, shared pilot password
  v
Vercel: Next.js app (web/)
  - chat page
  - middleware: password gate (PILOT_PASSWORD)
  - route handler /api/ask  ---- server side only ----+
                                                      |  HTTPS + Bearer BACKEND_TOKEN
                                                      v
VM: docker compose (deploy/pilot/)
  - caddy      : TLS termination, only public port (443)
  - api        : FastAPI, POST /ask, GET /health  -> src/answer.py
  - weaviate   : 1.33.x, collection IdearqGTE_800_50_v2, not exposed
  - ollama     : Qwen3-4B-Instruct-2507 Q8_0, not exposed
```

Why not Vercel alone: a Vercel function cannot hold Weaviate (a persistent
process), GTE (about 600 MB, over the function bundle limit) or Qwen3-4B
(4.3 GB, multi-second inference). Why not DRAGO: compute nodes have no inbound
internet access, the services node changes on every job, and jobs end.

## 3. Work packages

### WP1. `src/answer.py`: one question end to end

No such function exists today outside notebooks; `scripts/probe_question.py`
covers Route B only and `scripts/run_bridge.py` is a grid runner.

- `answer(question: str) -> AnswerResult` with fields `answer`, `sources`
  (title, file, chunk text, score), `route` (`geo:<kind>` or `vector`),
  `latency_ms`.
- Retrieval: `geo_route.retrieve_filtered(...)`; on `None`, vector search on
  `IdearqGTE_800_50_v2`; keep the top 5 for the context.
- Generation: Ollama chat with `prompt_one_shot`, temperature 0.5, `num_predict`
  capped at 1024 (an uncapped answer took about 2 h once, see
  `scripts/eval-mrr-hit.sbatch`).
- Configuration only from environment variables (`WEAVIATE_URL`, `OLLAMA_URL`,
  `HF_HOME`), no hard-coded hosts.
- Tests (`tests/test_answer.py`, plain Python like `tests/test_geo_route.py`):
  geo question takes Route B, non-geo question falls back to vector, empty
  geo filter is reported and not silently replaced, context holds 5 chunks,
  generation is called with the frozen prompt and temperature. Weaviate and
  Ollama replaced by fakes.

Acceptance: on DRAGO, the 34 questions through `answer()` reproduce the grid
retrieval numbers for GTE + geo_route (hit@10 within 0.01 of 0.882).

### WP2. Backend service (`backend/`)

- FastAPI app: `POST /ask {"question": "..."}` returns the `AnswerResult`;
  `GET /health` checks Weaviate and Ollama.
- `Authorization: Bearer <BACKEND_TOKEN>` required on `/ask`; constant-time
  comparison; 401 otherwise.
- Question length limit (1000 characters), one concurrent generation (Ollama
  runs one model), request timeout 180 s, simple per-IP rate limit.
- Logs: question length, route, latency, status. No question text by default.

### WP3. Docker stack (`deploy/pilot/`)

- `docker-compose.yml` with `caddy`, `api`, `weaviate`, `ollama`.
- Weaviate pinned to **1.33.x**: the DRAGO data was written by 1.33.0. The
  existing `deploy/docker/docker-compose.yml` pins 1.32.4 and must not be reused
  as is.
- Only Caddy publishes a port. Weaviate, Ollama and the API stay on the internal
  network.
- Model and embedding weights baked into volumes on first start, not downloaded
  per request.

### WP4. Data migration

Copy only `IdearqGTE_800_50_v2`, not the whole 3.5 GB `vectordb/`.

- `scripts/export_collection.py`: cursor over the collection on DRAGO, writes
  objects with properties and vectors to JSONL.
- `scripts/import_collection.py`: recreates the collection with the same
  schema on the VM and batch-imports with the stored vectors (no re-embedding).
- Check: object count identical on both sides; five fixed probe queries return
  the same top 5 ids on both sides.

### WP5. Web app on Vercel (`web/`)

- Next.js chat page: question box, answer, collapsible sources with file names,
  and the route that was used. A visible line states that this is a research
  pilot built on small models and can be wrong.
- `middleware.ts`: password gate with `PILOT_PASSWORD`, signed cookie.
- `app/api/ask/route.ts`: forwards to `BACKEND_URL` with `BACKEND_TOKEN`. The
  token never reaches the browser.
- Vercel project environment variables: `BACKEND_URL`, `BACKEND_TOKEN`,
  `PILOT_PASSWORD`, `PILOT_COOKIE_SECRET`. None of them in the repository.

### WP6. Deploy and pilot

1. VM: `docker compose up`, `/health` green, the 34-question check from WP1
   against the VM.
2. Vercel: `vercel deploy` (preview) with the four variables; manual run of
   five questions (two geo, two thematic, one out of corpus).
3. `vercel deploy --prod` only after step 2 passes.

## 4. VM sizing

| Option | Specification | Expected answer time |
|---|---|---|
| CPU only | 8 vCPU, 32 GB RAM, 40 GB disk | 30-90 s per answer (Qwen3-4B Q8 on CPU) |
| Small GPU | 1x T4 or L4, 8 vCPU, 32 GB RAM, 40 GB disk | a few seconds |

RAM budget: Qwen3-4B Q8 about 5 GB, GTE about 1.5 GB in memory, Weaviate with
the GTE collection about 2-3 GB, plus the API.

## 5. Secrets

- Vercel deploys use a token in the `VERCEL_TOKEN` environment variable of the
  deploying shell or `vercel login`; never a command-line argument, file or
  commit.
- `BACKEND_TOKEN` and `PILOT_PASSWORD` are generated randomly, stored only in
  the Vercel project and the VM `.env` (git-ignored).

## 6. Risks

| Risk | Mitigation |
|---|---|
| Unmeasured exact composite | WP1 acceptance re-measures retrieval; answer quality reported as "pilot", not as a result |
| Copyrighted article text shown in sources | password gate; show short chunks and file names, not whole documents |
| CPU latency too high for a chat | streaming the answer; or the GPU option |
| Qwen3-4B looping on long context | 5-chunk context and `num_predict` cap |
| Backend abuse | bearer token, rate limit, password gate |
| Weaviate version mismatch | pin 1.33.x; import by export/import, not by copying data files |

## 7. Open decisions

1. Who provides the VM and pays for it, CPU or GPU.
2. Domain for the backend certificate (Caddy needs a DNS name).
3. Whether the pilot keeps question logs for later evaluation; the default is
   no question text.
