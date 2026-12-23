# Usage Declaration

## Models and prompts
- LLM/provider: None invoked by the submitted prototype.
- Model name/version: Not applicable.
- Prompt templates: None. Agent roles are deterministic Python workflow stages.
- Random seeds: None used by the investigation engine; scenario fixtures are deterministic.

## Tool and token usage
- LLM input/output tokens: 0 (none used in the packaged test/demo run).
- LLM calls: 0.
- Agent external tool calls: 0. No external telemetry HTTP calls were made in the packaged synthetic test run. When configured, the backend gateway makes up to three fixed Prometheus instant-query requests and one fixed Loki range-query request per evidence retrieval.
- Runtime API calls: local test/client calls to FastAPI; the exact local request count is not tracked. Telemetry HTTP calls were 0 in the packaged synthetic test run.
- These figures describe this local prototype execution, not future deployments. Update counts from actual runtime logs before the final event if external models/tools are added.

## External services and dependencies
- Python packages: FastAPI, Uvicorn, Requests, Pydantic, prometheus-client and pytest (pinned in requirements.txt).
- Optional Compose telemetry images: Prometheus v3.2.1, Grafana Loki v3.4.2 and Grafana Alloy v1.7.5.
- No customer, production or personal data is included. Demo telemetry is synthetic.

## Human oversight and safety
- The system is an advisor, never an operator.
- It has no remediation execution function.
- Approval decisions are recorded for demonstration only and do not trigger infrastructure changes.
- The current prototype is not production-hardened; see README and design document.
