# Plan: pilot chat interface on Vercel

Deploy a password-protected chat, reachable by people outside the cluster
through a link, that answers with the best configuration from the complete grid
analysis (`docs/analisis-grid-completo-20261122.md`). Vercel hosts the interface;
the RAG keeps running on DRAGO's GPUs; an Upstash Redis queue connects them.

Status: plan. Nothing here is deployed yet.

## 1. Configuration served

Source: `docs/analisis-grid-completo-20261122.md` §12 (recommended composite).

| Piece | Value | Evidence |
|---|---|---|
| Embedding | `Alibaba-NLP/gte-multilingual-base` (768 d, `trust_remote_code=True`) | `src/config.py`, EMBEDDINGS |
| Collection | `IdearqGTE_800_50_v2` (chunk 800/50) | `src/config.py:39-50` |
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

## 2. Network constraint and architecture

Checked on 2026-12-02 from the DRAGO login node:

- Only private addresses (`10.5.32.15`, `10.5.24.15`); the DNS name resolves to
  a NAT64 address (`64:ff9b::a05:200f`). Nothing on the internet can open a
  connection to DRAGO.
- Outbound HTTPS works (`vercel.com` 200, `api.cloudflare.com` 301).

So DRAGO cannot be called, but it can call out. Both sides meet in a queue that
each one reaches over outbound HTTPS:

```
browser
  |  HTTPS, shared pilot password
  v
Vercel: Next.js app (web/)
  - chat page, password gate (middleware)
  - POST /api/ask      -> LPUSH job to Upstash, return job id
  - GET  /api/answer/id -> read result from Upstash
         |
         v
Upstash Redis (hosted, free tier, REST over HTTPS)
  queue   pilot:jobs           (list)
  results pilot:result:<id>    (string, expires after 1 h)
  beat    pilot:worker:heartbeat (string, expires after 30 s)
         ^
         |  outbound HTTPS only
DRAGO Slurm job (deploy/slurm/rag-pilot-worker.sbatch)
  - worker: BRPOP pilot:jobs -> answer() -> SET pilot:result:<id>
  - uses the running Weaviate (services.env, port 8090) and Ollama
```

Why not a tunnel (cloudflared, Tailscale Funnel): it publishes a cluster
service on the internet and would need written approval from CESGA/CSIC. The
queue only uses outbound HTTPS, the same traffic as downloading model weights.

Why not Streamlit: it needs a long-running Python process, which Vercel does
not run; hosted anywhere else it still cannot call DRAGO and would need the same
queue. Streamlit on DRAGO behind an SSH tunnel only serves people with DRAGO
accounts, and the pilot is for people outside the cluster.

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
  geo question takes Route B, non-geo question falls back to vector, empty geo
  filter is reported and not silently replaced, context holds 5 chunks,
  generation is called with the frozen prompt and temperature. Weaviate and
  Ollama replaced by fakes.

Acceptance: on DRAGO, the 34 questions through `answer()` reproduce the grid
retrieval numbers for GTE + geo_route (hit@10 within 0.01 of 0.882).

### WP2. Queue worker (`src/pilot_worker.py`)

- Loop: blocking pop on `pilot:jobs` (timeout 20 s), run `answer()`, write
  `pilot:result:<id>` as JSON with a 1 h expiry; on error write
  `{"error": "..."}` instead of leaving the job unanswered.
- Heartbeat: `SET pilot:worker:heartbeat <timestamp> EX 30` every 10 s, so the
  interface can say "backend offline" instead of waiting forever.
- One job at a time (Ollama serves one model); jobs older than 5 minutes are
  dropped with an explicit "expired" result.
- Credentials from `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN`
  in a git-ignored env file on DRAGO.
- Tests with a fake queue: result written, error written, expired job
  rejected, heartbeat refreshed.

### WP3. Slurm job (`deploy/slurm/rag-pilot-worker.sbatch`)

- Starts the worker only; Weaviate and Ollama keep their own jobs
  (`rag-services-cpu.sbatch`, `rag-ollama.sbatch` or `rag-ollama-cpu.sbatch`)
  and are found through `~/services/config/services.env`.
- Refuses to start when a worker heartbeat is already fresh (one worker).
- Explicit `--mem`, `-p generic`, 7-day limit.

### WP4. Web app on Vercel (`web/`)

- Next.js chat page: question box, answer, collapsible sources with file names,
  the route used, and a visible line stating that this is a research pilot on
  small models and can be wrong.
- `middleware.ts`: password gate with `PILOT_PASSWORD`, signed cookie.
- `POST /api/ask`: validate length (1000 characters), per-IP rate limit, push
  the job, return its id. `GET /api/answer/[id]`: return the result or
  "pending"; the page polls every 2 s.
- If the heartbeat is missing, the page shows "backend offline" and does not
  enqueue.
- Vercel project environment variables: `UPSTASH_REDIS_REST_URL`,
  `UPSTASH_REDIS_REST_TOKEN`, `PILOT_PASSWORD`, `PILOT_COOKIE_SECRET`.
  None of them in the repository.

### WP5. Deploy and pilot

1. DRAGO: services up, worker job up, heartbeat visible in Upstash.
2. The 34-question check from WP1 through the queue.
3. Vercel: `vercel deploy` (preview); manual run of five questions (two geo,
   two thematic, one out of corpus); then `vercel deploy --prod`.

## 4. Availability

The pilot answers only while three DRAGO jobs run: Weaviate, Ollama and the
worker.

- On 2026-12-02 every A100 and H200 was allocated and a GPU job was given a
  start time one week away. The `gpu` partition also ends jobs after 7 days.
- Fallback: Ollama on CPU (`rag-ollama-cpu.sbatch`, `-p generic`, starts in
  seconds) at 30-90 s per answer, acceptable for a pilot with few users.
- Jobs must be resubmitted weekly; the "backend offline" state makes gaps
  visible to users.

## 5. Secrets

- Vercel deploys use a token in the `VERCEL_TOKEN` environment variable of the
  deploying shell or `vercel login`; never a command-line argument, file or
  commit.
- Upstash credentials, `PILOT_PASSWORD` and `PILOT_COOKIE_SECRET` live only in
  the Vercel project settings and in a git-ignored env file on DRAGO.

## 6. Risks

| Risk | Mitigation |
|---|---|
| Unmeasured exact composite | WP1 acceptance re-measures retrieval; answer quality reported as "pilot", not as a result |
| Copyrighted article text shown in sources | password gate; short chunks and file names, not whole documents |
| GPU not available | CPU Ollama fallback; "backend offline" state |
| Qwen3-4B looping on long context | 5-chunk context and `num_predict` cap |
| Abuse of the link | password gate, rate limit, length limit, single worker |
| Questions stored in a third-party queue | results expire after 1 h; no question logs by default |

## 7. Open decisions

1. Whether the pilot keeps question logs for later evaluation; the default is
   no question text.
2. GPU or CPU Ollama for the pilot window.
