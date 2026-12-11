# Design Document

## Overview

The GovEase_Assistant becomes a careful clerk by moving the checks that must be exact (dates, mismatches, ordering, totals, the submission guard) into plain Python in the tool Lambda, and leaving only wording, language and conversation flow to the model.

Key decisions:

- **Deterministic logic in code, not in the prompt.** Expiry, lapse, ordering and sums are computed by a small pure module (`clerk.py`). The model reports the result and cannot miscount or skip a check.
- **Guard at the tool, not only in the prompt.** `submit_application` re-runs the checks and refuses to write when a blocking Finding exists. A prompt mistake therefore cannot submit bad papers.
- **Reuse what exists.** The existing Lambda, Gateway target, memory and Textract extraction stay. Three tools are added and one is changed. No new AWS resources are created.
- **Data additions only.** Omar Khalil is added as CIT-04 (CIT-03 is a different person, Omar Haddad). The new business licence service is added to the services table because the lapse rule needs its fee and time.
- **Happy path only**, per the project rules: no retry or edge-case handling beyond what the demo needs.

Findings from inspecting the sample data that shape the design:

- Today is 11 December 2026. Omar's ID expired 19 Aug 2026 (114 days, still within the 6-month ID renewal window). His tax clearance certificate expired 9 Jan 2026. His licence expired 14 Mar 2026 (272 days), which is beyond the 90-day Lapse_Period, so a new licence application is required even though the document itself says "Active - eligible for renewal".
- The Service_Catalogue has no tax clearance service. The certificate comes from the General Tax Authority, so its fee and time are "not available".
- Expected Omar plan: (1) renew ID, 40, 10 days; (2) obtain tax clearance, not available; (3) new business licence, 200, 14 days, on Hold. Total 240 excluding the tax paper, 24 days.

## Architecture

```mermaid
flowchart TD
    U[Citizen] -->|prompt, citizen id, document keys| RT[AgentCore Runtime: GovEaseAgent]
    RT -->|MCP over Gateway| GW[workshop-gateway]
    GW --> L[Lambda: workshop-govease-tools]
    L --> CK[clerk.py pure logic]
    L --> TX[Textract]
    L --> CT[(citizens table)]
    L --> ST[(services table)]
    L --> AT[(applications table)]
    L -. names .-> SSM[SSM /app/workshop/govease/*]
    RT --> MEM[AgentCore Memory]
```

Conversation flow for a request with documents:

```mermaid
sequenceDiagram
    participant C as Citizen
    participant A as Agent
    participant T as Tool Lambda
    C->>A: renew my licence + document keys
    A->>T: get_citizen(citizen_id)
    T-->>A: name, language
    A->>T: check_documents(document_keys)
    T-->>A: findings
    A->>T: build_plan(service_type, findings)
    T-->>A: steps, total cost, finish days, holds
    A-->>C: warnings, one plan, hold reason (in citizen's language)
    C->>A: please submit the licence
    A-->>C: declined, still on Hold, reason
```

## Components and Interfaces

### `lambda_functions/govease/clerk.py` (new, pure Python, no AWS imports)

```python
def parse_date(text: str) -> date                       # "19 August 2026" -> date
def classify_expiry(expiry: date, today: date) -> dict  # {"status": "EXPIRED"|"OK", "days_since_expiry": int}
def licence_status(days_since_expiry: int) -> str       # "VALID" | "WITHIN_GRACE" | "LATE_FEE" | "LAPSED"
def find_mismatches(docs: list[dict]) -> list[dict]     # MISMATCH findings for name / ID number differences
def build_findings(docs: list[dict], today: date) -> list[dict]
def is_blocking(findings: list[dict]) -> bool           # any EXPIRED or MISMATCH
def build_plan(service_id: str, findings: list[dict], catalogue: dict[str, dict]) -> dict
```

`licence_status` uses the Service_Rules: 0 to 30 days after expiry is renewable without penalty, 31 to 90 days is renewable with the late fee, more than 90 days is lapsed.

### Tool Lambda (`handler.py`, `tool_specs/govease.json`)

| Tool | Status | Behaviour |
| - | - | - |
| `get_citizen(citizen_id)` | new | Reads the citizens table (name from SSM `/app/workshop/govease/citizens-table`). Returns `name`, `language`. |
| `check_documents(document_keys)` | new | Runs the existing Textract extraction per key, detects the document type from its fields, parses the expiry field (`Expiry Date` or `Valid Until`), calls `build_findings` with today's date. Returns `{"documents": [...], "findings": [...], "blocking": bool}`. |
| `build_plan(service_type, findings)` | new | Loads the Service_Catalogue, calls `clerk.build_plan`. Returns ordered steps, each with fee, days, status (`TODO`, `HOLD`) and reason, plus `total_cost`, `total_days`, `excluded_from_total`. |
| `submit_application(service_type, form_data, citizen_id, document_keys)` | changed | Calls `check_documents(document_keys)` first. If `blocking`, returns `{"error": "BLOCKED", "reason": ...}` and writes nothing. Otherwise behaves as before. |
| `extract_document`, `lookup_service`, `check_status`, `book_appointment`, `translate_text` | unchanged | |

Document type detection (from Textract keys, because the sample PDFs have no type field): `Full Name` and `ID Number` means national ID; `License Holder` means business licence; `Tax Registration No` means tax clearance certificate.

### Plan rules in `build_plan`

1. If any document finding is EXPIRED or MISMATCH for the national ID, add the `SVC-ID-RENEW` Step first.
2. If the tax clearance certificate is EXPIRED, add a "Obtain current tax clearance certificate" Step with fee and days "not available", authority "General Tax Authority", after the ID Step and before the licence Step. It runs in parallel with the ID Step, so it adds no days to the finish time.
3. If the requested service is a licence renewal and `licence_status` is `LAPSED`, replace it with `SVC-LICENSE-NEW`. If `LATE_FEE`, keep `SVC-LICENSE-RENEW` and add the 50 late fee as part of that Step's fee.
4. The requested licence Step is last. It is marked `HOLD` while any earlier Step exists, with the reason.
5. `total_cost` is the sum of Step fees that are known. `total_days` is the sum of processing days of Steps that run in sequence (ID, then licence). `excluded_from_total` lists Steps without a known fee.

### Agent (`main.py`)

- `build_content` accepts `document_keys` (list) in addition to `document_key`, and appends `(Citizen id: <actor_id>)` and the key list to the user text.
- `SYSTEM_PROMPT` is extended with a clerk procedure: look up the citizen, answer in their language, run `check_documents` on every uploaded document before replying, report every finding even if not asked, call `build_plan`, present one numbered plan with a total cost line and a finish time line, never call `submit_application` for a held service, explain why, and ask for confirmation before submitting a Step that is clear. Fees, dates, document names and application ids are kept unchanged in Arabic.

### Data changes

- `workshop-govease-citizens`: add `CIT-04`, name `Omar Khalil`, language `ar`, contact `omar.khalil@example.com`.
- `workshop-govease-services`: add `SVC-LICENSE-NEW`, name `Business license (new)`, department `Commerce`, fee `200`, timeline_days `14`, required_documents `national_id, proof_of_premises, activity_description`.

### Deployment

1. Zip `lambda_functions/govease` and update the existing Lambda with `aws lambda update-function-code`.
2. Run `agentcore deploy --skip-bootstrap` from `AgentCoreProject` to publish the new `main.py` and the updated tool spec to the Gateway target.
3. Verify with `agentcore invoke` using `actor_id` CIT-04.

`setup.sh` embeds copies of `handler.py`, the tool spec and `main.py`. Re-running it would overwrite these changes. It is left unchanged to keep scope small; this is noted for the user.

## Data Models

Finding:

```json
{"type": "EXPIRED", "document": "national_id", "document_key": "samples/national-id.pdf",
 "field": "Expiry Date", "date": "2026-08-19", "days_since_expiry": 114, "blocks": ["SVC-LICENSE-RENEW"]}
{"type": "MISMATCH", "documents": ["national_id", "business_license"], "field": "holder name",
 "values": ["Omar Khalil", "Omar Khalid"]}
```

Plan:

```json
{"steps": [
  {"order": 1, "service_id": "SVC-ID-RENEW", "name": "National ID renewal", "fee": 40, "days": 10, "status": "TODO"},
  {"order": 2, "service_id": null, "name": "Obtain current tax clearance certificate", "fee": null, "days": null,
   "authority": "General Tax Authority", "status": "TODO"},
  {"order": 3, "service_id": "SVC-LICENSE-NEW", "name": "Business license (new)", "fee": 200, "days": 14,
   "status": "HOLD", "reason": "ID expired, tax clearance expired, licence lapsed"}],
 "total_cost": 240, "total_days": 24, "excluded_from_total": ["Obtain current tax clearance certificate"]}
```

Fees and days are stored as strings in DynamoDB and converted to integers by the plan builder.

## Error Handling

Per the project rules the design covers the happy path only. The one deliberate failure path is the submission guard: `submit_application` returns `{"error": "BLOCKED", "reason": ...}` and writes nothing when a blocking Finding exists. A missing fee or time in the catalogue is not an error: the Step is shown as "not available" and excluded from the total.

## Testing Strategy

Property-based tests use **Hypothesis** (Python), with `max_examples=100` or more, in `AgentCoreProject/tests/test_clerk.py`. They exercise `clerk.py` only, so no AWS access is needed. The submission guard property uses a fake table object in place of DynamoDB. Each property test carries a comment `Feature: govease-careful-clerk, Property N`.

Example and integration tests:

- Omar documents run through `build_findings` and `build_plan` with `today = 2026-12-11` give the expected findings, plan, total 240 and 24 days (7.1 to 7.7).
- Data checks with the AWS CLI: CIT-04 exists with language `ar`, CIT-01 to CIT-03 unchanged, `SVC-LICENSE-NEW` exists (6.1 to 6.4).
- `agentcore invoke` with `actor_id` CIT-04 and the three document keys: the reply is Arabic, names Omar, reports all three expired documents, lists the plan, and no application appears in the applications table (1.1, 1.6, 2.1, 4.2, 5.x, 7.8, 8.3).
- Follow-up invoke asking to submit the licence: the agent declines and no application is written (4.3).
- Code inspection: no table, bucket or ARN is hardcoded; all names come from SSM (8.1).
- LLM wording and layout (2.1, 3.9, 4.4, 5.2 to 5.5) are checked by reading the live reply, not by automated tests.

## Correctness Properties

*A property is a characteristic that must hold for all valid inputs. Each is implemented as one Hypothesis test.*

### Property 1: Expiry classification

*For any* expiry date and any Today, `classify_expiry` returns EXPIRED if and only if the expiry date is earlier than Today, and then `days_since_expiry` equals the number of days between them. Otherwise it returns OK.

**Validates: Requirements 1.2, 1.3, 1.7**

### Property 2: Mismatch detection

*For any* pair of national ID and licence documents, `find_mismatches` returns a MISMATCH Finding for the holder name if and only if the normalised names differ, and for the ID number if and only if the normalised numbers differ. Each Finding names both documents and both values.

**Validates: Requirements 1.4, 1.5**

### Property 3: Licence status bands

*For any* number of days since expiry, `licence_status` returns VALID when it is zero or less, WITHIN_GRACE from 1 to 30, LATE_FEE from 31 to 90, and LAPSED above 90.

**Validates: Requirements 2.3, 2.4**

### Property 4: Plan ordering and hold

*For any* set of Findings, in the plan produced by `build_plan` the national ID renewal Step comes before every Step for a service that requires a valid national ID, the tax clearance Step comes before the licence Step, and the licence Step has status HOLD if and only if at least one earlier Step exists.

**Validates: Requirements 3.1, 3.2, 3.3, 4.1, 4.2**

### Property 5: Plan totals

*For any* catalogue, including entries with a missing fee or processing time, and any set of Findings, each Step fee equals its catalogue fee, `total_cost` equals the sum of the known fees, `total_days` equals the sum of the processing days of the sequential Steps, and `excluded_from_total` lists exactly the Steps with no known fee, each marked "not available" with an authority.

**Validates: Requirements 3.4, 3.5, 3.6, 3.7, 3.8**

### Property 6: Submission guard

*For any* set of Uploaded_Documents, `submit_application` writes to the applications table if and only if no document produces an EXPIRED or MISMATCH Finding. When blocked it returns the BLOCKED error and the table receives no write.

**Validates: Requirements 4.1, 4.5**
