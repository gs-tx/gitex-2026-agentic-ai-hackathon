"""Pure clerk logic for GovEase: dates, expiry and licence status. No AWS imports."""
from datetime import date, datetime
from typing import Any

# Service blocked by an expired document (the demo's requested service)
BLOCKED_SERVICE = "SVC-LICENSE-RENEW"


def parse_date(text: str) -> date:
    """Parse a date like '19 August 2026'."""
    return datetime.strptime(text.strip(), "%d %B %Y").date()


def classify_expiry(expiry: date, today: date) -> dict[str, Any]:
    """EXPIRED when expiry is before today, else OK; days since expiry (<= 0 if not expired)."""
    days = (today - expiry).days
    return {"status": "EXPIRED" if expiry < today else "OK", "days_since_expiry": days}


def licence_status(days_since_expiry: int) -> str:
    """Map days since expiry to the Service_Rules bands."""
    if days_since_expiry <= 0:
        return "VALID"
    if days_since_expiry <= 30:
        return "WITHIN_GRACE"
    if days_since_expiry <= 90:
        return "LATE_FEE"
    return "LAPSED"


def build_findings(docs: list[dict[str, Any]], today: date) -> list[dict[str, Any]]:
    """One EXPIRED or OK finding per document."""
    findings: list[dict[str, Any]] = []
    for doc in docs:
        result = classify_expiry(doc["expiry"], today)
        expired = result["status"] == "EXPIRED"
        findings.append({
            "type": result["status"],
            "document": doc["type"],
            "document_key": doc["document_key"],
            "field": "Expiry Date",
            "date": doc["expiry"].isoformat(),
            "days_since_expiry": result["days_since_expiry"],
            "blocks": [BLOCKED_SERVICE] if expired else [],
        })
    return findings


def _norm_name(value: Any) -> str:
    """Collapse whitespace and lowercase."""
    return " ".join(str(value or "").split()).lower()


def _norm_id(value: Any) -> str:
    """Remove all whitespace from an ID number."""
    return "".join(str(value or "").split())


def find_mismatches(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compare holder name and ID number between the national ID and business licence."""
    by_type = {d["type"]: d for d in docs}
    nid, lic = by_type.get("national_id"), by_type.get("business_license")
    if not nid or not lic:
        return []
    mismatches: list[dict[str, Any]] = []
    for field, key, norm in (("holder name", "holder_name", _norm_name),
                             ("ID number", "id_number", _norm_id)):
        v1, v2 = nid.get(key), lic.get(key)
        # Ignore a document whose value is empty or missing
        if not norm(v1) or not norm(v2):
            continue
        if norm(v1) != norm(v2):
            mismatches.append({
                "type": "MISMATCH",
                "documents": ["national_id", "business_license"],
                "field": field,
                "values": [v1, v2],
            })
    return mismatches


def is_blocking(findings: list[dict[str, Any]]) -> bool:
    """True if any finding is EXPIRED or MISMATCH."""
    return any(f.get("type") in ("EXPIRED", "MISMATCH") for f in findings)


LATE_FEE = 50  # late fee added to a renewal 31-90 days after expiry
TAX_STEP_NAME = "Obtain current tax clearance certificate"


def _to_int(value: Any) -> int | None:
    """Convert a catalogue string to int; missing or blank means not available (None)."""
    if value is None or str(value).strip() == "":
        return None
    return int(str(value).strip())


def _step(order: int, service_id: str, catalogue: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Build a Step from a catalogue row (fee and days may be missing)."""
    row = catalogue.get(service_id, {})
    return {"order": order, "service_id": service_id, "name": row.get("name", service_id),
            "fee": _to_int(row.get("fee")), "days": _to_int(row.get("timeline_days")),
            "status": "TODO"}


def build_plan(service_id: str, findings: list[dict[str, Any]],
               catalogue: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Order the Steps, apply the licence rules and compute totals."""
    expired = {f["document"]: f for f in findings
               if f.get("type") == "EXPIRED" and "document" in f}
    id_mismatch = any(f.get("type") == "MISMATCH" and "national_id" in f.get("documents", [])
                      for f in findings)
    problems: list[str] = []
    steps: list[dict[str, Any]] = []

    # Rule 1: ID renewal first
    if "national_id" in expired or id_mismatch:
        steps.append(_step(len(steps) + 1, "SVC-ID-RENEW", catalogue))
        if "national_id" in expired:
            problems.append("ID expired")
        if id_mismatch:
            problems.append("ID details do not match")

    # Rule 2: tax clearance paper, runs in parallel with the ID Step
    if "tax_clearance" in expired:
        steps.append({"order": len(steps) + 1, "service_id": None, "name": TAX_STEP_NAME,
                      "fee": None, "days": None, "authority": "General Tax Authority",
                      "status": "TODO"})
        problems.append("tax clearance expired")

    # Rule 3: lapsed licence needs a new application; late fee added to a renewal
    lic = expired.get("business_license")
    lic_state = licence_status(lic["days_since_expiry"]) if lic else "VALID"
    if service_id == "SVC-LICENSE-RENEW" and lic_state == "LAPSED":
        service_id = "SVC-LICENSE-NEW"
        problems.append("licence lapsed")
    elif lic:
        problems.append("licence expired")

    # Rule 4: licence Step last, on HOLD if anything comes before it
    lic_step = _step(len(steps) + 1, service_id, catalogue)
    if service_id == "SVC-LICENSE-RENEW" and lic_state == "LATE_FEE" and lic_step["fee"] is not None:
        lic_step["fee"] += LATE_FEE
    if steps:
        lic_step["status"] = "HOLD"
        lic_step["reason"] = ", ".join(problems)
    steps.append(lic_step)

    return {
        "steps": steps,
        "total_cost": sum(s["fee"] for s in steps if s["fee"] is not None),
        # Only the ID Step and the licence Step run one after the other
        "total_days": sum(s["days"] or 0 for s in steps if s["service_id"] is not None),
        "excluded_from_total": [s["name"] for s in steps if s["fee"] is None],
    }
