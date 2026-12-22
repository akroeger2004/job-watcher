# Job Watcher

[![tests](https://github.com/akroeger2004/job-watcher/actions/workflows/tests.yml/badge.svg)](https://github.com/akroeger2004/job-watcher/actions/workflows/tests.yml)
[![daily](https://github.com/akroeger2004/job-watcher/actions/workflows/daily.yml/badge.svg)](https://github.com/akroeger2004/job-watcher/actions/workflows/daily.yml)

A tool that watches the job market for **entry-level FP&A and wealth management roles** (the
kind a new graduate applies to), with extra attention to **Dallas-Fort Worth** and
**Northwest Arkansas** as well as national employers. Every day, on its own, it pulls the open
postings at 97 employers (99 job boards), compares them with the day before, records what is new and what is
gone, and publishes the result to a website.

Live site: <https://akroeger2004.github.io/job-watcher/>

Financial Data Analytics course project. Built with Claude Code.

## How it works

1. A GitHub Actions workflow (`daily.yml`) runs once a day.
2. `jobwatcher/pipeline.py` calls every source and saves what it returns, compressed, to
   `data/raw/<date>/<source>.json.gz`. A source that fails writes no file that day; the failure
   is recorded in `data/status.json` and the run carries on. Workday rate-limits busy callers
   (it answered GitHub's servers with "429 Too Many Requests" on 2026-12-02), so boards on the
   same Workday server (wd1, wd5, ...) are called one at a time with a short pause between
   pages (each server has its own queue), a 429 is retried with longer
   waits, and every source that failed gets one more try at the end of the run. Fetching is
   capped at 40 minutes so the run always gets to the build and the commit.
3. `jobwatcher/build.py` builds `data/history.csv` from the raw files alone.
4. `jobwatcher/details.py` saves the job description of each new open in-role posting to
   `data/details/<source>.json` (Workday, Oracle and Greenhouse boards; at most 10 minutes, and a failure
   here never stops the run). Descriptions of postings removed more than 60 days ago are dropped.
5. The pipeline writes `data/status.json` and opens a GitHub Issue titled with the date that
   lists the new and removed postings (each with a link), then closes the previous day's issue.
   The issue is opened every day, even when nothing changed.
6. The workflow commits the raw files, the history, the descriptions and the status to the repository, and
   GitHub Pages serves the site from the repository root.

A successful run is one that finishes and commits, even when some sources failed. A second run
on the same day replaces that day's raw files, rebuilds the history and updates that day's issue,
so each day counts once. A source that fails on the re-run has the earlier run's file for that day
removed, so the day's raw files always match the latest run's status.

## Using it for a job search

The site is also a private tracker for the search itself. Everything you enter (applications,
notes, preferences, resume text) is saved only in your browser's local storage. It is never
committed or sent anywhere, because this repository and the site are public.

- **Pay.** The description step reads the pay range a description states (hourly or yearly) and
  writes every known range to `data/details/pay.json`. Postings show it as a tag.
- **Internships.** Internships carry a tag and are ranked by pay: one that pays at least your
  minimum (default $25 an hour) gains 10 points, one that pays less loses 25, and one with no pay
  listed loses 5. Browse can show full-time jobs only or internships only.
- **Best matches.** Every posting gets a match score from 0 to 100: up to 55 points for the title
  (an in-role title, plus your focus terms), 30 for the place (DFW and Northwest Arkansas by
  default, then remote, then elsewhere in the US), and 15 for how new it is; a senior title loses
  30 and an exclude term makes it 0. Today shows the 12 best open matches and Browse can sort by
  match. Change the preferences on My search.
- **Application tracker (My search).** The star saves a posting. Each application has a stage
  (Saved, Applied, Interviewing, Offer, Rejected, Withdrawn), applied and follow-up dates, a
  contact, the resume version you sent and notes. The to-do list flags follow-ups due, no response
  10 days after applying, saved postings that were removed from the job board and saved postings
  you have not applied to after a week.
- **Dashboard (My search).** Saved, applications, interviews, offers and response rate;
  applications per week; how many applications reached each step; response rate by employer;
  the median days from applying to a response.
- **Resume keyword check (posting page).** Each posting has its own page with the description and
  a list of the skills it mentions that your resume text does not, most mentioned first, with the
  terms highlighted in the description. For boards without a description feed, paste it in.
- **Backup.** My search can download your data as a JSON file and restore it on another device.

## Build the history from the raw files

```
python -m jobwatcher.build
```

This reads only `data/raw/` and rewrites `data/history.csv`. Running it again produces the same
file, and a change to the title rule applies to every day of the history.

Rules used for each day with raw files, in date order, for each source that has a file that day:

- A posting seen for the first time gets that day as `first_seen`.
- Every posting the source lists gets that day as `last_seen`. If it had been removed it becomes
  open again, `removed_date` is cleared and `first_seen` is unchanged.
- An open posting the source no longer lists is marked `removed` with that day's date.
- A source with no raw file that day (it failed) changes nothing that day.
- Rows are sorted by `posting_id`. `first_run` is true for postings listed in the first raw file
  of their source.

## Sources (97 employers, 99 job boards, 5 applicant tracking systems)

All of them return JSON to a request made with no login. No HTML is read. Greenhouse boards
(`boards-api.greenhouse.io/v1/boards/{board}/jobs`) list every posting in one request and are not
rate-limited, so they are called in parallel with the others.

| Employer | Applicant tracking system | Area |
|---|---|---|
| BlackRock | Workday | National |
| State Street | Workday | National |
| Invesco | Workday | National |
| T. Rowe Price | Workday | National |
| LPL Financial | Workday | National |
| Broadridge | Workday | National |
| Carlyle | Workday | National |
| Capital One | Workday | National |
| PNC | Workday | National |
| Cambridge Associates | Workday | National |
| Marcus & Millichap | Workday | National |
| Fortress Investment Group | Workday | National |
| Texas Capital Bank | Workday | Dallas |
| Tyson Foods | Workday | Northwest Arkansas |
| GM Financial | Oracle HCM | Fort Worth |
| JPMorgan Chase | Oracle HCM | National |
| Stephens Inc. | UKG UltiPro | Little Rock |
| Welltower | UKG UltiPro | National |
| First Citizens Bank | Jibe | National |
| Bank of America | Workday | DFW offices only |
| Citi | Workday | DFW offices only |
| Wells Fargo | Workday | DFW offices only |
| Fidelity Investments | Workday | DFW offices only (Westlake) |
| Morgan Stanley | Workday | DFW offices only |
| Truist | Workday | DFW offices only |
| Raymond James | Workday | DFW offices only |
| Ameriprise Financial | Workday | DFW offices only |
| AT&T | Workday (two boards: general and college) | DFW offices only / college board in full |
| McKesson | Workday | DFW offices only (Irving) |
| Kimberly-Clark | Workday | DFW offices only (Irving) |
| Nissan (NMAC) | Workday | DFW offices only (Irving) |
| Stryker | Workday | DFW offices only (Flower Mound) |
| Protiviti | Workday | DFW offices only |
| Revantage (Blackstone) | Workday | DFW offices only |
| Toyota North America | Workday | Plano HQ; board read in full |
| Southwest Airlines | Workday | Dallas HQ; board read in full |
| Vizient | Workday | Irving HQ; board read in full |
| Houlihan Lokey | Workday (campus board) | National campus programs, read in full |
| Origin Bank | Workday | Dallas and Frisco; board read in full |
| Raymond James | Workday (early careers board) | National campus programs, read in full |
| Piper Sandler | Workday | National |
| Harris Williams | Workday | National (M&A advisory) |
| CIBC | Workday (campus board) | National and Canada |
| Blackstone | Workday | National |
| Bain Capital | Workday | National |
| Ares Management | Workday | National (Dallas office) |
| PIMCO | Workday | National |
| Wellington Management | Workday | National |
| TIAA / Nuveen | Workday | National |
| Prudential / PGIM | Workday | National |
| Voya Financial | Workday | National |
| Northern Trust | Workday | National |
| KeyBank | Workday | National |
| Regions Bank | Workday | National |
| MUFG | Workday | National (Irving office) |
| RBC | Workday | National and Canada |
| BMO | Workday | National and Canada |
| TD Bank | Workday | Searched by `analyst`, `associate` and `intern` |
| Deutsche Bank | Workday | National and global |
| USAA | Workday | National (Plano office) |
| S&P Global | Workday | National |
| CME Group | Workday | National |
| Mastercard | Workday | National |
| PayPal | Workday | Searched by `finance` |
| Fiserv | Workday | National |
| Withum | Workday | National |
| Walmart | Workday | Searched by `finance` (Bentonville and national) |
| Target | Workday | Searched by `finance` |
| Salesforce | Workday | Searched by `finance` |
| Chevron | Workday | National |
| Huntington Bank | Workday | National |
| Ally Financial | Workday | National |
| U.S. Bank | Workday | Searched by `analyst`, `associate` and `intern` |
| M&T Bank | Workday | National |
| Travelers | Workday | National |
| Allstate | Workday | National |
| Sabre | Workday | Southlake HQ; board read in full |
| Frost Bank | Workday | Texas (Dallas and Fort Worth offices); board read in full |
| Interstate Batteries | Workday | Dallas HQ; board read in full |
| Alcon | Workday | DFW offices only (Fort Worth HQ) |
| JLL | Workday | DFW offices only |
| Samsung Electronics America | Workday | DFW offices only (Plano) |
| Johnson & Johnson | Workday | DFW offices only (Irving) |
| Carrier | Workday | DFW offices only (Fort Worth) |
| Santander US | Workday | DFW offices only (Dallas) |
| William Blair | Greenhouse | National |
| Lincoln International | Greenhouse | National (Dallas office) |
| Point72 | Greenhouse | National |
| AQR Capital Management | Greenhouse | National |
| Bridgewater Associates | Greenhouse | National |
| StepStone Group | Greenhouse | National |
| General Atlantic | Greenhouse | National |
| Schonfeld | Greenhouse | National |
| Charles River Associates | Greenhouse | National |
| SoFi | Greenhouse | National (Frisco office) |
| Robinhood | Greenhouse | National |
| Affirm | Greenhouse | National |
| Stripe | Greenhouse | National |

**Search terms.** JPMorgan Chase's board returns more than 5,000 postings (7,010 when this was
checked), so it is requested with search terms instead of in full: **`analyst`** and
**`associate`** (the two are requested separately and the results combined). The very large
boards added later (Walmart, Target, Salesforce, PayPal, TD Bank, U.S. Bank) are searched the same way with
the terms in the table. Every other board is read in full. Large text fields (job descriptions) are dropped from the raw files to keep the
repository small.

**DFW offices only.** The national boards added for Dallas-Fort Worth (marked above) are read
through the board's own location filter: on each run the pipeline asks the board for its list of
office locations, keeps the city-level ones whose names match the DFW place list in
`jobwatcher/sources.py` (`PLACES["DFW"]`: Dallas, Fort Worth, Irving, Plano, Westlake TX, Frisco
and the other DFW cities), and requests only postings at those offices. A posting listed in DFW
and elsewhere is included.

Employers that were tried and left out because their board has no login-free JSON feed: Walmart
(its Workday endpoint rejects requests), Lockheed Martin (HTML only), Hilltop (empty feed),
and, for DFW, Charles Schwab, Goldman Sachs, PwC and Comerica (their career sites have no
login-free JSON feed that could be found).

## US-based jobs

The jobs I want are in the United States, but the history deliberately keeps **every** posting
an employer's board returns (the assignment requires it), including London, Bangalore or Hong
Kong roles at the global employers. So the United States limit is applied when the site shows
the data, not when the data is saved:

- `isUS(location)` in `assets/calc.js` decides from the location text. An explicit "United
  States" wins, then a country name or Canadian province rules a place out, then a US state
  (abbreviation or name) makes it US, then well-known foreign cities, then well-known US cities
  written without a state. A location that matches none of these counts as not US.
- **Browse** and the lists on **Today** show every posting by default, with a switch for the
  United States (and for DFW, Northwest Arkansas and all of Arkansas on Browse). With the United
  States switch on, Browse says how many postings with no clear location are left out.
- **Market** keeps the definitions in the assignment as its default (all postings), and has a
  United States switch on the "open postings per employer" and "top locations" sections.
- **Top locations** counts the `location` column exactly as written by default, so it matches a
  count of `data/history.csv`. A "Combine spellings" switch groups the same place written
  differently ("McLean, VA" and "McLean VA (+2 more)").
- A Workday posting listed in several places only says "3 Locations", so its location is read
  from the first segment of the posting's own URL, which is its primary place, and shown as
  `McLean VA (+2 more)`. Postings that give no place at all stay "Multiple locations".
- `tests/test_us_filter.py` runs the classifier on real location strings from the sources.

## The title rule

`in_role` marks a posting as in my role: entry-level finance, or a finance internship. The rule
lives in `jobwatcher/role.py` and is tested in `tests/test_role.py`. A full-time title is in the
role when **all** of these hold:

1. It names a role keyword: FP&A, financial planning and analysis, financial/finance analyst or
   associate, business finance, corporate or strategic finance, financial reporting, treasury
   analyst, investment analyst or associate, portfolio analyst, wealth, financial advisor or
   planner, private client, private bank, client associate, STARs analyst, investment, corporate
   or commercial banking, capital markets, credit analyst, valuation, corporate development, M&A,
   equity research, private equity, asset management, sales and trading, finance leadership or
   rotational programs, and similar.
2. It carries a junior signal: analyst, associate, trainee, rotational, graduate, early career,
   entry level, junior, a development or leadership program, or level I / II.
3. It carries **no** senior signal (senior, Sr., principal, director, VP/AVP/SVP, managing, head,
   lead, chief, staff, executive, manager, partner, level III or higher) and is not an engineering,
   MBA, PhD or JD title (software, engineer, developer, MBA, recruiter, compliance, ...).

An **internship** title (intern, internship, summer analyst, co-op) is in the role when it has a
finance word (finance, treasury, investment, wealth, banking, capital markets, credit, valuation,
FP&A, M&A, equity, portfolio, asset management, corporate development), or is a summer analyst
program, and has no senior signal and no excluded word. Internships are ranked by the pay their
description states (see "Using it for a job search").

Every posting the employer's board returns is kept in the history; the rule only sets `in_role`.

## Files

| File | What it does |
|---|---|
| `jobwatcher/sources.py` | The 40 sources, how to call each applicant tracking system, and the conversion of each to the common columns |
| `jobwatcher/role.py` | The title rule |
| `jobwatcher/rawio.py` | Writes, reads and removes the compressed raw files |
| `jobwatcher/build.py` | Builds `data/history.csv` from the raw files (`python -m jobwatcher.build`) |
| `jobwatcher/status.py` | Builds `data/status.json` |
| `jobwatcher/issue.py` | Writes and publishes the daily GitHub Issue |
| `jobwatcher/pipeline.py` | The daily run (`python -m jobwatcher.pipeline --issue`) |
| `jobwatcher/details.py` | Saves job descriptions for in-role postings (`python -m jobwatcher.details` fills in missing ones) |
| `jobwatcher/__init__.py` | Marks `jobwatcher` as a Python package |
| `tests/conftest.py` | Shared test helpers for building raw files |
| `tests/test_role.py` | Tests of the title rule |
| `tests/test_sources.py` | Tests of the conversion of each source to the common columns and of the fetchers |
| `tests/test_history.py` | Tests of the first-seen, last-seen, removed and first-run logic and of the deterministic build |
| `tests/test_pipeline.py` | Tests of the daily run: failed sources, the second try, one queue per Workday server, status counts, same-day re-runs and issue text |
| `tests/test_issue.py` | Tests of how the daily GitHub Issue is created, updated, reopened and the previous one closed |
| `tests/test_us_filter.py` | Tests of the United States location check on real location strings |
| `tests/test_market_calc.py` | Runs `assets/calc.js` under Node and checks every Market number against Python |
| `tests/test_details.py` | Tests of the job description step: what is fetched, caching, pruning, failures and the detail requests |
| `tests/test_tracker_js.py` | Runs `assets/tracker.js` under Node: match scores, keyword check, the tracker store, backup, dashboard and to-do list |
| `pyproject.toml` | Project metadata and pytest settings |
| `.gitignore`, `.gitattributes` | Ignore rules and line-ending rules (raw `.gz` files are binary) |
| `data/raw/.gitkeep` | Keeps the raw data folder in the repository |
| `README.md` | This file |
| `.github/workflows/daily.yml` | Runs the pipeline every day and commits the data |
| `.github/workflows/tests.yml` | Runs the tests on every push |
| `data/raw/<date>/<source>.json.gz` | What each source returned that day |
| `data/history.csv` | One row per posting (see columns below) |
| `data/status.json` | Describes the latest run |
| `data/details/<source>.json` | Job descriptions of in-role postings, by the source's own ID |
| `index.html` | Today page: last run, source status, counts, new and removed postings |
| `browse.html` | Browse page: open postings, role switch, region, filters, search, sort by best match or date, save to My search |
| `search.html` | My search: to-do list, dashboard, applications, preferences, resume text, backup (stored in the browser only) |
| `posting.html` | One posting: match score, your application, description and resume keyword check |
| `market.html` | Market page: six sections computed in the browser from the history file |
| `assets/calc.js` | The Market calculations (pure functions, also run under Node by the tests) |
| `assets/tracker.js` | The tracker store, match scores, keyword check and dashboard numbers (pure functions, also run under Node) |
| `assets/common.js`, `assets/charts.js`, `assets/style.css` | Shared navigation, data loading, charts and styles |
| `assets/today.js`, `assets/browse.js`, `assets/search.js`, `assets/posting.js`, `assets/market.js` | Page scripts |
| `sw.js`, `manifest.webmanifest`, `icons/` | Make the site installable and usable offline |
| `tools/make_icons.py` | Draws the app icons |

## Data files

`data/history.csv` columns: `posting_id` (source and the source's own ID), `source`, `source_id`,
`employer`, `title`, `location`, `department`, `posted_date`, `url`, `in_role`, `first_run`,
`first_seen`, `last_seen`, `status` (`open` or `removed`), `removed_date`. Dates are UTC dates
(`YYYY-MM-DD`). A column a source does not provide is left empty for that source's rows (for
example Workday has no department, and its "30+ days ago" has no posted date). For a Workday
posting listed in several places, `location` is its primary place with a count of the others,
such as `McLean VA (+2 more)`.

`data/status.json` keys: `run_time`, `first_run_date`, `days_with_success`, `open`, `new_today`
(first seen in the latest run, leaving out first-run postings), `removed_today`, and `sources`
(one entry per source with `name`, `ok` and `count`).

## Run it yourself

```
python -m pip install pytest
python -m pytest -q                     # tests
python -m jobwatcher.pipeline           # fetch everything and rebuild (about 10 minutes)
python -m jobwatcher.build              # rebuild the history from data/raw only
python -m http.server 8000              # then open http://localhost:8000
```

Python 3.11 or later. The pipeline uses only the standard library.
