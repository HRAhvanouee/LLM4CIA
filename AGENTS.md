# LLM4CIA project context

Read `docs/PROJECT_CONTEXT.md` before substantive project work. Use
`docs/LLM4CIA_PAPER.md` as the searchable, detailed Markdown version of the
research paper; consult `LLM4CIA.pdf` for source layout or transcription checks.
The paper describes intended architecture. Check the Python implementation
before claiming a capability is already implemented. In particular, the paper
has unfinished evaluation/results sections and the repository currently returns
CIA results without applying engineering changes to external tools.

`docs/CODE_REVIEW.md` records the initial review and its validation limits.
Never copy the committed API credential into documentation, logs, graph labels,
or examples, and do not use it to contact a provider during routine inspection.

Run the offline suite with `.venv/Scripts/python.exe -m pytest
--basetemp=tmp/pytest --cov=llm4cia --cov-report=term-missing`. Live inference is
separate from the offline suite. Use provider-specific keys from the ignored
env file; OpenAI currently defaults to `gpt-6-sol` through Responses API.
Preserve deterministic numbered AAS selection and exact selected-record
coverage. Do not infer list order from RDF serialization or array iteration.
Use bounded local execution for model-generated SPARQL; arbitrary RDFLib
queries must not leave uncancellable background threads running.

Cost controls keep `gpt-6-sol`: preserve readable named RDF bindings and actual
literal values when compacting URI namespaces. Integer term dictionaries and
column vectors failed live interpretation despite reversible software encoding.
Keep strict citation/scope/source validation, operation-specific state requirements
and explicit incomplete outcomes. Report actual usage; character savings are
not measured dollar savings. See `docs/VERIFICATION.md` for the accepted run.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
