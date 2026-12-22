"""The daily run:  python -m jobwatcher.pipeline [--issue]

1. call every source and save what it returns to data/raw/<date>/<source>.json.gz
   (a source that fails writes no file; its failure is recorded in the status file).
   Boards on the same Workday server (wd1, wd5, ...) are called one at a time, because
   Workday rate-limits busy callers; each server gets its own queue, and the other boards
   are called in parallel alongside them. A source that failed gets
   one more try at the end of the run.
2. build data/history.csv from the raw files
3. save job descriptions for new in-role postings to data/details/ (time-limited;
   a failure here never stops the run)
4. write data/status.json
5. with --issue, open today's GitHub Issue and close the previous one
The workflow then commits the raw files, the history, the descriptions and the status.
"""
import argparse
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import sources as sources_mod
from .build import build_history, write_history
from .details import update_details
from .issue import publish_issue, render_issue
from .rawio import remove_raw, write_raw
from .sources import SOURCES, fetch
from .status import make_status, write_status

DATA = Path(__file__).resolve().parent.parent / "data"
ONE_AT_A_TIME = {"workday"}  # applicant tracking systems whose boards are called in turn


def lane(src):
    """Boards in the same lane are called one at a time: one lane per Workday server."""
    return (src["ats"], src["params"].get("wd"))


def run(sources=None, fetcher=fetch, data_dir=DATA, now=None, issue=False, workers=6,
        retry_wait=0, budget=None, details=False, details_budget=10 * 60, detail_fetch=None):
    """retry_wait: seconds to wait before the second try of failed sources.
    budget: seconds allowed for all fetching (None = no limit), so the run always gets to
    the build and the commit even on a day when boards are slow or rate-limited.
    details: also save job descriptions (data/details/) for new in-role postings, within
    details_budget seconds. detail_fetch replaces the real detail fetcher in tests."""
    sources = SOURCES if sources is None else sources
    now = now or datetime.now(timezone.utc)
    run_time = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    run_date = run_time[:10]
    raw_dir = Path(data_dir) / "raw"
    started = time.monotonic()
    if budget is not None:
        sources_mod.DEADLINE = started + budget

    def one(src):
        try:
            postings = fetcher(src)
        except Exception as exc:  # one source failing must not stop the run
            print(f"FAILED {src['name']}: {exc!r}", file=sys.stderr)
            if not isinstance(exc, OSError):
                traceback.print_exc()
            # a same-day re-run replaces the day's files: a source that fails now has none
            remove_raw(raw_dir, run_date, src["name"])
            return {"name": src["name"], "ok": False, "count": 0}
        write_raw(raw_dir, run_date, src, postings, fetched_at=run_time)
        print(f"ok {src['name']}: {len(postings)} postings")
        return {"name": src["name"], "ok": True, "count": len(postings)}

    try:
        lanes = {}
        for s in sources:
            if s["ats"] in ONE_AT_A_TIME:
                lanes.setdefault(lane(s), []).append(s)
        together = [s for s in sources if s["ats"] not in ONE_AT_A_TIME]
        with ThreadPoolExecutor(max_workers=workers + len(lanes)) as pool:
            futures = [pool.submit(one, s) for s in together]
            queues = [pool.submit(lambda q=q: [one(s) for s in q]) for q in lanes.values()]
            results = [f.result() for f in futures] + [r for q in queues for r in q.result()]

        failed = [s for s in sources if not next(r for r in results if r["name"] == s["name"])["ok"]]
        left = None if budget is None else budget - (time.monotonic() - started)
        if failed and (left is None or left > retry_wait + 120):
            print(f"retrying {len(failed)} failed source(s) after {retry_wait}s")
            time.sleep(retry_wait)
            again = {r["name"]: r for r in (one(s) for s in failed)}
            results = [again.get(r["name"], r) for r in results]
    finally:
        sources_mod.DEADLINE = None

    rows = build_history(raw_dir)
    write_history(rows, Path(data_dir) / "history.csv")
    if details:
        sources_mod.DEADLINE = time.monotonic() + details_budget
        try:
            kw = {"fetcher": detail_fetch} if detail_fetch else {}
            summary = update_details(rows, Path(data_dir) / "details", sources,
                                     today=now.date(), **kw)
            print(f"descriptions: {summary}")
        except Exception as exc:  # descriptions are extra: never block the commit
            print(f"WARNING: could not update descriptions: {exc!r}", file=sys.stderr)
        finally:
            sources_mod.DEADLINE = None
    status = make_status(rows, raw_dir, run_time, results)
    write_status(status, Path(data_dir) / "status.json")
    title, body = render_issue(run_date, rows, status)
    if issue:
        try:
            publish_issue(title, body)
        except Exception as exc:  # the issue must never block the commit
            print(f"WARNING: could not publish the issue: {exc!r}", file=sys.stderr)
    return status


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--issue", action="store_true", help="open/update today's GitHub Issue")
    parser.add_argument("--only", help="comma-separated source names (for testing)")
    args = parser.parse_args(argv)
    chosen = None
    if args.only:
        names = set(args.only.split(","))
        chosen = [s for s in SOURCES if s["name"] in names]
    # 40 minutes of fetching at most (the workflow allows 70), then build, status and issue
    status = run(sources=chosen, issue=args.issue, retry_wait=60, budget=40 * 60, details=True)
    ok = sum(1 for s in status["sources"] if s["ok"])
    print(f"{ok}/{len(status['sources'])} sources ok; {status['open']} open postings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
