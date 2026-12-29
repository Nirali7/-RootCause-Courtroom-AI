from fastapi.testclient import TestClient
from backend.main import app, mask_sensitive

client = TestClient(app)

def test_health():
    assert client.get('/health').json()['status'] == 'ok'

def test_dashboard_served():
    response = client.get('/')
    assert response.status_code == 200
    assert 'RootCause Courtroom AI' in response.text

def test_evidence_route_is_get_only():
    assert client.get('/gateway/evidence').status_code == 200
    assert client.post('/gateway/evidence').status_code == 405

def test_scenario_and_investigation():
    assert client.post('/demo/scenario/database_exhaustion').status_code == 200
    result = client.post('/investigate').json()
    assert result['verdict']['verdict'] == 'CONFIRMED'
    assert result['evidence']

def test_approval_package_is_advisory():
    client.post('/demo/scenario/ambiguous')
    package = client.get('/approval-package').json()
    assert package['approval']['status'] == 'PENDING_HUMAN_REVIEW'
    assert package['execution_allowed'] is False

def test_human_decision_does_not_execute():
    response = client.post('/approval-decision', json={'decision':'send_back','reviewer':'Test Reviewer','comments':'Need more logs'})
    assert response.status_code == 200
    assert response.json()['execution_allowed'] is False


def test_sensitive_data_masking():
    value = 'contact alice@example.com bearer abc.def token=secret123'
    masked = mask_sensitive(value)
    assert 'alice@example.com' not in masked
    assert 'abc.def' not in masked
    assert 'secret123' not in masked

def test_approval_package_contains_causal_chain_and_timeline():
    client.post('/demo/scenario/database_exhaustion')
    package = client.get('/approval-package').json()
    assert package['diagnosis']['causal_chain']
    assert package['diagnosis']['timeline']
    assert package['recommendation']['action'].startswith('Review connection-pool')
    assert package['execution_allowed'] is False
