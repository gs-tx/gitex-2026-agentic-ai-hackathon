# Implementation Plan: GovEase Careful Clerk

## Overview

Add the data first, then the pure logic in `clerk.py` with its tests, then the Lambda tools and the agent prompt, and finally deploy and try the Omar example. All code is Python with type hints and short comments. All AWS commands use `--region us-west-2 --no-cli-pager` and Git Bash syntax. Table and bucket names are read from SSM under `/app/workshop/`, never hardcoded.

## Tasks

- [x] 1. Add the data for the Omar example
  - [x] 1.1 Add Omar Khalil to the citizens table
    - Read the table name from SSM `/app/workshop/govease/citizens-table`
    - Put item `CIT-04`, name `Omar Khalil`, language `ar`, contact `omar.khalil@example.com`, with `attribute_not_exists(citizen_id)` so nothing is overwritten
    - Scan the table and confirm CIT-01 to CIT-03 are unchanged
    - _Requirements: 6.1, 6.2, 6.3_
  - [x] 1.2 Add the new business licence service to the services table
    - Read the table name from SSM `/app/workshop/govease/services-table`
    - Put item `SVC-LICENSE-NEW`, name `Business license (new)`, department `Commerce`, fee `200`, timeline_days `14`, required_documents `national_id, proof_of_premises, activity_description`
    - _Requirements: 6.4_

- [x] 2. Build the pure clerk logic
  - [x] 2.1 Create `AgentCoreProject/lambda_functions/govease/clerk.py` with date, expiry and licence status functions
    - Implement `parse_date`, `classify_expiry`, `licence_status` (VALID, WITHIN_GRACE, LATE_FEE, LAPSED) and `build_findings` with no AWS imports
    - `build_findings` takes parsed documents (type, holder name, ID number, expiry date) and `today`
    - _Requirements: 1.2, 1.3, 1.7, 2.3, 2.4_
  - [x] 2.2 Add mismatch detection and the blocking check
    - Implement `find_mismatches` (normalised name and ID number) and `is_blocking`
    - _Requirements: 1.4, 1.5, 4.1_
  - [x] 2.3 Add `build_plan`
    - Order the Steps ID renewal, tax clearance, licence; swap renewal for `SVC-LICENSE-NEW` when LAPSED; add the late fee when LATE_FEE; mark the licence Step HOLD with a reason
    - Compute `total_cost`, `total_days` and `excluded_from_total`; mark missing fee Steps "not available" with the General Tax Authority
    - _Requirements: 2.2, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 4.2_
  - [ ]* 2.4 Write property test for expiry classification
    - **Property 1: Expiry classification**
    - **Validates: Requirements 1.2, 1.3, 1.7**
    - Hypothesis in `AgentCoreProject/tests/test_clerk.py`, at least 100 examples
  - [ ]* 2.5 Write property test for mismatch detection
    - **Property 2: Mismatch detection**
    - **Validates: Requirements 1.4, 1.5**
  - [ ]* 2.6 Write property test for licence status bands
    - **Property 3: Licence status bands**
    - **Validates: Requirements 2.3, 2.4**
  - [ ]* 2.7 Write property test for plan ordering and hold
    - **Property 4: Plan ordering and hold**
    - **Validates: Requirements 3.1, 3.2, 3.3, 4.1, 4.2**
  - [ ]* 2.8 Write property test for plan totals
    - **Property 5: Plan totals**
    - **Validates: Requirements 3.4, 3.5, 3.6, 3.7, 3.8**
  - [x] 2.9 Write the Omar example test
    - With `today = 2026-12-11` and the three sample documents' values, assert the three EXPIRED findings, first Step ID renewal, licence on HOLD, total 240, 24 days, tax clearance excluded
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7_

- [x] 3. Checkpoint: run the clerk tests
  - Run `python -m pytest AgentCoreProject/tests` and ensure all tests pass, ask the user if questions arise.

- [x] 4. Add the Lambda tools
  - [x] 4.1 Add `get_citizen`, `check_documents` and `build_plan` to `handler.py`
    - Read the citizens table name from SSM `/app/workshop/govease/citizens-table`
    - `check_documents` reuses `extract_document`, detects document type from the Textract keys, parses `Expiry Date` or `Valid Until`, and calls `clerk.build_findings` and `clerk.find_mismatches`
    - Confirm the Lambda execution role can read the citizens table; if not, tell the user what permission is missing
    - Register the three tools in `TOOLS`
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 5.1, 8.1_
  - [x] 4.2 Add the submission guard to `submit_application`
    - Add the required `document_keys` argument, run `check_documents`, and return `{"error": "BLOCKED", "reason": ...}` without writing when `blocking` is true
    - _Requirements: 4.1, 4.5_
  - [x] 4.3 Update `tool_specs/govease.json`
    - Add `get_citizen`, `check_documents`, `build_plan` and the new `document_keys` argument of `submit_application`, with clear descriptions
    - _Requirements: 1.1, 5.1, 4.5_
  - [ ]* 4.4 Write property test for the submission guard
    - **Property 6: Submission guard**
    - **Validates: Requirements 4.1, 4.5**
    - Use a fake table object and fake document findings, no AWS calls

- [x] 5. Update the agent
  - [x] 5.1 Update `build_content` in `main.py`
    - Accept `document_keys` (list) as well as `document_key`, and add `(Citizen id: <actor_id>)` to the text
    - _Requirements: 5.1_
  - [x] 5.2 Extend `SYSTEM_PROMPT` with the clerk procedure
    - Look up the citizen and reply fully in their language, using the registry name
    - Run `check_documents` on every uploaded document before replying, report every finding even if not asked, report clean documents as in order
    - Call `build_plan`, present a numbered plan with one total cost line and one finish time line, and say what the total excludes
    - Never call `submit_application` for a held service, say it is on Hold and why, and ask for confirmation before submitting a clear Step
    - Keep fees, dates, document names and application ids unchanged in Arabic
    - _Requirements: 1.1, 1.6, 2.1, 2.2, 3.9, 4.2, 4.3, 4.4, 5.2, 5.3, 5.4, 5.5_

- [x] 6. Checkpoint: review the code before deploying
  - Ensure all tests pass and that no table, bucket or ARN is hardcoded, ask the user if questions arise.
  - _Requirements: 8.1_

- [x] 7. Deploy and try the Omar example
  - [x] 7.1 Update the tool Lambda
    - Zip `lambda_functions/govease` and run `aws lambda update-function-code` on `workshop-govease-tools`, then `aws lambda wait function-updated-v2`
    - _Requirements: 8.2_
  - [x] 7.2 Deploy the agent
    - From `AgentCoreProject` run `agentcore deploy --skip-bootstrap`
    - _Requirements: 8.2_
  - [x] 7.3 Run the Omar example live
    - Run `agentcore invoke` with `actor_id` CIT-04, the prompt asking to renew the business licence, and `document_keys` for the three sample PDFs
    - Confirm the Arabic reply reports the three expired documents, shows the plan with total 240 and 24 days, and holds the licence
    - Ask to submit the licence and confirm it is declined and the applications table has no new item
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 7.8, 4.3, 8.3_

## Task Dependency Graph

```json
{
"waves": [
  { "id": 0, "tasks": ["1.1", "1.2", "2.1"] },
  { "id": 1, "tasks": ["2.2", "2.4", "2.6"] },
  { "id": 2, "tasks": ["2.3", "2.5"] },
  { "id": 3, "tasks": ["2.7", "2.8", "2.9", "4.1"] },
  { "id": 4, "tasks": ["3", "4.2", "4.3"] },
  { "id": 5, "tasks": ["4.4", "5.1", "5.2"] },
  { "id": 6, "tasks": ["6"] },
  { "id": 7, "tasks": ["7.1"] },
  { "id": 8, "tasks": ["7.2"] },
  { "id": 9, "tasks": ["7.3"] }
]
}
```
