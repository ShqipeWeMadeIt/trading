"""Validate the private reviews pinned by the owner-approved development freeze."""
import hashlib
import json
from datetime import date


GATES = ("coverage", "source", "costs")


def require_alignable_source(metadata):
    label = str(metadata.get("source", "")).casefold().replace(" ", "")
    provider = str(metadata.get("provider", "")).casefold().replace(" ", "")
    if (provider in {"mt5", "metatrader5", "metaquotes"} or "mt5" in label or "metatrader5" in label
            or metadata.get("cross_source_alignment_allowed", True) is not True
            or metadata.get("clock_alignment_status", "verified") != "verified"):
        raise ValueError("Historical clock alignment unverified or unsupported for this source")


def _read_bound(path, expected):
    data = path.read_bytes()
    if not data.strip() or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Empty or mismatched readiness evidence: {path.name}")
    return data


def validate_reviews(directory, approval, inventory, calendar, execution):
    pins = approval.get("readiness_sha256")
    if not isinstance(pins, dict) or set(pins) != set(GATES):
        raise ValueError("Freeze must pin coverage, source and costs reviews")
    expected_context = {key: approval[key] for key in
                        ("authorization", "revision", "development_sha256", "calendar_sha256")}
    for gate in GATES:
        report = json.loads(_read_bound(directory / f"{gate}.json", pins[gate]))
        if (report.get("gate") != gate or report.get("status") != "approved"
                or report.get("context") != expected_context):
            raise ValueError(f"Unapproved or unrelated {gate} review")
        # Review decisions and their underlying private evidence are both bound.
        _read_bound(directory / f"{gate}.evidence", report.get("support_sha256"))
        if gate == "coverage":
            missing = inventory["incomplete_observed_sessions"]
            dates = set(missing) | {d.isoformat() for d, status in calendar.items() if status != "full"}
            exceptions = report.get("exceptions")
            if not isinstance(exceptions, dict) or set(exceptions) != dates:
                raise ValueError("Coverage dispositions differ from actual dates requiring review")
            for d in dates:
                row = exceptions[d]
                if (row.get("calendar_status") != calendar[date.fromisoformat(d)]
                        or row.get("missing_starts_utc") != missing.get(d, [])
                        or row.get("status") != "accepted"
                        or not isinstance(row.get("rationale"), str) or not row["rationale"].strip()):
                    raise ValueError(f"Unresolved or mismatched coverage exception on {d}")
        elif gate == "source":
            provenance = report.get("reference_provenance")
            if not isinstance(provenance, dict):
                raise ValueError("Reference provenance required")
            require_alignable_source(provenance)
            if (not isinstance(provenance.get("provider"), str) or not provenance["provider"].strip()
                    or report.get("independent_bid_ask_reconciled") is not True
                    or provenance.get("clock_alignment_status") != "verified"
                    or provenance.get("cross_source_alignment_allowed") is not True
                    or not isinstance(provenance.get("source"), str)
                    or not provenance["source"].strip()):
                raise ValueError("Independent bid/ask reconciliation and verified alignment required")
        elif json.dumps(report.get("execution"), sort_keys=True) != json.dumps(execution, sort_keys=True):
            raise ValueError("Reviewed costs differ from executable assumptions")
    return pins.copy()
