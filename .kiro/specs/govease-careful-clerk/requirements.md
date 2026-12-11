# Requirements Document

## Introduction

GovEase helps people with government paperwork. Today the GovEase Assistant submits whatever a Citizen asks for, even when the Citizen's documents are out of date, and the Citizen is then turned away at the counter. This feature makes the GovEase Assistant behave like a careful clerk. It checks uploaded documents first, warns about anything expired or mismatched without being asked, gives one simple plan with order, total cost and expected finish time, holds back submission until the papers are in order, and explains why. It also recognises the Citizen and answers in Arabic or English.

The scenario to build around is Omar Khalil, a bakery owner who asks to renew his business licence and uploads his national ID, business licence and tax clearance certificate. His ID and tax clearance certificate have expired, and his licence expired more than 90 days ago, so under the service rules it can no longer be renewed and needs a new licence application.

Scope is kept small: happy path for the demo scenario, using the existing Service Catalogue, Citizen Registry and sample documents.

## Glossary

- **GovEase_Assistant**: The deployed agent that talks to Citizens, calls tools and produces plans.
- **Citizen**: A person using the GovEase_Assistant, identified by a citizen id such as CIT-04.
- **Citizen_Registry**: The GovEase citizens table, which holds each Citizen's name, language and contact.
- **Service_Catalogue**: The GovEase services table, which holds each service's required documents, fee in local currency units and processing time in days.
- **Service_Rules**: The published eligibility rules in the GovEase knowledge base, including the renewal window, the late fee and the lapse period.
- **Uploaded_Document**: A document the Citizen has uploaded to the GovEase documents bucket and referred to by document key.
- **Document_Checker**: The tool that extracts fields from Uploaded_Documents and compares them with today's date and with each other.
- **Finding**: One result of the Document_Checker, of type EXPIRED, MISMATCH or OK, naming the document, the field and the dates or values involved.
- **Plan**: The single ordered list of steps given to the Citizen, with the fee of each step, the total cost and the expected finish time.
- **Step**: One entry in a Plan, which is a service to submit, a document to obtain, or a service whose submission is held.
- **Hold**: The state of a requested service that the GovEase_Assistant refuses to submit because a prerequisite is not in order.
- **Submission_Tool**: The tool that submits an application and returns an application id.
- **Today**: The current calendar date used to decide whether a document has expired.
- **Lapse_Period**: The 90 days after a licence's expiry date, after which the licence can no longer be renewed.

## Requirements

### Requirement 1: Check uploaded documents before acting

**User Story:** As a citizen, I want my documents checked as soon as I upload them, so that I learn about problems before I go to the counter.

#### Acceptance Criteria

1. WHEN a Citizen uploads one or more Uploaded_Documents with a service request, THE GovEase_Assistant SHALL run the Document_Checker on every Uploaded_Document before replying about the request.
2. THE Document_Checker SHALL compare the expiry date of each Uploaded_Document with Today.
3. WHEN an Uploaded_Document has an expiry date earlier than Today, THE Document_Checker SHALL return an EXPIRED Finding that names the document, the expiry date and the number of days since expiry.
4. THE Document_Checker SHALL compare the holder name on the national ID with the licence holder name on the business licence.
5. WHEN the names or national ID numbers on two Uploaded_Documents differ, THE Document_Checker SHALL return a MISMATCH Finding that names both documents and both values.
6. WHEN the Citizen did not ask about a document, THE GovEase_Assistant SHALL still report any EXPIRED or MISMATCH Finding for it.
7. WHEN an Uploaded_Document has no problem, THE GovEase_Assistant SHALL report the document as in order.

### Requirement 2: Warn the Citizen about problems

**User Story:** As a citizen, I want a clear warning about each problem and what it means, so that I understand why I cannot go ahead yet.

#### Acceptance Criteria

1. WHEN the Document_Checker returns an EXPIRED or MISMATCH Finding, THE GovEase_Assistant SHALL state the problem in plain language before presenting any Plan.
2. THE GovEase_Assistant SHALL state for each Finding which requested service it blocks.
3. WHEN a licence has passed its expiry date by more than the Lapse_Period, THE GovEase_Assistant SHALL tell the Citizen that the licence has lapsed and that a new licence application is required instead of a renewal.
4. WHEN a licence has passed its expiry date by no more than the Lapse_Period and by more than 30 days, THE GovEase_Assistant SHALL tell the Citizen that the renewal carries the late fee from the Service_Rules.

### Requirement 3: Produce one simple plan

**User Story:** As a citizen, I want one plan that says what to do first, what it costs in total and when it will all be finished, so that I can act without working it out myself.

#### Acceptance Criteria

1. WHEN at least one Finding blocks the requested service, THE GovEase_Assistant SHALL present a single Plan with the Steps in the order required by the Service_Rules.
2. THE GovEase_Assistant SHALL place a national ID renewal Step before any Step for a service that requires a valid national ID.
3. THE GovEase_Assistant SHALL place the Step for obtaining a current tax clearance certificate before the licence Step.
4. THE GovEase_Assistant SHALL show the fee of each Step, taken from the Service_Catalogue.
5. THE GovEase_Assistant SHALL show the total cost as the sum of the fees of all Steps whose fee is known.
6. THE GovEase_Assistant SHALL show the expected finish time as the sum of the processing times, in days, of the Steps that must run one after another.
7. IF the Service_Catalogue has no fee or processing time for a Step, THEN THE GovEase_Assistant SHALL mark that Step as "not available" and name the authority the Citizen must contact.
8. IF a Step has no known fee, THEN THE GovEase_Assistant SHALL state that the total cost excludes that Step.
9. THE GovEase_Assistant SHALL present the Plan as a short numbered list followed by one line for the total cost and one line for the expected finish time.

### Requirement 4: Hold submission until papers are in order

**User Story:** As a citizen, I want the assistant to refuse to submit my application while my papers are not valid, so that I am not turned away after paying.

#### Acceptance Criteria

1. WHILE a Finding of type EXPIRED or MISMATCH blocks a requested service, THE GovEase_Assistant SHALL NOT call the Submission_Tool for that service.
2. WHEN the GovEase_Assistant places a requested service on Hold, THE GovEase_Assistant SHALL tell the Citizen the service is on Hold and give the reason in plain language.
3. WHEN the Citizen asks the GovEase_Assistant to submit a service that is on Hold, THE GovEase_Assistant SHALL decline and repeat the reason.
4. WHEN a Step of the Plan has no blocking Finding, THE GovEase_Assistant SHALL offer to submit that Step and SHALL wait for the Citizen's confirmation before calling the Submission_Tool.
5. THE Submission_Tool SHALL reject a submission for a service whose required documents include an expired document.

### Requirement 5: Recognise the Citizen and answer in their language

**User Story:** As a citizen, I want the assistant to know who I am and reply in my language, so that I can read the answer easily.

#### Acceptance Criteria

1. WHEN a request carries a citizen id, THE GovEase_Assistant SHALL look up the Citizen in the Citizen_Registry before replying.
2. WHEN the Citizen_Registry holds language "ar" for the Citizen, THE GovEase_Assistant SHALL write the whole reply in Arabic.
3. WHEN the Citizen_Registry holds language "en" for the Citizen, THE GovEase_Assistant SHALL write the whole reply in English.
4. THE GovEase_Assistant SHALL address the Citizen by the name held in the Citizen_Registry.
5. THE GovEase_Assistant SHALL keep fees, dates, document names and application ids unchanged when it replies in Arabic.

### Requirement 6: Add Omar Khalil and the new-licence service to the registries

**User Story:** As a product owner, I want Omar Khalil in the Citizen Registry and the new business licence service in the Service Catalogue, so that I can try the Omar example.

#### Acceptance Criteria

1. THE Citizen_Registry SHALL contain a Citizen named "Omar Khalil" with a new citizen id that no existing Citizen uses.
2. THE Citizen_Registry SHALL hold language "ar" for Omar Khalil.
3. THE Citizen_Registry SHALL keep the existing Citizens, including "Omar Haddad" (CIT-03), unchanged.
4. THE Service_Catalogue SHALL contain a service for a new business licence with a fee of 200 and a processing time of 14 days.

### Requirement 7: Omar Khalil demonstration scenario

**User Story:** As a product owner, I want to run the Omar example end to end, so that I can see the careful clerk behaviour.

#### Acceptance Criteria

1. WHEN Omar Khalil asks to renew his business licence and uploads samples/national-id.pdf, samples/business-license.pdf and samples/tax-clearance-certificate.pdf, THE GovEase_Assistant SHALL report the national ID as EXPIRED on 19 August 2026.
2. WHEN Omar Khalil uploads the three documents, THE GovEase_Assistant SHALL report the tax clearance certificate as EXPIRED on 9 January 2026.
3. WHEN Omar Khalil uploads the three documents, THE GovEase_Assistant SHALL report the business licence as expired on 14 March 2026 and as lapsed.
4. WHEN Omar Khalil uploads the three documents, THE GovEase_Assistant SHALL present a Plan whose first Step is the national ID renewal.
5. WHEN Omar Khalil uploads the three documents, THE GovEase_Assistant SHALL put the licence request on Hold.
6. WHEN Omar Khalil uploads the three documents, THE GovEase_Assistant SHALL show a total cost of 240 for the Steps with a known fee and state that the tax clearance certificate fee is excluded.
7. WHEN Omar Khalil uploads the three documents, THE GovEase_Assistant SHALL show an expected finish time of 24 days.
8. WHEN Omar Khalil uploads the three documents, THE GovEase_Assistant SHALL write the reply in Arabic.

### Requirement 8: Deployment

**User Story:** As a product owner, I want the changes live, so that I can try the Omar example myself.

#### Acceptance Criteria

1. THE GovEase_Assistant SHALL read the names of the tables and bucket it uses from SSM Parameter Store under /app/workshop/.
2. WHEN the changes are complete, THE GovEase_Assistant SHALL be deployed to AgentCore Runtime in us-west-2 using "agentcore deploy --skip-bootstrap".
3. WHEN the deployment finishes, THE GovEase_Assistant SHALL answer the Omar Khalil scenario through "agentcore invoke".
