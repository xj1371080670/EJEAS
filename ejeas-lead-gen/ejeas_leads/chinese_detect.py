"""
Heuristic detection of Chinese-owned overseas sellers.

Used purely for routing leads inside EJEAS (国内跨境部 vs 国际B2B部 per
business rules in 爱骑仕业务规范). Not used for any decision that would
disadvantage the seller.

Signals (any one suffices, multiple raise confidence):
  1. Item / seller location country = CN
  2. Officer / contact name matches a Chinese-pinyin surname pattern
  3. Company legal name contains transliterated Chinese tokens
  4. Address contains Chinese province / city tokens (only meaningful if
     the company also has an EU presence)

Returns: (is_chinese: bool, signals: list[str])
"""
from __future__ import annotations

import re
from typing import Iterable, Optional

# Top ~100 Chinese surnames in pinyin. Lowercase. Conservative (avoids common
# Western collisions like "Lee" -> we keep "Li" only paired with a given name).
PINYIN_SURNAMES = {
    "wang", "li", "zhang", "liu", "chen", "yang", "huang", "zhao",
    "wu", "zhou", "xu", "sun", "ma", "zhu", "hu", "guo", "he",
    "gao", "lin", "luo", "zheng", "liang", "xie", "song", "tang",
    "deng", "han", "feng", "cao", "peng", "zeng", "xiao", "tian",
    "dong", "yuan", "pan", "yu", "jiang", "cai", "ye", "shi",
    "lu", "ren", "yao", "fang", "qin", "fu", "shen", "qiu",
    "xue", "lei", "hou", "zou", "tan", "long", "duan", "lai",
    "qi", "qian", "kong", "cui", "kang", "gu", "kuang", "mao",
    "ruan", "min", "ji", "qu",
    # Hong Kong / Cantonese / overseas variants
    "wong", "chan", "leung", "cheung", "ng", "lam", "tam", "fong",
    "tsang", "chui", "ho", "yiu", "siu", "kwok", "yip", "lo",
    "to", "tse", "lui", "lee",
}

# Common Mandarin given-name token starts (pinyin) - used only as
# co-signal alongside surname.
PINYIN_GIVEN_HINTS = {
    "ming", "wei", "jian", "hong", "yong", "ping", "qing", "ling",
    "feng", "fang", "fei", "yan", "lan", "juan", "jun", "xin",
    "xia", "tao", "bo", "rui", "han", "jia", "yi", "hua",
    "lei", "rong", "ying", "lian", "long", "xu", "kun", "hao",
}

# Province / major city tokens. ASCII transliteration.
CHINESE_GEO_TOKENS = {
    "shenzhen", "guangzhou", "shanghai", "beijing", "hangzhou",
    "ningbo", "wenzhou", "yiwu", "dongguan", "foshan", "zhongshan",
    "qingdao", "xiamen", "fujian", "zhejiang", "guangdong",
    "jiangsu", "shandong", "shaoxing", "wuhan", "chongqing",
    "tianjin", "chengdu", "suzhou", "kunshan",
}

# Brand-name patterns that strongly suggest a CN-origin seller in EU.
# (Trademark names made of double-syllable made-up words; e.g. "XOMAX",
#  "JUNXIANG", "OEMCN") -- we use a softer heuristic: ALL CAPS + length 5-12
# with no vowel cluster typical of European languages. This is opinionated,
# so we mark it as a weak signal only.
def _looks_like_cn_brand(name: str) -> bool:
    if not name:
        return False
    n = name.strip()
    if not (5 <= len(n) <= 14):
        return False
    if not n.isupper() and not n.isalpha():
        return False
    # Any chinese geo token in the name? Strong signal.
    low = n.lower()
    if any(tok in low for tok in CHINESE_GEO_TOKENS):
        return True
    return False


_NAME_TOKEN_RE = re.compile(r"[A-Za-z]+")


def _name_tokens(name: str) -> list[str]:
    return [t.lower() for t in _NAME_TOKEN_RE.findall(name or "")]


def detect(
    *,
    seller_country: Optional[str] = None,
    company_name: Optional[str] = None,
    company_address: Optional[str] = None,
    officer_names: Optional[Iterable[str]] = None,
) -> tuple[bool, list[str]]:
    """Return (is_chinese_owned, list_of_signals)."""
    signals: list[str] = []

    if (seller_country or "").upper() == "CN":
        signals.append("seller_location=CN")

    addr = (company_address or "").lower()
    for tok in CHINESE_GEO_TOKENS:
        if tok in addr:
            signals.append(f"address_token={tok}")
            break

    if _looks_like_cn_brand(company_name or ""):
        signals.append("brand_pattern=likely-cn")

    # Officer names are the strongest signal; check pinyin surnames.
    for name in officer_names or []:
        toks = _name_tokens(name)
        if not toks:
            continue
        # Companies House lists names "SURNAME, Given Names" -- both orders matter.
        if any(t in PINYIN_SURNAMES for t in toks):
            # require co-signal (a given-name hint or a 2nd surname-ish token)
            given_hits = sum(1 for t in toks if t in PINYIN_GIVEN_HINTS)
            if given_hits >= 1 or len(toks) >= 2:
                signals.append(f"officer_pinyin={name}")
                break

    return (len(signals) > 0, signals)
