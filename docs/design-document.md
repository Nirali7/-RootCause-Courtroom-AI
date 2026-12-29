# RootCause Courtroom AI — Design Document

## 1. Problem and objective

Modern systems generate metrics, logs and alerts from many services. A signal is not automatically an incident, and a plausible explanation is not necessarily a root cause. RootCause Courtroom AI is a read-only investigation advisor that classifies candidate incidents, gathers evidence, constructs and challenges hypotheses, reports uncertainty and prepares a package for a human engineer. It never changes code, configuration or infrastructure.

## 2. Architecture

```text
Demo application / monitored services
        | metrics                         | structured logs
        v                                 v
   Prometheus                         Alloy -> Loki
        \                                 /
         \---- fixed-query read-only gateway ----/
                         |
                  Evidence ledger
                         |
       Observe -> classify -> hypotheses
                         |
           Detective / Witness / Prosecutor
                         |
                  Defence challenge
                         |
           Citation validation + scoring
                         |
              Deterministic verdict
                         |
        Remediation advisor (Level 02)
                         |
            JSON + readable approval pack
                         |
                 Human approval gate
             approve / reject / send back
                         X
                No execution capability
```

The API exposes a fixed evidence endpoint. When telemetry URLs are configured, the gateway issues fixed Prometheus and Loki requests; arbitrary user-supplied queries are not accepted. Synthetic fixtures are used for the local demonstration. The demo injector is a separate control plane and is not available to the investigation workflow.

## 3. Investigation workflow

1. **Observe and detect:** ingest timestamped signals; identify baseline-only evidence as a false alarm; classify supported signal families by failure domain and severity.
2. **Investigate:** match evidence against reusable observable patterns; retrieve records through the gateway; retain source, timestamp, service and evidence ID; reconstruct an evidence timeline and list the services observed (without claiming an unverified dependency topology).
3. **Diagnose:** construct a causal-chain hypothesis; compare independent sources; validate every cited ID against the evidence ledger. Unknown patterns or insufficient corroboration return INCONCLUSIVE.
4. **Challenge:** Prosecutor presents supporting evidence; Defence identifies alternative explanations and missing discriminating evidence.
5. **Verdict:** deterministic Python rules assign CONFIRMED, PROBABLE, INCONCLUSIVE or FALSE_ALARM. Confidence is an evidence-strength heuristic, not a calibrated probability.
6. **Level 02:** produce a remediation recommendation with risks, impact, validation and rollback considerations. The approval package is handed to a human; no remediation action exists in the agent toolset.

## 4. Evidence and uncertainty

Every claim in the verdict must reference an ID from the retrieved evidence set. The included pattern registry covers database connectivity, resource exhaustion, API/dependency failures, authentication/permissions, data quality/contracts, data pipelines, SQL/transformation errors, cloud service degradation, network connectivity, application/framework defects and infrastructure/configuration signals. The registry is extensible. It does not claim exhaustive coverage. A signal with no matching pattern is not forced into a known class: it returns INCONCLUSIVE and lists missing evidence. A baseline-only signal can return FALSE_ALARM.

Confidence scores are heuristic. The implementation uses signal matches and source diversity as simple evidence-strength indicators. It does not claim statistical calibration. Mechanism and initiating trigger are kept separate so a mechanism may be supported while its deeper trigger remains unknown.

## 5. Safety, security and human oversight

The investigation workflow has no arbitrary shell, URL, code-edit, configuration-write or infrastructure-write tool. The gateway accepts only fixed telemetry queries. Fault injection is separate from investigation. Logs and ticket text are treated as untrusted data, not instructions. Secrets and personal data must be masked before any external processing. Human approval is mandatory and decision recording has no execution side effect.

The current local prototype is not a hardened production boundary: network policies, dedicated read-only credentials, gateway audit hardening and end-to-end Docker telemetry validation remain deployment tasks. This limitation is disclosed rather than overstated.

## 6. Evaluation and known limitations

Automated tests cover API availability, dashboard serving, read-only evidence method, supported signal patterns, unknown signals, false alarms, citation integrity and approval safety. Demo fixtures are deterministic and useful for repeatable demonstrations, but they are not a substitute for hidden-incident evaluation. Real deployment requires broader signal adapters, calibrated scoring, temporal/dependency graph reconstruction, stronger source authentication, adversarial prompt-injection tests and operational security review.
