from pydantic import BaseModel, Field
from typing import Literal

class Evidence(BaseModel):
    evidence_id: str
    source: str
    observed_at: str
    signal: str
    value: str
    numeric_value: float | None = None
    unit: str | None = None
    service: str | None = None
    supports: list[str] = Field(default_factory=list)
    contradicts: list[str] = Field(default_factory=list)

class Argument(BaseModel):
    role: str
    summary: str
    evidence_ids: list[str] = Field(default_factory=list)

class Verdict(BaseModel):
    verdict: Literal['CONFIRMED', 'PROBABLE', 'INCONCLUSIVE', 'FALSE_ALARM']
    confidence_score: int = Field(ge=0, le=100)
    failure_domain: str
    severity: Literal['LOW', 'MEDIUM', 'HIGH', 'CRITICAL', 'NONE']
    mechanism: str
    initiating_cause: str
    causal_chain: list[str] = Field(default_factory=list)
    explanation: str
    evidence_ids: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)

class ApprovalDecision(BaseModel):
    decision: Literal['approve', 'reject', 'send_back']
    reviewer: str = Field(min_length=1, max_length=120)
    comments: str = Field(default='', max_length=2000)
