"""assets/tracker.js runs in the browser (My search, Today, Browse, the posting page).
These tests run the same file under Node: match scores, the resume keyword check, the
tracker store, the dashboard numbers and the to-do list."""
import json
import subprocess
from pathlib import Path

import pytest

from test_market_calc import NODE

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")


def run_js(body):
    script = ("const T = require(process.argv[1]);\n"
              "const out = (function () {\n" + body + "\n})();\n"
              "console.log(JSON.stringify(out));")
    res = subprocess.run(NODE + ["-e", script, str(ROOT / "assets" / "tracker.js")],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


ROW = ("function row(o) { return Object.assign({ posting_id: 'a:1', source: 'a', source_id: '1', title: 'Financial Analyst',"
       " employer: 'Acme', location: 'Dallas, TX', url: 'https://x', status: 'open', first_seen: '2026-12-13',"
       " first_run: false, in_role: true, removed_date: '' }, o); }\n")


def test_match_score_parts_and_order():
    out = run_js(ROW + """
      const P = T.DEFAULT_PREFS, last = '2026-12-14';
      return {
        best: T.matchScore(row({ title: 'FP&A Analyst' }), P, last),
        plainUS: T.matchScore(row({ location: 'Boston, MA', first_seen: '2026-11-01' }), P, last),
        senior: T.matchScore(row({ title: 'Senior Financial Analyst', in_role: false }), P, last),
        abroad: T.matchScore(row({ location: 'London, UK', first_seen: '2026-11-01' }), P, last),
        excluded: T.matchScore(row({ title: 'Wealth Analyst' }), Object.assign({}, P, { exclude: 'wealth' }), last),
        remote: T.matchScore(row({ location: 'Remote', in_role: false, title: 'Analyst, Treasury', first_seen: '2026-12-01' }), P, last),
        ranked: T.bestMatches([row({ posting_id: 'a:1', location: 'Boston, MA' }), row({ posting_id: 'a:2' }),
                               row({ posting_id: 'a:3', status: 'removed' }), row({ posting_id: 'a:4', title: 'Teller', in_role: false })],
                              P, last, { min: 0 }).map(function (m) { return m.row.posting_id; })
      };
    """)
    # 45 role + 10 focus (fp&a) + 30 DFW + 15 new
    assert out["best"]["score"] == 100
    assert "In Dallas-Fort Worth" in out["best"]["reasons"]
    assert out["plainUS"]["score"] == 45 + 10 + 12   # "financial analyst" is a focus term; old posting
    assert out["senior"]["score"] == 25 - 30 + 30 + 15
    assert out["abroad"]["score"] == 55 and "Outside your areas" in out["abroad"]["reasons"]
    assert out["excluded"] == {"score": 0, "reasons": ['Title has "wealth", which you exclude']}
    assert out["remote"]["score"] == 10 + 10 + 20 + 5   # finance word, entry-level signal, remote, 2 weeks
    assert out["ranked"] == ["a:2", "a:1", "a:4"]    # removed postings are left out


def test_keyword_gap_and_highlight():
    out = run_js("""
      const desc = 'Build financial models in Excel. Excel and SQL required. Strong communication. Excellent pay.';
      const resume = 'Advanced Excel, Python, financial modeling (DCF)';
      const parts = T.highlight(desc, resume).filter(function (p) { return p.label; });
      return { gap: T.keywordGap(desc, resume), parts: parts, none: T.keywordGap('', resume) };
    """)
    gap = out["gap"]
    assert gap["matched"] == [{"label": "Excel", "count": 2}, {"label": "Financial modeling", "count": 1}]
    assert gap["missing"] == [{"label": "Communication", "count": 1}, {"label": "SQL", "count": 1}]
    assert gap["share"] == 0.5
    # "Excellent" is not the skill Excel
    assert [p["text"] for p in out["parts"]] == ["financial models", "Excel", "Excel", "SQL", "communication"]
    assert [p["have"] for p in out["parts"]] == [True, True, True, False, False]
    assert out["none"] == {"matched": [], "missing": [], "share": None}


def test_store_stages_and_saving():
    out = run_js(ROW + """
      const mem = {}; const storage = { getItem: function (k) { return k in mem ? mem[k] : null; },
        setItem: function (k, v) { mem[k] = String(v); }, removeItem: function (k) { delete mem[k]; } };
      const s = T.newStore();
      T.add(s, row(), '2026-12-01');
      T.setStage(s, 'a:1', 'interviewing', '2026-12-05');   // skipping Applied still records an applied date
      T.save(s, storage);
      const back = T.load(storage);
      const blank = T.load({ getItem: function () { return '{bad json'; } });
      return { app: back.apps['a:1'], blankApps: Object.keys(blank.apps).length, prefs: back.prefs.followUpDays };
    """)
    app = out["app"]
    assert app["stage"] == "interviewing" and app["applied"] == "2026-12-05" and app["saved"] == "2026-12-01"
    assert [h["stage"] for h in app["history"]] == ["saved", "interviewing"]
    assert app["title"] == "Financial Analyst" and app["employer"] == "Acme"
    assert out["blankApps"] == 0 and out["prefs"] == 10


def test_old_shortlist_stars_are_migrated_once():
    out = run_js(ROW + """
      const mem = { 'jobwatcher.shortlist': JSON.stringify(['a:1', 'gone:9']) };
      const storage = { getItem: function (k) { return k in mem ? mem[k] : null; },
        setItem: function (k, v) { mem[k] = String(v); }, removeItem: function (k) { delete mem[k]; } };
      const s = T.newStore();
      const n = T.migrateShortlist(s, storage, { 'a:1': row() }, '2026-12-14');
      const again = T.migrateShortlist(s, storage, { 'a:1': row() }, '2026-12-14');
      return { n: n, again: again, ids: Object.keys(T.load(storage).apps).sort(), title: s.apps['a:1'].title, left: 'jobwatcher.shortlist' in mem };
    """)
    assert out == {"n": 2, "again": 0, "ids": ["a:1", "gone:9"], "title": "Financial Analyst", "left": False}


def test_backup_round_trip_merges():
    out = run_js(ROW + """
      const a = T.newStore(); T.add(a, row(), '2026-12-01'); a.resume = 'my resume'; a.prefs.followUpDays = 14;
      const b = T.newStore(); T.add(b, row({ posting_id: 'b:2' }), '2026-12-02');
      const n = T.importJSON(b, T.exportJSON(a));
      return { n: n, ids: Object.keys(b.apps).sort(), resume: b.resume, days: b.prefs.followUpDays };
    """)
    assert out == {"n": 1, "ids": ["a:1", "b:2"], "resume": "my resume", "days": 14}


def test_dashboard_stats():
    out = run_js(ROW + """
      const s = T.newStore();
      T.add(s, row({ posting_id: 'p1', employer: 'Acme' }), '2026-11-20'); T.setStage(s, 'p1', 'applied', '2026-11-23');
      T.setStage(s, 'p1', 'interviewing', '2026-11-30'); T.setStage(s, 'p1', 'offer', '2026-12-10');
      T.add(s, row({ posting_id: 'p2', employer: 'Acme' }), '2026-12-01'); T.setStage(s, 'p2', 'applied', '2026-12-01');
      T.setStage(s, 'p2', 'rejected', '2026-12-05');
      T.add(s, row({ posting_id: 'p3', employer: 'Beta' }), '2026-12-08'); T.setStage(s, 'p3', 'applied', '2026-12-08');
      T.add(s, row({ posting_id: 'p4' }), '2026-12-09');
      return T.stats(s, '2026-12-14', 4);
    """)
    assert out["applied"] == 3 and out["responded"] == 2 and out["interviews"] == 1 and out["offers"] == 1
    assert out["byStage"]["saved"] == 1
    assert abs(out["responseRate"] - 2 / 3) < 1e-9
    assert out["medianDaysToResponse"] == 5.5          # 7 days (p1) and 4 days (p2)
    assert out["perWeek"]["days"] == ["2026-11-23", "2026-11-30", "2026-12-07", "2026-12-14"]
    assert out["perWeek"]["counts"] == [1, 1, 1, 0]
    assert out["funnel"] == [{"name": "Applied", "count": 3}, {"name": "Heard back", "count": 2},
                             {"name": "Interviewed", "count": 1}, {"name": "Offer", "count": 1}]
    assert [(e["name"], e["applied"], e["responded"]) for e in out["byEmployer"]] == [("Acme", 2, 2), ("Beta", 1, 0)]


def test_todo_list():
    out = run_js(ROW + """
      const s = T.newStore();
      T.add(s, row({ posting_id: 'late' }), '2026-11-20'); T.setStage(s, 'late', 'applied', '2026-11-25');   // 19 days, no answer
      T.add(s, row({ posting_id: 'fresh' }), '2026-12-10'); T.setStage(s, 'fresh', 'applied', '2026-12-10'); // 4 days: not yet
      T.add(s, row({ posting_id: 'set' }), '2026-12-01'); T.setStage(s, 'set', 'interviewing', '2026-12-02');
      s.apps['set'].followUp = '2026-12-14';
      T.add(s, row({ posting_id: 'gone' }), '2026-12-12');
      T.add(s, row({ posting_id: 'old' }), '2026-12-01');
      T.add(s, row({ posting_id: 'closed' }), '2026-11-01'); T.setStage(s, 'closed', 'rejected', '2026-11-05');
      const rows = { gone: row({ posting_id: 'gone', status: 'removed', removed_date: '2026-12-13' }), old: row({ posting_id: 'old' }) };
      const first = T.todo(s, '2026-12-14', rows).map(function (t) { return [t.app.id, t.kind]; });
      s.apps['late'].dismissed = { followup: '2026-12-05' };
      const after = T.todo(s, '2026-12-14', rows).map(function (t) { return t.app.id; });
      return { first: first, after: after };
    """)
    assert out["first"] == [["set", "followup"], ["late", "followup"], ["gone", "removed"], ["old", "stale"]]
    assert out["after"] == ["set", "gone", "old"]


def test_internships_are_ranked_by_pay():
    out = run_js(ROW + """
      const P = Object.assign({}, T.DEFAULT_PREFS, { minInternPay: 25 }), last = '2026-12-14';
      const intern = function (pay) { return row({ title: '2027 Finance Summer Internship', first_seen: '2026-11-01', pay: pay }); };
      return {
        good: T.matchScore(intern({ min: 34.62, max: 34.62, unit: 'hour' }), P, last),
        low: T.matchScore(intern({ min: 18, max: 20, unit: 'hour' }), P, last),
        unknown: T.matchScore(intern(null), P, last),
        hidden: T.matchScore(intern(null), Object.assign({}, P, { internships: false }), last),
        salaryLow: T.matchScore(row({ first_seen: '2026-11-01', pay: { min: 50000, max: 55000, unit: 'year' } }), Object.assign({}, P, { minSalary: 60000 }), last),
        texts: [T.payText({ min: 34.62, max: 34.62, unit: 'hour' }), T.payText({ min: 28, max: 38, unit: 'hour' }), T.payText({ min: 85000, max: 120000, unit: 'year' })],
        isIntern: [T.isInternship('Summer Analyst'), T.isInternship('Internal Audit Analyst')]
      };
    """)
    assert out["good"]["score"] - out["unknown"]["score"] == 15
    assert out["unknown"]["score"] - out["low"]["score"] == 20
    assert "Internship" in out["good"]["reasons"] and "Pay not listed" in out["unknown"]["reasons"]
    assert out["hidden"] == {"score": 0, "reasons": ["Internship (you hide internships)"]}
    assert any("under your $60k" in r for r in out["salaryLow"]["reasons"])
    assert out["texts"] == ["$34.62/hr", "$28–$38/hr", "$85k–$120k/yr"]
    assert out["isIntern"] == [True, False]
