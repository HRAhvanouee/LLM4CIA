# LLM4CIA

LLM4CIA is a research implementation for engineering change impact analysis.
It uses a knowledge graph and specialized language-model agents to identify
affected engineering assets, trace dependencies, and report evidence gaps.
The application reads RDF and returns an analysis for engineering review.
Automatic application of validated changes is a direction described in the
manuscript.

## Quick start

Use Python 3.11 or later. From the repository root, create a virtual
environment, install the package, and copy the example configuration.

```sh
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
cp -n .env.example .env.local
.venv/bin/python -m llm4cia
```

On Windows PowerShell, use `.\.venv\Scripts\python.exe` as the interpreter
and copy the configuration with
`if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }`.
Open [the local application](http://127.0.0.1:1992).

The installed `llm4cia` command also starts the web application. Pass
`--config-dir PATH` to load configuration from another directory or
`--port PORT` to change the local port. For a pinned Python 3.13 environment,
install `requirements.lock` before installing the package with `--no-deps`.

## Configure and run an analysis

Settings load from `.env`, then `.env.local`, then environment variables.
Set a credential for the provider you want to use in `.env.local` and select
that provider and model in the interface. The example uses `OPENAI_API_KEY`
for OpenAI and `KICONNECT_API_KEY` for KI:connect.

- The example loads the three checked-in Turtle graphs. To use a remote
  repository, clear `GRAPH_FILES` and set `GRAPHDB_ENDPOINT`.
- Change numbers are one-based and use explicit AAS list indices. For
  example, `1, 3` selects records with `aas:index` values 0 and 2. The change
  catalog shows available numbers and list URIs.
- Graph rows and row references are hidden in the browser and the
  `/analyze` response by default. Set `SHOW_EVIDENCE_DETAILS=true` and restart
  to show them. The analysis uses internal evidence validation in both modes.

The browser displays the selected changes, generated SPARQL, impact analysis,
completeness state, and provider-reported usage. For a command-line analysis,
run `python scripts/run_analysis.py --help`.

## Repository layout

| Path | Contents |
| --- | --- |
| `llm4cia/` | Analysis, AAS record selection, evidence validation, graph access, and provider integration |
| `llm4cia/web/` | Flask routes, templates, browser JavaScript, and styles |
| `scripts/` | Command-line analysis and scenario evaluation |
| `tests/` | Offline software regression and integration tests |
| `evaluation/` | Scenario manifest, evaluation protocol, and results summaries |
| `docs/` | Architecture, data guide, manuscript, and figures |

The [data guide](docs/datasets.md) describes the checked-in graph and scenario
files. The [architecture guide](docs/architecture.md) describes the request
flow and the evidence and execution limits.

## Verify the software

```sh
python -m pytest --cov=llm4cia --cov-report=term-missing
node --check llm4cia/web/static/app.js
python -m pip check
```

The suite uses synthetic model responses, local data, and the checked-in
Turtle fixtures. A provider account or GraphDB instance is unnecessary for
these checks.

## Scenario evaluation

The [protocol](evaluation/PROTOCOL.md) defines 40 development cases and eight
reserved final cases. The [results](evaluation/RESULTS.md) record the
completed evaluation and its scope. The reserved cases have already been
used and a new independent evaluation needs a new holdout set.

Run the offline scenario preflight with
`python scripts/evaluate_scenarios.py`. The workbook supplies input
descriptions and author attribution. The reported checks cover source,
coverage, and citations. Expert impact annotations are needed to measure
engineering accuracy.

## Architecture benchmark

[Interactive results dashboard](https://darvishiyan.github.io/llm4cia-benchmark/) ·
[Benchmark report (PDF)](docs/LLM4CIA-benchmark.pdf)

The benchmark compares Direct LLM, Single agent, and Multi-agent workflows with
and without access to the AutomationML knowledge graph. All six configurations
used `gpt-6-sol` and evaluated the same 48 engineering-change scenarios. All
288 runs reached inference and issued 891 model requests. Of those runs, 165
had an endpoint score, 110 returned answers without an eligible reference,
and 13 ended in an execution error.

The table uses the same 20 scenarios with scores in all six configurations.

| Workflow | Endpoint F1 without KG | Endpoint F1 with KG | Target accuracy without KG | Target accuracy with KG |
| --- | ---: | ---: | ---: | ---: |
| Direct LLM | 35.0% | 73.9% | 0% | 70% |
| Single agent | 35.0% | 90.5% | 0% | 80% |
| Multi-agent | 35.0% | 80.5% | 0% | 80% |

Endpoint F1 measures recovery of assets one or two links away in the pre-change
AutomationML model. Target accuracy requires the full set of changed assets.
Evaluating downstream engineering consequences requires independently validated
reference impacts.

The [benchmark suite branch](https://github.com/HRAhvanouee/LLM4CIA/blob/benchmark/evaluation-suite/benchmark/README.md)
contains the runner, scoring code, and report interface for the original
10-scenario development experiments and the separate synthetic pilot. The
dashboard and PDF report summarize the expanded 48-scenario benchmark.

## Manuscript and contact

*Agentic LLM-Driven Engineering Change Impact Analysis across Engineering
Toolchains Using Semantic Knowledge Graphs*, by Hesam Rezaee Ahvanouee,
Sina Namaki Araghi, Marcel Auer, Mohammad Hossein Rimaz, Mike Barth, and
Alexander Fay. [Manuscript PDF](docs/LLM4CIA.pdf) ·
[Markdown reading copy](docs/LLM4CIA_PAPER.md)

For research questions or queries about reuse of the code, manuscript, or
dataset, contact [Hesam Rezaee Ahvanouee](mailto:hesam.rezaeeahvanouee@rub.de)
at the Ruhr University Bochum Chair of Automation.
