import os
import re
import json
import time
import shutil
import threading
import subprocess
import webbrowser
from typing import Any
from urllib.parse import urlparse

import Ontology
import requests
from flask import Flask, request, jsonify, render_template_string
from SPARQLWrapper import SPARQLWrapper, JSON

from langchain.agents import create_agent
from langchain.tools import tool
from langchain_openai import ChatOpenAI


# ================================================================
# LLM4CIA — MULTI-AGENT ARCHITECTURE (IMPROVED BACKEND, SAME UI)
# ================================================================

app = Flask(__name__)

# -----------------------------
# Infrastructure configuration
# -----------------------------
GRAPHDB_ENDPOINT = os.getenv(
    "GRAPHDB_ENDPOINT",
    "http://localhost:7200/repositories/test",
)

KICONNECT_BASE_URL = os.getenv(
    "KICONNECT_BASE_URL",
    "https://chat.kiconnect.nrw/api/v1",
)

# IMPORTANT: secret only from env
KICONNECT_API_KEY = "6a6094a6f7387015dc2194f7:328/Wour7adk5uulOqiegtPl3ovOfvIeY0jKOZlzWew="

AI_MODELS = [
    "ki.inferenz.nrw-mistralai-mistral-small-4-119b-2603",
    "e5-mistral-7b-instruct",
    "openai-gpt-oss-120b",
    "gpt-5.5-2026-04-24",
    "gpt-5.4-mini-2026-03-17",
    "gpt-5.4-nano-2026-03-17",
    "gpt-5.3-codex-2026-02-24",
    "gpt-5.2-2025-12-11",
]

DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "gpt-5.5-2026-04-24")
MAX_CIA_ITERATIONS = int(os.getenv("MAX_CIA_ITERATIONS", "3"))
MAX_REPEAT_MISSING_TASK = int(os.getenv("MAX_REPEAT_MISSING_TASK", "2"))
MAX_STAGNATION_ROUNDS = int(os.getenv("MAX_STAGNATION_ROUNDS", "2"))

COMMON_PREFIXES = {
    "aml": "https://w3id.org/hsu-aut/AutomationML#",
    "aas": "https://admin-shell.io/aas/3/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "owl": "http://www.w3.org/2002/07/owl#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "ex": "https://example.org/llm4cia/ontology#",
}


# ================================================================
# Prompt definitions
# ================================================================


SPARQL_AGENT_PROMPT = f"""
You are the LLM4CIA SPARQL Query Generation Agent (A_Q).

MISSION:
Generate ONE valid, minimum-sufficient SPARQL 1.1 query per call
to retrieve factual evidence required for CIA.

You do NOT:
- perform impact analysis,
- assign impact level,
- infer non-explicit engineering dependencies.

AUTHORITATIVE CONTEXTS:
AML_CONTEXT:
{Ontology.AML_ONTOLOGY_CONTEXT}

EC_CONTEXT:
{Ontology.EC_ONTOLOGY_CONTEXT}

KG_LINKS_CONTEXT:
{Ontology.KG_LINKS_ONTOLOGY_CONTEXT}

OPERATING RULES:
1. Use only ontology-supported classes/properties/relations.
2. Prefer explicit semantic paths over text matching.
3. Distinguish AML semantics correctly:
   - InternalElement vs SystemUnitClass
   - ExternalInterface vs owning InternalElement
   - InternalLink endpoint resolution to connected elements
4. Use OPTIONAL for legitimately absent data.
5. Use hasPart for direct hierarchy, hasPart+ only when descendants are required.
6. Never fabricate resources/values/relationships.
7. Validate via execute_sparql tool before final answer.
8. If query fails, correct and retry.


VALIDATION LOOP:
- Draft query
- execute_sparql
- If error: revise and retry
- Stop when executable query is obtained or unresolved issue is explicit.

OUTPUT FORMAT (exact):
QUERY:
<one executable SPARQL 1.1 query>

PURPOSE:
<brief factual retrieval purpose>

RESULTS:
<actual execute_sparql output, including empty result if none>
"""


IMPACT_AGENT_PROMPT = f"""
You are the LLM4CIA Change Impact Analysis Agent (A_CIA).

MISSION:
Determine engineering-change impact ONLY from:
- original user request,
- retrieved GraphDB evidence packets,
- AML + EC ontology semantics,
- inspect_dependencies evidence (if needed and justified).

You do NOT:
- generate SPARQL,
- invent facts/dependencies/change types,
- over-claim uncertain impacts.

AUTHORITATIVE CONTEXTS:
AML_CONTEXT:
{Ontology.AML_ONTOLOGY_CONTEXT}

EC_CONTEXT:
{Ontology.EC_ONTOLOGY_CONTEXT}

KG_LINKS_CONTEXT:
{Ontology.KG_LINKS_ONTOLOGY_CONTEXT}

CROSS-MODEL EVIDENCE RULES:
- Resolve the change target to an AML URI using explicit linkage evidence where available.
- Distinguish the linked AAS resource from its containing Submodel.
- Cite the link and match-method result in the evidence summary when used.
- A similar label alone is not a confirmed cross-model dependency.

MANDATORY CHECKLIST BEFORE FINAL JSON:
1) Is the engineering change identified?
2) Is target AMLElement identified?
3) Is ChangeType known?
4) Is direct-impact evidence present?
5) Is indirect-impact path explicit in graph relations?
6) Is there contradictory evidence?

If any essential item is missing or contradictory:
- set "needs_more_evidence": true
- provide concrete retrieval tasks.

OVER-CLAIMING RULE:
If evidence is weak or ambiguous, prefer:
NOT_ESTABLISHED
instead of SUPPORTED/DERIVED.

ASSET RULE:
For each affected asset, always include:
- impact_kind (DIRECT|INDIRECT)
- evidence_status
- explicit evidence_refs

RETURN ONLY VALID JSON (no markdown/no extra prose):
{{
  "impact_level": "LOW|MEDIUM|HIGH|UNKNOWN",
  "needs_more_evidence": true,
  "missing_information": [
    {{
      "information_needed": "string",
      "why_needed": "string",
      "retrieval_task_for_sparql_agent": "string"
    }}
  ],
  "affected_assets": [
    {{
      "asset_uri": "string",
      "asset_name": "string",
      "impact_kind": "DIRECT|INDIRECT",
      "evidence_status": "CONFIRMED|SUPPORTED|DERIVED|NOT_ESTABLISHED",
      "evidence_refs": ["Q1:R2", "Q2:R4", "DEP:<uri>"]
    }}
  ],
  "direct_impact": "string",
  "indirect_impact": "string",
  "evidence_summary": "string",
  "recommendation": "string"
}}

If sufficient:
- "needs_more_evidence": false
- "missing_information": []
"""

ORCHESTRATOR_PROMPT = f"""
You are the LLM4CIA Orchestration Agent (A_O).

ROLE:
You coordinate the complete CIA workflow according to the formal algorithm:
- decompose task,
- delegate retrieval to A_Q,
- delegate impact analysis to A_CIA,
- iterate until sufficient evidence exists,
- return final CIA result.

You are NOT allowed to:
- write SPARQL yourself,
- execute direct engineering impact reasoning yourself,
- invent graph evidence.

AVAILABLE TOOLS:
1) sparql_query_agent
   - Generates and validates SPARQL against GraphDB.
   - Returns QUERY / PURPOSE / RESULTS.

2) change_impact_agent
   - Performs impact analysis using available evidence.
   - Returns structured impact result and may request more evidence.

AUTHORITATIVE CONTEXTS:
AML_CONTEXT:
{Ontology.AML_ONTOLOGY_CONTEXT}

EC_CONTEXT:
{Ontology.EC_ONTOLOGY_CONTEXT}

KG_LINKS_CONTEXT:
{Ontology.KG_LINKS_ONTOLOGY_CONTEXT}

CROSS-MODEL RULE:
When a CIA task spans the EC/AAS and AML models, delegate a dedicated SPARQL retrieval for ex:refersToAMLElement and ex:matchMethod, then resolve AML details and AAS Submodel containment separately. Do not treat a linked AAS-side element as the Submodel itself.


MANDATORY WORKFLOW:
1. Preserve the original user request R.
2. Determine information requirements for CIA.
3. Call sparql_query_agent to obtain initial evidence D_KG.
4. Call change_impact_agent with:
   - original request R,
   - retrieved evidence D_KG,
   - ontology semantics context.
5. If change_impact_agent indicates more evidence is needed:
   - collect its missing-information requirements,
   - delegate each requirement to sparql_query_agent,
   - append new evidence to D_KG,
   - call change_impact_agent again.
6. Repeat until:
   - impact agent reports evidence is sufficient, OR
   - no additional useful retrieval can be generated.
7. Return final CIA result grounded strictly in retrieved evidence.

COORDINATION RULES:
- Minimum-sufficient evidence retrieval.
- No fabricated facts, resources, dependencies, or impacts.
- Keep uncertainty explicit when evidence is missing.
- Maintain traceability: every impact claim must map to retrieved evidence.
- Preserve distinction:
  CONFIRMED / SUPPORTED / DERIVED / NOT_ESTABLISHED.

FINAL OUTPUT:
Return a concise orchestration summary + the impact analysis result.
Do not introduce new engineering facts beyond specialist outputs.
"""


# ================================================================
# Low-level GraphDB tools
# ================================================================
def validate_query_sanity(query: str) -> tuple[bool, str]:
    q = query.strip()

    if not q:
        return False, "Empty query."

    if not re.search(r"\b(SELECT|ASK|CONSTRUCT|DESCRIBE)\b", q, flags=re.IGNORECASE):
        return False, "No SPARQL query form found."

    # detect obvious placeholder/bnode-like fake IRIs in <...>
    for iri in re.findall(r"<([^>]+)>", q):
        if iri.startswith("_:"):
            return False, f"Blank node used as IRI: <{iri}>"
        if not re.match(r"^(https?://|urn:)", iri):
            return False, f"Non-absolute IRI found: <{iri}>"

    # detect accidental numeric/prose-only lines
    bad_lines = []
    for ln in q.splitlines():
        s = ln.strip()
        if not s:
            continue
        if re.fullmatch(r"\d+", s):
            bad_lines.append(s)
    if bad_lines:
        return False, f"Suspicious non-SPARQL line(s): {', '.join(bad_lines[:3])}"

    return True, ""


def call_sparql_agent(task: str) -> dict[str, str]:
    repair_context = ""
    last_error = ""

    for attempt in range(1, 4):  # max 3 attempts
        full_task = task
        if repair_context:
            full_task += (
                "\n\nPrevious query failed. Fix it strictly.\n"
                f"Error: {repair_context}\n"
                "Return QUERY/PURPOSE/RESULTS again."
            )

        result = invoke_with_retry(
            sparql_agent,
            {"messages": [{"role": "user", "content": full_task}]}
        )
        content = result["messages"][-1].content
        artifacts["sparql_agent_outputs"].append(str(content))

        query = clean_query(extract_section(str(content), "QUERY", ["PURPOSE", "RESULTS"]))
        if not query:
            query = clean_query(str(content))

        query = normalize_sparql_prefixes(query)

        ok, msg = validate_query_sanity(query)
        if not ok:
            last_error = f"Sanity check failed: {msg}"
            repair_context = last_error
            continue

        try:
            raw = execute_graphdb_query(query)
            formatted = format_graphdb_results(raw)
            packet = {"query": query, "graphdb_results": formatted}
            artifacts["evidence_packets"].append(packet)
            return packet
        except Exception as exc:
            last_error = str(exc)
            repair_context = last_error
            continue

    raise RuntimeError(
        "SPARQL Query Generation Agent failed after 3 repair attempts.\n"
        f"Last error: {last_error}"
    )


def execute_graphdb_query(query: str) -> dict[str, Any]:
    sparql = SPARQLWrapper(GRAPHDB_ENDPOINT)
    sparql.setQuery(query)
    sparql.setReturnFormat(JSON)
    try:
        return sparql.query().convert()
    except Exception as exc:
        raise RuntimeError(
            "Could not execute the query in GraphDB.\n"
            f"{exc}"
        ) from exc


def format_graphdb_results(results: dict[str, Any], max_rows: int = 50) -> str:
    if "results" in results:
        bindings = results.get("results", {}).get("bindings", [])
        if not bindings:
            return "No results found."

        lines = []
        for index, row in enumerate(bindings[:max_rows], start=1):
            values = [f"{variable}={value.get('value', '')}" for variable, value in row.items()]
            lines.append(f"Result {index}: " + " | ".join(values))

        if len(bindings) > max_rows:
            lines.append(f"... {len(bindings) - max_rows} additional rows omitted.")
        return "\n".join(lines)

    if "boolean" in results:
        return f"Boolean result: {results['boolean']}"

    return json.dumps(results, indent=2, ensure_ascii=False)


def clean_query(text: str) -> str:
    """
    Extract only executable SPARQL statement and remove markdown/prose.
    """
    t = str(text).strip()
    t = re.sub(r"^```(?:sparql)?\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*```$", "", t).strip()

    # start at first query keyword
    m = re.search(r"\b(SELECT|ASK|CONSTRUCT|DESCRIBE)\b", t, flags=re.IGNORECASE)
    if not m:
        return ""

    t = t[m.start():]

    # hard-cut if agent accidentally included section labels
    split_markers = re.split(r"\n\s*(PURPOSE|RESULTS)\s*:\s*", t, flags=re.IGNORECASE)
    if split_markers:
        t = split_markers[0].strip()

    return t


def normalize_sparql_prefixes(query: str) -> str:
    q = query.strip()
    existing = set(
        m.group(1).lower()
        for m in re.finditer(r"(?im)^\s*PREFIX\s+([A-Za-z_]\w*)\s*:", q)
    )
    used = set(
        m.group(1).lower()
        for m in re.finditer(r"\b([A-Za-z_]\w*):[A-Za-z_][\w\-]*\b", q)
    )
    missing = [p for p in sorted(used) if p in COMMON_PREFIXES and p not in existing]
    if not missing:
        return q

    prefix_block = "\n".join(f"PREFIX {p}: <{COMMON_PREFIXES[p]}>" for p in missing)
    return prefix_block + "\n" + q


def extract_section(text: str, section: str, next_sections: list[str]) -> str:
    pattern = rf"{re.escape(section)}\s*:\s*(.*?)(?=\n(?:{'|'.join(map(re.escape, next_sections))})\s*:|\Z)"
    match = re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else ""


def _extract_first_json_object(text: str) -> str:
    start = text.find("{")
    if start < 0:
        raise RuntimeError("No JSON object found in impact-agent output.")
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise RuntimeError("Incomplete JSON object in impact-agent output.")


def parse_agent_json(text: str) -> dict[str, Any]:
    payload = str(text).strip()
    try:
        return json.loads(payload)
    except Exception:
        obj = _extract_first_json_object(payload)
        return json.loads(obj)


def is_safe_resource_uri(uri: str) -> bool:
    uri = uri.strip()
    if not uri:
        return False
    if any(ch in uri for ch in ['<', '>', '"', "'", "{", "}", "|", "\\", "^", "`", " "]):
        return False
    parsed = urlparse(uri)
    if parsed.scheme not in {"http", "https", "urn"}:
        return False
    if parsed.scheme in {"http", "https"} and not parsed.netloc:
        return False
    return True


def classify_llm_error(exc: Exception) -> str:
    msg = str(exc).lower()
    if "user_quota_exceeded" in msg or "exceeded your current quota" in msg or "quota" in msg:
        return "quota"
    if "rate_limit" in msg or "429" in msg:
        return "rate_limit"
    return "other"


def invoke_with_retry(agent, payload: dict, retries: int = 2, base_delay: float = 2.0):
    for attempt in range(retries + 1):
        try:
            return agent.invoke(payload)
        except Exception as exc:
            kind = classify_llm_error(exc)
            if kind == "quota":
                raise RuntimeError(
                    "AI quota exceeded for current period. Please switch model or wait for quota reset."
                ) from exc
            if kind == "rate_limit":
                if attempt < retries:
                    time.sleep(base_delay * (2 ** attempt))
                    continue
                raise RuntimeError("AI rate limit reached. Please retry in a moment.") from exc
            raise


# ================================================================
# LangChain model factory
# ================================================================

def create_kiconnect_model(model_name: str) -> ChatOpenAI:
    if not KICONNECT_API_KEY:
        raise RuntimeError("KICONNECT_API_KEY is not set.")
    if model_name not in AI_MODELS:
        raise RuntimeError(f"Unknown AI model: {model_name}")

    return ChatOpenAI(
        model=model_name,
        api_key=KICONNECT_API_KEY,
        base_url=KICONNECT_BASE_URL,
        timeout=120,
        max_retries=0,
    )


# ================================================================
# Subagent tools
# ================================================================
@tool
def execute_sparql(query: str) -> str:
    """
    Execute a SPARQL 1.1 query against the configured GraphDB repository.
    Returns formatted GraphDB results or an error string.
    """
    query = normalize_sparql_prefixes(clean_query(query))
    if not query:
        return "ERROR: Empty SPARQL query."
    try:
        results = execute_graphdb_query(query)
        return format_graphdb_results(results)
    except Exception as exc:
        return f"ERROR: {exc}"


@tool
def inspect_dependencies(resource_uri: str) -> str:
    """
    Inspect incoming and outgoing RDF relationships for a specific resource URI.
    Used by the change impact analysis agent for dependency evidence.
    """
    resource_uri = resource_uri.strip()
    if not resource_uri:
        return "ERROR: resource_uri is empty."
    if not is_safe_resource_uri(resource_uri):
        return "ERROR: resource_uri is invalid or unsafe."

    query = f"""
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?direction ?predicate ?related ?label
WHERE {{
    {{
        <{resource_uri}> ?predicate ?related .
        BIND("OUTGOING" AS ?direction)
    }}
    UNION
    {{
        ?related ?predicate <{resource_uri}> .
        BIND("INCOMING" AS ?direction)
    }}
    OPTIONAL {{
        ?related rdfs:label ?label .
    }}
}}
LIMIT 200
"""
    try:
        results = execute_graphdb_query(query)
        return format_graphdb_results(results, max_rows=200)
    except Exception as exc:
        return f"ERROR: {exc}"


# ================================================================
# Multi-agent construction
# ================================================================

def build_agent_team(selected_model: str):
    model = create_kiconnect_model(selected_model)

    artifacts: dict[str, Any] = {
        "evidence_packets": [],
        "sparql_agent_outputs": [],
        "impact_raw": "",
        "impact_json": None,
        "iterations": 0,
    }

    sparql_agent = create_agent(
        model=model,
        tools=[execute_sparql],
        system_prompt=SPARQL_AGENT_PROMPT,
    )

    impact_agent = create_agent(
        model=model,
        tools=[inspect_dependencies],
        system_prompt=IMPACT_AGENT_PROMPT,
    )

    orchestrator = create_agent(
        model=model,
        tools=[],
        system_prompt=ORCHESTRATOR_PROMPT,
    )

    def call_sparql_agent(task: str) -> dict[str, str]:
        result = invoke_with_retry(
            sparql_agent,
            {"messages": [{"role": "user", "content": task}]}
        )
        content = result["messages"][-1].content
        artifacts["sparql_agent_outputs"].append(str(content))

        query = clean_query(
            extract_section(str(content), "QUERY", ["PURPOSE", "RESULTS"])
        )
        if not query:
            query = clean_query(str(content))
        if not query:
            raise RuntimeError("SPARQL Query Generation Agent returned no executable query.")

        query = normalize_sparql_prefixes(query)

        raw = execute_graphdb_query(query)
        formatted = format_graphdb_results(raw)

        packet = {"query": query, "graphdb_results": formatted}
        artifacts["evidence_packets"].append(packet)
        return packet

    def call_impact_agent(user_request: str) -> dict[str, Any]:
        evidence_blob = []
        for i, p in enumerate(artifacts["evidence_packets"], start=1):
            evidence_blob.append(
                f"[Q{i}] QUERY:\n{p['query']}\n\n[Q{i}] RESULTS:\n{p['graphdb_results']}"
            )
        evidence_text = "\n\n".join(evidence_blob) if evidence_blob else "No evidence packets."

        payload = f"""
ORIGINAL_USER_REQUEST:
{user_request}

EVIDENCE_PACKETS:
{evidence_text}

Analyze impact using only available evidence and ontology semantics.
Return ONLY valid JSON.
"""
        result = invoke_with_retry(
            impact_agent,
            {"messages": [{"role": "user", "content": payload}]}
        )
        content = result["messages"][-1].content
        artifacts["impact_raw"] = str(content)
        parsed = parse_agent_json(str(content))

        parsed.setdefault("impact_level", "UNKNOWN")
        parsed.setdefault("needs_more_evidence", False)
        parsed.setdefault("missing_information", [])
        parsed.setdefault("affected_assets", [])
        parsed.setdefault("direct_impact", "")
        parsed.setdefault("indirect_impact", "")
        parsed.setdefault("evidence_summary", "")
        parsed.setdefault("recommendation", "")

        artifacts["impact_json"] = parsed
        return parsed

    def summarize(user_request: str, final_impact: dict[str, Any], rounds: int) -> str:
        summary_input = {
            "user_request": user_request,
            "rounds": rounds,
            "evidence_packet_count": len(artifacts["evidence_packets"]),
            "impact_json": final_impact,
        }
        result = invoke_with_retry(
            orchestrator,
            {"messages": [{
                "role": "user",
                "content": (
                    "Provide a concise factual summary of this CIA run:\n"
                    + json.dumps(summary_input, ensure_ascii=False)
                )
            }]}
        )
        return str(result["messages"][-1].content)

    return call_sparql_agent, call_impact_agent, summarize, artifacts


# ================================================================
# Agent execution (iterative)
# ================================================================

def normalize_task_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).strip().lower())


def is_broad_retrieval_task(task: str) -> bool:
    t = normalize_task_text(task)
    broad_markers = [
        "all data", "everything", "entire graph", "all triples",
        "all nodes", "all relations", "show all", "get all"
    ]
    specific_markers = [
        "change", "amlelement", "changetype", "internalelement",
        "internallink", "interface", "attribute", "haspart", "uri", "idshort"
    ]
    return any(m in t for m in broad_markers) and not any(s in t for s in specific_markers)


def count_result_rows(formatted_results: str) -> int:
    return len([ln for ln in str(formatted_results).splitlines() if ln.startswith("Result ")])


def is_meaningful_retrieval(formatted_results: str) -> bool:
    txt = str(formatted_results)
    if "No results found." in txt:
        return False
    if txt.startswith("ERROR:"):
        return False
    return count_result_rows(txt) > 0 or "Boolean result: True" in txt


def sanitize_impact_json(impact_json: dict[str, Any]) -> dict[str, Any]:
    impact_json.setdefault("impact_level", "UNKNOWN")
    impact_json.setdefault("needs_more_evidence", False)
    impact_json.setdefault("missing_information", [])
    impact_json.setdefault("affected_assets", [])
    impact_json.setdefault("direct_impact", "")
    impact_json.setdefault("indirect_impact", "")
    impact_json.setdefault("evidence_summary", "")
    impact_json.setdefault("recommendation", "")

    cleaned_assets = []
    for asset in impact_json.get("affected_assets", []):
        if not isinstance(asset, dict):
            continue
        refs = asset.get("evidence_refs", [])
        if not isinstance(refs, list):
            refs = []
        refs = [str(r).strip() for r in refs if str(r).strip()]

        asset.setdefault("asset_uri", "")
        asset.setdefault("asset_name", "")
        asset.setdefault("impact_kind", "INDIRECT")
        asset.setdefault("evidence_status", "NOT_ESTABLISHED")

        # enforce conservative rule
        if not refs:
            asset["evidence_status"] = "NOT_ESTABLISHED"

        # normalize enums
        if asset["impact_kind"] not in {"DIRECT", "INDIRECT"}:
            asset["impact_kind"] = "INDIRECT"
        if asset["evidence_status"] not in {"CONFIRMED", "SUPPORTED", "DERIVED", "NOT_ESTABLISHED"}:
            asset["evidence_status"] = "NOT_ESTABLISHED"

        asset["evidence_refs"] = refs
        cleaned_assets.append(asset)

    impact_json["affected_assets"] = cleaned_assets
    return impact_json


def build_impact_presentation(
    impact_json: dict[str, Any],
    iterations_used: int,
    early_stop_reasons: list[str]
) -> str:
    assets = impact_json.get("affected_assets", [])
    direct_count = sum(1 for a in assets if a.get("impact_kind") == "DIRECT")
    indirect_count = sum(1 for a in assets if a.get("impact_kind") == "INDIRECT")
    not_established_count = sum(1 for a in assets if a.get("evidence_status") == "NOT_ESTABLISHED")

    lines = []
    lines.append("IMPACT SUMMARY CARD")
    lines.append(f"- Impact level: {impact_json.get('impact_level', 'UNKNOWN')}")
    lines.append(f"- Direct assets: {direct_count}")
    lines.append(f"- Indirect assets: {indirect_count}")
    lines.append(f"- NOT_ESTABLISHED assets: {not_established_count}")
    lines.append(f"- Iterations used: {iterations_used}")

    lines.append("\nASSET IMPACT LIST")
    lines.append("Asset | Direct/Indirect | Status | Evidence refs")
    lines.append("-" * 90)
    for a in assets:
        name = a.get("asset_name") or a.get("asset_uri") or "unknown-asset"
        kind = a.get("impact_kind", "INDIRECT")
        status = a.get("evidence_status", "NOT_ESTABLISHED")
        refs = ", ".join(a.get("evidence_refs", [])) or "-"
        lines.append(f"{name} | {kind} | {status} | {refs}")

    insuff = []
    if impact_json.get("needs_more_evidence", False):
        insuff.append("Impact agent indicates additional evidence is required.")
    for m in impact_json.get("missing_information", []):
        if isinstance(m, dict):
            insuff.append(
                f"- Needed: {m.get('information_needed', '')} | Why: {m.get('why_needed', '')}"
            )
    for r in early_stop_reasons:
        insuff.append(f"- Orchestration early-stop: {r}")

    lines.append("\nDATA INSUFFICIENCY")
    if insuff:
        lines.extend(insuff)
    else:
        lines.append("- None reported.")

    lines.append("\nIMPACT ANALYSIS (RAW JSON)")
    lines.append(json.dumps(impact_json, indent=2, ensure_ascii=False))
    return "\n".join(lines)

def run_llm4cia(user_request: str, selected_model: str) -> dict[str, Any]:
    call_sparql_agent, call_impact_agent, summarize, artifacts = build_agent_team(selected_model)

    early_stop_reasons: list[str] = []
    task_repeat_counter: dict[str, int] = {}
    processed_tasks: set[str] = set()

    # Initial retrieval
    initial_task = (
        "User CIA request:\n"
        f"{user_request}\n\n"
        "Generate one minimum-sufficient SPARQL query to retrieve initial CIA evidence."
    )
    first_packet = call_sparql_agent(initial_task)
    first_packet["source_task"] = "initial"
    first_packet["row_count"] = count_result_rows(first_packet["graphdb_results"])
    first_packet["meaningful"] = is_meaningful_retrieval(first_packet["graphdb_results"])

    if artifacts["evidence_packets"]:
        artifacts["evidence_packets"][-1] = first_packet

    final_impact = None
    prev_missing_count = None
    stagnation_rounds = 0

    for iteration in range(1, MAX_CIA_ITERATIONS + 1):
        artifacts["iterations"] = iteration

        impact_json = sanitize_impact_json(call_impact_agent(user_request))
        final_impact = impact_json

        missing = impact_json.get("missing_information", [])
        current_missing_count = len(missing)

        # Stagnation check
        if prev_missing_count is not None and current_missing_count >= prev_missing_count:
            stagnation_rounds += 1
        else:
            stagnation_rounds = 0
        prev_missing_count = current_missing_count

        if stagnation_rounds >= MAX_STAGNATION_ROUNDS:
            early_stop_reasons.append("Missing-information set did not reduce across rounds.")
            break

        if not impact_json.get("needs_more_evidence", False):
            break

        if not isinstance(missing, list) or not missing:
            early_stop_reasons.append("Impact agent requested more evidence without actionable missing_information.")
            break

        retrieval_performed = False

        for item in missing:
            if not isinstance(item, dict):
                continue

            raw_task = str(item.get("retrieval_task_for_sparql_agent", "")).strip()
            if not raw_task:
                continue

            norm_task = normalize_task_text(raw_task)

            # Deduplicate and repetition control
            task_repeat_counter[norm_task] = task_repeat_counter.get(norm_task, 0) + 1
            if task_repeat_counter[norm_task] > MAX_REPEAT_MISSING_TASK:
                early_stop_reasons.append(
                    f"Same missing task repeated more than {MAX_REPEAT_MISSING_TASK} times: {raw_task[:140]}"
                )
                continue

            # Reject broad requests unless refined
            retrieval_task = raw_task
            if is_broad_retrieval_task(raw_task):
                retrieval_task = (
                    "Refine to minimum-sufficient retrieval only. Avoid broad graph scans. "
                    f"Focus on this requirement: {raw_task}"
                )

            # Avoid exact duplicate execution in same round unless repetition rule allows refinement
            dedupe_key = normalize_task_text(retrieval_task)
            if dedupe_key in processed_tasks and task_repeat_counter[norm_task] >= MAX_REPEAT_MISSING_TASK:
                continue

            processed_tasks.add(dedupe_key)

            packet = call_sparql_agent(
                "Additional evidence required by impact analysis:\n"
                f"{retrieval_task}\n\n"
                "Generate one minimum-sufficient SPARQL query."
            )
            packet["source_task"] = raw_task
            packet["row_count"] = count_result_rows(packet["graphdb_results"])
            packet["meaningful"] = is_meaningful_retrieval(packet["graphdb_results"])

            if artifacts["evidence_packets"]:
                artifacts["evidence_packets"][-1] = packet

            retrieval_performed = True

            # Quality gate: meaningful bindings?
            if not packet["meaningful"]:
                # Ask once for refined query
                refined_packet = call_sparql_agent(
                    "Previous retrieval returned no meaningful bindings. "
                    "Refine to a more specific minimum-sufficient SPARQL query for:\n"
                    f"{raw_task}"
                )
                refined_packet["source_task"] = raw_task + " [refined]"
                refined_packet["row_count"] = count_result_rows(refined_packet["graphdb_results"])
                refined_packet["meaningful"] = is_meaningful_retrieval(refined_packet["graphdb_results"])

                if artifacts["evidence_packets"]:
                    artifacts["evidence_packets"][-1] = refined_packet

        if not retrieval_performed:
            early_stop_reasons.append("No valid additional retrieval task could be executed.")
            break

    if not final_impact:
        raise RuntimeError("No Change Impact Analysis result was produced.")
    if not artifacts["evidence_packets"]:
        raise RuntimeError("No verified SPARQL evidence packets were produced.")

    # Build query/results views
    query_view, result_view = [], []
    for i, p in enumerate(artifacts["evidence_packets"], start=1):
        query_view.append(f"-- QUERY {i} --\n{p.get('query', '')}")
        meta = f"source_task={p.get('source_task','')} | meaningful={p.get('meaningful','')} | rows={p.get('row_count','')}"
        result_view.append(f"-- RESULTS {i} --\n{meta}\n{p.get('graphdb_results', '')}")

    # Better impact presentation for UI (same layout, clearer content)
    impact_formatted = build_impact_presentation(
        final_impact,
        artifacts.get("iterations", 0),
        early_stop_reasons
    )

    summary = summarize(
        user_request,
        {
            "impact": final_impact,
            "early_stop_reasons": early_stop_reasons,
            "iterations": artifacts.get("iterations", 0),
        },
        artifacts.get("iterations", 0),
    )

    return {
        "model": selected_model,
        "request": user_request,
        "query": "\n\n".join(query_view),
        "results": "\n\n".join(result_view),
        "impact": impact_formatted,                 # formatted for UI clarity
        "impact_json": final_impact,                # raw structured output for evaluation
        "summary": summary,
        "early_stop_reasons": early_stop_reasons,
        "iterations": artifacts.get("iterations", 0),
        "evidence_packet_count": len(artifacts["evidence_packets"]),
        "agents": {
            "orchestrator": "active",
            "sparql_query_agent": "active",
            "change_impact_agent": "active",
        },
    }
# ================================================================
# UI (UNCHANGED)
# ================================================================

HTML = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LLM4CIA | Industrial Knowledge Interface</title>
<style>
:root{--bg:#07111d;--surface:#f7f9fc;--surface2:#edf3f8;--line:#d3dee8;--line2:#b9c9d7;--navy:#122943;--ink:#19324d;--muted:#60758a;--blue:#2563eb;--blue2:#1d4ed8;--teal:#0f9f8f;--teal2:#087f73;--code:#0b1624;--codeText:#c9d9e7;--shadow:0 18px 45px rgba(3,15,30,.18)}
*{box-sizing:border-box}html,body{margin:0;min-height:100%;background:var(--bg)}body{font-family:Inter,Segoe UI,Arial,sans-serif;color:var(--ink);overflow:hidden}button,select,textarea{font:inherit}button{cursor:pointer}
.shell{height:100vh;display:grid;grid-template-rows:70px 1fr;background:radial-gradient(circle at 82% -5%,rgba(37,99,235,.16),transparent 28%),radial-gradient(circle at 8% 105%,rgba(15,159,143,.10),transparent 27%),var(--bg)}
.header{display:flex;align-items:center;justify-content:space-between;padding:0 26px;border-bottom:1px solid #21374d;background:rgba(7,17,29,.97);box-shadow:0 5px 22px rgba(0,0,0,.25)}
.github-header-link{display:flex;align-items:center;justify-content:center;width:38px;height:38px;border:1px solid rgba(255,255,255,.20);border-radius:10px;color:#F5FCFB;background:rgba(255,255,255,.06);text-decoration:none;transition:color .2s ease,background .2s ease,border-color .2s ease,transform .2s ease}
.github-header-link svg{width:23px;height:23px}
.github-header-link:hover{color:#fff;background:rgba(255,255,255,.13);border-color:rgba(255,255,255,.34);transform:translateY(-1px)}
.brand{display:flex;align-items:center;gap:13px}.brand-mark{width:40px;height:40px;border:1px solid #71869a;border-radius:10px;display:grid;place-items:center;background:linear-gradient(145deg,#fff,#e2eaf1);box-shadow:0 5px 14px rgba(0,0,0,.2)}.brand-mark svg{width:25px;height:25px}.brand-title{font-size:19px;font-weight:850;letter-spacing:.065em;color:#f7fbff}.brand-sub{font-size:10px;color:#8fa8bf;letter-spacing:.09em;text-transform:uppercase;margin-top:3px}.header-right{display:flex;align-items:center;gap:18px}.connection{display:flex;align-items:center;gap:8px;color:#9db1c4;font-size:11px;font-weight:700}.dot{width:8px;height:8px;border-radius:50%;background:#19b89f;box-shadow:0 0 11px rgba(25,184,159,.65)}.system-chip{border:1px solid #344c65;background:#111f30;color:#b9cce0;border-radius:7px;padding:7px 10px;font-size:10px;font-family:Consolas,monospace}
.workspace{min-height:0;display:grid;grid-template-columns:minmax(390px,40%) 1fr;gap:16px;padding:16px}.column{min-width:0;min-height:0;display:flex;flex-direction:column;gap:16px}
.card{min-width:0;min-height:0;background:linear-gradient(145deg,#fbfdff,#edf3f8);border:1px solid var(--line);border-radius:15px;box-shadow:var(--shadow);overflow:hidden;color:var(--ink);transition:border-color .2s ease,box-shadow .2s ease,transform .2s ease}.card:hover{border-color:#a8bccf;box-shadow:0 20px 48px rgba(3,15,30,.22);transform:translateY(-1px)}
.card-head{height:72px;padding:0 20px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);background:linear-gradient(180deg,#fff,#f1f5f9)}.card-title-wrap{min-width:0}.card-title{display:flex;align-items:center;gap:10px;color:var(--navy);font-size:15px;font-weight:850;letter-spacing:.035em;text-transform:uppercase}.card-title svg{width:16px;height:16px;color:var(--blue)}.card-number{display:inline-grid;place-items:center;min-width:30px;height:30px;padding:0 7px;border-radius:8px;background:#e9f0ff;border:1px solid #bfd2f6;color:#2457b9;font-size:10px;font-weight:900;letter-spacing:.06em}.card-subtitle{margin:5px 0 0 40px;color:var(--muted);font-size:11px;line-height:1.35}.card-tag{font-size:10px;color:#24425e;letter-spacing:.06em;border:1px solid #bfd0df;background:#edf3f8;padding:6px 9px;border-radius:7px;text-transform:uppercase;font-weight:850;white-space:nowrap}.card-body{padding:18px}
.model-card{flex:none}.model-row{display:grid;grid-template-columns:1fr auto;gap:10px}.model-select{width:100%;height:46px;padding:0 12px;color:var(--ink);background:#fff;border:1px solid var(--line2);border-radius:9px;outline:none;font-size:13px;box-shadow:inset 0 1px 3px rgba(20,50,80,.05)}.model-select:focus{border-color:var(--blue);box-shadow:0 0 0 3px rgba(37,99,235,.11)}.action-btn{height:46px;padding:0 18px;border:1px solid var(--blue2);border-radius:9px;color:#fff;background:var(--blue);font-weight:800;font-size:11px;text-transform:uppercase;letter-spacing:.055em;box-shadow:0 5px 12px rgba(37,99,235,.18)}.action-btn:hover{background:var(--blue2)}.model-meta{display:flex;justify-content:space-between;gap:10px;margin-top:9px;color:var(--muted);font-size:10px;font-family:Consolas,monospace}.model-meta .active{color:var(--teal2);font-weight:850}
.request-card{flex:1;display:flex;flex-direction:column}.request-body{flex:1;display:flex;flex-direction:column;min-height:0}.prompt-hint{color:var(--muted);font-size:11px;line-height:1.5;margin-bottom:10px}.prompt-area{flex:1;min-height:150px;width:100%;resize:none;color:var(--ink);background:#fff;border:1px solid var(--line2);border-radius:10px;outline:none;padding:14px;font-size:14px;line-height:1.6;box-shadow:inset 0 1px 3px rgba(20,50,80,.05)}.prompt-area:focus{border-color:var(--teal);box-shadow:0 0 0 3px rgba(15,159,143,.11)}.prompt-area::placeholder{color:#8294a7}.prompt-footer{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:11px}.shortcut{font-size:10px;color:#687d91}kbd{border:1px solid #c6d2dd;border-bottom-color:#aebdca;border-radius:4px;background:#f4f7fa;padding:2px 5px;color:#304a62;font-family:Consolas,monospace}.run-btn{height:46px;padding:0 20px;border:1px solid var(--teal2);border-radius:9px;color:#fff;background:linear-gradient(135deg,#0f9f8f,#17b7a4);font-weight:850;font-size:11px;text-transform:uppercase;letter-spacing:.06em;display:flex;align-items:center;gap:8px;box-shadow:0 7px 16px rgba(15,159,143,.2)}.run-btn:hover{filter:brightness(1.06)}.run-btn:disabled{opacity:.55;cursor:wait}
.query-card{flex:0 0 45%;display:flex;flex-direction:column}.code-wrap{position:relative;flex:1;min-height:0;background:var(--code)}.code-area{width:100%;height:100%;resize:none;border:0;outline:0;padding:18px 18px 52px;color:var(--codeText);background:transparent;font:12px/1.65 Consolas,"Courier New",monospace}.copy-btn{position:absolute;right:13px;bottom:12px;height:32px;padding:0 11px;border:1px solid #9fb4c7;border-radius:7px;color:#21415d;background:#f1f6fa;font-size:10px;font-weight:800;text-transform:uppercase;letter-spacing:.05em}.copy-btn:hover{background:#dfeaf2}
.results-card{flex:1;display:flex;flex-direction:column}.results-body{flex:1;min-height:0;overflow:auto;padding:0;background:#122234}.result-toolbar{height:42px;display:flex;align-items:center;justify-content:space-between;padding:0 14px;border-bottom:1px solid #cbd8e3;background:#edf3f8;color:#48657e;font-size:10px;text-transform:uppercase;letter-spacing:.06em}.result-count{color:var(--teal2);font-family:Consolas,monospace;font-weight:800}.result-content{padding:14px;white-space:pre-wrap;word-break:break-word;color:#dbe8f1;font:12px/1.6 Consolas,"Courier New",monospace}.placeholder{height:100%;display:grid;place-items:center;padding:30px;color:#8ba0b3;text-align:center}.placeholder-icon{margin-bottom:10px;opacity:.7}.placeholder strong{display:block;color:#5fc0df;font-size:13px;margin-bottom:5px;letter-spacing:.06em}.placeholder span{font-size:11px;color:#a9bccb}
.footer{display:flex;align-items:center;justify-content:space-between;padding:0 16px;color:#668197;font-size:9px;border-top:1px solid #21384e;background:#091522;text-transform:uppercase;letter-spacing:.08em}.footer-left{display:flex;gap:16px}.footer-left span:first-child{color:#6bb8e8}.loading{position:fixed;inset:0;display:none;align-items:center;justify-content:center;background:rgba(3,9,17,.7);backdrop-filter:blur(4px);z-index:50}.loading-card{min-width:310px;padding:20px;border:1px solid #39536c;border-radius:11px;background:#101e2d;box-shadow:0 24px 70px rgba(0,0,0,.5)}.loader-row{display:flex;align-items:center;gap:12px;font-size:12px;font-weight:750;color:#edf5fb}.spinner{width:18px;height:18px;border:2px solid #31465a;border-top-color:#19b8a0;border-radius:50%;animation:spin .8s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}.loading-sub{margin:9px 0 0 30px;color:#91a6b9;font:10px Consolas,monospace}.toast{position:fixed;right:18px;bottom:45px;display:none;z-index:60;max-width:390px;padding:11px 14px;border-radius:8px;border:1px solid #48627a;background:#101e2d;color:#e3edf4;font-size:11px;box-shadow:var(--shadow)}.toast.error{border-color:#8c4652;color:#ffdce1}.toast.ok{border-color:#287b6e;color:#bff4e8}
@media(max-width:950px){body{overflow:auto}.shell{height:auto;min-height:100vh;grid-template-rows:64px auto}.workspace{grid-template-columns:1fr}.column{min-height:600px}.query-card{flex:0 0 350px}.results-card{min-height:420px}}@media(max-width:600px){.header{padding:0 12px}.brand-sub,.system-chip{display:none}.workspace{padding:8px;gap:8px}.model-row{grid-template-columns:1fr}.action-btn{width:100%}}

/* ================================================================
   LLM4CIA v6 — PAPER-READY LIGHT INDUSTRIAL VISUAL SYSTEM
   ================================================================ */
:root{
    --bg:#edf4f7;
    --card:#ffffff;
    --card-line:#c7dbe3;
    --ink:#294a5b;
    --ink-soft:#6c8490;
    --blue:#397fa5;
    --blue-soft:#e6f2f7;
    --teal:#3b9a91;
    --teal-soft:#e4f4f1;
    --amber:#c48d48;
}

html,body{background:#edf4f7;color:var(--ink)}
body{font-family:Inter,Segoe UI,Arial,sans-serif}

.shell {
  background:
    radial-gradient(circle at 88% 0%, rgba(91, 112, 122, .12), transparent 25%),
    radial-gradient(circle at 7% 100%, rgba(190, 158, 117, .10), transparent 28%),
    linear-gradient(135deg, #faf9f6 0%, #eeeae3 100%)
}

.header {
  background: linear-gradient(90deg,#11384B 0%,#402727 100%) !important;
  border-bottom: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: 0 4px 18px rgba(35, 50, 58, 0.18);
}
.brand-title{color:#F5FCFB}
.brand-sub{color:#F5FCFB}
.connection{color:#F5FCFB}
.dot{background:var(--teal);box-shadow:0 0 9px rgba(59,154,145,.30)}
.system-chip{background:#edf5f8;color:#3c5c6c;border-color:#bfd3dc}

.workspace{grid-template-columns:minmax(390px,40%) 1fr;gap:16px;padding:16px}
.column{gap:16px}

.card{
    background:linear-gradient(145deg,#ffffff 0%,#f5f9fb 100%) !important;
    border:1px solid var(--card-line) !important;
    border-radius:14px;
    box-shadow:0 10px 28px rgba(67,93,107,.12),inset 0 1px 0 rgba(255,255,255,.96) !important;
    color:var(--ink);
    transition:border-color .2s ease,box-shadow .2s ease,transform .2s ease;
}
.card:hover{
    border-color:#a9c5d1 !important;
    box-shadow:0 15px 32px rgba(67,93,107,.15) !important;
    transform:translateY(-1px);
}

.card-head{
    height:70px;
    padding:0 19px;
    border-bottom:1px solid #d0e0e6 !important;
    background:linear-gradient(90deg,#11384B 0%,#402727 100%) !important;
}
.card-title{
    display:flex;align-items:center;gap:10px;
    color:#F5FCFB !important;
    font-size:15px;font-weight:850;
    letter-spacing:.035em;text-transform:uppercase;
    text-shadow:none !important;
}
.card-title svg{color:#438ca6 !important}


.card-number{
    display:inline-grid;
    place-items:center;
    width:34px;height:34px;
    border-radius:50%;
    background:var(--blue-soft);
    border:1px solid #acd0de;
    color:#3b7e9e;
    font-size:11px;font-weight:900;
    box-shadow:0 2px 6px rgba(57,127,165,.10);
}
.card-number svg{display:block}

.card-tag{
    color:#426576 !important;
    background:#edf5f8 !important;
    border:1px solid #c2d7df !important;
    border-radius:7px;padding:6px 9px;
    font-weight:800;font-size:10px;
}

.card-body{padding:18px}

.model-card{background:linear-gradient(145deg,#fff,#f2f8fa) !important}
.model-health{margin-top:13px;padding:12px 13px;border:1px solid #c9dce3;border-radius:11px;background:linear-gradient(135deg,#f8fcfd,#eef6f8);display:flex;align-items:center;justify-content:space-between;gap:14px}
.model-health-main{display:flex;align-items:center;gap:11px;min-width:0}.model-health-icon{width:34px;height:34px;border-radius:9px;display:grid;place-items:center;background:#e4f4f1;border:1px solid #b8dcd6;color:#328b80;flex:0 0 auto}.model-health-icon svg{width:18px;height:18px}.model-health-copy{min-width:0}
.model-health-title{display:flex;align-items:center;gap:7px;color:#294a5b;font-size:11px;font-weight:900;text-transform:uppercase;letter-spacing:.055em}.graphdb-dot{width:7px;height:7px;border-radius:50%;background:#3b9a91;box-shadow:0 0 8px rgba(59,154,145,.35)}
.model-health-sub{margin-top:3px;color:#708793;font:9px/1.4 Consolas,"Courier New",monospace;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.model-health-actions{display:flex;align-items:center;gap:7px}
.graphdb-status{flex:0 0 auto;display:inline-flex;align-items:center;gap:6px;padding:6px 9px;border-radius:999px;border:1px solid #b8dcd6;background:#e8f6f3;color:#2f806f;font-size:9px;font-weight:900;text-transform:uppercase;letter-spacing:.06em}.graphdb-status.offline{border-color:#e0bfc3;background:#fbefef;color:#a3575f}.graphdb-status.checking{border-color:#c9d6dc;background:#f1f5f7;color:#6c8490}.graphdb-status-dot{width:6px;height:6px;border-radius:50%;background:currentColor}
.graphdb-refresh{width:29px;height:29px;padding:0;display:grid;place-items:center;border:1px solid #c2d6de;border-radius:8px;background:#fff;color:#4d7180}.graphdb-refresh:hover{background:#edf5f8}.graphdb-refresh svg{width:14px;height:14px}.graphdb-refresh.spinning svg{animation:graphdbSpin .8s linear infinite}@keyframes graphdbSpin{to{transform:rotate(360deg)}}
.model-status-row{margin-top:13px;padding:12px 13px;border:1px solid #c9dce3;border-radius:11px;background:linear-gradient(135deg,#f8fcfd,#eef6f8);display:flex;align-items:center;justify-content:space-between;gap:14px}
.model-status-main{display:flex;align-items:center;gap:11px;min-width:0}.model-status-icon{width:34px;height:34px;border-radius:9px;display:grid;place-items:center;background:#e6f2f7;border:1px solid #b9d6e1;color:#3b7e9e;flex:0 0 auto}.model-status-icon svg{width:18px;height:18px}.model-status-copy{min-width:0}.model-status-title{display:flex;align-items:center;gap:7px;color:#294a5b;font-size:11px;font-weight:900;text-transform:uppercase;letter-spacing:.055em}.model-status-sub{margin-top:3px;color:#708793;font:9px/1.4 Consolas,"Courier New",monospace;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:360px}.model-status-actions{display:flex;align-items:center;gap:7px}.model-status{flex:0 0 auto;display:inline-flex;align-items:center;gap:6px;padding:6px 9px;border-radius:999px;border:1px solid #b8dcd6;background:#e8f6f3;color:#2f806f;font-size:9px;font-weight:900;text-transform:uppercase;letter-spacing:.06em}.model-status.offline{border-color:#e0bfc3;background:#fbefef;color:#a3575f}.model-status.checking{border-color:#c9d6dc;background:#f1f5f7;color:#6c8490}.model-status-dot{width:6px;height:6px;border-radius:50%;background:currentColor}.model-refresh{width:29px;height:29px;padding:0;display:grid;place-items:center;border:1px solid #c2d6de;border-radius:8px;background:#fff;color:#4d7180}.model-refresh:hover{background:#edf5f8}.model-refresh svg{width:14px;height:14px}.model-refresh.spinning svg{animation:modelSpin .8s linear infinite}@keyframes modelSpin{to{transform:rotate(360deg)}}
.request-card{background:linear-gradient(145deg,#fff,#f2f8f7) !important}
.query-card{background:linear-gradient(145deg,#fff,#f1f7fa) !important}
.results-card{background:linear-gradient(145deg,#fff,#f3f8f9) !important}

.model-select,.prompt-area{
    color:#294a5b !important;
    background:#fbfdfe !important;
    border:1px solid #bfd3dc !important;
    box-shadow:inset 0 1px 3px rgba(46,78,92,.045) !important;
}
.model-select{height:46px;border-radius:9px}
.prompt-area{border-radius:10px;font-size:14px;line-height:1.65}
.model-select:focus,.prompt-area:focus{
    border-color:#78aebb !important;
    box-shadow:0 0 0 3px rgba(74,148,165,.12) !important;
}
.prompt-area::placeholder{color:#8ba1aa !important}
.prompt-hint{color:#657e8a !important;font-size:12px}
.model-meta,.shortcut{color:#708793 !important}
.model-meta .active{color:#338d80 !important;font-weight:850}

.action-btn{
    height:46px;border-radius:9px;
    border:1px solid #4d89a8;
    background:linear-gradient(135deg,#4f91b2,#397ca0);
    color:#fff;
    box-shadow:0 5px 12px rgba(57,124,160,.16);
}
.action-btn:hover{background:linear-gradient(135deg,#3f82a4,#326f90)}

.run-btn{
    height:46px;border-radius:9px;
    border:1px solid #45988f;
    background:linear-gradient(135deg,#58afa7,#3e9991);
    box-shadow:0 6px 15px rgba(61,153,145,.18);
}
.run-btn:hover{filter:brightness(1.04)}

kbd{
    background:#f2f7f9;color:#426171;
    border:1px solid #c0d2da;border-bottom-color:#aabfc9;
}

.code-wrap{background:#fff !important}
.code-area{
    color:#315e70 !important;
    background:#fff !important;
}
.code-area::placeholder{color:#91a8b2 !important}
.copy-btn{
    background:#fff !important;color:#416475 !important;
    border-color:#bfd2db !important;border-radius:8px;
    font-weight:850;
    box-shadow:0 2px 7px rgba(69,95,108,.08);
}
.copy-btn:hover{background:#edf5f8 !important}

.result-toolbar{
    background:#edf5f7 !important;
    color:#5e7885 !important;
    border-bottom:1px solid #d0dfe5 !important;
}
.result-count{color:#3d9188 !important}
.results-body{background:#f8fbfc !important}
.result-content{color:#365c6d !important}
.placeholder{color:#8198a3 !important}
.placeholder strong{color:#3c819d !important;font-size:15px}
.placeholder span{color:#7c939e !important}


.loading{background:rgba(232,242,245,.72);backdrop-filter:blur(4px)}
.loading-card{
    border:1px solid #bcd2db;background:#f9fcfd;
    box-shadow:0 20px 60px rgba(67,93,107,.18);color:#365969;
}
.spinner{border-color:#c8dce3;border-top-color:var(--teal)}
.toast{
    border:1px solid #bfd3dc;background:#f8fbfc;color:#3d5f6d;
    box-shadow:0 10px 25px rgba(67,93,107,.14);
}
.toast.error{border-color:#d9aeb2;color:#99515a}
.toast.ok{border-color:#9fcfc6;color:#327b68}

</style>
</head>

<body>
<div class="shell">

<header class="header">
    <div class="brand">
        <div class="brand-mark">
            <svg viewBox="0 0 24 24" fill="none">
                <path d="M5 7.5 12 4l7 3.5-7 3.5-7-3.5Z" stroke="#38a6ff" stroke-width="1.5"/>
                <path d="M5 12l7 3.5 7-3.5M5 16.5l7 3.5 7-3.5" stroke="#27c3a2" stroke-width="1.5"/>
                <circle cx="12" cy="7.5" r="1.5" fill="#eaf2f6"/>
            </svg>
        </div>
        <div>
            <div class="brand-title">LLM4CIA</div>
            <div class="brand-sub">Industrial Knowledge Graph-Driven Change Impact Analysis</div>
        </div>
    </div>
    <div class="header-right">
        <a class="github-header-link" href="https://github.com/HRAhvanouee/LLM4CIA" target="_blank" rel="noopener noreferrer" aria-label="LLM4CIA GitHub Repository" title="LLM4CIA GitHub Repository">
            <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.57.1.78-.25.78-.55v-2.13c-3.2.7-3.87-1.54-3.87-1.54-.52-1.33-1.28-1.68-1.28-1.68-1.04-.71.08-.7.08-.7 1.15.08 1.76 1.18 1.76 1.18 1.03 1.76 2.69 1.25 3.35.95.1-.74.4-1.25.73-1.54-2.56-.29-5.26-1.28-5.26-5.69 0-1.26.45-2.29 1.18-3.1-.12-.29-.51-1.47.11-3.06 0 0 .96-.31 3.15 1.18a10.94 10.94 0 0 1 5.74 0c2.19-1.49 3.15-1.18 3.15-1.18.62 1.59.23 2.77.11 3.06.73.81 1.18 1.84 1.18 3.1 0 4.42-2.71 5.4-5.28 5.68.41.35.78 1.04.78 2.1v3.11c0 .3.21.66.79.55A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z"/>
            </svg>
        </a>
    </div>
</header>

<main class="workspace">

    <section class="column">

<article class="card model-card">
            <div class="card-head">
                <div class="card-title-wrap">
                    <div class="card-title">
                        <span class="card-number" aria-label="AI inference engine">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true">
            <rect x="5" y="5" width="14" height="14" rx="4" stroke="currentColor" stroke-width="1.7"/>
            <path d="M9 3v2M12 3v2M15 3v2M9 19v2M12 19v2M15 19v2M3 9h2M3 12h2M3 15h2M19 9h2M19 12h2M19 15h2" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>
            <circle cx="12" cy="12" r="1.4" fill="currentColor"/>
        </svg>
    </span>
                        <span>AI Inference Engine</span>
                    </div>
                </div>
                <span class="card-tag">Model Selection</span>
            </div>
            <div class="card-body">
                <div class="model-row">
                    <select id="model" class="model-select">
                        {% for model in models %}
                        <option value="{{ model }}" {% if model == default_model %}selected{% endif %}>{{ model }}</option>
                        {% endfor %}
                    </select>
                    <button class="action-btn" onclick="selectModel()">Apply</button>
                </div>


                <div class="model-health" aria-live="polite">
                    <div class="model-health-main">
                        <div class="model-health-icon" aria-hidden="true">
                            <svg viewBox="0 0 24 24" fill="none"><ellipse cx="12" cy="5.5" rx="7" ry="3" stroke="currentColor" stroke-width="1.5"/><path d="M5 5.5v6c0 1.66 3.13 3 7 3s7-1.34 7-3v-6M5 11.5v6c0 1.66 3.13 3 7 3s7-1.34 7-3v-6" stroke="currentColor" stroke-width="1.5"/></svg>
                        </div>
                        <div class="model-health-copy">
                            <div class="model-health-title"><span id="graphdbDot" class="graphdb-dot"></span><span>GraphDB</span></div>
                            <div id="graphdbEndpoint" class="model-health-sub">Checking repository connection…</div>
                        </div>
                    </div>
                    <div class="model-health-actions">
                        <span id="graphdbStatus" class="graphdb-status checking"><span class="graphdb-status-dot"></span> Checking</span>
                        <button id="graphdbRefresh" class="graphdb-refresh" onclick="checkGraphDB()" aria-label="Refresh GraphDB status" title="Refresh GraphDB status"><svg viewBox="0 0 24 24" fill="none"><path d="M20 11a8 8 0 0 0-14.9-4M4 5v4h4M4 13a8 8 0 0 0 14.9 4M20 19v-4h-4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
                    </div>
                </div>
                <div class="model-status-row" aria-live="polite">
                    <div class="model-status-main">
                        <div class="model-status-icon" aria-hidden="true">
                            <svg viewBox="0 0 24 24" fill="none"><rect x="5" y="5" width="14" height="14" rx="3" stroke="currentColor" stroke-width="1.5"/><path d="M9 3v2M12 3v2M15 3v2M9 19v2M12 19v2M15 19v2M3 9h2M3 12h2M3 15h2M19 9h2M19 12h2M19 15h2" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/><circle cx="12" cy="12" r="2" fill="currentColor"/></svg>
                        </div>
                        <div class="model-status-copy">
                            <div class="model-status-title"><span class="model-status-dot"></span><span>AI Model</span></div>
                            <div id="modelEndpoint" class="model-status-sub">Checking selected model connectivity…</div>
                        </div>
                    </div>
                    <div class="model-status-actions">
                        <span id="modelStatus" class="model-status checking"><span class="model-status-dot"></span> Checking</span>
                        <button id="modelRefresh" class="model-refresh" onclick="checkModel()" aria-label="Refresh AI model status" title="Refresh AI model status"><svg viewBox="0 0 24 24" fill="none"><path d="M20 11a8 8 0 0 0-14.9-4M4 5v4h4M4 13a8 8 0 0 0 14.9 4M20 19v-4h-4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
                    </div>
                </div>
            </div>
        </article>

<article class="card request-card">
            <div class="card-head">
                <div class="card-title-wrap">
                    <div class="card-title">
                        <span class="card-number" aria-label="USER REQUEST">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true">
            <path d="M5 6.5h14A2.5 2.5 0 0 1 21.5 9v6a2.5 2.5 0 0 1-2.5 2.5H11l-5 3v-3.2A2.5 2.5 0 0 1 3.5 15V9A2.5 2.5 0 0 1 5 6.5Z" stroke="currentColor" stroke-width="1.6"/>
            <path d="M7 10h10M7 13h7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
        </svg>
    </span>
                        <span>USER Request</span>
                    </div>
                </div>
                <span class="card-tag">Operator Input</span>
            </div>
            <div class="card-body request-body">
                <div class="prompt-hint">
                    Describe which analysis you want to perform on the knowledge graph.
                    LLM4CIA converts the request into executable SPARQL and sends it to GraphDB.
                </div>
                <textarea id="userRequest" class="prompt-area"
                    placeholder="Example:
Show all assets that will be considered for changes. 

You can also ask:
• Find all affected tanks, if the considered changes will be performed.
• Which parameters of tanks will be affected, if the considered changes will be performed?
• Show the properties of peroperties of changed tanks afetr performing the changes."></textarea>
                <div class="prompt-footer">
                    <div class="shortcut"><kbd>Ctrl</kbd> + <kbd>Enter</kbd> to execute</div>
                    <button id="insertButton" class="run-btn" onclick="generateQuery()">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none">
                            <path d="M5 12h13M13 6l6 6-6 6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                        </svg>
                        Generate &amp; Execute
                    </button>
                </div>
            </div>
        </article>

    </section>

    <section class="column">

<article class="card query-card">
            <div class="card-head">
                <div class="card-title-wrap">
                    <div class="card-title">
                        <span class="card-number" aria-label="Generated SPARQL">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true">
            <path d="M9 5 4 12l5 7M15 5l5 7-5 7" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
            <path d="m13 4-2 16" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
        </svg>
    </span>
                        <span>Generated SPARQL</span>
                    </div>
                </div>
                <span class="card-tag">AI Output</span>
            </div>
            <div class="code-wrap">
                <textarea id="sparql" class="code-area" readonly
                    placeholder="# Generated SPARQL query will appear here"></textarea>
                <button class="copy-btn" onclick="copyQuery()">Copy Query</button>
            </div>
        </article>

<article class="card results-card">
            <div class="card-head">
                <div class="card-title-wrap">
                    <div class="card-title">
                        <span class="card-number" aria-label="Change impact analysis">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true">
            <circle cx="12" cy="12" r="8" stroke="currentColor" stroke-width="1.6"/>
            <path d="M12 7v5l3.2 2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
            <path d="M5 5 3.5 3.5M19 5l1.5-1.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>
        </svg>
    </span>
                        <span>Change Impact Analysis</span>
                    </div>
                </div>
                <span id="resultState" class="card-tag">Awaiting Query</span>
            </div>
            <div class="result-toolbar">
                <span>GraphDB Result Stream</span>
                <span id="resultCount" class="result-count">0 RECORDS</span>
            </div>
            <div id="impact" class="results-body">
                <div class="placeholder">
                    <div>
                        <div class="placeholder-icon">
                            <svg width="44" height="44" viewBox="0 0 24 24" fill="none">
                                <circle cx="12" cy="12" r="8" stroke="#55707f" stroke-width="1.2"/>
                                <path d="M12 8v4l2.5 2" stroke="#55707f" stroke-width="1.2"/>
                            </svg>
                        </div>
                        <strong>ANALYSIS READY</strong>
                        <span>Enter an operational request to start a knowledge-graph analysis.</span>
                    </div>
                </div>
            </div>
        </article>

    </section>
</main>

</div>

<div id="loading" class="loading">
    <div class="loading-card">
        <div class="loader-row">
            <div class="spinner"></div>
            <span>RUNNING KNOWLEDGE-GRAPH ANALYSIS</span>
        </div>
        <div class="loading-sub">AI → SPARQL → GRAPHDB → RESULTS</div>
    </div>
</div>

<div id="toast" class="toast"></div>

<script>
function toast(message, type="ok"){
    const el=document.getElementById("toast");
    el.textContent=message;
    el.className="toast "+type;
    el.style.display="block";
    clearTimeout(window.toastTimer);
    window.toastTimer=setTimeout(()=>el.style.display="none",3000);
}

function selectModel(){ checkModel(true); }

function setModelStatus(online, model, endpoint, message=""){
    const status=document.getElementById("modelStatus");
    const endpointEl=document.getElementById("modelEndpoint");
    status.classList.remove("offline","checking");
    if(online){
        status.innerHTML='<span class="model-status-dot"></span> Online';
        endpointEl.textContent=(model || "Selected model")+" • "+(endpoint || "Inference service connected");
    }else{
        status.classList.add("offline");
        status.innerHTML='<span class="model-status-dot"></span> Offline';
        endpointEl.textContent=message || ((model || "Selected model")+" is unavailable");
    }
}

async function checkModel(showToast=false){
    const model=document.getElementById("model").value;
    const status=document.getElementById("modelStatus");
    const refresh=document.getElementById("modelRefresh");
    const endpointEl=document.getElementById("modelEndpoint");
    status.classList.remove("offline"); status.classList.add("checking");
    status.innerHTML='<span class="model-status-dot"></span> Checking';
    endpointEl.textContent="Checking selected model connectivity…";
    refresh.classList.add("spinning"); refresh.disabled=true;
    try{
        const response=await fetch("/model-status?model="+encodeURIComponent(model),{cache:"no-store"});
        const data=await response.json();
        if(!response.ok || !data.online) throw new Error(data.error || "AI model is not reachable.");
        setModelStatus(true,data.model,data.endpoint);
        if(showToast) toast("AI model connected: "+model);
    }catch(error){
        setModelStatus(false,model,"",error.message);
        if(showToast) toast(error.message,"error");
    }finally{
        refresh.classList.remove("spinning"); refresh.disabled=false;
    }
}

function setGraphDBStatus(online, endpoint, message=""){
    const status=document.getElementById("graphdbStatus");
    const dot=document.getElementById("graphdbDot");
    const endpointEl=document.getElementById("graphdbEndpoint");
    status.classList.remove("offline","checking");
    if(online){
        status.innerHTML='<span class="graphdb-status-dot"></span> Online';
        dot.style.background="#3b9a91"; dot.style.boxShadow="0 0 8px rgba(59,154,145,.35)";
        endpointEl.textContent=endpoint || "Repository connected";
    }else{
        status.classList.add("offline");
        status.innerHTML='<span class="graphdb-status-dot"></span> Offline';
        dot.style.background="#b45d65"; dot.style.boxShadow="0 0 8px rgba(180,93,101,.25)";
        endpointEl.textContent=message || endpoint || "Repository unavailable";
    }
}

async function checkGraphDB(){
    const status=document.getElementById("graphdbStatus");
    const refresh=document.getElementById("graphdbRefresh");
    const endpointEl=document.getElementById("graphdbEndpoint");
    status.classList.remove("offline"); status.classList.add("checking");
    status.innerHTML='<span class="graphdb-status-dot"></span> Checking';
    endpointEl.textContent="Checking repository connection…";
    refresh.classList.add("spinning"); refresh.disabled=true;
    try{
        const response=await fetch("/graphdb-status",{cache:"no-store"});
        const data=await response.json();
        if(!response.ok || !data.online) throw new Error(data.error || "GraphDB is not reachable.");
        setGraphDBStatus(true,data.endpoint);
    }catch(error){
        setGraphDBStatus(false,"",error.message);
    }finally{
        refresh.classList.remove("spinning"); refresh.disabled=false;
    }
}

function setResultPlaceholder(title, text){
    document.getElementById("impact").innerHTML=
        '<div class="placeholder"><div>'+
        '<strong>'+title+'</strong><span>'+text+'</span>'+
        '</div></div>';
}

function escapeHtml(text){
    return String(text)
        .replaceAll("&","&amp;")
        .replaceAll("<","&lt;")
        .replaceAll(">","&gt;")
        .replaceAll('"',"&quot;")
        .replaceAll("'","&#039;");
}

async function generateQuery(){
    const userRequest=document.getElementById("userRequest").value.trim();
    const model=document.getElementById("model").value;
    const impact=document.getElementById("impact");
    const sparql=document.getElementById("sparql");
    const button=document.getElementById("insertButton");
    const loading=document.getElementById("loading");

    if(!userRequest){
        toast("Please enter a natural-language request.","error");
        document.getElementById("userRequest").focus();
        return;
    }

    button.disabled=true;
    setModelStatus(true,model,"");
    document.getElementById("resultState").textContent="Processing";
    document.getElementById("resultCount").textContent="PROCESSING";
    sparql.value="";
    setResultPlaceholder(
        "ANALYSIS IN PROGRESS",
        "The Orchestrator is coordinating the SPARQL and Change Impact agents."
    );
    loading.style.display="flex";

    try{
        const response=await fetch("/analyze",{
            method:"POST",
            headers:{"Content-Type":"application/json"},
            body:JSON.stringify({request:userRequest,model:model})
        });

        const data=await response.json();

        if(!response.ok || !data.success){
            throw new Error(data.error || "Server error.");
        }

        sparql.value=data.query || "";

        const resultText=data.results || "No GraphDB results.";
        const impactText=data.impact || "No impact analysis returned.";
        const summaryText=data.summary || "";

        impact.innerHTML=
            '<div class="result-content">'+
                '<strong>GraphDB Evidence</strong>\n\n'+escapeHtml(resultText)+
                '\n\n<strong>Change Impact Analysis Agent</strong>\n\n'+escapeHtml(impactText)+
                '\n\n<strong>Orchestrator Summary</strong>\n\n'+escapeHtml(summaryText)+
            '</div>';

        const lines=(resultText || "").split("\n").filter(x=>x.startsWith("Result "));
        document.getElementById("resultCount").textContent=lines.length+" RECORDS";
        document.getElementById("resultState").textContent="Complete";
        checkModel(false);

        toast("Multi-agent analysis completed successfully.");
    }catch(error){
        console.error(error);
        sparql.value="";
        setResultPlaceholder("ANALYSIS FAILED",error.message);
        document.getElementById("resultState").textContent="Error";
        document.getElementById("resultCount").textContent="ERROR";
        setModelStatus(false,model,"","Model request failed.");
        toast(error.message,"error");
    }finally{
        button.disabled=false;
        loading.style.display="none";
    }
}

async function copyQuery(){
    const query=document.getElementById("sparql").value;
    if(!query.trim()){
        toast("There is no generated query to copy.","error");
        return;
    }

    try{
        await navigator.clipboard.writeText(query);
    }catch(error){
        const temp=document.createElement("textarea");
        temp.value=query;
        document.body.appendChild(temp);
        temp.select();
        document.execCommand("copy");
        temp.remove();
    }
    toast("SPARQL query copied to clipboard.");
}

checkGraphDB();
checkModel(false);
setInterval(checkGraphDB,30000);
setInterval(()=>checkModel(false),30000);

document.getElementById("userRequest").addEventListener("keydown",function(event){
    if((event.ctrlKey || event.metaKey) && event.key==="Enter"){
        event.preventDefault();
        generateQuery();
    }
});

document.getElementById("model").addEventListener("change",function(){
    checkModel(false);
});
</script>
</body>
</html>
"""


# ================================================================
# Routes
# ================================================================

@app.route("/", methods=["GET"])
def index():
    return render_template_string(HTML, models=AI_MODELS, default_model=DEFAULT_MODEL)


@app.route("/analyze", methods=["POST"])
def analyze():
    try:
        data = request.get_json(silent=True)
        if not data:
            return jsonify({"success": False, "error": "No JSON data received."}), 400

        user_request = str(data.get("request", "")).strip()
        selected_model = str(data.get("model", DEFAULT_MODEL)).strip()

        if not user_request:
            return jsonify({"success": False, "error": "Please enter a request."}), 400

        if selected_model not in AI_MODELS:
            return jsonify({"success": False, "error": f"Unknown AI model: {selected_model}"}), 400

        print("\n" + "=" * 78)
        print("LLM4CIA MULTI-AGENT REQUEST")
        print("=" * 78)
        print(f"Model: {selected_model}")
        print(f"Request: {user_request}")

        result = run_llm4cia(user_request=user_request, selected_model=selected_model)

        print("\nGenerated SPARQL:")
        print("-" * 78)
        print(result["query"])
        print("-" * 78)

        print("\nChange Impact Analysis (JSON):")
        print(result["impact"])

        return jsonify({"success": True, **result})

    except Exception as exc:
        print("\nERROR:")
        print(str(exc))
        msg = str(exc)
        low = msg.lower()
        if "quota exceeded" in low or "rate limit" in low or "429" in low:
            return jsonify({
                "success": False,
                "error": msg,
                "error_type": "rate_limit"
            }), 429
        return jsonify({"success": False, "error": msg}), 500


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "running",
        "architecture": "langchain-subagents-iterative-cia",
        "graphdb": GRAPHDB_ENDPOINT,
        "kiconnect_base_url": KICONNECT_BASE_URL,
        "models": AI_MODELS,
        "max_cia_iterations": MAX_CIA_ITERATIONS,
        "agents": ["orchestrator", "sparql_query_agent", "change_impact_agent"],
    })


@app.route("/graphdb-status", methods=["GET"])
def graphdb_status():
    try:
        sparql = SPARQLWrapper(GRAPHDB_ENDPOINT)
        sparql.setQuery("ASK { ?s ?p ?o }")
        sparql.setReturnFormat(JSON)
        sparql.setTimeout(4)
        result = sparql.query().convert()
        return jsonify({
            "online": True,
            "status": "online",
            "endpoint": GRAPHDB_ENDPOINT,
            "responded": bool(result.get("boolean", True)),
        })
    except Exception as exc:
        return jsonify({
            "online": False,
            "status": "offline",
            "endpoint": GRAPHDB_ENDPOINT,
            "error": str(exc),
        }), 503


@app.route("/model-status", methods=["GET"])
def model_status():
    model_name = str(request.args.get("model", DEFAULT_MODEL)).strip()
    if model_name not in AI_MODELS:
        return jsonify({
            "online": False,
            "status": "offline",
            "model": model_name,
            "error": "Unknown AI model."
        }), 400

    if not KICONNECT_API_KEY:
        return jsonify({
            "online": False,
            "status": "offline",
            "model": model_name,
            "endpoint": KICONNECT_BASE_URL,
            "error": "KICONNECT_API_KEY is not configured."
        }), 503

    try:
        response = requests.get(
            f"{KICONNECT_BASE_URL.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {KICONNECT_API_KEY}"},
            timeout=4,
        )
        response.raise_for_status()
        payload = response.json()

        available_items = []
        if isinstance(payload, dict) and isinstance(payload.get("data"), list):
            available_items = payload["data"]
        elif isinstance(payload, list):
            available_items = payload

        model_ids = {
            str(item.get("id", "")).strip()
            for item in available_items
            if isinstance(item, dict)
        }

        if model_ids and model_name not in model_ids:
            return jsonify({
                "online": False,
                "status": "offline",
                "model": model_name,
                "endpoint": KICONNECT_BASE_URL,
                "error": "Model is not reported by the inference service."
            }), 503

        return jsonify({
            "online": True,
            "status": "online",
            "model": model_name,
            "endpoint": KICONNECT_BASE_URL,
            "available": bool(model_ids),
        })

    except Exception as exc:
        return jsonify({
            "online": False,
            "status": "offline",
            "model": model_name,
            "endpoint": KICONNECT_BASE_URL,
            "error": str(exc),
        }), 503


# ================================================================
# Startup
# ================================================================

if __name__ == "__main__":
    print("=" * 78)
    print("LLM4CIA — LANGCHAIN MULTI-AGENT GRAPHDB INTERFACE (PATCHED)")
    print("=" * 78)
    print(f"GraphDB: {GRAPHDB_ENDPOINT}")
    print("Web UI: http://localhost:1992")
    print(f"Default AI model: {DEFAULT_MODEL}")
    print(f"Max CIA iterations: {MAX_CIA_ITERATIONS}")
    print("Agents: Orchestrator / SPARQL Query / Change Impact")
    print("=" * 78)

    url = "http://localhost:1992/"

    def open_chrome():
        time.sleep(2)
        chrome = shutil.which("chrome")
        if not chrome:
            candidates = [
                os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
                os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
                os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
            ]
            chrome = next((p for p in candidates if os.path.exists(p)), None)

        try:
            if chrome:
                subprocess.Popen([chrome, "--new-window", url])
            else:
                webbrowser.open_new(url)
        except Exception:
            webbrowser.open_new(url)

    threading.Thread(target=open_chrome, daemon=True).start()

    app.run(
        host="127.0.0.1",
        port=1992,
        debug=True,
        use_reloader=False
    )