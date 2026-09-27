from ejeas_leads.chinese_detect import detect


def test_seller_country_cn():
    is_cn, sigs = detect(seller_country="CN", company_name="Anything Ltd")
    assert is_cn
    assert any("seller_location=CN" in s for s in sigs)


def test_address_token():
    is_cn, sigs = detect(
        company_name="Acme Trading Limited",
        company_address="Room 502, 8 Industrial Rd, Shenzhen 518000",
    )
    assert is_cn
    assert any("address_token=shenzhen" in s for s in sigs)


def test_officer_pinyin():
    is_cn, sigs = detect(
        company_name="UK Imports Ltd",
        officer_names=["WANG, Ming"],
    )
    assert is_cn


def test_local_european_not_chinese():
    is_cn, sigs = detect(
        seller_country="DE",
        company_name="Bayer Motorrad GmbH",
        company_address="Hauptstr. 12, 80331 München, Germany",
        officer_names=["Mueller, Hans"],
    )
    assert not is_cn
    assert sigs == []


def test_pinyin_alone_insufficient():
    # A surname alone with no co-signal should not flip the bit.
    is_cn, sigs = detect(officer_names=["LI"])
    assert not is_cn
