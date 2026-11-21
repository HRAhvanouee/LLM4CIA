# RDF data and scenario fixtures

## Local example graph

The example configuration loads three Turtle files from the repository root.

| File | Role |
| --- | --- |
| [AML.ttl](../AML.ttl) | AutomationML engineering model |
| [EC.ttl](../EC.ttl) | AAS records for the local engineering change example |
| [KG_links.ttl](../KG_links.ttl) | Links between the engineering and change models |

## Evaluation inputs

The [scenario directory](../RDF-based%20EC%20Senarios/) contains 48 upstream
Turtle files and the workbook with input descriptions, categories and author
attribution. The [manifest](../evaluation/scenarios.json) records every
scenario path and SHA-256 hash. Paths retain their upstream spelling and
locations because relative RDF resource identifiers can resolve against the
source file URI. Keep the original bytes and paths when reproducing the
recorded evaluation.

The runner combines each scenario's AAS change graph with the specified
supporting engineering graph. The small `EC.ttl` example is a separate
input. Follow the [evaluation protocol](../evaluation/PROTOCOL.md) for the
development split, final cohort and source review rules.
