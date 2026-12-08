(() => {
  'use strict';

  const pageSize = 10;
  const missing = '—';
  const approaches = new Map([['direct', 'Direct LLM'], ['single', 'Single agent'], ['multi', 'Multi-agent']]);
  const conditions = new Map([['no_graph', 'Without'], ['kg', 'With']]);
  const outcomes = new Map([['scored', 'Scored'], ['unscored', 'Completed'], ['error', 'Error'], ['stopped', 'Stopped'], ['not_run', 'Not run']]);
  const categories = new Map([['parameter', 'Parameter'], ['structural', 'Structural'], ['composite', 'Composite']]);
  const scopes = new Map([['single_target', 'Single verified target'], ['multi_target', 'Multiple verified targets'],
    ['incomplete', 'Incomplete source'], ['conflicting', 'Conflicting source'], ['unresolved', 'Reference unavailable']]);
  const integer = new Intl.NumberFormat('en');
  const seconds = new Intl.NumberFormat('en', {maximumFractionDigits: 2});
  const percentage = new Intl.NumberFormat('en', {style: 'percent', maximumFractionDigits: 1});
  const query = new URLSearchParams(window.location.search);
  const isPilot = query.get('study') === 'pilot';
  const id = value => document.getElementById(value);
  const rows = id('run-rows');
  const controls = {
    case: id('case-filter'),
    architecture: id('architecture-filter'),
    evidence: id('evidence-filter'),
    outcome: id('outcome-filter'),
  };

  function element(tag, value, className) {
    const result = document.createElement(tag);
    if (value !== undefined && value !== null) result.textContent = value;
    if (className) result.className = className;
    return result;
  }

  function cell(row, value, className) {
    const result = element('td', value, className);
    row.append(result);
    return result;
  }

  function note(cellElement, value) {
    cellElement.append(element('span', value, 'subline'));
  }

  const formatInteger = number => Number.isFinite(number) ? integer.format(number) : missing;
  const formatRate = number => Number.isFinite(number) ? percentage.format(number) : missing;
  const formatSeconds = number => Number.isFinite(number) ? `${seconds.format(number)} s` : missing;
  const formatCountPair = (first, second) => Number.isFinite(first) || Number.isFinite(second)
    ? `${formatInteger(first)} / ${formatInteger(second)}` : missing;
  const usedInference = run => run.inference_attempted ?? run.requests > 0;
  const completed = run => ['scored', 'unscored'].includes(run.outcome);
  const endpointScore = run => Number.isFinite(run.score?.f1);
  const hasEvidenceGap = run => completed(run) && run.score?.status === 'insufficient_evidence';

  function renderRun(run, info) {
    const row = element('tr');
    const header = element('th', run.case_id);
    header.scope = 'row';
    if (info?.title && info.title !== run.case_id) header.append(element('span', info.title, 'runs-case-title'));
    if (info?.category) note(header, categories.get(info.category) ?? info.category);
    if (!isPilot && scopes.has(info?.reference_scope)) note(header, scopes.get(info.reference_scope));
    row.append(header);

    cell(row, approaches.get(run.architecture) ?? missing);
    const graphBadge = run.condition === 'kg' ? 'graph-chip graph-on' : 'graph-chip';
    cell(row).append(element('span', conditions.get(run.condition) ?? missing, graphBadge));

    const outcome = outcomes.has(run.outcome) ? run.outcome : 'not_run';
    const status = cell(row);
    const label = completed(run) && !endpointScore(run) ? 'Completed' : outcomes.get(outcome);
    status.append(element('span', label, `status-text ${outcome}`));
    if (hasEvidenceGap(run)) note(status, 'Evidence gap reported');
    if (completed(run) && !endpointScore(run)) note(status, 'Endpoint score unavailable');
    if (!usedInference(run)) note(status, 'Did not reach inference');
    else if (outcome === 'error' || outcome === 'stopped') note(status, 'Reached inference');

    const score = completed(run) ? run.score : null;
    cell(row, formatRate(score?.f1), 'numeric score-cell');
    const counts = cell(row, formatCountPair(score?.predicted_count, score?.expected_count), 'numeric');
    if (Number.isFinite(score?.expected_count)) note(counts, 'predicted / expected');
    cell(row, formatInteger(run.requests), 'numeric');
    cell(row, formatSeconds(run.latency_seconds), 'numeric');

    if (!isPilot) {
      const retrieval = run.retrieval;
      const tools = cell(row, formatCountPair(retrieval?.searches, retrieval?.lookups), 'numeric');
      if (Number.isFinite(retrieval?.searches) || Number.isFinite(retrieval?.lookups)) note(tools, 'searches / lookups');
      if (Number.isFinite(retrieval?.unique_graph_rows)) note(tools, `${formatInteger(retrieval.unique_graph_rows)} distinct rows`);
      const coverage = cell(row, formatRate(retrieval?.proof_recall), 'numeric');
      if (Number.isFinite(retrieval?.proof_recall) && Number.isFinite(retrieval?.reference_endpoints)) {
        note(coverage, `${formatCountPair(retrieval.covered_endpoints, retrieval.reference_endpoints)} endpoints`);
      }
      const target = cell(row, typeof score?.target_correct === 'boolean' ? (score.target_correct ? 'Correct' : 'Incorrect') : missing, 'score-cell');
      if (run.condition === 'kg' && typeof retrieval?.target_found === 'boolean') {
        note(target, retrieval.target_found ? 'Target set found in search' : 'Target set incomplete in search');
      }
    }
    return row;
  }

  function tableMessage(message) {
    const row = element('tr');
    cell(row, message, 'empty-table').colSpan = isPilot ? 8 : 11;
    rows.replaceChildren(row);
  }

  function selectValue(control, value) {
    if (Array.from(control.options).some(option => option.value === value)) control.value = value;
  }

  function initialize(source) {
    if (source?.schema_version !== 1 || !Array.isArray(source.cases) || !Array.isArray(source.runs)) {
      tableMessage('No case runs are available.');
      return;
    }
    const runs = isPilot ? source.runs : [...source.runs].sort((a, b) => a.case_id.localeCompare(b.case_id, 'en', {numeric: true}));
    const cases = new Map(source.cases.map(info => [info.id, info]));
    if (!isPilot) {
      const inferredCount = runs.filter(usedInference).length;
      const completedCount = runs.filter(completed).length;
      const endpointScored = runs.filter(endpointScore).length;
      id('study-subtitle').textContent = `${inferredCount} of ${runs.length} runs across ${cases.size} scenarios reached inference. ${completedCount} completed with an answer and ${endpointScored} have endpoint scores.`;
    }
    for (const info of cases.values()) {
      const option = element('option', info.title ? `${info.id} — ${info.title}` : info.id);
      option.value = info.id;
      controls.case.append(option);
    }
    selectValue(controls.case, query.get('case'));
    selectValue(controls.architecture, query.get('architecture') ?? query.get('approach'));
    selectValue(controls.evidence, query.get('evidence') ?? query.get('graph'));
    selectValue(controls.outcome, query.get('outcome'));

    const pagination = id('pagination');
    const previous = id('previous-page');
    const next = id('next-page');
    let page = 0;

    function matchesOutcome(run, choice) {
      if (choice === 'all') return true;
      if (choice === 'scored') return endpointScore(run);
      if (choice === 'unscored') return completed(run) && !endpointScore(run);
      if (choice === 'not_inferred') return !usedInference(run);
      if (choice === 'evidence_gap') return hasEvidenceGap(run);
      return choice === run.outcome;
    }

    function render() {
      const filtered = runs.filter(run => (controls.case.value === 'all' || controls.case.value === run.case_id)
        && (controls.architecture.value === 'all' || controls.architecture.value === run.architecture)
        && (controls.evidence.value === 'all' || controls.evidence.value === run.condition)
        && matchesOutcome(run, controls.outcome.value));
      const pageCount = Math.ceil(filtered.length / pageSize);
      page = Math.max(0, Math.min(page, pageCount - 1));
      const start = page * pageSize;
      const end = Math.min(start + pageSize, filtered.length);
      if (filtered.length) {
        rows.replaceChildren(...filtered.slice(start, end).map(run => renderRun(run, cases.get(run.case_id))));
      } else {
        tableMessage(runs.length ? 'No runs match these filters.' : 'No case runs are available.');
      }
      id('run-range').textContent = filtered.length
        ? `${formatInteger(start + 1)}–${formatInteger(end)} of ${formatInteger(filtered.length)} matching runs`
        : '0 matching runs';
      pagination.hidden = pageCount < 2;
      previous.disabled = page === 0;
      next.disabled = page + 1 >= pageCount;
      id('page-label').textContent = pageCount ? `Page ${page + 1} of ${pageCount}` : '';
    }

    for (const control of Object.values(controls)) control.addEventListener('change', () => { page = 0; render(); });
    previous.addEventListener('click', () => { page -= 1; render(); });
    next.addEventListener('click', () => { page += 1; render(); });
    render();
  }

  if (isPilot) {
    for (const link of document.querySelectorAll('[data-overview-link]')) link.href = '../?study=pilot';
    id('cases-link').href = './?study=pilot';
    id('study-name').textContent = 'Setup rehearsal';
    id('study-subtitle').textContent = 'Inspect the synthetic cases across all six workflow settings.';
    id('counts-heading').textContent = 'Impact counts';
    id('metric-note').textContent = 'The score balances precision and recall across expected impacts.';
    id('runs-table').dataset.study = 'pilot';
    for (const heading of document.querySelectorAll('[data-discovery-column]')) heading.hidden = true;
    tableMessage('Loading case results…');
  }

  const script = document.createElement('script');
  script.src = isPilot ? '../pilot-data.js' : '../data.js';
  script.addEventListener('load', () => initialize(isPilot ? window.CIA_BENCHMARK_PILOT : window.CIA_BENCHMARK_DISCOVERY), {once: true});
  script.addEventListener('error', () => tableMessage('No case runs are available.'), {once: true});
  document.head.append(script);
})();
