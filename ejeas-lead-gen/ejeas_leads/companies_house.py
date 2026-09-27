"""
UK Companies House API client.

Docs: https://developer-specs.company-information.service.gov.uk/
Auth: HTTP Basic with API key as username, empty password. Free tier.
Rate limit: 600 requests / 5 min (default).

The data is public and provided by the UK government for re-use.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Optional

import requests

from .models import CompanyRecord

log = logging.getLogger(__name__)

CH_BASE = "https://api.company-information.service.gov.uk"


class CompaniesHouseError(RuntimeError):
    pass


class CompaniesHouseClient:
    def __init__(
        self,
        api_key: Optional[str] = None,
        rps: float = 1.0,
        timeout: int = 20,
    ):
        self.api_key = api_key or os.getenv("COMPANIES_HOUSE_API_KEY", "")
        if not self.api_key:
            raise CompaniesHouseError(
                "COMPANIES_HOUSE_API_KEY missing. "
                "Get a free key at "
                "https://developer.company-information.service.gov.uk/manage-applications"
            )
        self.session = requests.Session()
        self.session.auth = (self.api_key, "")
        self._min_interval = 1.0 / rps if rps > 0 else 0
        self._last_call = 0.0
        self.timeout = timeout

    def _throttle(self) -> None:
        elapsed = time.time() - self._last_call
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_call = time.time()

    def _get(self, path: str, params: Optional[dict] = None) -> Optional[dict]:
        self._throttle()
        r = self.session.get(f"{CH_BASE}{path}", params=params, timeout=self.timeout)
        if r.status_code == 404:
            return None
        if r.status_code == 429:
            log.warning("Companies House rate-limited, sleeping 60s")
            time.sleep(60)
            return self._get(path, params)
        if r.status_code != 200:
            log.warning("Companies House %s -> %s", path, r.status_code)
            return None
        return r.json()

    # ---------- public ----------
    def search(self, query: str, items_per_page: int = 5) -> list[dict]:
        """Free-text company search."""
        if not query.strip():
            return []
        data = self._get(
            "/search/companies",
            {"q": query, "items_per_page": items_per_page},
        )
        return (data or {}).get("items", [])

    def get_company(self, company_number: str) -> Optional[CompanyRecord]:
        data = self._get(f"/company/{company_number}")
        if not data:
            return None
        addr = data.get("registered_office_address") or {}
        return CompanyRecord(
            source="companies_house",
            legal_name=data.get("company_name", ""),
            company_number=data.get("company_number"),
            address=_format_address(addr),
            country="GB",
            status=data.get("company_status"),
            incorporated_on=data.get("date_of_creation"),
            sic_codes=data.get("sic_codes") or [],
            raw=data,
        )

    def get_officers(self, company_number: str) -> list[str]:
        data = self._get(f"/company/{company_number}/officers")
        if not data:
            return []
        return [
            o.get("name", "")
            for o in data.get("items", [])
            if not o.get("resigned_on")
        ]

    def best_match(self, query: str) -> Optional[CompanyRecord]:
        """Return the top search hit fully resolved with officers, or None."""
        hits = self.search(query, items_per_page=3)
        for h in hits:
            num = h.get("company_number")
            if not num:
                continue
            rec = self.get_company(num)
            if rec and rec.is_active():
                rec.officers = self.get_officers(num)
                return rec
        return None


def _format_address(a: dict) -> str:
    parts = [
        a.get("address_line_1"),
        a.get("address_line_2"),
        a.get("locality"),
        a.get("region"),
        a.get("postal_code"),
        a.get("country"),
    ]
    return ", ".join(p for p in parts if p)
