from hltv_bot.cdp import is_challenge_cdp


def _c(name, value, domain=".hltv.org", **extra):
    row = {"name": name, "value": value, "domain": domain}
    row.update(extra)
    return row


def test_expired_clearance_is_a_challenge():
    now = 1_700_000_000.0
    cdp = [_c("cf_clearance", "expired", expires=now - 10)]
    assert is_challenge_cdp("Matches", "https://www.hltv.org/matches", cdp, now=now)


def test_session_cookie_expires_minus_one_is_usable():
    cdp = [_c("cf_clearance", "sess", expires=-1), _c("__cf_bm", "bm", expires=-1)]
    assert not is_challenge_cdp("Matches", "https://www.hltv.org/matches", cdp)


def test_first_party_partition_key_is_usable():
    cdp = [
        _c(
            "cf_clearance",
            "fp",
            partitionKey={"topLevelSite": "https://hltv.org", "hasCrossSiteAncestor": False},
        ),
        _c("__cf_bm", "bm"),
    ]
    assert not is_challenge_cdp("Matches", "https://www.hltv.org/matches", cdp)


def test_cross_site_partition_is_a_challenge():
    cdp = [
        _c(
            "cf_clearance",
            "part",
            partitionKey={"topLevelSite": "https://hltv.org", "hasCrossSiteAncestor": True},
        )
    ]
    assert is_challenge_cdp("Matches", "https://www.hltv.org/matches", cdp)


def test_title_and_missing_clearance_are_challenge():
    assert is_challenge_cdp("Just a moment...", "https://www.hltv.org/matches", [_c("__cf_bm", "x")])
    assert is_challenge_cdp("Matches", "https://challenges.cloudflare.com/turnstile", [_c("cf_clearance", "x")])
    good = [_c("cf_clearance", "x"), _c("__cf_bm", "y")]
    assert not is_challenge_cdp("Matches", "https://www.hltv.org/matches", good)
    assert is_challenge_cdp("Matches", "https://www.hltv.org/matches", [_c("cf_clearance", "bad\n")])
