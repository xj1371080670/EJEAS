"""
Lead scoring engine.

Implements the rubric in BRIEFING.md section 3, configurable via
config/scoring.yaml so business can tune weights without code changes.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml

from .models import Lead

_DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "scoring.yaml"

_COMPETITORS = {
    "cardo", "sena", "midland", "lexin", "fodsports", "uclear",
    "scala rider", "interphone", "schuberth sc", "vimoto", "freedconn",
    "lx", "lexin et com",
}


def load_config(path: Optional[Path] = None) -> dict:
    p = path or _DEFAULT_CONFIG
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def _product_fit_points(matched_categories: list[str], cfg: dict) -> float:
    pf = cfg["product_fit"]
    if "motorcycle_intercom" in matched_categories:
        return pf["motorcycle_intercom"]
    if "motorcycle_accessory" in matched_categories:
        return pf["motorcycle_accessory"]
    if "ski_intercom" in matched_categories or "ski_outdoor" in matched_categories:
        return pf["ski_outdoor"]
    return pf["other"]


def _volume_points(feedback_score: int, cfg: dict) -> float:
    for tier in cfg["volume_capacity"]:
        if feedback_score >= tier["min"]:
            return tier["points"]
    return 0


def _legitimacy_points(lead: Lead, cfg: dict) -> float:
    leg = cfg["legitimacy"]
    has_company = lead.company is not None
    has_vat_ok = bool(lead.company and lead.company.vat_number and lead.company.source == "vies")
    if has_vat_ok and has_company:
        return leg["vat_validated_and_company_found"]
    if has_company:
        return leg["company_found_only"]
    return leg["ebay_seller_only"]


def _market_points(lead: Lead, cfg: dict) -> float:
    mm = cfg["market_match"]
    country = (lead.company.country if lead.company else lead.seller.country) or ""
    country = country.upper()
    if country in mm:
        return mm[country]
    if country in {"BE", "PT", "SE", "DK", "FI", "IE", "GR", "CZ", "RO", "HU"}:
        return mm.get("default_eu", 5)
    return mm.get("other", 0)


def _language_points(lead: Lead, cfg: dict) -> float:
    lf = cfg["language_fit"]
    if lead.chinese_seller:
        return lf["chinese_seller_in_eu"]
    return lf["local_european"]


def _competitor_check(title: str) -> tuple[bool, list[str]]:
    t = (title or "").lower()
    found = [b for b in _COMPETITORS if b in t]
    return (len(found) > 0, found)


def _tier(score: float, cfg: dict) -> str:
    t = cfg["tiers"]
    if score >= t["A"]:
        return "A"
    if score >= t["B"]:
        return "B"
    return "C"


def score_lead(lead: Lead, cfg: Optional[dict] = None) -> Lead:
    """Mutate `lead` in place with score, breakdown, tier."""
    cfg = cfg or load_config()
    breakdown: dict[str, float] = {}

    # 1. product fit (we infer category from the keyword bucket)
    breakdown["product_fit"] = _product_fit_points(lead.seller.matched_categories, cfg)

    # 2. volume
    breakdown["volume_capacity"] = _volume_points(lead.seller.feedback_score, cfg)

    # 3. legitimacy
    breakdown["legitimacy"] = _legitimacy_points(lead, cfg)

    # 4. market match
    breakdown["market_match"] = _market_points(lead, cfg)

    # 5. language fit
    breakdown["language_fit"] = _language_points(lead, cfg)

    base = sum(breakdown.values())

    # Penalties
    sells_competitor, brands = _competitor_check(lead.seller.sample_item_title)
    lead.sells_competitor = sells_competitor
    lead.competitor_brands_seen = brands

    pen = cfg.get("penalties", {})
    penalty_total = 0.0
    if sells_competitor:
        penalty_total += pen.get("sells_competitor_same_sku", 0)
    if lead.seller.feedback_pct is not None and lead.seller.feedback_pct < 95:
        penalty_total += pen.get("feedback_below_95_pct", 0)
    if not lead.company:
        penalty_total += pen.get("no_company_resolved", 0)

    if penalty_total:
        breakdown["penalties"] = penalty_total

    final = max(0.0, base + penalty_total)
    lead.score = final
    lead.score_breakdown = breakdown
    lead.tier = _tier(final, cfg)
    return lead
