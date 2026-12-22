import json
from datetime import date

from jobwatcher import details, pipeline
from jobwatcher.details import html_to_text, load_details, update_details

from conftest import cfg
from test_pipeline import at, fake_fetcher

WD = {"name": "wd", "employer": "WD Bank", "ats": "workday",
      "params": {"tenant": "wdbank", "wd": 5, "site": "Careers"}}
OR = {"name": "orc", "employer": "Orc Bank", "ats": "oracle",
      "params": {"host": "orc.example.com", "site": "CX_1"}}
JB = cfg("jib", "Jib Bank")  # jibe: no detail endpoint
TODAY = date(2026, 12, 14)


def row(source, sid, title="Financial Analyst", status="open", in_role="true", removed=""):
    return {"posting_id": f"{source}:{sid}", "source": source, "source_id": sid, "title": title,
            "url": f"https://wdbank.wd5.myworkdayjobs.com/en-US/Careers/job/Dallas-TX/A_{sid}",
            "status": status, "in_role": in_role, "removed_date": removed}


def test_html_to_text_keeps_paragraphs_and_bullets():
    text = html_to_text("<p>Hello&nbsp;<b>there</b></p><ul><li>Excel</li><li>SQL &amp; Python</li></ul><br><script>x()</script>")
    assert text == "Hello there\n• Excel\n• SQL & Python"


def test_html_to_text_caps_long_text_at_a_line():
    text = html_to_text("<p>" + "</p><p>".join(["word " * 20] * 200) + "</p>", limit=1000)
    assert len(text) <= 1002 and text.endswith("…")


def test_fetches_only_open_in_role_postings_of_supported_boards(tmp_path):
    rows = [row("wd", "1"), row("wd", "2", in_role="false"), row("wd", "3", status="removed", removed="2026-12-01"),
            row("orc", "9"), row("jib", "5")]
    seen = []

    def fetcher(src, r):
        seen.append(r["posting_id"])
        return "Description of " + r["source_id"]

    summary = update_details(rows, tmp_path, [WD, OR, JB], fetcher=fetcher, today=TODAY, pause=0)
    assert sorted(seen) == ["orc:9", "wd:1"]
    assert summary == {"fetched": 2, "failed": 0, "kept": 2, "pruned": 0, "with_pay": 0, "rate_limited": []}
    assert load_details(tmp_path, "wd") == {"1": {"title": "Financial Analyst", "fetched": "2026-12-14",
                                                  "text": "Description of 1", "pay": None}}
    assert not (tmp_path / "jib.json").exists()


def test_saved_descriptions_are_not_fetched_again(tmp_path):
    calls = []
    fetcher = lambda src, r: calls.append(r["source_id"]) or "text"  # noqa: E731
    update_details([row("wd", "1")], tmp_path, [WD], fetcher=fetcher, today=TODAY, pause=0)
    update_details([row("wd", "1"), row("wd", "2")], tmp_path, [WD], fetcher=fetcher, today=TODAY, pause=0)
    assert calls == ["1", "2"]


def test_prunes_postings_removed_long_ago_or_gone(tmp_path):
    fetcher = lambda src, r: "text"  # noqa: E731
    update_details([row("wd", "1"), row("wd", "2"), row("wd", "3")], tmp_path, [WD], fetcher=fetcher,
                   today=TODAY, pause=0)
    later = [row("wd", "1", status="removed", removed="2026-12-10"),   # recent: kept
             row("wd", "2", status="removed", removed="2026-09-01")]   # long ago: dropped; 3 is gone
    summary = update_details(later, tmp_path, [WD], fetcher=fetcher, today=TODAY, pause=0)
    assert summary["pruned"] == 2
    assert sorted(load_details(tmp_path, "wd")) == ["1"]


def test_one_failure_does_not_stop_the_rest_and_time_out_stops_cleanly(tmp_path):
    def fetcher(src, r):
        if r["source_id"] == "1":
            raise OSError("boom")
        if r["source_id"] == "3":
            raise TimeoutError("budget")
        return "ok"

    rows = [row("wd", "1"), row("wd", "2"), row("wd", "3"), row("wd", "4")]
    summary = update_details(rows, tmp_path, [WD], fetcher=fetcher, today=TODAY, pause=0)
    assert summary["failed"] == 1 and summary["fetched"] == 1
    assert sorted(load_details(tmp_path, "wd")) == ["2"]


def test_a_rate_limited_board_is_skipped_for_the_rest_of_the_run(tmp_path):
    import urllib.error
    calls = []

    def fetcher(src, r):
        calls.append(r["posting_id"])
        if src["name"] == "wd":
            raise urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
        return "text"

    rows = [row("wd", "1"), row("wd", "2"), row("wd", "3"), row("orc", "9")]
    summary = update_details(rows, tmp_path, [WD, OR], fetcher=fetcher, today=TODAY, pause=0)
    assert calls == ["orc:9", "wd:1"]       # wd:2 and wd:3 are not tried after the 429
    assert summary["rate_limited"] == ["wd"] and summary["fetched"] == 1 and summary["failed"] == 1


def test_limit_caps_fetches_per_run(tmp_path):
    rows = [row("wd", str(i)) for i in range(10)]
    summary = update_details(rows, tmp_path, [WD], fetcher=lambda s, r: "t", today=TODAY, limit=3, pause=0)
    assert summary["fetched"] == 3


def test_workday_and_oracle_detail_requests(monkeypatch):
    calls = []

    def fake_http(url, body=None, headers=None, **kw):
        calls.append(url)
        if "myworkdayjobs" in url:
            return {"jobPostingInfo": {"jobDescription": "<p>Build <b>models</b></p>"}}
        return {"items": [{"ExternalDescriptionStr": "<p>About</p>", "ExternalResponsibilitiesStr": "",
                           "ExternalQualificationsStr": "<ul><li>Excel</li></ul>"}]}

    monkeypatch.setattr(details.sources_mod, "http_json", fake_http)
    assert details.fetch_detail(WD, row("wd", "R1")) == "Build models"
    assert calls[-1] == "https://wdbank.wd5.myworkdayjobs.com/wday/cxs/wdbank/Careers/job/Dallas-TX/A_R1"
    assert details.fetch_detail(OR, {"source_id": "77", "url": ""}) == "About\n• Excel"
    assert 'finder=ById;Id=%2277%22,siteNumber=CX_1' in calls[-1]


def test_pipeline_saves_descriptions_and_survives_a_broken_detail_step(tmp_path):
    src = dict(WD)
    fetch = lambda s: [{"title": "Financial Analyst", "externalPath": "/job/Dallas-TX/Financial-Analyst_R1",  # noqa: E731
                        "locationsText": "Dallas, TX", "bulletFields": ["R1"]}]
    pipeline.run([src], fetch, tmp_path, now=at("2026-12-14"), details=True,
                 detail_fetch=lambda s, r: "the description")
    saved = json.loads((tmp_path / "details" / "wd.json").read_text(encoding="utf-8"))
    assert saved["postings"]["R1"]["text"] == "the description"

    def broken(s, r):
        raise RuntimeError("unexpected")
    status = pipeline.run([src], fetch, tmp_path / "b", now=at("2026-12-15"), details=True, detail_fetch=broken)
    assert status["sources"][0]["ok"] and (tmp_path / "b" / "status.json").exists()


def test_pipeline_without_details_writes_none(tmp_path):
    pipeline.run([JB], fake_fetcher({"jib": ["a"]}), tmp_path, now=at("2026-12-14"))
    assert not (tmp_path / "details").exists()


def test_parse_pay_formats():
    from jobwatcher.details import parse_pay
    assert parse_pay("The listed pay is $34.62 per hour for Irving") == {"min": 34.62, "max": 34.62, "unit": "hour"}
    assert parse_pay("Base Pay/Salary\nPlano,TX $85,000.00 - $120,000.00") == {"min": 85000.0, "max": 120000.0, "unit": "year"}
    assert parse_pay("Salary range: $77k-$121k") == {"min": 77000.0, "max": 121000.0, "unit": "year"}
    assert parse_pay("Intern pay $28.00 – $38.00/hr") == {"min": 28.0, "max": 38.0, "unit": "hour"}
    # amounts that are not pay
    assert parse_pay("We manage $5 billion in assets. Bonus up to $2,500. A $25 gift card.") is None
    # a pay range beats an earlier stray amount
    assert parse_pay("Over $400,000 raised for charity. Compensation: $60,000 - $70,000") == {"min": 60000.0, "max": 70000.0, "unit": "year"}


def test_pay_index_lists_every_known_range(tmp_path):
    texts = {"1": "Pay range $30 - $40 per hour", "2": "No pay stated"}
    update_details([row("wd", "1"), row("wd", "2")], tmp_path, [WD], fetcher=lambda s, r: texts[r["source_id"]],
                   today=TODAY, pause=0)
    index = json.loads((tmp_path / "pay.json").read_text(encoding="utf-8"))
    assert index == {"wd:1": {"min": 30.0, "max": 40.0, "unit": "hour"}}
    assert load_details(tmp_path, "wd")["2"]["pay"] is None


def test_greenhouse_detail_unescapes_the_description(monkeypatch):
    calls = []

    def fake_http(url, **kw):
        calls.append(url)
        return {"content": "&lt;p&gt;Build &lt;b&gt;models&lt;/b&gt;&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Excel &amp;amp; SQL&lt;/li&gt;&lt;/ul&gt;"}

    monkeypatch.setattr(details.sources_mod, "http_json", fake_http)
    gh = {"name": "gh", "employer": "GH Capital", "ats": "greenhouse", "params": {"board": "ghcap"}}
    assert details.fetch_detail(gh, {"source_id": "123", "url": ""}) == "Build models\n• Excel & SQL"
    assert calls == ["https://boards-api.greenhouse.io/v1/boards/ghcap/jobs/123"]
