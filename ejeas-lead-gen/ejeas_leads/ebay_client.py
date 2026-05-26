"""
eBay Browse API client.

Docs: https://developer.ebay.com/api-docs/buy/browse/overview.html
Auth: Application access token (Client Credentials grant).

Compliance:
- We use ONLY the official Browse API. No HTML scraping.
- All eBay data accessed here is public marketplace data exposed by eBay
  for buyers and listed by sellers under eBay's ToS.
- Seller usernames + storefront URLs are public; for full company info
  the user must visit the seller's "Business Seller Information" panel
  (which the EU Omnibus Directive / GPSR requires sellers to display).
"""
from __future__ import annotations

import base64
import logging
import os
import time
from dataclasses import dataclass
from typing import Iterator, Optional

import requests

from .models import EbaySeller

log = logging.getLogger(__name__)

EBAY_OAUTH_URL = "https://api.ebay.com/identity/v1/oauth2/token"
EBAY_BROWSE_BASE = "https://api.ebay.com/buy/browse/v1"
SCOPE = "https://api.ebay.com/oauth/api_scope"


class EbayAuthError(RuntimeError):
    pass


@dataclass
class _Token:
    access_token: str
    expires_at: float


class EbayBrowseClient:
    """Thin wrapper around eBay Browse API search."""

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        rps: float = 2.0,
        timeout: int = 20,
    ):
        self.client_id = client_id or os.getenv("EBAY_CLIENT_ID", "")
        self.client_secret = client_secret or os.getenv("EBAY_CLIENT_SECRET", "")
        if not self.client_id or not self.client_secret:
            raise EbayAuthError(
                "EBAY_CLIENT_ID / EBAY_CLIENT_SECRET missing. "
                "Get them at https://developer.ebay.com/my/keys"
            )
        self._token: Optional[_Token] = None
        self._min_interval = 1.0 / rps if rps > 0 else 0
        self._last_call = 0.0
        self.timeout = timeout
        self.session = requests.Session()

    # ---------- auth ----------
    def _ensure_token(self) -> str:
        if self._token and self._token.expires_at > time.time() + 30:
            return self._token.access_token
        creds = f"{self.client_id}:{self.client_secret}"
        b64 = base64.b64encode(creds.encode()).decode()
        r = self.session.post(
            EBAY_OAUTH_URL,
            headers={
                "Authorization": f"Basic {b64}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={"grant_type": "client_credentials", "scope": SCOPE},
            timeout=self.timeout,
        )
        if r.status_code != 200:
            raise EbayAuthError(f"OAuth failed: {r.status_code} {r.text}")
        data = r.json()
        self._token = _Token(
            access_token=data["access_token"],
            expires_at=time.time() + int(data.get("expires_in", 7200)),
        )
        return self._token.access_token

    # ---------- rate limit ----------
    def _throttle(self) -> None:
        elapsed = time.time() - self._last_call
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_call = time.time()

    # ---------- public search ----------
    def search(
        self,
        keyword: str,
        marketplace: str = "EBAY_DE",
        category_id: str = "",
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        """Run one Browse-API item_summary/search call and return raw items."""
        token = self._ensure_token()
        params = {"q": keyword, "limit": min(limit, 200), "offset": offset}
        if category_id:
            params["category_ids"] = category_id

        self._throttle()
        r = self.session.get(
            f"{EBAY_BROWSE_BASE}/item_summary/search",
            headers={
                "Authorization": f"Bearer {token}",
                "X-EBAY-C-MARKETPLACE-ID": marketplace,
                "Accept-Language": _accept_language_for(marketplace),
            },
            params=params,
            timeout=self.timeout,
        )
        if r.status_code == 429:
            log.warning("Rate-limited, sleeping 30s")
            time.sleep(30)
            return self.search(keyword, marketplace, category_id, limit, offset)
        if r.status_code != 200:
            log.error("Browse API %s -> %s %s", params, r.status_code, r.text[:200])
            return []
        return r.json().get("itemSummaries") or []

    # ---------- discovery ----------
    def discover_sellers(
        self,
        keyword: str,
        marketplace: str = "EBAY_DE",
        category_id: str = "",
        limit: int = 100,
    ) -> Iterator[EbaySeller]:
        """Yield one EbaySeller per unique seller seen for this keyword."""
        seen: set[str] = set()
        for item in self.search(keyword, marketplace, category_id, limit):
            seller_obj = item.get("seller") or {}
            username = seller_obj.get("username")
            if not username or username in seen:
                continue
            seen.add(username)
            loc = item.get("itemLocation") or {}
            price = item.get("price") or {}
            yield EbaySeller(
                username=username,
                marketplace=marketplace,
                country=loc.get("country"),
                feedback_score=int(seller_obj.get("feedbackScore") or 0),
                feedback_pct=_safe_float(seller_obj.get("feedbackPercentage")),
                sample_item_title=item.get("title", ""),
                sample_item_url=item.get("itemWebUrl", ""),
                sample_item_price=_safe_float(price.get("value")),
                sample_item_currency=price.get("currency"),
                matched_keywords=[keyword],
            )


def _safe_float(v) -> Optional[float]:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _accept_language_for(marketplace: str) -> str:
    return {
        "EBAY_DE": "de-DE",
        "EBAY_GB": "en-GB",
        "EBAY_US": "en-US",
        "EBAY_FR": "fr-FR",
        "EBAY_IT": "it-IT",
        "EBAY_ES": "es-ES",
    }.get(marketplace, "en-US")
