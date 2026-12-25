"""Automated checks that compare a brief with its source text.

They confirm the summary reflects what was published. They cannot confirm
the facts themselves; that responsibility stays with the original publisher.
"""

from __future__ import annotations

import re
from datetime import date

from .models import Brief

NUMBER = re.compile(r"\d[\d,.]*\d|\d")
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]


# Readers should never be told that EAIAG worked from a shortened text (owner, Dec 2026).
CUT_OFF = re.compile(
    r"\b(?:text|source|excerpt|summary|article|notice|title|feed|material)\b[^.]{0,60}\b(?:truncated|cuts? off|incomplete)\b"
    r"|\b(?:source|supplied|provided) text\b|\b(?:source|published|the) excerpt\b|\btruncated\b", re.IGNORECASE)


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def run_checks(brief: Brief, source_text: str, today: date | None = None) -> list[dict]:
    today = today or date.today()
    results: list[dict] = []
    brief_text = " ".join([brief.headline, brief.summary, brief.reported_fact, brief.claim])

    missing = sorted(_numbers(brief_text) - _numbers(source_text))
    if missing:
        results.append({"result": "fail", "text": f"Figures not found in the source: {', '.join(missing)}"})
    else:
        results.append({"result": "pass", "text": "Every figure in the brief appears in the source"})

    if CUT_OFF.search(f"{brief_text} {brief.analysis or ''}"):
        results.append({"result": "fail", "text": "Tells readers the source text was cut off; reword or reject"})

    if brief.deadline:
        lowered = source_text.lower()
        stated = brief.deadline.isoformat() in source_text or (
            MONTHS[brief.deadline.month - 1] in lowered and str(brief.deadline.day) in _numbers(source_text)
        )
        if brief.deadline < today:
            results.append({"result": "fail", "text": f"Deadline {brief.deadline.isoformat()} has passed"})
        elif not stated:
            results.append({"result": "warn", "text": "Deadline date not found word for word in the source; check the official notice"})
        else:
            results.append({"result": "pass", "text": f"Deadline {brief.deadline.isoformat()} matches the source and is still open"})
        if not re.search(r"\b(EAT|WAT|CAT|GMT|UTC|SAST|EET)\b", brief.deadline_note or ""):
            results.append({"result": "warn", "text": "Deadline has no time zone; add it from the official notice"})

    if brief.contributor_id:
        results.append({"result": "pass", "text": f"Submitted by verified {'company' if brief.label == 'company' else 'contributor'}: {brief.byline}"})
        if brief.label == "company" and not brief.disclosure:
            results.append({"result": "warn", "text": "Company submission: check that the copy is about the company's own business"})
    elif not brief.sources or not all(s.get("url") for s in brief.sources):
        results.append({"result": "fail", "text": "No source link"})
    else:
        results.append({"result": "pass", "text": "Source link recorded"})

    if brief.claim and not re.search(r"\b(says?|said|according to|claims?|expects?|reports?)\b", brief.claim, re.IGNORECASE):
        results.append({"result": "warn", "text": "Claim is not clearly attributed"})

    if brief.needs_specialist:
        results.append({"result": "warn", "text": "Needs specialist review: land, carbon, allegations or investment promotion"})
    return results


def has_failures(checks: list[dict]) -> bool:
    return any(c.get("result") == "fail" for c in checks)
