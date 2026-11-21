
# 🔗  Engineering Change Impact Analysis with Knowledge Graphs and Agentic LLMs

This repository contains the implementation and resources for our developed Framework **LLM4CIA** to **automated Engineering Change (EC) propagation** and **Change Impact Analysis** in Industry 4.0 environments.


## 📄 Overview

Engineering changes often propagate across multiple engineering disciplines and heterogeneous tools, making manual impact analysis time-consuming and error-prone. This work combines a **semantic Knowledge Graph (KG)** with **agentic Large Language Models (LLMs)** to automate engineering change management.

The proposed framework:

- 🧠 Uses a **Knowledge Graph** to represent semantic relationships between engineering artifacts.
- 🔍 Performs **automated change impact analysis** and identifies affected artifacts.
- 🤖 Uses **agentic LLMs** for semantic reasoning and decision-making.
- 🔄 Supports **automatic propagation and implementation of validated changes**.
- 🔗 Enables a **closed-loop engineering change workflow** across an integrated engineering toolchain.
- 🏭 Is validated through a **Factory-X** use case.

## Project documentation

- [Research paper in Markdown](docs/LLM4CIA_PAPER.md): full text, tables,
  algorithm, figures, and references from the supplied PDF.
- [Project context](docs/PROJECT_CONTEXT.md): architecture, terminology,
  evaluation scope, and the distinction between the paper and current code.
- [Initial code review](docs/CODE_REVIEW.md): prioritized findings and validation.

The supplied paper has unfinished evaluation and results sections; the current
repository implements CIA output and does not yet apply engineering changes to
external tools.

Graphify is configured for Codex in this repository. Its local code graph is at
`graphify-out/graph.json`, with an interactive view in `graphify-out/graph.html`.
Use `graphify explain "run_llm4cia"` to explore the workflow and
`graphify update .` after code changes. The graph indexes code; use the Markdown
paper and context above for research details.

## Run locally

Python 3.11 or newer is required. The verified dependency snapshot is in
`requirements.lock`; the package and development dependencies are declared in
`pyproject.toml`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
.\.venv\Scripts\python.exe LLM4CIAN.py
```

Open [the local interface](http://localhost:1992). Settings load from `.env`,
then `.env.local`, then process environment variables. Real credentials belong
in the ignored `.env.local` file. Keep one provider key per service:
`OPENAI_API_KEY` and `KICONNECT_API_KEY`. Select the provider and model in the UI
or set `DEFAULT_PROVIDER`, `OPENAI_MODEL`, and `KICONNECT_MODEL` in the environment.
Keys are never sent to the browser. A key that was previously committed must be
rotated at its provider; moving it to an env file does not revoke it.

The example configuration uses the union of `AML.ttl`, `EC.ttl`, and
`KG_links.ttl` locally through RDFLib. Set `GRAPH_FILES` empty to query the
configured `GRAPHDB_ENDPOINT` instead. Neither mode modifies the graph or
applies engineering changes.
Local model-generated queries use Oxigraph in an isolated worker with a real
deadline; RDFLib handles fixture loading and short deterministic source queries.

Change numbers are one-based and use explicit AAS list indices: user number
`N` selects `aas:index N-1`. Use the optional change-number input for an explicit
selection, or ask in natural language (for example, "analyze changes 2 and 6").
The available-changes button shows source metadata. A change-list URI can
disambiguate multiple lists. Missing/ambiguous indices and references produce
an explicit error or incomplete result rather than a guessed mapping.

Graph evidence and row references are hidden in the browser and `/analyze`
responses by default. Set `SHOW_EVIDENCE_DETAILS=true` in `.env.local` and
restart the app to include them. Use `false` to hide them again. The compact
response skips formatting raw graph rows locally. Both modes use the same
model calls and evidence checks and show the generated SPARQL and analysis.

## Tests and architecture

```powershell
.\.venv\Scripts\python.exe -m pytest --basetemp=tmp/pytest --cov=llm4cia --cov-report=term-missing
node --check llm4cia/static/app.js
.\.venv\Scripts\python.exe -m pip check
```

The default test suite uses injected model responses, in-memory graphs, and the
real checked-in Turtle fixtures. It makes no live provider calls. An explicit
live run is available separately:

```powershell
.\.venv\Scripts\python.exe scripts/run_analysis.py --provider openai --model gpt-6-sol --changes 1,3 --request "Analyze the selected engineering changes" --output tmp/live-analysis.json
```

`LLM4CIAN.py` is now a launcher. The `llm4cia` package separates configuration
and provider selection, SPARQL validation/graph access, AAS record resolution,
evidence validation, agent roles, orchestration, presentation, and Flask routes.
Templates and browser assets are separate from Python. Each run owns its
evidence and agent state. See [implementation and paper alignment](docs/IMPLEMENTATION_ALIGNMENT.md)
for diagnosis, source-data limitations, and the distinction between regression
tests and scientific evaluation.

## Frozen scenario evaluation

The 48 upstream inputs are versioned in `evaluation/scenarios.json`: 40
development cases and eight reserved final cases. Read
[the protocol](evaluation/PROTOCOL.md) before opening final cases. The workbook
contains task descriptions, without expert expected impacts. The development
[source review](evaluation/development-source-review.json) records input
contradictions and missing or ambiguous source data separately from software
failures. Do not silently correct the frozen inputs.

Run offline development checks first:

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_scenarios.py
```

After offline checks, `--live --cases EC01,EC05,EC48` explicitly enables a small
development probe. The runner keeps `gpt-6-sol`, disables result caching and
provider retries, and blocks reviewed input contradictions. It retains every
attempt under `tmp/scenario-evaluation`, including failed requests. Successful
identical measured runs can be resumed without another model call; resumed
results are identified as reused rather than fresh measurements.

A shared persistent `tmp/scenario-evaluation/budget.json` enforces the user's
USD 10 total evaluation limit across batches and final testing. Before each
actual inference request, the runner uses the free exact Responses input-token
counter and reserves a conservative charge including the output cap. Unknown
usage retains its reservation and stops further inference. Recorded token
charges are conservative upper bounds at the documented rates, not invoices.
Do not delete or replace the ledger to restart spending.

The default message guard remains 300,000 characters. The current benchmark
configuration uses `--max-input-characters 500000` so larger composite cases can
retain their complete evidence, together with the same hard USD 10 ledger.
Character sizes describe context volume; they are not billed-token estimates.

Final cases require an explicit implementation/configuration freeze and a
matching `--frozen-run` identity. Run them only after development is complete;
an explicit freeze does not establish quality. Passing source, coverage and
citation checks does not measure engineering impact accuracy.

## Cost controls

OpenAI remains `gpt-6-sol` for every inference role. Model evidence uses a
reversible named typed rows with abbreviated URI namespaces; complete raw facts and `Qn:Rn`
citations remain available for display and validation. Short role-specific
prompts replace repeated reference examples. The query specialist can look up
bounded sections of the complete local ontology for unusual vocabulary;
schema text is not graph evidence.

Resolved targets use standard read-only queries for direct facts, attributes,
typed hierarchy and two-link interface paths without model planning/query
generation. Missing requirements and failed standard retrievals retain the
agent fallback. Two links are an initial retrieval scope, not a claim that all
propagation ends there. Set `STANDARD_RETRIEVAL=false` for agent-planned initial
retrieval when reproducing that experimental configuration.

`MAX_MODEL_CALLS=16` bounds actual model steps, including retries/tool follow-ups;
`MAX_OUTPUT_TOKENS=8000` caps each response, including reasoning where applicable.
`MAX_INPUT_CHARACTERS=300000` guards message content before each call, including
tool history. It excludes hidden/transport/schema overhead and is not a token
or monetary estimate. Reaching a limit yields an explicit incomplete outcome.
Provider usage is recorded per actual call; unavailable counts remain unknown.
Reasoning/cache detail counts are subsets, not extra output/input tokens.

The process-local cache stores only complete, reviewed analyses. Its identity
covers graph contents, selected records, exact request, provider/model,
credential scope, configuration and code/prompts. Graph changes invalidate reuse
even when triple counts stay equal. Remote graphs without a trustworthy revision
token are uncached. Concurrent identical requests share one analysis; cache hits
report zero new model calls. The default cache holds 8 results for 900 seconds;
set `ANALYSIS_CACHE_SIZE=0` to disable it. No raw credentials or results are
written to a persistent cache.





## 📬 Contact

For questions, collaboration, or further information, feel free to contact us:

- **Hesam Rezaee Ahvanouee**  
  Ruhr-University Bochum, Chair of Automation  
  📧 [hesam.rezaeeahvanouee@rub.de](mailto:hesam.rezaeeahvanouee@rub.de)




