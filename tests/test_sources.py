from datetime import date

import pytest

from jobwatcher import sources
from jobwatcher.sources import CONVERTED, SOURCES, convert, workday_posted_date

RUN = date(2026, 11, 13)

WORKDAY = {"tenant": "tysonfoods", "wd": 5, "site": "TSN"}
ORACLE = {"host": "fa-exvu-saasfaprod1.fa.ocs.oraclecloud.com", "site": "CX_1"}
ULTIPRO = {"base": "https://recruiting.ultipro.com/WEL1008WLLT/JobBoard/abc"}
JIBE = {"host": "jobs.firstcitizens.com"}
GREENHOUSE = {"board": "williamblair"}


def test_workday_conversion():
    posting = {
        "title": "Manager Procurement - Energy",
        "externalPath": "/job/Corporate---Springdale-Arkansas/Manager-Procurement---Energy_R0493843",
        "locationsText": "Corporate - Springdale, Arkansas",
        "postedOn": "Posted Yesterday",
        "bulletFields": ["R0493843"],
    }
    row = convert("workday", posting, WORKDAY, RUN)
    assert row == {
        "source_id": "R0493843",
        "title": "Manager Procurement - Energy",
        "location": "Corporate - Springdale, Arkansas",
        "department": "",
        "posted_date": "2026-11-12",
        "url": "https://tysonfoods.wd5.myworkdayjobs.com/en-US/TSN/job/"
               "Corporate---Springdale-Arkansas/Manager-Procurement---Energy_R0493843",
    }


def test_workday_falls_back_to_path_id_and_resolves_multiple_locations():
    posting = {"title": "Analyst", "externalPath": "/job/McLean-VA/Analyst_R77-1",
               "locationsText": "3 Locations", "postedOn": "Posted 30+ Days Ago"}
    row = convert("workday", posting, WORKDAY, RUN)
    assert row["source_id"] == "R77-1"
    assert row["location"] == "McLean VA (+2 more)"  # primary place from the URL path
    assert row["posted_date"] == ""  # 30+ days has no usable date


@pytest.mark.parametrize(
    "path,count,expected",
    [
        ("/job/FL---Tampa/Wealth-Advisor_R1", 9, "FL - Tampa (+8 more)"),
        ("/job/New-York-NY/Analyst_R1", 3, "New York NY (+2 more)"),
        ("/job/Boston-Massachusetts/Threat_R1", 4, "Boston Massachusetts (+3 more)"),
        ("/job/Krakow-Poland/Manager_R1", 2, "Krakow Poland (+1 more)"),
        ("/job/Multiple-Locations/Analyst_R1", 5, "Multiple locations"),
        ("/job", 5, "Multiple locations"),
    ],
)
def test_workday_primary_location_from_path(path, count, expected):
    assert sources.workday_primary_location(path, count) == expected


def test_single_location_text_is_kept_as_is():
    posting = {"title": "A", "externalPath": "/job/Dallas-TX/A_R2", "locationsText": "Dallas, TX"}
    assert convert("workday", posting, WORKDAY, RUN)["location"] == "Dallas, TX"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Posted Today", "2026-11-13"),
        ("Posted Yesterday", "2026-11-12"),
        ("Posted 5 Days Ago", "2026-11-08"),
        ("Posted 30+ Days Ago", ""),
        ("", ""),
        (None, ""),
    ],
)
def test_workday_posted_date(text, expected):
    assert workday_posted_date(text, RUN) == expected


def test_oracle_conversion():
    posting = {"Id": "261069", "Title": "Sr Financial Analyst - Financial Reporting",
               "PostedDate": "2026-11-12", "PrimaryLocation": "Fort Worth, TX, United States",
               "JobFamily": None, "Department": None}
    row = convert("oracle", posting, ORACLE, RUN)
    assert row["source_id"] == "261069"
    assert row["location"] == "Fort Worth, TX, United States"
    assert row["department"] == ""
    assert row["posted_date"] == "2026-11-12"
    assert row["url"] == ("https://fa-exvu-saasfaprod1.fa.ocs.oraclecloud.com/hcmUI/"
                          "CandidateExperience/en/sites/CX_1/job/261069")


def test_oracle_uses_job_family_as_department():
    posting = {"Id": 5, "Title": "Analyst", "PrimaryLocation": "New York, NY",
               "JobFamily": "Finance", "PostedDate": "2026-11-13"}
    assert convert("oracle", posting, ORACLE, RUN)["department"] == "Finance"


def test_ultipro_conversion_joins_distinct_locations():
    posting = {
        "Id": "e3acb0c3", "Title": "Human Capital Technology Analyst",
        "JobCategoryName": "Indiv Contributor-Slry", "PostedDate": "2026-11-13T17:21:20.021Z",
        "Locations": [
            {"Address": {"City": "Frisco", "State": {"Code": "TX"}}},
            {"Address": {"City": "Frisco", "State": {"Code": "TX"}}},
            {"Address": {"City": "Toledo", "State": {"Code": "OH"}}},
        ],
    }
    row = convert("ultipro", posting, ULTIPRO, RUN)
    assert row["location"] == "Frisco, TX; Toledo, OH"
    assert row["department"] == "Indiv Contributor-Slry"
    assert row["posted_date"] == "2026-11-13"
    assert row["url"].endswith("/OpportunityDetail?opportunityId=e3acb0c3")


def test_jibe_conversion():
    posting = {"data": {
        "slug": "36596", "req_id": "36596", "title": "Sales & Service Representative (Teller)",
        "full_location": "Florence, South Carolina", "categories": [{"name": "Branch Sales"}],
        "department": "", "posted_date": "2026-11-13T19:52:00+0000"}}
    row = convert("jibe", posting, JIBE, RUN)
    assert row == {
        "source_id": "36596",
        "title": "Sales & Service Representative (Teller)",
        "location": "Florence, South Carolina",
        "department": "Branch Sales",
        "posted_date": "2026-11-13",
        "url": "https://jobs.firstcitizens.com/jobs/36596",
    }


def test_greenhouse_conversion():
    posting = {"id": 4812, "title": " 2028 Investment Banking Summer Analyst ", "location": "Dallas, TX",
               "departments": ["Investment Banking", "Campus"], "first_published": "2026-12-01T09:00:00-05:00",
               "updated_at": "2026-12-20T10:00:00-05:00",
               "absolute_url": "https://job-boards.greenhouse.io/williamblair/jobs/4812"}
    assert convert("greenhouse", posting, GREENHOUSE, RUN) == {
        "source_id": "4812", "title": "2028 Investment Banking Summer Analyst", "location": "Dallas, TX",
        "department": "Investment Banking", "posted_date": "2026-12-01",
        "url": "https://job-boards.greenhouse.io/williamblair/jobs/4812"}
    bare = convert("greenhouse", {"id": 9, "title": "Analyst", "updated_at": "2026-12-20T10:00:00Z"}, GREENHOUSE, RUN)
    assert bare["posted_date"] == "2026-12-20" and bare["location"] == "" and bare["department"] == ""
    assert bare["url"] == "https://job-boards.greenhouse.io/williamblair/jobs/9"


def test_fetch_greenhouse_keeps_small_fields_and_drops_the_description(monkeypatch):
    urls = []

    def fake(url, body=None, headers=None, **kw):
        urls.append(url)
        return {"jobs": [{"id": 1, "title": "Analyst", "content": "&lt;p&gt;long&lt;/p&gt;",
                          "location": {"name": "New York"}, "departments": [{"name": "Finance"}],
                          "absolute_url": "https://x/1", "updated_at": "2026-12-20", "metadata": [1, 2]}]}

    monkeypatch.setattr(sources, "http_json", fake)
    rows = sources.fetch_greenhouse({"board": "aqr"})
    assert urls == ["https://boards-api.greenhouse.io/v1/boards/aqr/jobs?content=true"]
    assert rows == [{"id": 1, "title": "Analyst", "location": "New York", "departments": ["Finance"],
                     "first_published": "", "updated_at": "2026-12-20", "absolute_url": "https://x/1"}]


def test_missing_optional_columns_are_empty_strings():
    row = convert("jibe", {"data": {"slug": "9", "title": "Analyst"}}, JIBE, RUN)
    assert row["location"] == "" and row["department"] == "" and row["posted_date"] == ""


@pytest.mark.parametrize("ats", sorted(sources.CONVERTERS))
def test_every_converter_returns_exactly_the_common_columns(ats):
    sample = {
        "workday": {"title": "A", "externalPath": "/job/a/A_R1"},
        "oracle": {"Id": 1, "Title": "A"},
        "ultipro": {"Id": "u1", "Title": "A"},
        "jibe": {"data": {"slug": "1", "title": "A"}},
        "greenhouse": {"id": 1, "title": "A"},
    }[ats]
    params = {"workday": WORKDAY, "oracle": ORACLE, "ultipro": ULTIPRO, "jibe": JIBE,
              "greenhouse": GREENHOUSE}[ats]
    assert tuple(convert(ats, sample, params, RUN)) == CONVERTED


def test_source_list_meets_the_assignment_minimums():
    assert len(SOURCES) >= 15
    assert len({s["name"] for s in SOURCES}) == len(SOURCES)
    assert len({s["ats"] for s in SOURCES}) >= 2
    assert {s["ats"] for s in SOURCES} <= set(sources.FETCHERS)


def test_fetch_workday_pages_until_total_and_dedupes(monkeypatch):
    pages = {
        0: {"total": 25, "jobPostings": [{"externalPath": "/a"}, {"externalPath": "/b"}]},
        20: {"total": 0, "jobPostings": [{"externalPath": "/b"}, {"externalPath": "/c"}]},
    }
    seen_offsets = []

    def fake(url, body=None, **kw):
        seen_offsets.append(body["offset"])
        return pages[body["offset"]]

    monkeypatch.setattr(sources, "http_json", fake)
    rows = sources.fetch_workday(WORKDAY)
    assert [r["externalPath"] for r in rows] == ["/a", "/b", "/c"]
    assert seen_offsets == [0, 20]  # total came from the first page only


def test_fetch_workday_sends_browser_headers(monkeypatch):
    sent = {}

    def fake(url, body=None, headers=None, **kw):
        sent.update(headers or {})
        return {"total": 1, "jobPostings": [{"externalPath": "/a"}]}

    monkeypatch.setattr(sources, "http_json", fake)
    sources.fetch_workday(WORKDAY)
    assert sent["Origin"].endswith(".myworkdayjobs.com") and "Referer" in sent


def _http_error(code, retry_after=None):
    import email.message
    import urllib.error
    hdrs = email.message.Message()
    if retry_after is not None:
        hdrs["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError("https://x.test", code, "err", hdrs, None)


def test_http_json_waits_and_retries_after_429(monkeypatch):
    import io
    answers = [_http_error(429, retry_after=7), _http_error(429), io.BytesIO(b'{"ok": true}')]
    waits = []

    def fake_urlopen(req, timeout=None):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    monkeypatch.setattr(sources.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(sources.time, "sleep", waits.append)
    assert sources.http_json("https://x.test") == {"ok": True}
    assert waits == [7, 10]   # Retry-After first, then 5 x 2^attempt


def test_http_json_gives_up_when_the_time_budget_is_used(monkeypatch):
    called = []
    monkeypatch.setattr(sources.urllib.request, "urlopen", lambda *a, **k: called.append(1))
    monkeypatch.setattr(sources, "DEADLINE", sources.time.monotonic() - 1)
    with pytest.raises(TimeoutError):
        sources.http_json("https://x.test")
    assert not called


def test_fetch_oracle_drops_description_and_pages(monkeypatch):
    def fake(url, **kw):
        assert "limit=200" in url
        return {"items": [{"TotalJobsCount": 1, "requisitionList": [
            {"Id": "1", "Title": "A", "ShortDescriptionStr": "x" * 1000}]}]}

    monkeypatch.setattr(sources, "http_json", fake)
    rows = sources.fetch_oracle(ORACLE)
    assert rows == [{"Id": "1", "Title": "A"}]


def test_fetch_oracle_searches_each_term(monkeypatch):
    urls = []

    def fake(url, **kw):
        urls.append(url)
        n = "1" if "keyword=analyst" in url else "2"
        return {"items": [{"TotalJobsCount": 1, "requisitionList": [{"Id": n, "Title": "T"}]}]}

    monkeypatch.setattr(sources, "http_json", fake)
    rows = sources.fetch_oracle({**ORACLE, "terms": ["analyst", "associate"]})
    assert sorted(r["Id"] for r in rows) == ["1", "2"]
    assert any("keyword=associate" in u for u in urls)


def test_workday_place_facets_pick_dfw_cities_only():
    facets = [
        {"facetParameter": "locationMainGroup", "values": [
            {"facetParameter": "locations", "descriptor": "Locations", "values": [
                {"descriptor": "Dallas, TX", "id": "d", "count": 4},
                {"descriptor": "US-TX-Irving", "id": "i", "count": 2},
                {"descriptor": "Westlake, TX", "id": "w", "count": 9},
                {"descriptor": "Westlake, OH", "id": "wo", "count": 1},
                {"descriptor": "Houston, TX", "id": "h", "count": 3},
            ]},
            {"facetParameter": "locationRegionStateProvince", "descriptor": "State", "values": [
                {"descriptor": "Texas", "id": "tx", "count": 18},
            ]},
        ]},
        {"facetParameter": "City", "descriptor": "City", "values": [
            {"descriptor": "Frisco, Texas - United States", "id": "f", "count": 2},
        ]},
        {"facetParameter": "jobFamilyGroup", "descriptor": "Job Category", "values": [
            {"descriptor": "Dallas Operations", "id": "x", "count": 1},
        ]},
    ]
    assert sources.workday_place_facets(facets, "DFW") == {"locations": ["d", "i", "w"], "City": ["f"]}


def test_workday_fetch_with_places_applies_the_filter_and_skips_boards_without_dfw(monkeypatch):
    bodies = []

    def fake_http(url, body=None, headers=None, **kw):
        bodies.append(body)
        if body["limit"] == 1:
            return {"total": 500, "facets": [{"facetParameter": "locations", "values": [
                {"descriptor": "Plano, TX", "id": "p", "count": 1}]}]}
        return {"total": 1, "jobPostings": [{"externalPath": "/job/Plano-TX/A_R1", "title": "A"}]}

    monkeypatch.setattr(sources, "http_json", fake_http)
    monkeypatch.setattr(sources, "WORKDAY_PAUSE", 0)
    rows = sources.fetch_workday({"tenant": "t", "wd": 1, "site": "S", "places": "DFW"})
    assert len(rows) == 1 and bodies[-1]["appliedFacets"] == {"locations": ["p"]}

    monkeypatch.setattr(sources, "http_json", lambda *a, **k: {"total": 9, "facets": []})
    assert sources.fetch_workday({"tenant": "t", "wd": 1, "site": "S", "places": "DFW"}) == []
