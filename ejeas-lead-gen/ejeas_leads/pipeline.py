"""
Top-level pipeline orchestrator.

Stages:
  1. Discover: hit eBay Browse API with all configured keywords, dedupe sellers.
  2. Enrich:   for each seller, attempt Companies House lookup (UK) and VIES
               VAT validation (if VAT can be inferred from username/title).
  3. Classify: heuristic Chinese-seller detection.
  4. Score:    compute lead score per scoring.yaml.
  5. Export:   CSV ready for EC / 小满 import.

The pipeline is fail-soft: if an API key is missing or a call errors, the
affected enrichment fields are left blank and the lead still flows through
with whatever data we have.
"""
from __future__ import annotations

import csv
import logging
import re
from dataclasses import replace
from pathlib import Path
from typing import Optional

import yaml

from .chinese_detect import detect as detect_chinese
from .companies_house import CompaniesHouseClient, CompaniesHouseError
from .ebay_client import EbayBrowseClient, EbayAuthError
from .models import EbaySeller, Lead
from .scoring import load_config as load_scoring, score_lead
from .vies import ViesClient

log = logging.getLogger(__name__)

_VAT_INLINE_RE = re.compile(r"\b([A-Z]{2}\s?[A-Z0-9]{2,12})\b", re.IGNORECASE)


# ----------------------------------------------------------------------------
# Stage 1: discovery
# ----------------------------------------------------------------------------
def discover(keywords_path: Path) -> list[EbaySeller]:
    cfg = yaml.safe_load(keywords_path.read_text(encoding="utf-8"))
    items_per = cfg.get("items_per_keyword", 100)
    cat_filter = cfg.get("ebay_category_filter", {})

    try:
        client = EbayBrowseClient()
    except EbayAuthError as e:
        log.error("Skipping eBay discovery: %s", e)
        return []

    by_username: dict[tuple[str, str], EbaySeller] = {}

    for marketplace, categories in (cfg.get("ebay") or {}).items():
        for category, kws in (categories or {}).items():
            cat_id = cat_filter.get(category, "")
            for kw in kws or []:
                log.info("[%s] %s :: %s", marketplace, category, kw)
                for s in client.discover_sellers(
                    keyword=kw,
                    marketplace=marketplace,
                    category_id=cat_id,
                    limit=items_per,
                ):
                    key = (marketplace, s.username)
                    if key in by_username:
                        existing = by_username[key]
                        if kw not in existing.matched_keywords:
                            existing.matched_keywords.append(kw)
                        if category not in existing.matched_categories:
                            existing.matched_categories.append(category)
                    else:
                        s.matched_categories = [category]
                        by_username[key] = s
    return list(by_username.values())


# ----------------------------------------------------------------------------
# Stage 2 + 3: enrichment + classification
# ----------------------------------------------------------------------------
def enrich(seller: EbaySeller, ch: Optional[CompaniesHouseClient], vies: ViesClient) -> Lead:
    lead = Lead(seller=seller)

    # Try VIES first if a VAT number appears anywhere in the listing title.
    vat_match = _VAT_INLINE_RE.search(seller.sample_item_title or "")
    if vat_match:
        rec = vies.check(vat_match.group(1))
        if rec:
            lead.company = rec

    # If no company yet and we are on UK marketplace, try Companies House
    # using the eBay username as a search query (often it matches the
    # registered trading name closely enough to find a hit).
    if not lead.company and ch and seller.marketplace == "EBAY_GB":
        try:
            rec = ch.best_match(seller.username)
        except Exception as e:
            log.debug("CH lookup failed for %s: %s", seller.username, e)
            rec = None
        if rec:
            lead.company = rec

    # Chinese-seller heuristic
    is_cn, signals = detect_chinese(
        seller_country=seller.country,
        company_name=(lead.company.legal_name if lead.company else seller.username),
        company_address=(lead.company.address if lead.company else None),
        officer_names=(lead.company.officers if lead.company else None),
    )
    lead.chinese_seller = is_cn
    lead.chinese_seller_signals = signals

    if not lead.company:
        lead.notes = (
            "公司主体未能自动解析。请手动访问店铺页面查看 'Business Seller "
            "Information' / Impressum 获取公司全名/地址/邮箱（EU 法律强制公示）。"
        )

    return lead


# ----------------------------------------------------------------------------
# Stage 4: scoring
# ----------------------------------------------------------------------------
def score_all(leads: list[Lead], scoring_cfg_path: Optional[Path] = None) -> list[Lead]:
    cfg = load_scoring(scoring_cfg_path)
    for lead in leads:
        score_lead(lead, cfg)
    leads.sort(key=lambda l: l.score, reverse=True)
    return leads


# ----------------------------------------------------------------------------
# Stage 5: export
# ----------------------------------------------------------------------------
def export_csv(leads: list[Lead], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not leads:
        out_path.write_text("", encoding="utf-8-sig")
        return out_path
    fieldnames = list(leads[0].to_csv_row().keys())
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for lead in leads:
            writer.writerow(lead.to_csv_row())
    return out_path


# ----------------------------------------------------------------------------
# end-to-end
# ----------------------------------------------------------------------------
def run(
    keywords_path: Path,
    out_path: Path,
    scoring_cfg_path: Optional[Path] = None,
) -> Path:
    sellers = discover(keywords_path)
    log.info("Discovered %d unique sellers", len(sellers))

    try:
        ch = CompaniesHouseClient()
    except CompaniesHouseError as e:
        log.warning("Skipping Companies House enrichment: %s", e)
        ch = None
    vies = ViesClient()

    leads = [enrich(s, ch, vies) for s in sellers]
    score_all(leads, scoring_cfg_path)
    path = export_csv(leads, out_path)
    log.info("Wrote %d leads to %s", len(leads), path)
    return path
