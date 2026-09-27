from ejeas_leads.models import CompanyRecord, EbaySeller, Lead
from ejeas_leads.scoring import load_config, score_lead


def make_lead(**kwargs) -> Lead:
    seller = EbaySeller(
        username=kwargs.get("username", "seller1"),
        marketplace=kwargs.get("marketplace", "EBAY_DE"),
        country=kwargs.get("country", "DE"),
        feedback_score=kwargs.get("feedback_score", 5000),
        feedback_pct=kwargs.get("feedback_pct", 99.0),
        sample_item_title=kwargs.get(
            "title", "Motorrad Bluetooth Headset Helm Intercom"
        ),
        matched_categories=kwargs.get(
            "matched_categories", ["motorcycle_intercom"]
        ),
    )
    lead = Lead(seller=seller)
    if kwargs.get("company"):
        lead.company = kwargs["company"]
    if "chinese_seller" in kwargs:
        lead.chinese_seller = kwargs["chinese_seller"]
    return lead


def test_perfect_lead_is_tier_a():
    lead = make_lead(
        feedback_score=12000,
        feedback_pct=99.5,
        company=CompanyRecord(
            source="vies",
            legal_name="MotoTrade GmbH",
            vat_number="DE123456789",
            country="DE",
            status="valid",
        ),
        chinese_seller=False,
    )
    score_lead(lead)
    # 30 + 25 + 25 + 10 + 5 = 95
    assert lead.tier == "A"
    assert lead.score >= 80


def test_no_company_drops_tier():
    lead = make_lead(feedback_score=300)
    score_lead(lead)
    # 30 (product) + 10 (vol) + 5 (legitimacy: ebay only) + 10 (DE) + 5 (local)
    # = 60, then -15 penalty (no company) = 45 -> tier C
    assert lead.tier == "C"
    assert lead.score < 60


def test_competitor_penalty():
    lead = make_lead(title="Cardo Packtalk Edge Bluetooth Motorcycle Intercom")
    score_lead(lead)
    assert lead.sells_competitor
    assert "cardo" in lead.competitor_brands_seen


def test_chinese_seller_routes_to_crossborder():
    lead = make_lead(
        chinese_seller=True,
        company=CompanyRecord(
            source="vies",
            legal_name="UK ABC Ltd",
            vat_number="GB987654321",
            country="GB",
            address="London, UK",
            status="valid",
        ),
    )
    lead.seller.marketplace = "EBAY_GB"
    lead.seller.country = "GB"
    score_lead(lead)
    row = lead.to_csv_row()
    assert row["归属部门"] == "国内跨境部"
    assert row["中国卖家"] == "是"


def test_config_loads():
    cfg = load_config()
    assert cfg["weights"]["product_fit"] == 30
    assert cfg["tiers"]["A"] == 80
