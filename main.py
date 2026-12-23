from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse, HTMLResponse
from prometheus_client import Gauge, Counter, generate_latest, CONTENT_TYPE_LATEST
from datetime import datetime, timezone
from pathlib import Path
import json, os, time, uuid, requests, re
from backend.agents.courtroom import Courtroom
from backend.models import Evidence, ApprovalDecision

app = FastAPI(title='RootCause Courtroom AI', version='2.0.0', description='Read-only evidence-backed incident investigation advisor')
SCENARIOS = {'database_exhaustion', 'memory_leak', 'ambiguous', 'normal'}
state = {'scenario': 'normal', 'started': time.time(), 'incident_id': 'INC-DEMO-001'}
latency = Gauge('demo_request_latency_ms', 'Synthetic request latency in milliseconds')
connections = Gauge('demo_db_connections_used', 'Synthetic database connections used')
errors = Counter('demo_errors_total', 'Synthetic application errors')
requests = Counter('demo_requests_total', 'Synthetic requests observed')
DATA = Path(os.getenv('DATA_DIR', './data')); DATA.mkdir(parents=True, exist_ok=True)
LOG_PATH = DATA / 'app.log'; TRACE_PATH = DATA / 'reasoning_traces.jsonl'; APPROVAL_PATH = DATA / 'approval_packages.jsonl'

# Scenario injection is a separate demo control plane. Investigators only receive evidence records.

def mask_sensitive(value: str) -> str:
    """Mask common credentials and direct identifiers before evidence leaves the gateway."""
    value = re.sub(r'(?i)bearer\s+[A-Za-z0-9._~+/=-]+', 'Bearer [REDACTED]', value)
    value = re.sub(r'(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*[^\s,;]+', r'\1=[REDACTED]', value)
    value = re.sub(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', '[REDACTED_EMAIL]', value)
    value = re.sub(r'(?<!\d)(?:\+?\d[\d .()-]{8,}\d)(?!\d)', '[REDACTED_PHONE]', value)
    return value

def emit(level, message, signal, service='order-api'):
    row = {'timestamp': datetime.now(timezone.utc).isoformat(), 'level': level, 'message': message, 'signal': signal, 'service': service}
    with LOG_PATH.open('a', encoding='utf-8') as f: f.write(json.dumps(row) + '\n')

@app.get('/')
def dashboard():
    html = (Path(__file__).resolve().parent.parent / 'frontend' / 'index.html').read_text(encoding='utf-8')
    return HTMLResponse(html)

@app.get('/health')
def health(): return {'status': 'ok', 'service': 'rootcause-courtroom-api', 'version': '2.0.0'}

@app.post('/demo/scenario/{scenario}')
def set_scenario(scenario: str):
    if scenario not in SCENARIOS: raise HTTPException(404, 'Unknown demo scenario')
    state.update(scenario=scenario, started=time.time(), incident_id=f'INC-{uuid.uuid4().hex[:8].upper()}')
    if scenario == 'database_exhaustion':
        latency.set(1850); connections.set(98); errors.inc(12)
        emit('ERROR', 'Database request timeout observed', 'db_timeout', 'order-api')
        emit('WARN', 'Connection pool utilization above 95 percent', 'connection_pool_saturation', 'postgres')
        emit('ERROR', 'Connection acquisition failed', 'db_connections', 'payment-api')
    elif scenario == 'memory_leak':
        latency.set(920); connections.set(35); errors.inc(4)
        emit('WARN', 'Process memory rising over observation window', 'memory_growth', 'order-api')
        emit('ERROR', 'Request latency elevated during memory pressure', 'memory pressure', 'order-api')
    elif scenario == 'ambiguous':
        latency.set(430); connections.set(54); errors.inc(2)
        emit('WARN', 'Intermittent latency spike without corroborating signal', 'ambiguous_latency', 'order-api')
    else:
        latency.set(120); connections.set(20)
        emit('INFO', 'System returned to healthy baseline', 'baseline', 'order-api')
    return {'scenario': scenario, 'status': 'simulated', 'incident_id': state['incident_id'], 'note': 'Synthetic fault injector is separate from read-only investigation.'}

@app.get('/metrics')
def metrics():
    requests.inc(); return PlainTextResponse(generate_latest().decode(), media_type=CONTENT_TYPE_LATEST)

def external_telemetry_evidence():
    """Query only fixed, allowlisted Prometheus and Loki expressions. No user query is accepted."""
    prom = os.getenv('PROMETHEUS_URL', '').rstrip('/')
    loki = os.getenv('LOKI_URL', '').rstrip('/')
    if not prom and not loki:
        return None
    rows = []
    now = datetime.now(timezone.utc).isoformat()
    if prom:
        fixed_queries = {
            'db_connections': 'demo_db_connections_used',
            'request_latency': 'demo_request_latency_ms',
            'application_errors': 'demo_errors_total'
        }
        for signal, query in fixed_queries.items():
            try:
                response = requests.get(f'{prom}/api/v1/query', params={'query': query}, timeout=3)
                response.raise_for_status()
                payload = response.json()
                for index, item in enumerate(payload.get('data', {}).get('result', [])):
                    value = item.get('value', [None, ''])[1]
                    rows.append(Evidence(evidence_id=f'PROM-{signal.upper()}-{index+1}', source='Prometheus', observed_at=now,
                                         signal=signal, value=str(value), numeric_value=float(value), service='monitored-service'))
            except (requests.RequestException, ValueError, TypeError):
                continue
    if loki:
        try:
            response = requests.get(f'{loki}/loki/api/v1/query_range', params={'query': '{job="courtroom-demo"}', 'limit': 50, 'direction': 'backward'}, timeout=3)
            response.raise_for_status()
            for stream_index, stream in enumerate(response.json().get('data', {}).get('result', [])):
                for value_index, (timestamp, line) in enumerate(stream.get('values', [])):
                    try:
                        item = json.loads(line)
                        rows.append(Evidence(evidence_id=f'LOKI-{stream_index+1}-{value_index+1}-{str(timestamp)}', source='Loki', observed_at=now,
                                             signal=str(item.get('signal', 'log_event')), value=mask_sensitive(str(item.get('message', line))),
                                             service=str(item.get('service', 'unknown'))))
                    except (ValueError, TypeError):
                        continue
        except requests.RequestException:
            pass
    return rows if rows else None

@app.get('/gateway/evidence')
def evidence():
    live_rows = external_telemetry_evidence()
    if live_rows is not None:
        return {'incident_id': state['incident_id'], 'scenario': 'external_telemetry', 'evidence': [r.model_dump() for r in live_rows],
                'access': 'read-only fixed allowlisted queries', 'data_mode': 'external_telemetry'}
    s = state['scenario']; now = datetime.now(timezone.utc).isoformat(); rows = []
    if s == 'database_exhaustion':
        rows = [Evidence(evidence_id='EV-DB-001', source='Prometheus', observed_at=now, signal='db_connections', value='98 / 100', numeric_value=98, unit='connections', service='postgres'),
                Evidence(evidence_id='EV-DB-002', source='Loki', observed_at=now, signal='db_timeout', value='Database request timeout observed', service='order-api'),
                Evidence(evidence_id='EV-DB-003', source='Loki', observed_at=now, signal='connection_pool_saturation', value='Connection pool utilization above 95 percent', service='postgres'),
                Evidence(evidence_id='EV-DB-004', source='Loki', observed_at=now, signal='db_connections', value='Connection acquisition failed', service='payment-api')]
    elif s == 'memory_leak':
        rows = [Evidence(evidence_id='EV-MEM-001', source='Prometheus', observed_at=now, signal='memory_growth', value='Sustained process memory growth', numeric_value=88, unit='percent', service='order-api'),
                Evidence(evidence_id='EV-MEM-002', source='Loki', observed_at=now, signal='memory pressure', value='Request latency elevated during memory pressure', service='order-api')]
    elif s == 'ambiguous':
        rows = [Evidence(evidence_id='EV-AMB-001', source='Loki', observed_at=now, signal='ambiguous_latency', value='Intermittent latency spike without corroborating signal', service='order-api')]
    else:
        rows = [Evidence(evidence_id='EV-NORM-001', source='Prometheus', observed_at=now, signal='baseline', value='Healthy baseline; no anomaly detected', service='order-api')]
    return {'incident_id': state['incident_id'], 'scenario': s, 'evidence': [r.model_dump() for r in rows], 'access': 'read-only fixed evidence adapter', 'data_mode': 'synthetic_demo'}

@app.post('/investigate')
def investigate():
    snapshot = evidence()
    ev = [Evidence(**e) for e in snapshot['evidence']]
    result = Courtroom().investigate(ev, state['incident_id'])
    result.update(scenario=snapshot.get('scenario', state['scenario']), evidence=[e.model_dump() for e in ev], data_mode=snapshot.get('data_mode', 'synthetic_demo'))
    with TRACE_PATH.open('a', encoding='utf-8') as f: f.write(json.dumps(result, ensure_ascii=False) + '\n')
    return result

@app.get('/approval-package')
def approval_package():
    snapshot = evidence()
    result = Courtroom().investigate([Evidence(**e) for e in snapshot['evidence']], state['incident_id'])
    v = result['verdict']
    package = {'package_id': f'AP-{state["incident_id"]}', 'incident_id': state['incident_id'], 'classification': {'status': v['verdict'], 'failure_domain': v['failure_domain'], 'severity': v['severity']},
      'diagnosis': {'root_cause': v['mechanism'], 'initiating_cause': v['initiating_cause'], 'causal_chain': v['causal_chain'], 'confidence_score': v['confidence_score'], 'evidence_ids': v['evidence_ids'], 'missing_evidence': v['missing_evidence'], 'timeline': result['timeline'], 'observed_services': result['observed_services']},
      'recommendation': result['recommendation'],
      'approval': {'status': 'PENDING_HUMAN_REVIEW', 'decision': None, 'reviewer': None, 'comments': None}, 'execution_allowed': False, 'data_mode': snapshot.get('data_mode', 'synthetic_demo')}
    with APPROVAL_PATH.open('a', encoding='utf-8') as f: f.write(json.dumps(package, ensure_ascii=False) + '\n')
    return package

@app.post('/approval-decision')
def approval_decision(decision: ApprovalDecision):
    row = {'incident_id': state['incident_id'], **decision.model_dump(), 'recorded_at': datetime.now(timezone.utc).isoformat(), 'execution_allowed': False}
    with APPROVAL_PATH.open('a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')
    return {'status': 'recorded', 'decision': decision.decision, 'execution_allowed': False, 'note': 'Recording a human decision does not execute remediation.'}

@app.get('/gateway/prometheus-health')
def prometheus_health(): return {'configured_target': 'api:8000/metrics', 'mode': 'read-only', 'note': 'The demo gateway currently exposes its own synthetic metrics endpoint.'}
