"""
EU VIES VAT validation.

Public REST endpoint (no auth):
  https://ec.europa.eu/taxation_customs/vies/rest-api/check-vat-number

Validates a VAT number registered in any EU member state and returns the
official trader name + address. This is the legally-canonical answer to
"is this VAT real and which company does it belong to".

Note: the service has a per-IP soft rate limit. Be polite.
"""
from __future__ import annotations

import logging
import re
import time
from typing import Optional

import requests

from .models import CompanyRecord

log = logging.getLogger(__name__)

VIES_URL = "https://ec.europa.eu/taxation_customs/vies/rest-api/check-vat-number"

VAT_RE = re.compile(r"^([A-Z]{2})([A-Z0-9]{2,12})$", re.IGNORECASE)


class ViesClient:
    def __init__(self, rps: float = 1.0, timeout: int = 25):
        self.session = requests.Session()
        self._min_interval = 1.0 / rps if rps > 0 else 0
        self._last_call = 0.0
        self.timeout = timeout

    def _throttle(self) -> None:
        elapsed = time.time() - self._last_call
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_call = time.time()

    def check(self, vat_number: str) -> Optional[CompanyRecord]:
        """Validate a full VAT number like 'DE123456789'."""
        m = VAT_RE.match((vat_number or "").replace(" ", "").upper())
        if not m:
            log.debug("Bad VAT format: %s", vat_number)
            return None
        country, number = m.group(1), m.group(2)
        self._throttle()
        try:
            r = self.session.post(
                VIES_URL,
                json={"countryCode": country, "vatNumber": number},
                timeout=self.timeout,
            )
        except requests.RequestException as e:
            log.warning("VIES request failed: %s", e)
            return None
        if r.status_code != 200:
            log.warning("VIES %s%s -> %s", country, number, r.status_code)
            return None
        data = r.json()
        if not data.get("valid"):
            return None
        return CompanyRecord(
            source="vies",
            legal_name=(data.get("name") or "").strip(),
            vat_number=f"{country}{number}",
            address=(data.get("address") or "").strip(),
            country=country,
            status="valid",
            raw=data,
        )
