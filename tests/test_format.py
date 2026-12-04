from hltv_bot.format import format_match_list, format_match_list_rich


def test_match_list_rich_text():
    text = format_match_list(
        [
            {
                "id": "111",
                "team1": "A",
                "team2": "B",
                "event": "CCT",
                "live": "1",
                "stars": "1",
            },
            {
                "id": "2396932",
                "team1": "G2",
                "team2": "Spirit",
                "event": "BLAST Open Porto 2026",
                "live": "1",
                "stars": "5",
                "time": "21:00",
            },
            {
                "id": "2396933",
                "team1": "NaVi",
                "team2": "paiN",
                "event": "BLAST Open Porto 2026",
                "live": "0",
                "stars": "4",
            },
        ]
    )
    assert text.index("BLAST") < text.index("CCT")
    assert text.index("G2") < text.index("NaVi")
    assert "⭐⭐⭐⭐⭐" in text
    assert "<code>2396932</code>" in text
    assert text.count("BLAST Open Porto 2026") == 1
    assert "🔴" in text
    assert "21:00" in text
    hidden = format_match_list(
        [
            {
                "id": "9",
                "team1": "x",
                "team2": "y",
                "event": "low",
                "live": "1",
                "stars": "0",
            }
        ],
        starred_only=True,
    )
    assert "1 星" in hidden
    shown = format_match_list(
        [
            {
                "id": "9",
                "team1": "x",
                "team2": "y",
                "event": "low",
                "live": "1",
                "stars": "0",
            }
        ],
        starred_only=False,
    )
    assert "9" in shown
    rich_list = format_match_list_rich(
        [
            {
                "id": "2396932",
                "team1": "G2",
                "team2": "Spirit",
                "event": "BLAST Open Porto 2026",
                "live": "1",
                "stars": "5",
                "time": "21:00",
            }
        ]
    )
    assert "<table" in rich_list
    assert "<mark>LIVE</mark>" in rich_list
    assert "G2" in rich_list
    assert "/watch" not in rich_list
    assert "<h4>" in rich_list


def test_format_kv_table_standard_html():
    from hltv_bot.format import format_kv_table

    out = format_kv_table("Status", [("a", "1"), ("b", "2")])
    assert "<b>Status</b>" in out
    assert "• <b>a</b>: 1" in out
    assert "• <b>b</b>: 2" in out
    for tag in ("<h3>", "<table", "<tr>", "<td>", "<th>"):
        assert tag not in out


def test_format_match_list_excludes_both_tbd():
    from hltv_bot.format import format_match_list

    matches = [
        {"id": "1", "team1": "Spirit", "team2": "G2", "event": "IEM", "stars": "3"},
        {"id": "2", "team1": "TBD", "team2": "TBD", "event": "IEM", "stars": "3"},
        {"id": "3", "team1": "?", "team2": "", "event": "IEM", "stars": "3"},
    ]
    res = format_match_list(matches)
    assert "Spirit" in res and "G2" in res
    assert "TBD" not in res
    assert "id=2" not in res


def test_format_match_list_retains_id_when_url_present():
    from hltv_bot.format import format_match_list

    matches = [
        {
            "id": "2396932",
            "team1": "Spirit",
            "team2": "G2",
            "event": "IEM",
            "stars": "3",
            "url": "https://www.hltv.org/matches/2396932/spirit-vs-g2",
        },
    ]
    res = format_match_list(matches)
    assert "<code>2396932</code>" in res
    assert '<a href="https://www.hltv.org/matches/2396932/spirit-vs-g2">打开</a>' in res


