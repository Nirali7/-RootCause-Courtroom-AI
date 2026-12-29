from backend.agents.courtroom import Courtroom
from backend.models import Evidence

def ev(i, source, signal, value='observed'):
    return Evidence(evidence_id=i, source=source, observed_at='2026-12-23T12:00:00Z', signal=signal, value=value)

def test_database_hypothesis_uses_evidence_not_scenario_name():
    result = Courtroom().investigate([ev('E1','Prometheus','db_connections','98'), ev('E2','Loki','db_timeout','timeout')])
    assert result['verdict']['verdict'] == 'PROBABLE'
    assert result['verdict']['failure_domain'] == 'database_connectivity'
    assert set(result['verdict']['evidence_ids']) == {'E1','E2'}

def test_memory_pattern_is_detected_from_unseen_incident_id():
    result = Courtroom().investigate([ev('M1','Prometheus','memory_growth','memory rising'), ev('M2','Loki','memory pressure','latency elevated')], 'INC-HIDDEN-99')
    assert result['incident_id'] == 'INC-HIDDEN-99'
    assert result['verdict']['failure_domain'] == 'resource_exhaustion'
    assert result['verdict']['verdict'] == 'PROBABLE'

def test_ambiguous_signal_is_inconclusive():
    result = Courtroom().investigate([ev('A1','Loki','ambiguous_latency','intermittent spike')])
    assert result['verdict']['verdict'] == 'INCONCLUSIVE'

def test_normal_baseline_is_false_alarm():
    result = Courtroom().investigate([ev('N1','Prometheus','baseline','Healthy baseline; no anomaly detected')])
    assert result['verdict']['verdict'] == 'FALSE_ALARM'

def test_unknown_failure_class_does_not_get_guessed():
    result = Courtroom().investigate([ev('U1','Loki','strange_signal_xyz','unclassified payload')])
    assert result['verdict']['verdict'] == 'INCONCLUSIVE'
    assert result['verdict']['missing_evidence']

def test_evidence_ids_are_actual_retrieved_ids():
    evidence = [ev('E1','Prometheus','db_connections','98'), ev('E2','Loki','db_timeout','timeout')]
    result = Courtroom().investigate(evidence)
    actual = {e.evidence_id for e in evidence}
    assert set(result['verdict']['evidence_ids']).issubset(actual)
    for argument in result['arguments']:
        assert set(argument['evidence_ids']).issubset(actual)

def test_sql_transformation_failure_classification():
    result = Courtroom().investigate([ev('S1','Loki','sql_error','query failed'), ev('S2','Loki','transformation_error','job failed')])
    assert result['verdict']['failure_domain'] == 'sql_transformation'
    assert result['recommendation']['action'].startswith('Review the failing SQL')

def test_network_failure_classification():
    result = Courtroom().investigate([ev('W1','Loki','dns_failure','lookup failed'), ev('W2','Prometheus','connection_refused','dependency unavailable')])
    assert result['verdict']['failure_domain'] == 'network_connectivity'
