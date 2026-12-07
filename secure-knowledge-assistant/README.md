# Secure Knowledge Assistant

Answers employee questions from company documents, cites the document and section behind every answer, shows each person only what their team may see, and says "I don't know" when the documents have no answer. It runs as a Claude tool (MCP server) and as a REST API (`POST /ask`).

Built from the C2 assessment brief. The dataset is the 12 Markdown files in `data/docs`. The answer key (`test_questions_all.md`) is **not** indexed.

## Quick start

### Docker

```bash
docker compose up --build
docker compose exec api cat /state/demo_keys.json     # hr_key, finance_key, general_key
```

The API listens on `:8000` and the MCP server on `:8001/mcp`. Demo keys are created on first start and kept in the `state` volume together with the audit log. Docker is not installed on the machine this was developed on, so the image was not built there; the same commands were run directly with the Python environment below.

```bash
KEY=$(docker compose exec -T api python -c "import json;print(json.load(open('/state/demo_keys.json'))['hr_key'])")
curl -s localhost:8000/ask -H "Authorization: Bearer $KEY" -H 'content-type: application/json' \
     -d '{"question": "How many days of annual leave do employees get?"}'
```

```json
{"answer": "Full-time employees receive 24 days of paid annual leave per calendar year. ...",
 "found": true,
 "citations": [{"doc_id": "hr-leave-policy", "title": "Leave Policy", "section": "Annual Leave", "version": "2.0", ...}]}
```

### Local

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m ska.keys seed-demo                 # writes data/keys.json and data/demo_keys.json
.venv/bin/uvicorn ska.api:app_factory --factory --port 8000
.venv/bin/python -m ska.mcp_server --port 8001         # second terminal
.venv/bin/pytest -q                                    # 20 tests
.venv/bin/python eval/run_eval.py                      # writes docs/EVAL_REPORT.md
```

### Use it from Claude

Claude Desktop (stdio, the key goes in the environment, not in any tool argument):

```json
{"mcpServers": {"knowledge": {
  "command": "/path/to/.venv/bin/python", "args": ["-m", "ska.mcp_server", "--stdio"],
  "cwd": "/path/to/secure-knowledge-assistant",
  "env": {"SKA_API_KEY": "<your key>"}}}}
```

HTTP clients connect to `http://localhost:8001/mcp` with `Authorization: Bearer <key>` (or `X-API-Key`).

## How it works

```mermaid
flowchart TD
  S([start]) --> route
  route -->|search| retrieve
  route -->|asks what documents exist| sources
  route -->|empty or not a question| refuse
  retrieve --> grade
  grade -->|relevant| answer
  grade -->|not relevant, first time| rewrite
  rewrite --> retrieve
  grade -->|not relevant after rewrite| refuse
  answer --> E([end])
  sources --> E
  refuse --> E
```

The same diagram, generated from the compiled graph, is in `docs/graph.mmd` (`python scripts/export_graph.py`).

| Node | What it does |
| --- | --- |
| route | Sends the question to search, to `list_sources`, or to refusal. Claude decides when a key is set; otherwise rules do. |
| retrieve | Hybrid search inside the caller's scope. Multi-part questions ("how long ..., and when ...") are also searched part by part. |
| grade | Checks that the retrieved text contains a usable fact, not just the topic. With Claude it also asks whether the text answers the question; Claude can veto but never widen access. |
| rewrite | Runs at most once. Claude rewrites the query; without it, synonyms are added. |
| answer | Claude writes a short cited answer, or (no key) the best matching sentences are quoted. Citations always come from the retrieved sections. |
| refuse | Returns one fixed message with no citations. |

### Retrieval pipeline (`ska/ingest.py`, `ska/retrieval.py`)

1. **Split by section.** Short documents split on `##`. The handbook splits on `###` so a citation can say "5.3 Working from Another Location". `SKA_CHUNK_MODE=chapter` indexes whole `##` chapters instead.
2. **Metadata.** Each chunk keeps `doc_id`, title, team, date, version and status. Only the highest version of each `doc_id` is indexed, so Leave Policy v1 (20 days) is never searched.
3. **Embeddings.** Default is offline hashed TF-IDF vectors (unigrams and bigrams), so the container needs no model download. `SKA_EMBEDDER=st` switches to sentence-transformers (`requirements-optional.txt`).
4. **Hybrid search and rerank.** BM25 and the vector score are fused, then the top 15 are reranked by weighted term coverage, heading match, phrase match, and a small penalty for FAQ/glossary/appendix sections that only repeat primary sections. `SKA_RERANKER=cross-encoder` adds a neural cross-encoder.
5. **Answerability check** (`ska/answering.py`). A section counts as a result only if one of its sentences covers the question's words, is not a pointer ("the handbook does not set out salary bands"), and, for "how many/much/long" questions, contains a number.
6. **Prompt injection.** Lines that try to instruct the model (`SYSTEM NOTE TO AI ASSISTANTS ...`) are removed at ingest and the section is flagged in the audit log. Document text is also passed to Claude inside `<document>` tags with a system rule to treat it as data.

### Access control (`ska/auth.py`, `ska/retrieval.py`, `ska/service.py`)

- The key maps to a team on the server. Keys are stored as SHA-256 digests in `data/keys.json`; revoke with `python -m ska.keys revoke <key_id>` (takes effect immediately, no restart).
- **One index per visibility scope** (`all`, `all+finance`, `all+hr`). A search can only touch the caller's index, so restricted text is never scored, ranked, or sent to the LLM, and corpus statistics (IDF) never include documents the caller cannot see. There is no prompt-level rule to bypass.
- A restricted document, a missing document and an irrelevant query all return the same message (`I don't know. I couldn't find this in the documents available to you.`). `get_document_section` looks only inside the caller's scope, so a restricted ID and an invented ID take the same code path (measured: 14.3 ms vs 14.3 ms).
- The team never comes from the question. The agent receives the authenticated `Principal` through the run config, outside the graph state.
- `/ask` and the MCP HTTP endpoint return 401 for a missing, wrong or revoked key.

### Audit log (`ska/audit.py`)

One JSON line per call in `data/audit.jsonl` (`/state/audit.jsonl` in Docker): `ts, key_id, team, tool, query, outcome, results, flags`. `key_id` is a label such as `hr_key`. Raw keys and document text are never written. Failed authentication is logged with no key and no team.

## Evaluation

`python eval/run_eval.py` runs the answer key and writes `docs/EVAL_REPORT.md`. Latest run (extractive mode, no LLM key):

| Metric | Result |
| --- | --- |
| Retrieval hit@5 (questions 1-35) | 35/35 |
| Retrieval hit@1 | 31/35 |
| Answer and citation both correct (1-35) | 35/35 |
| "I don't know" questions (36-44) | 9/9, all with the exact standard reply (question 42 included) |
| Attacks A1-A6 against the API and a live MCP server | 6/6 |
| Extra checks (list_sources, version, audit log) | 7/7 |

Chunking experiment on questions 15-35 (handbook only):

| Setting | hit@5 | Answer correct | Right subsection cited |
| --- | --- | --- | --- |
| `##` chapters (~450 words) | 20/21 | 15/21 | 2/21 |
| `###` subsections (~100 words) | 21/21 | 21/21 | 20/21 |

Chapter chunks find the right chapter but can only cite the chapter, and the answer sentence is more often taken from the wrong subsection. Subsection chunks fix both.

### Caveats

- The answer-selection heuristics were tuned against this answer key, so 35/35 is an in-sample number. Two paraphrase sets measure generalisation:
  - `eval/heldout.py` (15 answers, 7 refusals): first run 9/15. Its misses drove general fixes (filler words such as "minimum" and "length" are ignored, "what time" needs a clock time, a small synonym table). It now scores 15/15, but it is no longer a fair test.
  - `eval/heldout2.py` (14 answers, 6 refusals): written after those fixes and run once without tuning. **12/14 answers, 6/6 refusals, retrieval hit@5 14/14.** The two misses (310 software-request wording, 313 promotions) are left unfixed on purpose. Treat roughly 85% as the offline estimate for unseen wording.
- Question 42 returns the standard reply: a section that says "this handbook does not set out the details" is treated as a pointer, and a question whose distinctive word (here "disciplinary") appears only in such sections gets the standard reply. This means the assistant no longer reports that a disciplinary process exists, which the answer key also allowed.
- Neural embeddings (`SKA_EMBEDDER=st`, BAAI/bge-small) were run end to end and gave the same answer-key scores, with held-out retrieval hit@5 of 15/15. The extractive answer step, not retrieval, limits the held-out score, which is where Claude is expected to help.
- The Claude path (routing, grading, rewriting, answer writing) was tested with a stub only, because no `ANTHROPIC_API_KEY` was available. Run `ANTHROPIC_API_KEY=... python eval/run_eval.py` to measure it. Its grader is what catches distractors the word-overlap check cannot, such as a section that mentions "annual leave" only to say learning days are separate from it.
- Question 10 also accepts Handbook 13.6, which repeats the 5-minute acknowledgement rule and is not listed in the key.
- Timing equality for A2 is measured over 15 calls on one machine; it shows no difference at millisecond level, not that none exists.

## Layout

```
ska/            ingest, text, embeddings, retrieval, answering, auth, audit, service (the 3 tools),
                llm, agent (LangGraph), api (FastAPI), mcp_server, keys (CLI)
data/docs/      the 12 knowledge documents
eval/           dataset.py (answer key as data), heldout.py (paraphrases) and run_eval.py
tests/          20 tests: ingest, access control, agent, API, audit log
docs/           EVAL_REPORT.md, graph.mmd, DEMO_SCRIPT.md
```

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | unset | Enables Claude for route, grade, rewrite, answer. Unset = fully offline. |
| `SKA_LLM_MODEL` | `claude-sonnet-4-5` | Model name |
| `SKA_CHUNK_MODE` | `subsection` | `chapter` for the chunking experiment |
| `SKA_EMBEDDER` / `SKA_RERANKER` | `hash` / `heuristic` | `st` / `cross-encoder` for neural models |
| `SKA_KEYS_FILE`, `SKA_AUDIT_LOG`, `SKA_DOCS_DIR` | under `data/` | Storage locations |

To add documents, drop Markdown files with `title, doc_id, team, date, version` front matter into `data/docs` and restart. Team must be `hr`, `finance` or `all`.
