"""Job descriptions for postings in your role, kept in data/details/<source>.json.

    python -m jobwatcher.details        (fill in missing descriptions without a full run)

The posting page shows a description next to your resume to find the skills the job
asks for that your resume does not mention. Only boards with a public JSON detail
endpoint are supported (Workday, Oracle and Greenhouse); for the others the page lets you paste
the description in yourself.

Each run fetches descriptions only for open, in-role postings it has not saved yet,
so after the first run only a handful of new postings are fetched each day. A
description is dropped once its posting has been removed for more than KEEP_DAYS.

The pay range a description states (hourly or yearly) is saved with it, and every known
range is also written to data/details/pay.json ({posting_id: {min, max, unit}}), a small
file the Today and Browse pages load to show pay and to rank internships by it.
"""
import html
import json
import re
import sys
import time
import urllib.error
from datetime import date, timedelta
from pathlib import Path

from . import sources as sources_mod

KEEP_DAYS = 60          # keep a removed posting's description this long (it may be in your tracker)
MAX_CHARS = 12000       # cap per description; longer ones are cut at a paragraph
LIMIT = 300             # at most this many fetches per run
SUPPORTED = {"workday", "oracle", "greenhouse"}
PAUSE = 1.0            # seconds between Workday detail requests
RETRIES = 2            # a detail is not worth long waits: it is tried again tomorrow


# ------------------------------------------------------------------ html -> text

_BLOCK = re.compile(r"<\s*(?:br|/p|/div|/h[1-6]|/ul|/ol|/tr|/section)\b[^>]*>", re.I)
_ITEM = re.compile(r"<\s*li\b[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")


def html_to_text(markup, limit=MAX_CHARS):
    """Readable plain text: paragraphs on their own lines, list items as bullets."""
    if not markup:
        return ""
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", markup)
    t = _ITEM.sub("\n• ", t)
    t = _BLOCK.sub("\n", t)
    t = _TAG.sub(" ", t)
    t = html.unescape(t).replace("\xa0", " ")
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in t.split("\n")]
    lines = [line for line in lines if line and line != "•"]
    text = "\n".join(lines)
    if len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        text = text[: cut if cut > limit // 2 else limit].rstrip() + "\n…"
    return text


# ------------------------------------------------------------------- pay ranges

_AMOUNT = r"\$\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?\s?(k\b)?"
_PAY = re.compile(_AMOUNT + r"(?:\s*(?:-|–|—|to)\s*(?:USD\s*)?" + _AMOUNT + r")?", re.I)
_PAY_WORD = re.compile(r"\b(pay|salary|salaries|compensation|wage|hourly|base|rate|range)\b", re.I)
_HOUR_WORD = re.compile(r"\b(hour|hourly|hr)\b|/\s?h(ou)?r\b", re.I)
_BIG = re.compile(r"\s*(million|billion|mm\b|bn\b|m\b|b\b|\+)", re.I)


def _amount(whole, cents, k):
    value = float(whole.replace(",", "")) + (float("0." + cents) if cents else 0.0)
    return value * 1000 if k else value


def parse_pay(text):
    """The pay range a description states, as {'min', 'max', 'unit': 'hour'|'year'}, or None.
    Hourly amounts need a pay word or "hour" nearby; yearly ones must be $15,000 to $1M.
    A range next to a word like pay, salary or compensation wins over a lone amount."""
    best = None
    for m in _PAY.finditer(text or ""):
        after = text[m.end(): m.end() + 40]
        if _BIG.match(after):
            continue  # "$5 billion in assets", "$100+"
        lo = _amount(m.group(1), m.group(2), m.group(3))
        hi = _amount(m.group(4), m.group(5), m.group(6)) if m.group(4) else lo
        lo, hi = min(lo, hi), max(lo, hi)
        before = text[max(0, m.start() - 100): m.start()]
        near_pay = bool(_PAY_WORD.search(before))
        hourly = _HOUR_WORD.search(after) or _HOUR_WORD.search(before[-30:])
        if 7 <= lo and hi <= 250 and (near_pay or hourly):
            unit = "hour"
        elif 15000 <= lo and hi <= 1_000_000:
            unit = "year"
        else:
            continue
        rank = (2 if near_pay else 0) + (1 if m.group(4) else 0)
        if best is None or rank > best[0]:
            best = (rank, {"min": round(lo, 2), "max": round(hi, 2), "unit": unit})
    return best[1] if best else None


# --------------------------------------------------------------- detail fetchers

def workday_detail(params, row):
    t, n, site = params["tenant"], params["wd"], params["site"]
    host = f"https://{t}.wd{n}.myworkdayjobs.com"
    marker = f"/en-US/{site}"
    if marker not in row["url"]:
        raise ValueError("unexpected Workday url: " + row["url"])
    path = row["url"].split(marker, 1)[1]
    data = sources_mod.http_json(f"{host}/wday/cxs/{t}/{site}{path}",
                                 headers={"Origin": host, "Referer": f"{host}/en-US/{site}",
                                          "Accept-Language": "en-US"}, retries=RETRIES)
    return html_to_text((data.get("jobPostingInfo") or {}).get("jobDescription") or "")


def oracle_detail(params, row):
    host, site = params["host"], params["site"]
    url = (f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails"
           f"?expand=all&onlyData=true&finder=ById;Id=%22{row['source_id']}%22,siteNumber={site}")
    items = sources_mod.http_json(url, retries=RETRIES).get("items") or []
    if not items:
        return ""
    item = items[0]
    parts = [item.get(k) or "" for k in
             ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr")]
    return html_to_text("<br>".join(p for p in parts if p.strip()))


def greenhouse_detail(params, row):
    data = sources_mod.http_json(
        f"https://boards-api.greenhouse.io/v1/boards/{params['board']}/jobs/{row['source_id']}",
        retries=RETRIES)
    # Greenhouse sends the description's HTML with its tags escaped (&lt;p&gt;)
    return html_to_text(html.unescape(data.get("content") or ""))


DETAIL_FETCHERS = {"workday": workday_detail, "oracle": oracle_detail, "greenhouse": greenhouse_detail}


def fetch_detail(source, row):
    """Description text for one posting, or '' when the board gives none."""
    return DETAIL_FETCHERS[source["ats"]](source["params"], row)


# ------------------------------------------------------------------- the store

def _path(details_dir, source):
    return Path(details_dir) / f"{source}.json"


def load_details(details_dir, source):
    p = _path(details_dir, source)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("postings", {})
    except (ValueError, OSError):
        return {}


def save_details(details_dir, source, postings):
    p = _path(details_dir, source)
    if not postings:
        if p.exists():
            p.unlink()
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps({"source": source, "postings": postings}, indent=1, sort_keys=True,
                      ensure_ascii=False)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(body + "\n", encoding="utf-8", newline="\n")
    tmp.replace(p)


def update_details(rows, details_dir, sources, fetcher=fetch_detail, today=None,
                   limit=LIMIT, pause=PAUSE):
    """Fetch missing descriptions for open in-role postings and prune old ones.
    rows: history rows (dicts with string fields, as build_history returns them).
    A board that answers 429 (too many requests) is skipped for the rest of the run, so
    a rate-limited day costs seconds, not the whole time budget; its postings are tried
    again on the next run.
    Returns {'fetched': n, 'failed': n, 'kept': n, 'pruned': n, 'with_pay': n,
    'rate_limited': [source names]}."""
    today = today or date.today()
    cutoff = (today - timedelta(days=KEEP_DAYS)).isoformat()
    by_source = {s["name"]: s for s in sources}
    rows_by_source = {}
    for r in rows:
        rows_by_source.setdefault(r["source"], []).append(r)

    summary = {"fetched": 0, "failed": 0, "kept": 0, "pruned": 0, "rate_limited": []}
    pay_index = {}
    out_of_time = False
    for name in sorted(by_source):
        src = by_source[name]
        if src["ats"] not in SUPPORTED:
            continue
        store = load_details(details_dir, name)
        mine = rows_by_source.get(name, [])
        # prune: posting gone from the history, or removed long ago
        keep_ids = {r["source_id"] for r in mine
                    if r["status"] == "open" or (r.get("removed_date") or "") >= cutoff}
        for sid in list(store):
            if sid not in keep_ids:
                del store[sid]
                summary["pruned"] += 1
        wanted = [r for r in mine if r["status"] == "open" and r["in_role"] == "true"
                  and r["source_id"] not in store]
        for r in wanted:
            if out_of_time or summary["fetched"] + summary["failed"] >= limit:
                break
            try:
                text = fetcher(src, r)
            except TimeoutError:
                out_of_time = True
                break
            except urllib.error.HTTPError as exc:
                summary["failed"] += 1
                if exc.code == 429:
                    summary["rate_limited"].append(name)
                    break  # this board is rate-limiting us: try it again next run
                print(f"detail failed {r['posting_id']}: {exc!r}", file=sys.stderr)
                continue
            except Exception as exc:  # one posting failing must not stop the rest
                print(f"detail failed {r['posting_id']}: {exc!r}", file=sys.stderr)
                summary["failed"] += 1
                continue
            if text:
                store[r["source_id"]] = {"title": r["title"], "fetched": today.isoformat(),
                                         "text": text, "pay": parse_pay(text)}
                summary["fetched"] += 1
            if pause and src["ats"] == "workday":
                time.sleep(pause)
        for sid, entry in store.items():
            if "pay" not in entry:  # saved before pay was read
                entry["pay"] = parse_pay(entry.get("text", ""))
            if entry["pay"]:
                pay_index[f"{name}:{sid}"] = entry["pay"]
        save_details(details_dir, name, store)
        summary["kept"] += len(store)
    write_pay_index(details_dir, pay_index)
    summary["with_pay"] = len(pay_index)
    return summary


def write_pay_index(details_dir, pay_index):
    p = Path(details_dir) / "pay.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(pay_index, sort_keys=True, separators=(",", ":"))
    p.write_text(body + "\n", encoding="utf-8", newline="\n")


def main(argv=None):
    from .build import read_history
    data = Path(__file__).resolve().parent.parent / "data"
    rows = read_history(data / "history.csv")
    summary = update_details(rows, data / "details", sources_mod.SOURCES)
    print(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
