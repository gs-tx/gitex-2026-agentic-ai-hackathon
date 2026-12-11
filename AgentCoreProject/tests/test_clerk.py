"""Omar example test for the pure clerk logic (Requirements 7.1-7.7)."""
import sys
from datetime import date
from pathlib import Path

# Make lambda_functions/govease importable as a flat module
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lambda_functions" / "govease"))

import clerk  # noqa: E402

TODAY = date(2026, 12, 11)

# Values taken from the three sample PDFs
DOCS = [
    {"type": "national_id", "document_key": "national_id.pdf", "holder_name": "Omar Khalil",
     "id_number": "2884 0193 771", "expiry": date(2026, 8, 19)},
    {"type": "business_license", "document_key": "business_license.pdf", "holder_name": "Omar Khalil",
     "id_number": "2884 0193 771", "expiry": date(2026, 3, 14)},
    {"type": "tax_clearance", "document_key": "tax_clearance.pdf", "holder_name": None,
     "id_number": None, "expiry": date(2026, 1, 9)},
]

CATALOGUE = {
    "SVC-ID-RENEW": {"name": "ID renewal", "fee": "40", "timeline_days": "10"},
    "SVC-LICENSE-RENEW": {"name": "Business license renewal", "fee": "150", "timeline_days": "7"},
    "SVC-LICENSE-NEW": {"name": "Business license (new)", "fee": "200", "timeline_days": "14"},
}


def test_omar_example() -> None:
    findings = clerk.build_findings(DOCS, TODAY)
    mismatches = clerk.find_mismatches(DOCS)
    all_findings = findings + mismatches

    # Three EXPIRED findings with the expected day counts
    expired = {f["document"]: f["days_since_expiry"] for f in findings if f["type"] == "EXPIRED"}
    assert expired == {"national_id": 114, "business_license": 272, "tax_clearance": 336}

    # No mismatch, and the case is blocking
    assert mismatches == []
    assert clerk.is_blocking(all_findings) is True

    plan = clerk.build_plan("SVC-LICENSE-RENEW", all_findings, CATALOGUE)
    steps = plan["steps"]

    # ID renewal first
    assert steps[0]["service_id"] == "SVC-ID-RENEW"

    # Tax clearance step present and excluded from the total
    tax = [s for s in steps if s["name"] == clerk.TAX_STEP_NAME]
    assert len(tax) == 1
    assert clerk.TAX_STEP_NAME in plan["excluded_from_total"]

    # Lapsed licence becomes a new application, on HOLD
    lic = steps[-1]
    assert lic["service_id"] == "SVC-LICENSE-NEW"
    assert lic["status"] == "HOLD"

    # Totals: 40 + 200 and 10 + 14
    assert plan["total_cost"] == 240
    assert plan["total_days"] == 24
