"use strict";

const uiConfig = JSON.parse(document.getElementById("llm4cia-config").textContent);
let modelCheckSequence = 0;
let evidenceQueries = [];

function clearQuerySelection() {
    evidenceQueries = [];
    const select = document.getElementById("queryPacket");
    const empty = document.createElement("option");
    empty.value = "";
    empty.textContent = "No executable query";
    select.replaceChildren(empty);
    select.value = "";
    select.disabled = true;
    document.getElementById("sparql").value = "";
    document.getElementById("copyQueryButton").disabled = true;
}

function selectEvidenceQuery() {
    const select = document.getElementById("queryPacket");
    const entry = evidenceQueries[Number(select.value)];
    document.getElementById("sparql").value = entry ? entry.query : "";
    document.getElementById("copyQueryButton").disabled = !entry;
}

function populateQuerySelection(data) {
    clearQuerySelection();
    const byQuery = new Map();
    const packets = Array.isArray(data.evidence_packets) ? data.evidence_packets : [];
    for (const packet of packets) {
        if (!packet || packet.source_task === "selected_change_context" || typeof packet.query !== "string") continue;
        const query = packet.query.trim();
        if (!/^(?:PREFIX|BASE|SELECT|ASK)\b/i.test(query)) continue;
        if (!byQuery.has(query)) byQuery.set(query, {query, packetIds: []});
        const packetId = typeof packet.packet_id === "string" ? packet.packet_id : "Evidence";
        const entry = byQuery.get(query);
        if (!entry.packetIds.includes(packetId)) entry.packetIds.push(packetId);
    }
    evidenceQueries = Array.from(byQuery.values());
    if (!evidenceQueries.length) return;
    const select = document.getElementById("queryPacket");
    const options = evidenceQueries.map((entry, index) => {
        const option = document.createElement("option");
        option.value = String(index);
        option.textContent = entry.packetIds.join(", ");
        return option;
    });
    select.replaceChildren(...options);
    select.disabled = false;
    select.value = "0";
    selectEvidenceQuery();
}

function toast(message, type = "ok") {
    const element = document.getElementById("toast");
    element.textContent = message;
    element.className = "toast " + type;
    element.style.display = "block";
    clearTimeout(window.toastTimer);
    window.toastTimer = setTimeout(() => { element.style.display = "none"; }, 3500);
}

function statusBadge(element, dotClass, text) {
    const dot = document.createElement("span");
    dot.className = dotClass;
    element.replaceChildren(dot, document.createTextNode(" " + text));
}

function selectedProvider() {
    return document.getElementById("provider").value;
}

function selectModel() {
    checkModel(true);
}

function setModelStatus(online, model, endpoint, message = "") {
    const status = document.getElementById("modelStatus");
    status.classList.remove("offline", "checking");
    status.classList.toggle("offline", !online);
    statusBadge(status, "model-status-dot", online ? "Available" : "Offline");
    document.getElementById("modelEndpoint").textContent = online
        ? (model || "Selected model") + " • " + (endpoint || "Model listing available")
        : message || (model || "Selected model") + " is unavailable";
}

async function checkModel(showToast = false) {
    const provider = selectedProvider();
    const model = document.getElementById("model").value;
    const sequence = ++modelCheckSequence;
    const status = document.getElementById("modelStatus");
    const refresh = document.getElementById("modelRefresh");
    status.classList.remove("offline");
    status.classList.add("checking");
    statusBadge(status, "model-status-dot", "Checking");
    document.getElementById("modelEndpoint").textContent = "Checking selected provider and model…";
    refresh.classList.add("spinning");
    refresh.disabled = true;
    try {
        const params = new URLSearchParams({provider, model});
        const response = await fetch("/model-status?" + params.toString(), {cache: "no-store"});
        const data = await response.json();
        if (sequence !== modelCheckSequence) return;
        if (!response.ok || !data.online) throw new Error(data.error || "The selected model is unavailable.");
        setModelStatus(true, data.model, data.endpoint);
        if (showToast) toast("Selected model is available: " + model);
    } catch (error) {
        if (sequence !== modelCheckSequence) return;
        setModelStatus(false, model, "", error.message);
        if (showToast) toast(error.message, "error");
    } finally {
        if (sequence === modelCheckSequence) {
            refresh.classList.remove("spinning");
            refresh.disabled = false;
        }
    }
}

function changeProvider() {
    const provider = uiConfig.providers[selectedProvider()];
    const select = document.getElementById("model");
    const options = provider.models.map((model) => {
        const option = document.createElement("option");
        option.value = model;
        option.textContent = model;
        option.selected = model === provider.default_model;
        return option;
    });
    select.replaceChildren(...options);
    checkModel(false);
}

function setGraphDBStatus(online, endpoint, message = "") {
    const status = document.getElementById("graphdbStatus");
    const dot = document.getElementById("graphdbDot");
    status.classList.remove("offline", "checking");
    status.classList.toggle("offline", !online);
    statusBadge(status, "graphdb-status-dot", online ? "Online" : "Offline");
    dot.style.background = online ? "#3b9a91" : "#b45d65";
    document.getElementById("graphdbEndpoint").textContent = online
        ? endpoint || "Local graph connected"
        : message || endpoint || "Repository unavailable";
}

async function checkGraphDB() {
    const status = document.getElementById("graphdbStatus");
    const refresh = document.getElementById("graphdbRefresh");
    status.classList.remove("offline");
    status.classList.add("checking");
    statusBadge(status, "graphdb-status-dot", "Checking");
    document.getElementById("graphdbEndpoint").textContent = "Checking repository connection…";
    refresh.classList.add("spinning");
    refresh.disabled = true;
    try {
        const response = await fetch("/graphdb-status", {cache: "no-store"});
        const data = await response.json();
        if (!response.ok || !data.online) throw new Error(data.error || "Knowledge graph is unavailable.");
        const description = data.backend === "rdflib" ? "Local Turtle graph • " + data.triple_count + " triples" : data.endpoint;
        setGraphDBStatus(true, description);
    } catch (error) {
        setGraphDBStatus(false, "", error.message);
    } finally {
        refresh.classList.remove("spinning");
        refresh.disabled = false;
    }
}

function setResultPlaceholder(title, text) {
    const placeholder = document.createElement("div");
    placeholder.className = "placeholder";
    const body = document.createElement("div");
    const heading = document.createElement("strong");
    const detail = document.createElement("span");
    heading.textContent = title;
    detail.textContent = text;
    body.append(heading, detail);
    placeholder.append(body);
    document.getElementById("impact").replaceChildren(placeholder);
}

function parseChangeIndices(value) {
    if (!value.trim()) return null;
    const tokens = value.split(",").map((token) => token.trim());
    if (tokens.some((token) => !/^[0-9]+$/.test(token))) {
        throw new Error("Enter change numbers separated by commas, for example 1, 3.");
    }
    const indices = tokens.map(Number);
    if (indices.some((number) => !Number.isSafeInteger(number) || number <= 0)) {
        throw new Error("Change numbers must be positive whole numbers.");
    }
    if (new Set(indices).size !== indices.length) throw new Error("Each change number must appear only once.");
    return indices;
}

async function loadChangeCatalog() {
    const button = document.getElementById("changeCatalogButton");
    const output = document.getElementById("changeCatalog");
    button.disabled = true;
    output.hidden = false;
    output.textContent = "Loading change records…";
    try {
        const listUri = document.getElementById("changeListUri").value.trim();
        const query = listUri ? "?" + new URLSearchParams({list_uri: listUri}).toString() : "";
        const response = await fetch("/changes" + query, {cache: "no-store"});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Change records are unavailable.");
        output.textContent = data.records.length ? data.records.map((record) => {
            const number = record.number === null || record.number === undefined ? "Unnumbered" : "Change " + record.number;
            const target = (record.target_uris || []).join(", ") || "Target unresolved";
            return number + " • " + (record.type || "Unknown operation") + "\n" + target;
        }).join("\n\n") : "No change records found.";
    } catch (error) {
        output.textContent = error.message;
    } finally {
        button.disabled = false;
    }
}

function readable(value, fallback = "") {
    if (value === null || value === undefined || value === "") return fallback;
    return typeof value === "string" ? value : JSON.stringify(value, null, 2);
}

function usageSummary(data) {
    const usage = data.usage;
    if (data.cache && data.cache.hit) return "Local result cache • 0 new model calls • 0 new model tokens";
    if (!usage) return "Provider usage was not reported.";
    const count = (value) => Number.isFinite(value) ? value.toLocaleString() : "not reported";
    const totals = usage.totals || {};
    const lines = [
        "Model calls: " + count(usage.model_calls),
        "Input tokens: " + count(totals.input_tokens),
        "Output tokens: " + count(totals.output_tokens),
        "Cached input tokens: " + count(totals.cached_input_tokens),
        "Reasoning tokens (included in output): " + count(totals.reasoning_tokens),
    ];
    if (usage.usage_complete === false) lines.push("Some token counts are unavailable; these figures are not a complete cost total.");
    if (usage.budget_exhausted || usage.output_limit_reached || usage.input_character_limit_reached) lines.push("Inference budget reached; inspect the incomplete-analysis status.");
    if (data.cache) lines.push("Result cache: " + data.cache.status);
    for (const call of usage.calls || []) {
        lines.push("Call " + call.call + " • " + call.stage + " • " + call.status + " • input " + count(call.input_tokens) + " / output " + count(call.output_tokens));
    }
    return lines.join("\n");
}

function renderAnalysis(data, provider, model, requestedIndices) {
    const content = document.createElement("div");
    content.className = "result-content";
    const chosen = data.selected_change_indices || data.change_indices || requestedIndices;
    const selection = Array.isArray(data.selected_changes) && data.selected_changes.length
        ? data.selected_changes.map((record) => "Change " + (record.number ?? record.uri) + " • " + (record.type || "Unknown operation") + " • " + record.uri).join("\n")
        : Array.isArray(chosen) && chosen.length ? chosen.join(", ") : "Selected through the natural-language request";
    const sections = [
        ["Analysis selection", "Provider: " + uiConfig.providers[provider].label + "\nModel: " + model + "\nChange records: " + selection],
        ["Change Impact Analysis Agent", readable(data.impact || data.impact_json, "No impact analysis returned.")],
        ["Orchestrator Summary", readable(data.summary)],
        ["Model usage", usageSummary(data)],
    ];
    for (const [title, text] of sections) {
        const heading = document.createElement("h3");
        heading.textContent = title;
        const body = document.createElement("div");
        body.dir = "auto";
        body.textContent = text;
        content.append(heading, body);
    }
    if (uiConfig.show_evidence_details) {
        const evidence = document.createElement("details");
        const evidenceTitle = document.createElement("summary");
        evidenceTitle.textContent = "Graph evidence and row references";
        const evidenceBody = document.createElement("div");
        evidenceBody.textContent = readable(data.results, "No graph evidence returned.");
        evidence.append(evidenceTitle, evidenceBody);
        content.append(evidence);
    }
    document.getElementById("impact").replaceChildren(content);
}

async function generateQuery() {
    const userRequest = document.getElementById("userRequest").value.trim();
    const provider = selectedProvider();
    const model = document.getElementById("model").value;
    if (!userRequest) {
        toast("Please enter a natural-language request.", "error");
        document.getElementById("userRequest").focus();
        return;
    }
    let changeIndices;
    try {
        changeIndices = parseChangeIndices(document.getElementById("changeNumbers").value);
    } catch (error) {
        toast(error.message, "error");
        document.getElementById("changeNumbers").focus();
        return;
    }
    const button = document.getElementById("insertButton");
    const loading = document.getElementById("loading");
    const resultState = document.getElementById("resultState");
    const resultCount = document.getElementById("resultCount");
    button.disabled = true;
    document.getElementById("provider").disabled = true;
    document.getElementById("model").disabled = true;
    resultState.textContent = "Processing";
    if (resultCount) resultCount.textContent = "PROCESSING";
    clearQuerySelection();
    setResultPlaceholder("ANALYSIS IN PROGRESS", "The Orchestrator is coordinating the SPARQL and Change Impact agents.");
    loading.style.display = "flex";
    try {
        const payload = {request: userRequest, provider, model, change_indices: changeIndices};
        const listUri = document.getElementById("changeListUri").value.trim();
        if (listUri) payload.change_list_uri = listUri;
        const response = await fetch("/analyze", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (!response.ok || !data.success) throw new Error(data.error || "Analysis could not be completed.");
        populateQuerySelection(data);
        renderAnalysis(data, provider, model, changeIndices);
        if (resultCount) {
            const rows = Array.isArray(data.evidence_packets)
                ? data.evidence_packets.reduce((count, packet) => count + (Number(packet.visible_row_count) || 0), 0)
                : readable(data.results).split("\n").filter((line) => /^Q\d+:R\d+\s*\|/.test(line)).length;
            resultCount.textContent = rows + " EVIDENCE ROWS";
        }
        const incomplete = data.complete === false || data.analysis_status === "incomplete" || Boolean(data.impact_json && data.impact_json.needs_more_evidence);
        resultState.textContent = incomplete ? "Incomplete evidence" : "Complete";
        toast(incomplete ? "Analysis returned with evidence gaps." : "Multi-agent analysis completed.");
    } catch (error) {
        clearQuerySelection();
        setResultPlaceholder("ANALYSIS FAILED", error.message);
        resultState.textContent = "Error";
        if (resultCount) resultCount.textContent = "ERROR";
        toast(error.message, "error");
    } finally {
        button.disabled = false;
        document.getElementById("provider").disabled = false;
        document.getElementById("model").disabled = false;
        loading.style.display = "none";
    }
}

async function copyQuery() {
    const query = document.getElementById("sparql").value;
    if (document.getElementById("copyQueryButton").disabled || !query.trim()) { toast("There is no executable query to copy.", "error"); return; }
    try {
        await navigator.clipboard.writeText(query);
    } catch (error) {
        const temporary = document.createElement("textarea");
        temporary.value = query;
        document.body.append(temporary);
        temporary.select();
        document.execCommand("copy");
        temporary.remove();
    }
    toast("SPARQL query copied to clipboard.");
}

document.getElementById("provider").addEventListener("change", changeProvider);
document.getElementById("queryPacket").addEventListener("change", selectEvidenceQuery);
document.getElementById("changeCatalogButton").addEventListener("click", loadChangeCatalog);
document.getElementById("model").addEventListener("change", () => checkModel(false));
document.getElementById("userRequest").addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        event.preventDefault();
        if (!document.getElementById("insertButton").disabled) generateQuery();
    }
});
checkGraphDB();
checkModel(false);
setInterval(checkGraphDB, 30000);
setInterval(() => checkModel(false), 30000);
