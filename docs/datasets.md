# RDF data and scenario fixtures

## Local example graph

The example configuration loads three Turtle files from the `rdf/` directory.

| File | Role |
| --- | --- |
| [AML.ttl](../rdf/AML.ttl) | AutomationML engineering model |
| [EC.ttl](../rdf/EC.ttl) | AAS records for the local engineering change example |
| [KG_links.ttl](../rdf/KG_links.ttl) | Links between the engineering and change models |

## Evaluation inputs

The [RDF directory](../rdf/) also contains 48 upstream
Turtle files and the workbook with input descriptions, categories and author
attribution. The [manifest](../evaluation/scenarios.json) records every
scenario's source path and SHA-256 hash. The evaluator resolves the original
paths to this directory and keeps the original base URIs for relative RDF
identifiers. The files retain the original bytes for hash verification. To
reproduce a historical run, use its recorded code revision and configuration.

The runner combines each scenario's AAS change graph with the specified
supporting engineering graph. The small `EC.ttl` example is a separate
input. Follow the [evaluation protocol](../evaluation/PROTOCOL.md) for the
development split, final cohort and source review rules.
