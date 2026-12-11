import boto3
import clerk
from datetime import date
from decimal import Decimal
REGION = "us-west-2"
ddb = boto3.resource("dynamodb", region_name=REGION)
ssm = boto3.client("ssm", region_name=REGION)
textract = boto3.client("textract", region_name=REGION)
translate = boto3.client("translate", region_name=REGION)
def _p(n): return ssm.get_parameter(Name=n)["Parameter"]["Value"]
SERVICES = _p("/app/workshop/govease/services-table")
APPS = _p("/app/workshop/govease/applications-table")
CITIZENS = _p("/app/workshop/govease/citizens-table")
DOCS_BUCKET = _p("/app/workshop/govease/documents-bucket")
def handler(event, context):
    # The Gateway passes "<target>___<tool>" in the client context; strip the target prefix.
    raw = context.client_context.custom["bedrockAgentCoreToolName"]
    tool = raw.split("___")[-1] if "___" in raw else raw.split("__")[-1]
    return TOOLS[tool](**event)
def _text(block, blocks):
    words = []
    for rel in block.get("Relationships", []):
        if rel["Type"] == "CHILD":
            words += [blocks[c]["Text"] for c in rel["Ids"] if blocks[c]["BlockType"] == "WORD"]
    return " ".join(words)
def _value_text(key_block, blocks):
    for rel in key_block.get("Relationships", []):
        if rel["Type"] == "VALUE":
            return _text(blocks[rel["Ids"][0]], blocks)
    return ""
def extract_document(document_key):
    r = textract.analyze_document(Document={"S3Object": {"Bucket": DOCS_BUCKET, "Name": document_key}}, FeatureTypes=["FORMS"])
    blocks = {b["Id"]: b for b in r.get("Blocks", [])}
    fields = {}
    for b in r.get("Blocks", []):
        if b["BlockType"] == "KEY_VALUE_SET" and "KEY" in b.get("EntityTypes", []):
            key = _text(b, blocks)
            if key:
                fields[key] = _value_text(b, blocks)
    return {"document_key": document_key, "fields": fields}
def _services():
    return ddb.Table(SERVICES).scan().get("Items", [])
def lookup_service(service_type):
    q = str(service_type).strip().lower()
    rows = _services()
    for r in rows:
        name = r.get("name", "").lower()
        if q == r["service_id"].lower() or (q and (q in name or name in q)):
            return r
    return {"error": "not found", "available_services": [{"service_id": r["service_id"], "name": r.get("name")} for r in rows]}
def submit_application(service_type, form_data, citizen_id, document_keys):
    # Guard: re-run the document checks and refuse to write if any finding blocks
    checked = check_documents(document_keys)
    if checked["blocking"]:
        parts = []
        for f in checked["findings"]:
            if f.get("type") == "EXPIRED":
                parts.append(f"{f.get('document')} expired on {f.get('date')}")
            elif f.get("type") == "MISMATCH":
                parts.append(f"{f.get('field')} does not match across {' and '.join(f.get('documents', []))}: {' vs '.join(map(str, f.get('values', [])))}")
        return {"error": "BLOCKED", "reason": "Application not submitted: " + "; ".join(parts) + ".", "findings": checked["findings"]}
    svc = lookup_service(service_type)
    sid = svc.get("service_id", service_type)
    aid = f"APP-{citizen_id}-{sid}"
    ddb.Table(APPS).put_item(Item={"application_id": aid, "citizen_id": citizen_id, "service_id": sid, "status": "SUBMITTED"})
    return {"application_id": aid, "service_id": sid, "timeline_days": svc.get("timeline_days")}
def _plain(v):
    # DynamoDB returns Decimal; make outputs JSON-serialisable
    if isinstance(v, Decimal): return int(v) if v == v.to_integral_value() else str(v)
    if isinstance(v, dict): return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, list): return [_plain(x) for x in v]
    return v
def get_citizen(citizen_id):
    item = ddb.Table(CITIZENS).get_item(Key={"citizen_id": citizen_id}).get("Item", {})
    return _plain({"citizen_id": citizen_id, "name": item.get("name"), "language": item.get("language")})
def _doc(document_key):
    # Textract keys may end with a colon; strip it
    f = {k.strip().rstrip(":").strip(): v for k, v in extract_document(document_key)["fields"].items()}
    dtype = ("tax_clearance" if "Tax Registration No" in f else "business_license" if "License Holder" in f
             else "national_id" if "Full Name" in f and "ID Number" in f else "unknown")
    exp = f.get("Expiry Date") or f.get("Valid Until")
    # Licence ID value looks like "2884 0193 771 (see ID document)"; drop from "("
    idn = (f.get("ID Number") or f.get("National ID") or "").split("(")[0].strip()
    return {"document_key": document_key, "type": dtype, "expiry": clerk.parse_date(exp),
            "holder_name": f.get("Full Name") or f.get("License Holder"), "id_number": idn}
def check_documents(document_keys):
    docs = [_doc(k) for k in document_keys]
    findings = clerk.build_findings(docs, date.today()) + clerk.find_mismatches(docs)
    out = [{**d, "expiry": d["expiry"].isoformat()} for d in docs]
    return {"documents": out, "findings": findings, "blocking": clerk.is_blocking(findings)}
def build_plan(service_type, findings):
    sid = lookup_service(service_type).get("service_id", service_type)
    catalogue = {r["service_id"]: r for r in _services()}
    return _plain(clerk.build_plan(sid, findings, catalogue))
def check_status(application_id):
    return ddb.Table(APPS).get_item(Key={"application_id": application_id}).get("Item", {"error": "not found"})
def book_appointment(service_type, preferred_date):
    return {"confirmed": True, "service_type": service_type, "date": preferred_date}
def translate_text(text, target_language):
    r = translate.translate_text(Text=text, SourceLanguageCode="auto", TargetLanguageCode=target_language)
    return {"translated_text": r["TranslatedText"], "source_language": r["SourceLanguageCode"], "target_language": r["TargetLanguageCode"]}
TOOLS = {"extract_document": extract_document, "lookup_service": lookup_service,
         "submit_application": submit_application, "check_status": check_status,
         "book_appointment": book_appointment, "translate_text": translate_text,
         "get_citizen": get_citizen, "check_documents": check_documents, "build_plan": build_plan}
