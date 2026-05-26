"""Data models for the lead-gen pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class EbaySeller:
    """A seller candidate discovered via eBay Browse API."""
    username: str                      # eBay seller username
    marketplace: str                   # e.g. "EBAY_DE"
    country: Optional[str] = None      # ISO-2 country code from itemLocation
    feedback_score: int = 0
    feedback_pct: Optional[float] = None
    sample_item_title: str = ""
    sample_item_url: str = ""
    sample_item_price: Optional[float] = None
    sample_item_currency: Optional[str] = None
    matched_keywords: list[str] = field(default_factory=list)
    matched_categories: list[str] = field(default_factory=list)
    profile_url: str = ""              # public eBay seller page

    @property
    def storefront_url(self) -> str:
        if self.marketplace == "EBAY_DE":
            return f"https://www.ebay.de/usr/{self.username}"
        if self.marketplace == "EBAY_GB":
            return f"https://www.ebay.co.uk/usr/{self.username}"
        return f"https://www.ebay.com/usr/{self.username}"


@dataclass
class CompanyRecord:
    """Verified company info from official registries."""
    source: str                        # "companies_house" | "vies" | "manual"
    legal_name: str
    company_number: Optional[str] = None
    vat_number: Optional[str] = None
    address: str = ""
    country: Optional[str] = None
    status: Optional[str] = None       # active / dissolved / etc.
    incorporated_on: Optional[str] = None
    sic_codes: list[str] = field(default_factory=list)
    officers: list[str] = field(default_factory=list)
    raw: Optional[dict] = None         # original API payload (for audit)

    def is_active(self) -> bool:
        if not self.status:
            return True   # benefit of doubt
        return self.status.lower() in ("active", "valid", "registered")


@dataclass
class Lead:
    """A scored lead row -- unit of CSV output."""
    # Discovery
    seller: EbaySeller

    # Enrichment
    company: Optional[CompanyRecord] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None

    # Classification
    chinese_seller: bool = False
    chinese_seller_signals: list[str] = field(default_factory=list)
    sells_competitor: bool = False
    competitor_brands_seen: list[str] = field(default_factory=list)

    # Scoring
    score: float = 0.0
    score_breakdown: dict[str, float] = field(default_factory=dict)
    tier: str = "C"
    notes: str = ""

    def to_csv_row(self) -> dict:
        """Flatten to a CRM-friendly dict (matches EC / 小满 fields)."""
        c = self.company
        return {
            "客户姓名": "",   # CRM-required, fill manually after first contact
            "公司名称": (c.legal_name if c else self.seller.username),
            "店铺名": self.seller.username,
            "店铺链接": self.seller.storefront_url,
            "邮箱": self.contact_email or "",
            "电话": self.contact_phone or "",
            "地址": (c.address if c else ""),
            "国家": (c.country if c else self.seller.country or ""),
            "VAT": (c.vat_number if c else ""),
            "公司编号": (c.company_number if c else ""),
            "公司状态": (c.status if c else ""),
            "沟通渠道": "eBay",
            "平台站点": self.seller.marketplace,
            "反馈分": self.seller.feedback_score,
            "反馈率": self.seller.feedback_pct or "",
            "样品商品": self.seller.sample_item_title[:80],
            "样品链接": self.seller.sample_item_url,
            "匹配关键词": "; ".join(self.seller.matched_keywords),
            "中国卖家": "是" if self.chinese_seller else "否",
            "中国卖家依据": "; ".join(self.chinese_seller_signals),
            "在售竞品": "是" if self.sells_competitor else "否",
            "竞品品牌": "; ".join(self.competitor_brands_seen),
            "评分": round(self.score, 1),
            "等级": self.tier,
            "评分明细": "; ".join(f"{k}={v}" for k, v in self.score_breakdown.items()),
            "归属部门": "国内跨境部" if self.chinese_seller else "国际B2B部",
            "备注": self.notes,
        }

    def to_dict(self) -> dict:
        d = asdict(self)
        return d
