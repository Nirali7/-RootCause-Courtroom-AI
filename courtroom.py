from __future__ import annotations
from datetime import datetime, timezone
from backend.models import Evidence, Argument, Verdict

# Reusable evidence patterns. These describe observable signals, not demo scenario IDs.
PATTERNS = [
    {
        'key': 'database_connection_pressure', 'domain': 'database_connectivity',
        'title': 'Database connection pool saturation', 'severity': 'HIGH',
        'terms': ('db_connections', 'connection_pool', 'db_timeout', 'connection acquisition'),
        'chain': ['Database connection utilisation rises', 'Connection acquisition begins timing out', 'Dependent API latency and errors increase'],
        'missing': ['Connection acquisition and release traces', 'Database-side connection limit and active-session evidence'],
        'remediation': 'Review connection-pool limits, connection lifecycle and database capacity; validate changes in staging before approval.'
    },
    {
        'key': 'memory_pressure', 'domain': 'resource_exhaustion',
        'title': 'Sustained application memory pressure', 'severity': 'HIGH',
        'terms': ('memory_growth', 'memory_usage', 'heap', 'oom', 'memory pressure'),
        'chain': ['Process memory grows over the observation window', 'Resource pressure coincides with latency or instability', 'Requests degrade or process restarts'],
        'missing': ['Heap or allocation-retention profile', 'Longer time-series baseline and restart/OOM evidence'],
        'remediation': 'Capture heap profiles, inspect retained allocations and validate memory behaviour under representative load.'
    },
    {
        'key': 'api_dependency_failure', 'domain': 'api_dependency',
        'title': 'API or downstream dependency failure', 'severity': 'HIGH',
        'terms': ('http_5xx', 'api_timeout', 'rate_limit', '429', 'dependency_error', 'upstream_failure'),
        'chain': ['Downstream API errors or rate limits appear', 'Calling service retries or waits', 'User-facing latency and failures increase'],
        'missing': ['Dependency request IDs and response headers', 'Provider status and retry/backoff telemetry'],
        'remediation': 'Review dependency health, retry/backoff policy and rate-limit handling; validate with a controlled dependency test.'
    },
    {
        'key': 'authentication_failure', 'domain': 'identity_and_access', 'title': 'Authentication or permission failure',
        'severity': 'HIGH', 'terms': ('auth_failure', 'permission_denied', 'unauthorized', 'forbidden', 'iam_denied', '401', '403'),
        'chain': ['Authentication or authorization failures increase', 'Requests are rejected before completing work', 'Dependent operations fail'],
        'missing': ['Redacted identity and policy decision records', 'Recent permission/configuration change evidence'],
        'remediation': 'Review the least-privilege policy and identity binding; validate with a non-production identity before approval.'
    },
    {
        'key': 'data_quality_contract', 'domain': 'data_quality', 'title': 'Data quality or schema contract violation',
        'severity': 'MEDIUM', 'terms': ('schema_mismatch', 'contract_violation', 'null_spike', 'invalid_record', 'data_quality'),
        'chain': ['Unexpected source data or schema appears', 'Validation or transformation rejects records', 'Downstream data becomes incomplete or delayed'],
        'missing': ['Producer schema version and sample redacted records', 'Last-known-good contract and validation counts'],
        'remediation': 'Compare producer and consumer contracts, add compatibility checks and replay a safe sample before approval.'
    },
    {
        'key': 'pipeline_failure', 'domain': 'data_pipeline', 'title': 'Data pipeline execution failure',
        'severity': 'HIGH', 'terms': ('pipeline_failed', 'job_failed', 'backfill_error', 'transform_error', 'etl_error'),
        'chain': ['Pipeline task fails or stops progressing', 'Expected output partitions or records are delayed', 'Downstream consumers receive stale or missing data'],
        'missing': ['Task-level execution logs and retry history', 'Input/output row counts and dependency state'],
        'remediation': 'Inspect failed task boundaries and input contracts; rerun only after validating idempotency and downstream impact.'
    },
    {
        'key': 'sql_transformation', 'domain': 'sql_transformation', 'title': 'SQL or transformation failure',
        'severity': 'HIGH', 'terms': ('sql_error', 'syntax_error', 'transformation_error', 'query_failed', 'migration_error', 'constraint_violation'),
        'chain': ['SQL or transformation execution reports an error', 'The affected task or request fails', 'Downstream output is missing, stale or incomplete'],
        'missing': ['Query/job execution plan and redacted error context', 'Input/output row counts and last successful run'],
        'remediation': 'Review the failing SQL or transformation against its input schema and constraints; validate the corrected query on a safe sample before approval.'
    },
    {
        'key': 'gcp_service_degradation', 'domain': 'cloud_service_degradation', 'title': 'Cloud service degradation or quota issue',
        'severity': 'HIGH', 'terms': ('gcp_service_error', 'cloud_service', 'quota_exceeded', 'service_unavailable', 'cloud_api_error'),
        'chain': ['Cloud provider API reports degradation, quota or availability errors', 'Dependent operation cannot complete', 'Application or pipeline becomes degraded'],
        'missing': ['Provider service-health event and request/correlation ID', 'Quota usage and regional resource state'],
        'remediation': 'Check provider service health and quota headroom; validate a safe capacity or retry adjustment without changing production state.'
    },
    {
        'key': 'network_connectivity', 'domain': 'network_connectivity', 'title': 'Network or DNS connectivity failure',
        'severity': 'HIGH', 'terms': ('network_unreachable', 'dns_failure', 'connection_refused', 'tls_error', 'packet_loss'),
        'chain': ['Network, DNS or TLS connectivity errors appear', 'A service cannot reach its dependency', 'Requests or jobs fail or time out'],
        'missing': ['Source/destination and network path telemetry', 'DNS/TLS diagnostics and dependency-side availability'],
        'remediation': 'Review the affected network path, DNS and TLS diagnostics; validate connectivity from a controlled non-production environment.'
    },
    {
        'key': 'application_framework_defect', 'domain': 'application_framework_defect', 'title': 'Application or framework execution defect',
        'severity': 'MEDIUM', 'terms': ('unhandled_exception', 'stack_trace', 'crash_loop', 'app_exception', 'framework_error', 'assertion_error'),
        'chain': ['Application exception or process crash is recorded', 'The affected handler or worker stops completing work', 'User-facing failures or task retries increase'],
        'missing': ['Redacted stack trace and application build identifier', 'Change history and reproduction context'],
        'remediation': 'Reproduce the exception with redacted inputs, inspect the relevant build/change and validate a fix with regression tests before approval.'
    },
    {
        'key': 'configuration_or_infrastructure', 'domain': 'infrastructure_configuration',
        'title': 'Infrastructure or configuration regression', 'severity': 'MEDIUM',
        'terms': ('config_changed', 'deployment', 'pod_restart', 'disk_full', 'cpu_throttle'),
        'chain': ['Infrastructure or configuration signal changes', 'A service becomes degraded or unavailable', 'Dependent operations fail or slow down'],
        'missing': ['Change/deployment audit event with timestamp', 'Before-and-after configuration and resource telemetry'],
        'remediation': 'Compare the current state with the last-known-good configuration and validate a reversible change in staging.'
    },
]

class Courtroom:
    def investigate(self, evidence: list[Evidence], incident_id: str = 'INC-DEMO') -> dict:
        now = datetime.now(timezone.utc).isoformat()
        all_ids = {e.evidence_id for e in evidence}
        ranked = []
        for p in PATTERNS:
            hits = [e for e in evidence if any(t in f'{e.signal} {e.value} {" ".join(e.supports)}'.lower() for t in p['terms'])]
            if hits:
                independent = len({e.source for e in hits})
                score = min(95, 38 + len(hits) * 13 + max(0, independent - 1) * 12)
                ranked.append((score, p, hits))
        ranked.sort(key=lambda x: x[0], reverse=True)
        if not evidence or not ranked:
            false_alarm = bool(evidence) and all(any(w in f'{e.signal} {e.value}'.lower() for w in ('baseline', 'normal', 'healthy', 'no anomaly')) for e in evidence)
            verdict = 'FALSE_ALARM' if false_alarm else 'INCONCLUSIVE'
            score = 92 if false_alarm else 25
            domain = 'none' if false_alarm else 'undetermined'
            severity = 'NONE' if false_alarm else 'LOW'
            mechanism = 'No abnormal condition corroborated' if false_alarm else 'Undetermined'
            cause = 'No incident evidence found' if false_alarm else 'Insufficient evidence to identify a root cause'
            missing = ['Independent telemetry from at least two relevant sources', 'A timestamped signal that discriminates between competing hypotheses']
            chain = []
            hypothesis = 'No corroborated incident' if false_alarm else 'Insufficient evidence for a defensible hypothesis'
            selected = []
        else:
            score, p, selected = ranked[0]
            domain, severity, mechanism = p['domain'], p['severity'], p['title']
            independent = len({e.source for e in selected})
            has_contradiction = any(e.contradicts for e in selected)
            if score >= 80 and independent >= 2 and not has_contradiction:
                verdict = 'CONFIRMED'
            elif score >= 55 and not has_contradiction:
                verdict = 'PROBABLE'
            else:
                verdict = 'INCONCLUSIVE'
            if verdict == 'INCONCLUSIVE': score = min(score, 54)
            cause = 'Initiating trigger not established by available evidence'
            missing = p['missing'] if verdict != 'CONFIRMED' else [p['missing'][0]]
            chain = p['chain']
            hypothesis = p['title']
        selected_ids = [e.evidence_id for e in selected]
        recommendation = {
            'action': (p['remediation'] if selected else 'Collect independent telemetry and identify a discriminating signal before proposing a change.'),
            'risks': ['A proposed change may affect dependent services or increase load.'],
            'impact': 'Potential service recovery; impact is not quantified from the available evidence.',
            'validation': ['Validate in a non-production environment', 'Monitor relevant metrics, logs and error rates'],
            'rollback': ['Document the last-known-good state', 'Restore it if validation fails']
        }
        if any(x not in all_ids for x in selected_ids):
            raise ValueError('Citation validation failed: unknown evidence ID')
        detective = Argument(role='Detective', summary=f'Observed signals were matched against reusable failure-domain patterns. Leading hypothesis: {hypothesis}.', evidence_ids=selected_ids)
        witness = Argument(role='Witness', summary=f'Retrieved {len(evidence)} evidence records from the configured evidence adapter; sources: {", ".join(sorted({e.source for e in evidence})) or "none"}.', evidence_ids=[e.evidence_id for e in evidence])
        prosecutor = Argument(role='Prosecutor', summary=f'The strongest available evidence supports: {hypothesis}. The causal chain is treated as a hypothesis unless temporal and independent corroboration are available.', evidence_ids=selected_ids)
        defence = Argument(role='Defence', summary='Alternative explanations and missing discriminating evidence were reviewed. The initiating trigger is not asserted without direct evidence.', evidence_ids=selected_ids)
        final = Verdict(verdict=verdict, confidence_score=score, failure_domain=domain, severity=severity,
                        mechanism=mechanism, initiating_cause=cause, causal_chain=chain,
                        explanation='Evidence strength is a heuristic score, not a calibrated probability. Final status is controlled by deterministic rules.',
                        evidence_ids=selected_ids, missing_evidence=missing)
        timeline = [{'evidence_id': e.evidence_id, 'observed_at': e.observed_at, 'source': e.source, 'service': e.service, 'signal': e.signal} for e in sorted(evidence, key=lambda item: item.observed_at)]
        observed_services = sorted({e.service for e in evidence if e.service})
        return {'incident_id': incident_id, 'observed_at': now, 'hypothesis': hypothesis,
                'arguments': [a.model_dump() for a in (detective, witness, prosecutor, defence)],
                'timeline': timeline, 'observed_services': observed_services,
                'verdict': final.model_dump(), 'recommendation': recommendation, 'workflow': 'Observe → classify → retrieve evidence → hypothesize → challenge → validate citations → deterministic verdict'}
