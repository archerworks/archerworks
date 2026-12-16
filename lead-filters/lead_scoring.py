"""
lead_scoring.py - lead-scoring filters for ArcherWorks.

The scoring step is rule-based, so it runs offline with no model or API keys.

Pipeline for each lead:
  1. normalize_lead()      - fill in a missing summary or link
  2. hard_filter()         - cheap checks that reject a lead before scoring:
                             duplicate, already contacted, listing/category page,
                             excluded job type, budget below the floor
  3. score_lead()          - 0-100 score from buying-intent signals
  4. adjust_for_source()   - weight the score by how trustworthy the source is
  5. decide()              - archived / quarantine / review / approval

Standard library only. Python 3.9+.
"""

import os
import re

from budget_floor import is_below_budget_floor

# Score bands (defaults can be overridden with env vars).
SCORE_ARCHIVE = int(os.environ.get("SCORE_ARCHIVE", "60"))  # below: archived
SCORE_QUARANTINE_TOP = 70                                   # 60-69: quarantine
SCORE_FLAG = int(os.environ.get("SCORE_FLAG", "80"))        # 80+: draft for approval

# Leads that are not a fit for fixed-price small-business work.
HARD_EXCLUSIONS = [
    "fortune 500", "enterprise", "on-site", "on site", "hybrid", "relocation",
    "equity only", "unpaid", "commission only", "entry level", "junior",
    "background check", "drug test", "security clearance",
]

# Listing, category, directory and article pages, not individual job posts.
URL_BLACKLIST_PATTERNS = [
    r"upwork\.com/hire/",
    r"upwork\.com/l/",
    r"upwork\.com/freelance-jobs/[^/]+/$",
    r"freelancer\.com/jobs/[^/]+/$",
    r"indeed\.com/q-",
    r"indeed\.com/jobs",
    r"glassdoor\.com/Job/",
    r"ziprecruiter\.com/Jobs/",
    r"goodfirms\.co/directory",
    r"docs\.",
    r"/docs/",
    r"/documentation",
    r"-guide/?$",
    r"-tutorial/?$",
    r"-alternatives/?$",
    r"-vs-",
    r"blog\.",
    r"/blog/",
    r"/articles/",
]

# How much to trust each source (0-1).
SOURCE_WEIGHTS = {
    "upwork": 0.90,
    "fiverr": 0.90,
    "workana": 0.85,
    "freelancer": 0.85,
    "peopleperhour": 0.80,
    "contra": 0.80,
    "referral": 0.95,
    "website": 0.90,
    "search": 0.55,
    "default": 0.60,
}

# Buying-intent signals and the points they add.
INTENT_SIGNALS = {
    "looking for": 15, "need a": 15, "need someone": 15, "hiring": 15,
    "looking to hire": 20, "seeking": 10, "quote": 10, "estimate": 10,
    "budget": 15, "fixed price": 15, "fixed-price": 15, "asap": 10,
    "this week": 10, "deadline": 5, "redesign": 5, "build": 5,
    "website": 5, "landing page": 10, "shopify": 10, "woocommerce": 10,
    "chatbot": 10, "contact form": 5, "e-commerce": 5, "ecommerce": 5,
    "wordpress": 5, "online store": 5,
    # Spanish
    "busco": 15, "necesito": 15, "presupuesto": 15, "cotizacion": 10,
    "cotización": 10, "sitio web": 5, "página web": 5, "pagina web": 5,
    "tienda online": 5,
}

# Signals that the post is not a real client request.
NEGATIVE_SIGNALS = {
    "tutorial": 40, "how to": 30, "course": 30, "we are hiring a full-time": 30,
    "job opening": 20, "salary": 25, "per year": 25, "news": 20, "review of": 20,
    "top 10": 30, "best ": 10,
}


def normalize_lead(lead: dict) -> dict:
    """Fill in 'summary' and 'link' from common alternative field names."""
    lead = dict(lead)
    if not lead.get("summary"):
        lead["summary"] = (lead.get("snippet") or lead.get("description")
                           or lead.get("content") or lead.get("title", ""))
    if not lead.get("link"):
        lead["link"] = lead.get("url", "")
    return lead


def is_blacklisted_url(url: str) -> bool:
    """True if the URL is a listing, category, directory or article page."""
    url_lower = (url or "").lower()
    return any(re.search(p, url_lower) for p in URL_BLACKLIST_PATTERNS)


def is_excluded(text: str) -> bool:
    t = (text or "").lower()
    return any(ex in t for ex in HARD_EXCLUSIONS)


def get_source_weight(lead: dict) -> float:
    link = (lead.get("link") or "").lower()
    source = (lead.get("source") or "").lower()
    for name, weight in SOURCE_WEIGHTS.items():
        if name != "default" and (name in link or name in source):
            return weight
    return SOURCE_WEIGHTS["default"]


def hard_filter(lead: dict, seen_ids=(), contacted_ids=(), floor=None) -> tuple:
    """
    Run all hard filters before scoring.
    Returns (passes: bool, reason: str).
    """
    lead_id = lead.get("id", "")
    combined = f"{lead.get('title', '')} {lead.get('summary', '')}"

    if lead_id and lead_id in seen_ids:
        return False, "duplicate"
    if lead_id and lead_id in contacted_ids:
        return False, "already_contacted"
    if is_blacklisted_url(lead.get("link", "")):
        return False, "blacklisted_url"
    if is_excluded(combined):
        return False, "hard_excluded"
    if is_below_budget_floor(combined, floor):
        return False, "below_budget_floor"
    return True, "ok"


def score_lead(lead: dict) -> tuple:
    """
    Rule-based 0-100 score. Returns (score, reasons).
    80-100: clear buying intent, budget signals
    40-79:  possible opportunity, unclear intent
    0-39:   article, tutorial, job ad or other non-client post
    """
    text = f"{lead.get('title', '')} {lead.get('summary', '')}".lower()
    score = 30
    reasons = []
    for phrase, points in INTENT_SIGNALS.items():
        if phrase in text:
            score += points
            reasons.append(f"+{points} '{phrase}'")
    for phrase, points in NEGATIVE_SIGNALS.items():
        if phrase in text:
            score -= points
            reasons.append(f"-{points} '{phrase}'")
    from budget_floor import extract_budget
    if extract_budget(text) > 0:
        score += 10
        reasons.append("+10 budget mentioned")
    return min(max(score, 0), 100), reasons


def adjust_for_source(score: int, source_weight: float) -> int:
    """Lower-trust sources lose up to 30% of the score."""
    return int(score * (0.7 + source_weight * 0.3))


def decide(adjusted_score: int) -> str:
    """Map an adjusted score to a lane."""
    if adjusted_score < SCORE_ARCHIVE:
        return "archived"
    if adjusted_score < SCORE_QUARANTINE_TOP:
        return "quarantine"   # ambiguous: owner reviews
    if adjusted_score < SCORE_FLAG:
        return "review"       # worth a look, no draft yet
    return "approval"         # strong lead: draft goes to chat approval


def evaluate(lead: dict, seen_ids=(), contacted_ids=(), floor=None) -> dict:
    """Run the whole pipeline on one lead and return a result dict."""
    lead = normalize_lead(lead)
    passes, reason = hard_filter(lead, seen_ids, contacted_ids, floor)
    result = {"id": lead.get("id", ""), "title": lead.get("title", ""),
              "link": lead.get("link", "")}
    if not passes:
        result.update(status="rejected", reason=reason, score=None)
        return result
    raw, reasons = score_lead(lead)
    sw = get_source_weight(lead)
    adjusted = adjust_for_source(raw, sw)
    result.update(status=decide(adjusted), reason="; ".join(reasons) or "no signals",
                  score=adjusted, raw_score=raw, source_weight=sw)
    return result
