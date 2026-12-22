"""Source definitions: how to call each employer's job board and how to convert
what it returns into the common columns.

Every source is described by plain data (ats + params). The params are stored in
the raw file next to the postings, so the history build can convert a raw file
without importing this list: the raw files alone are enough.

Supported applicant tracking systems (all return JSON with no login):
  workday  - POST {tenant}.wd{n}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs
  oracle   - GET  {host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions
  ultipro  - POST recruiting.ultipro.com/{company}/JobBoard/{guid}/JobBoardView/LoadSearchResults
  jibe     - GET  {host}/api/jobs
  greenhouse - GET boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# Fields every converter returns. The build adds employer, source, ids and dates.
CONVERTED = ("source_id", "title", "location", "department", "posted_date", "url")

SOURCES = [
    # --- Workday ---
    {"name": "blackrock", "employer": "BlackRock", "ats": "workday",
     "params": {"tenant": "blackrock", "wd": 1, "site": "BlackRock_Professional"}},
    {"name": "statestreet", "employer": "State Street", "ats": "workday",
     "params": {"tenant": "statestreet", "wd": 1, "site": "Global"}},
    {"name": "invesco", "employer": "Invesco", "ats": "workday",
     "params": {"tenant": "invesco", "wd": 1, "site": "IVZ"}},
    {"name": "troweprice", "employer": "T. Rowe Price", "ats": "workday",
     "params": {"tenant": "troweprice", "wd": 5, "site": "TRowePrice"}},
    {"name": "lpl", "employer": "LPL Financial", "ats": "workday",
     "params": {"tenant": "lplfinancial", "wd": 1, "site": "External"}},
    {"name": "broadridge", "employer": "Broadridge", "ats": "workday",
     "params": {"tenant": "broadridge", "wd": 5, "site": "Careers"}},
    {"name": "carlyle", "employer": "Carlyle", "ats": "workday",
     "params": {"tenant": "carlyle", "wd": 1, "site": "carlyle"}},
    {"name": "capitalone", "employer": "Capital One", "ats": "workday",
     "params": {"tenant": "capitalone", "wd": 12, "site": "Capital_One"}},
    {"name": "pnc", "employer": "PNC", "ats": "workday",
     "params": {"tenant": "pnc", "wd": 5, "site": "External"}},
    {"name": "texascapital", "employer": "Texas Capital Bank", "ats": "workday",
     "params": {"tenant": "texascapitalbank", "wd": 12, "site": "Careers"}},
    {"name": "tyson", "employer": "Tyson Foods", "ats": "workday",
     "params": {"tenant": "tysonfoods", "wd": 5, "site": "TSN"}},
    {"name": "cambridgeassociates", "employer": "Cambridge Associates", "ats": "workday",
     "params": {"tenant": "cambridgeassociates", "wd": 5, "site": "Cambridge_Associates"}},
    {"name": "marcusmillichap", "employer": "Marcus & Millichap", "ats": "workday",
     "params": {"tenant": "marcusmillichap", "wd": 108, "site": "MarcusMillichap"}},
    {"name": "fortress", "employer": "Fortress Investment Group", "ats": "workday",
     "params": {"tenant": "fortress", "wd": 503, "site": "Careers"}},
    # --- Workday, added 2026-12-14 for Dallas-Fort Worth. National boards are read only for
    #     their DFW offices ("places": the board's own location filter); DFW-based or small
    #     boards are read in full. ---
    {"name": "bankofamerica", "employer": "Bank of America", "ats": "workday",
     "params": {"tenant": "ghr", "wd": 1, "site": "Lateral-US", "places": "DFW"}},
    {"name": "citi", "employer": "Citi", "ats": "workday",
     "params": {"tenant": "citi", "wd": 5, "site": "2", "places": "DFW"}},
    {"name": "wellsfargo", "employer": "Wells Fargo", "ats": "workday",
     "params": {"tenant": "wf", "wd": 1, "site": "WellsFargoJobs", "places": "DFW"}},
    {"name": "fidelity", "employer": "Fidelity Investments", "ats": "workday",
     "params": {"tenant": "fmr", "wd": 1, "site": "FidelityCareers", "places": "DFW"}},
    {"name": "morganstanley", "employer": "Morgan Stanley", "ats": "workday",
     "params": {"tenant": "ms", "wd": 5, "site": "External", "places": "DFW"}},
    {"name": "truist", "employer": "Truist", "ats": "workday",
     "params": {"tenant": "truist", "wd": 1, "site": "Careers", "places": "DFW"}},
    {"name": "raymondjames", "employer": "Raymond James", "ats": "workday",
     "params": {"tenant": "raymondjames", "wd": 1, "site": "RaymondJamesCareers", "places": "DFW"}},
    {"name": "ameriprise", "employer": "Ameriprise Financial", "ats": "workday",
     "params": {"tenant": "ameriprise", "wd": 5, "site": "Ameriprise", "places": "DFW"}},
    {"name": "att", "employer": "AT&T", "ats": "workday",
     "params": {"tenant": "att", "wd": 1, "site": "ATTGeneral", "places": "DFW"}},
    {"name": "attcollege", "employer": "AT&T", "ats": "workday",
     "params": {"tenant": "att", "wd": 1, "site": "attcollege"}},
    {"name": "mckesson", "employer": "McKesson", "ats": "workday",
     "params": {"tenant": "mckesson", "wd": 3, "site": "External_Careers", "places": "DFW"}},
    {"name": "kimberlyclark", "employer": "Kimberly-Clark", "ats": "workday",
     "params": {"tenant": "kimberlyclark", "wd": 1, "site": "GLOBAL", "places": "DFW"}},
    {"name": "nissan", "employer": "Nissan (NMAC)", "ats": "workday",
     "params": {"tenant": "alliance", "wd": 3, "site": "nissanjobs", "places": "DFW"}},
    {"name": "stryker", "employer": "Stryker", "ats": "workday",
     "params": {"tenant": "stryker", "wd": 1, "site": "StrykerCareers", "places": "DFW"}},
    {"name": "protiviti", "employer": "Protiviti", "ats": "workday",
     "params": {"tenant": "roberthalf", "wd": 1, "site": "ProtivitiNA", "places": "DFW"}},
    {"name": "toyota", "employer": "Toyota North America", "ats": "workday",
     "params": {"tenant": "toyota", "wd": 503, "site": "TMNA"}},
    {"name": "southwest", "employer": "Southwest Airlines", "ats": "workday",
     "params": {"tenant": "swa", "wd": 1, "site": "external"}},
    {"name": "vizient", "employer": "Vizient", "ats": "workday",
     "params": {"tenant": "vizient", "wd": 1, "site": "Vizient_Careers"}},
    {"name": "revantage", "employer": "Revantage (Blackstone)", "ats": "workday",
     "params": {"tenant": "revantage", "wd": 1, "site": "Revantage", "places": "DFW"}},
    {"name": "houlihanlokey", "employer": "Houlihan Lokey", "ats": "workday",
     "params": {"tenant": "hl", "wd": 1, "site": "Campus"}},
    {"name": "originbank", "employer": "Origin Bank", "ats": "workday",
     "params": {"tenant": "originbank", "wd": 1, "site": "careers"}},
    # --- Workday, added 2026-12-22: more entry-level finance employers and campus boards.
    #     Very large boards are read by search term ("terms") or for DFW offices only. ---
    {"name": "raymondjamescampus", "employer": "Raymond James", "ats": "workday",
     "params": {"tenant": "raymondjames", "wd": 1, "site": "RaymondJamesEarlyCareers"}},
    {"name": "pipersandler", "employer": "Piper Sandler", "ats": "workday",
     "params": {"tenant": "pipersandler", "wd": 501, "site": "Piper_Sandler_Careers"}},
    {"name": "harriswilliams", "employer": "Harris Williams", "ats": "workday",
     "params": {"tenant": "pnc", "wd": 5, "site": "HarrisWilliams"}},
    {"name": "cibccampus", "employer": "CIBC", "ats": "workday",
     "params": {"tenant": "cibc", "wd": 3, "site": "campus"}},
    {"name": "blackstone", "employer": "Blackstone", "ats": "workday",
     "params": {"tenant": "blackstone", "wd": 1, "site": "Blackstone_Careers"}},
    {"name": "baincapital", "employer": "Bain Capital", "ats": "workday",
     "params": {"tenant": "baincapital", "wd": 1, "site": "External_Public"}},
    {"name": "ares", "employer": "Ares Management", "ats": "workday",
     "params": {"tenant": "aresmgmt", "wd": 1, "site": "External"}},
    {"name": "pimco", "employer": "PIMCO", "ats": "workday",
     "params": {"tenant": "pimco", "wd": 1, "site": "pimco-careers"}},
    {"name": "wellington", "employer": "Wellington Management", "ats": "workday",
     "params": {"tenant": "wellington", "wd": 5, "site": "External"}},
    {"name": "tiaa", "employer": "TIAA / Nuveen", "ats": "workday",
     "params": {"tenant": "tiaa", "wd": 1, "site": "Search"}},
    {"name": "prudential", "employer": "Prudential / PGIM", "ats": "workday",
     "params": {"tenant": "pru", "wd": 5, "site": "Careers"}},
    {"name": "voya", "employer": "Voya Financial", "ats": "workday",
     "params": {"tenant": "godirect", "wd": 5, "site": "voya_jobs"}},
    {"name": "northerntrust", "employer": "Northern Trust", "ats": "workday",
     "params": {"tenant": "ntrs", "wd": 1, "site": "northerntrust"}},
    {"name": "keybank", "employer": "KeyBank", "ats": "workday",
     "params": {"tenant": "keybank", "wd": 5, "site": "External_Career_Site"}},
    {"name": "regions", "employer": "Regions Bank", "ats": "workday",
     "params": {"tenant": "regions", "wd": 5, "site": "Regions_Careers"}},
    {"name": "mufg", "employer": "MUFG", "ats": "workday",
     "params": {"tenant": "mufgub", "wd": 3, "site": "MUFG-Careers"}},
    {"name": "rbc", "employer": "RBC", "ats": "workday",
     "params": {"tenant": "rbc", "wd": 3, "site": "RBCGLOBAL1"}},
    {"name": "bmo", "employer": "BMO", "ats": "workday",
     "params": {"tenant": "bmo", "wd": 3, "site": "External"}},
    {"name": "td", "employer": "TD Bank", "ats": "workday",
     "params": {"tenant": "td", "wd": 3, "site": "TD_Bank_Careers", "terms": ["analyst", "associate", "intern"]}},
    {"name": "deutschebank", "employer": "Deutsche Bank", "ats": "workday",
     "params": {"tenant": "db", "wd": 3, "site": "DBWebsite"}},
    {"name": "usaa", "employer": "USAA", "ats": "workday",
     "params": {"tenant": "usaa", "wd": 1, "site": "USAAJOBSWD"}},
    {"name": "spglobal", "employer": "S&P Global", "ats": "workday",
     "params": {"tenant": "spgi", "wd": 5, "site": "SPGI_Careers"}},
    {"name": "cme", "employer": "CME Group", "ats": "workday",
     "params": {"tenant": "cmegroup", "wd": 1, "site": "cme_careers"}},
    {"name": "mastercard", "employer": "Mastercard", "ats": "workday",
     "params": {"tenant": "mastercard", "wd": 1, "site": "CorporateCareers"}},
    {"name": "paypal", "employer": "PayPal", "ats": "workday",
     "params": {"tenant": "paypal", "wd": 1, "site": "jobs", "terms": ["finance"]}},
    {"name": "fiserv", "employer": "Fiserv", "ats": "workday",
     "params": {"tenant": "fiserv", "wd": 5, "site": "EXT"}},
    {"name": "withum", "employer": "Withum", "ats": "workday",
     "params": {"tenant": "withum", "wd": 108, "site": "CR_Career_Site"}},
    {"name": "walmart", "employer": "Walmart", "ats": "workday",
     "params": {"tenant": "walmart", "wd": 504, "site": "WalmartExternal", "terms": ["finance"]}},
    {"name": "target", "employer": "Target", "ats": "workday",
     "params": {"tenant": "target", "wd": 5, "site": "targetcareers", "terms": ["finance"]}},
    {"name": "salesforce", "employer": "Salesforce", "ats": "workday",
     "params": {"tenant": "salesforce", "wd": 12, "site": "External_Career_Site", "terms": ["finance"]}},
    {"name": "chevron", "employer": "Chevron", "ats": "workday",
     "params": {"tenant": "chevron", "wd": 5, "site": "jobs"}},
    {"name": "huntington", "employer": "Huntington Bank", "ats": "workday",
     "params": {"tenant": "huntington", "wd": 12, "site": "HNBcareers"}},
    {"name": "ally", "employer": "Ally Financial", "ats": "workday",
     "params": {"tenant": "ally", "wd": 1, "site": "Ally"}},
    {"name": "usbank", "employer": "U.S. Bank", "ats": "workday",
     "params": {"tenant": "usbank", "wd": 1, "site": "US_Bank_Careers", "terms": ["analyst", "associate", "intern"]}},
    {"name": "mtb", "employer": "M&T Bank", "ats": "workday",
     "params": {"tenant": "mtb", "wd": 5, "site": "MTB"}},
    {"name": "travelers", "employer": "Travelers", "ats": "workday",
     "params": {"tenant": "travelers", "wd": 5, "site": "External"}},
    {"name": "allstate", "employer": "Allstate", "ats": "workday",
     "params": {"tenant": "allstate", "wd": 5, "site": "allstate_careers"}},
    # DFW: headquarters read in full, national boards for their DFW offices only
    {"name": "sabre", "employer": "Sabre", "ats": "workday",
     "params": {"tenant": "sabre", "wd": 1, "site": "SabreJobs"}},
    {"name": "frost", "employer": "Frost Bank", "ats": "workday",
     "params": {"tenant": "frostbank", "wd": 5, "site": "External"}},
    {"name": "interstate", "employer": "Interstate Batteries", "ats": "workday",
     "params": {"tenant": "interstate", "wd": 1, "site": "InterstateBatteries-Careers"}},
    {"name": "alcon", "employer": "Alcon", "ats": "workday",
     "params": {"tenant": "alcon", "wd": 5, "site": "careers_alcon", "places": "DFW"}},
    {"name": "jll", "employer": "JLL", "ats": "workday",
     "params": {"tenant": "jll", "wd": 1, "site": "jllcareers", "places": "DFW"}},
    {"name": "samsung", "employer": "Samsung Electronics America", "ats": "workday",
     "params": {"tenant": "sec", "wd": 3, "site": "Samsung_Careers", "places": "DFW"}},
    {"name": "jnj", "employer": "Johnson & Johnson", "ats": "workday",
     "params": {"tenant": "jj", "wd": 5, "site": "JJ", "places": "DFW"}},
    {"name": "carrier", "employer": "Carrier", "ats": "workday",
     "params": {"tenant": "carrier", "wd": 5, "site": "jobs", "places": "DFW"}},
    {"name": "santander", "employer": "Santander US", "ats": "workday",
     "params": {"tenant": "santander", "wd": 3, "site": "SantanderCareers", "places": "DFW"}},
    # --- Oracle HCM (JPMorgan has more than 5,000 postings, so it is searched by term) ---
    {"name": "gmfinancial", "employer": "GM Financial", "ats": "oracle",
     "params": {"host": "fa-exvu-saasfaprod1.fa.ocs.oraclecloud.com", "site": "CX_1"}},
    {"name": "jpmorgan", "employer": "JPMorgan Chase", "ats": "oracle",
     "params": {"host": "jpmc.fa.oraclecloud.com", "site": "CX_1001",
                "terms": ["analyst", "associate"]}},
    # --- UKG UltiPro ---
    {"name": "stephens", "employer": "Stephens Inc.", "ats": "ultipro",
     "params": {"base": "https://recruiting2.ultipro.com/STE1004/JobBoard/"
                        "fbeef081-b55b-0ae3-a2ac-7b4fb3db6826"}},
    {"name": "welltower", "employer": "Welltower", "ats": "ultipro",
     "params": {"base": "https://recruiting.ultipro.com/WEL1008WLLT/JobBoard/"
                        "30969ce4-3b7e-40a6-b86c-34d3616fe0ed"}},
    # --- Jibe ---
    {"name": "firstcitizens", "employer": "First Citizens Bank", "ats": "jibe",
     "params": {"host": "jobs.firstcitizens.com"}},
    # --- Greenhouse, added 2026-12-22: investment banks, funds and fintechs (each board is
    #     one small request with no rate limit, so they are read in full) ---
    {"name": "williamblair", "employer": "William Blair", "ats": "greenhouse",
     "params": {"board": "williamblair"}},
    {"name": "lincoln", "employer": "Lincoln International", "ats": "greenhouse",
     "params": {"board": "lincolninternational"}},
    {"name": "point72", "employer": "Point72", "ats": "greenhouse",
     "params": {"board": "point72"}},
    {"name": "aqr", "employer": "AQR Capital Management", "ats": "greenhouse",
     "params": {"board": "aqr"}},
    {"name": "bridgewater", "employer": "Bridgewater Associates", "ats": "greenhouse",
     "params": {"board": "bridgewater89"}},
    {"name": "stepstone", "employer": "StepStone Group", "ats": "greenhouse",
     "params": {"board": "stepstone"}},
    {"name": "generalatlantic", "employer": "General Atlantic", "ats": "greenhouse",
     "params": {"board": "generalatlantic"}},
    {"name": "schonfeld", "employer": "Schonfeld", "ats": "greenhouse",
     "params": {"board": "schonfeld"}},
    {"name": "cra", "employer": "Charles River Associates", "ats": "greenhouse",
     "params": {"board": "charlesriverassociates"}},
    {"name": "sofi", "employer": "SoFi", "ats": "greenhouse",
     "params": {"board": "sofi"}},
    {"name": "robinhood", "employer": "Robinhood", "ats": "greenhouse",
     "params": {"board": "robinhood"}},
    {"name": "affirm", "employer": "Affirm", "ats": "greenhouse",
     "params": {"board": "affirm"}},
    {"name": "stripe", "employer": "Stripe", "ats": "greenhouse",
     "params": {"board": "stripe"}},
]


# --------------------------------------------------------------------------- http


# Set by the pipeline: a time.monotonic() value after which no more requests or retries are
# made, so a day of slow or rate-limited boards can never push the run past the workflow's
# time limit (the run must still finish and commit). None means no limit.
DEADLINE = None


def _time_left():
    return None if DEADLINE is None else DEADLINE - time.monotonic()


def _retry_after(exc):
    """Seconds from a Retry-After header, if the server sent a usable one (capped at 60)."""
    try:
        return min(60, max(1, int(exc.headers.get("Retry-After", ""))))
    except (TypeError, ValueError, AttributeError):
        return None


def http_json(url, body=None, headers=None, retries=5, timeout=60):
    """GET (or POST when body is given) and decode JSON, retrying transient errors.
    A 429 (too many requests) waits longer each time: Retry-After if given, else 5, 10, 20, 40 s."""
    hdrs = {"User-Agent": UA, "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json; charset=utf-8"
    hdrs.update(headers or {})
    last = None
    for attempt in range(retries):
        left = _time_left()
        if left is not None and left <= 0:
            raise TimeoutError("time budget for fetching is used up")
        try:
            req = urllib.request.Request(url, data=data, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code < 500 and exc.code != 429:
                raise
            wait = _retry_after(exc) or (min(60, 5 * 2 ** attempt) if exc.code == 429
                                         else 3 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = exc
            wait = 3 * (attempt + 1)
        if attempt + 1 == retries:
            break
        left = _time_left()
        if left is not None and wait >= left:
            break
        time.sleep(wait)
    raise last


# ------------------------------------------------------------------------- fetch


# Workday rate-limits busy callers (it answered GitHub's servers with 429 on 2026-12-02),
# so its pages are requested with a short pause and the headers a browser sends.
WORKDAY_PAUSE = 0.5

# Named place filters for national boards. A board's location filter values (its own
# office names, such as "Dallas, TX" or "US-TX-Irving") are matched against the pattern.
# Ambiguous names need Texas beside them (Westlake OH, Arlington VA, Allen Park MI).
PLACES = {
    "DFW": r"\b(dallas|fort worth|ft\.? worth|irving|las colinas|plano|frisco|addison|richardson"
           r"|southlake|lewisville|carrollton|mckinney|grapevine|coppell|flower mound|denton|garland"
           r"|euless|keller|trophy club|the colony|farmers branch|dfw)\b"
           r"|\b(westlake|arlington|allen|bedford|roanoke)\b\W{0,3}(tx|texas)\b"
           r"|\b(tx|texas)\W{1,3}(westlake|arlington|allen|bedford|roanoke)\b",
}


def workday_place_facets(facets, pattern):
    """The location filter values whose names match pattern, as Workday's appliedFacets
    ({parameter: [ids]}). Only city-level location filters are used: a state filter such as
    "Texas" would also bring in Houston and Austin."""
    rx = re.compile(PLACES.get(pattern, pattern), re.I)
    chosen = {}

    def city_level(param):
        p = (param or "").lower()
        return (("location" in p or "city" in p)
                and not any(w in p for w in ("region", "state", "country", "group", "main")))

    def visit(items, param):
        for f in items or []:
            here = f.get("facetParameter") or param
            if f.get("values") is not None and "id" not in f:
                visit(f["values"], here)       # a facet, or a group of facets
            elif city_level(param) and rx.search(f.get("descriptor") or ""):
                chosen.setdefault(param, []).append(f["id"])

    visit(facets, None)
    return chosen


def fetch_workday(params):
    t, n, site = params["tenant"], params["wd"], params["site"]
    host = f"https://{t}.wd{n}.myworkdayjobs.com"
    url = f"{host}/wday/cxs/{t}/{site}/jobs"
    headers = {"Origin": host, "Referer": f"{host}/en-US/{site}", "Accept-Language": "en-US"}
    facets = {}
    if params.get("places"):
        first = http_json(url, {"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""},
                          headers=headers)
        facets = workday_place_facets(first.get("facets") or [], params["places"])
        if not facets:
            return []  # the board has no office in those places today
        time.sleep(WORKDAY_PAUSE)
    out, seen = [], set()
    for term in params.get("terms") or [""]:
        offset, total = 0, None
        while total is None or offset < total:
            if offset:
                time.sleep(WORKDAY_PAUSE)
            page = http_json(url, {"appliedFacets": facets, "limit": 20, "offset": offset,
                                   "searchText": term}, headers=headers)
            if total is None:  # Workday only reports the total on the first page
                total = page.get("total", 0)
            rows = page.get("jobPostings") or []
            if not rows:
                break
            for row in rows:
                key = row.get("externalPath")
                if key and key not in seen:
                    seen.add(key)
                    out.append(row)
            offset += 20
    return out


def fetch_oracle(params):
    host, site = params["host"], params["site"]
    base = f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
    out, seen = [], set()
    for term in params.get("terms") or [""]:
        offset, total, limit = 0, None, 200
        while total is None or offset < total:
            finder = f"findReqs;siteNumber={site},limit={limit},offset={offset}," \
                     f"sortBy=POSTING_DATES_DESC"
            if term:
                finder += f",keyword={term}"
            query = urllib.parse.urlencode(
                {"onlyData": "true", "expand": "requisitionList.secondaryLocations",
                 "finder": finder}, safe=";,=")
            item = http_json(f"{base}?{query}")["items"][0]
            if total is None:
                total = item.get("TotalJobsCount", 0)
            rows = item.get("requisitionList") or []
            if not rows:
                break
            for row in rows:
                row.pop("ShortDescriptionStr", None)  # large text, not used
                if row.get("Id") not in seen:
                    seen.add(row.get("Id"))
                    out.append(row)
            offset += limit
    return out


def fetch_ultipro(params):
    url = params["base"] + "/JobBoardView/LoadSearchResults"
    out, seen, skip, top, total = [], set(), 0, 50, None
    while total is None or skip < total:
        body = {
            "opportunitySearch": {
                "Top": top, "Skip": skip, "QueryString": "",
                "OrderBy": [{"Value": "postedDateDesc", "PropertyName": "PostedDate",
                             "Ascending": False}],
                "Filters": [],
            },
            "matchCriteria": {"PreferredJobs": [], "Educations": [],
                              "LicenseAndCertifications": [], "Skills": [],
                              "hasNoLicenses": False, "SkippedSkills": []},
        }
        page = http_json(url, body)
        if total is None:
            total = page.get("totalCount", 0)
        rows = page.get("opportunities") or []
        if not rows:
            break
        for row in rows:
            if row.get("Id") not in seen:
                seen.add(row.get("Id"))
                out.append(row)
        skip += top
    return out


def fetch_jibe(params):
    host = params["host"]
    out, seen, page_no, total = [], set(), 1, None
    while total is None or len(seen) < total:
        page = http_json(f"https://{host}/api/jobs?page={page_no}&limit=100")
        if total is None:
            total = page.get("totalCount", 0)
        rows = page.get("jobs") or []
        if not rows:
            break
        for row in rows:
            data = row.get("data") or {}
            for big in ("description", "qualifications", "responsibilities"):
                data.pop(big, None)  # large HTML, not used
            key = data.get("req_id") or data.get("slug")
            if key not in seen:
                seen.add(key)
                out.append(row)
        page_no += 1
    return out


def fetch_greenhouse(params):
    """Greenhouse lists every posting in one response. content=true adds the departments
    (and the description, which is dropped here; the descriptions step fetches it)."""
    page = http_json(f"https://boards-api.greenhouse.io/v1/boards/{params['board']}/jobs?content=true")
    out = []
    for row in page.get("jobs") or []:
        out.append({
            "id": row.get("id"),
            "title": row.get("title"),
            "location": (row.get("location") or {}).get("name") or "",
            "departments": [d.get("name") for d in row.get("departments") or [] if d.get("name")],
            "first_published": row.get("first_published") or "",
            "updated_at": row.get("updated_at") or "",
            "absolute_url": row.get("absolute_url") or "",
        })
    return out


FETCHERS = {"workday": fetch_workday, "oracle": fetch_oracle,
            "ultipro": fetch_ultipro, "jibe": fetch_jibe, "greenhouse": fetch_greenhouse}


def fetch(source):
    """Return the postings a source's board lists right now."""
    return FETCHERS[source["ats"]](source["params"])


# ----------------------------------------------------------------------- convert

_POSTED_ON = re.compile(r"posted\s+(today|yesterday|(\d+)\+?\s+days?\s+ago)", re.I)


def workday_posted_date(text, run_date):
    """Workday gives a relative age. '30+ Days Ago' has no usable date."""
    m = _POSTED_ON.search(text or "")
    if not m or "+" in m.group(1):
        return ""
    word = m.group(1).lower()
    days = 0 if word == "today" else 1 if word == "yesterday" else int(m.group(2))
    return (run_date - timedelta(days=days)).isoformat()


def workday_primary_location(path, count):
    """A posting listed in several places only says '3 Locations', but its URL path
    starts with its primary location ('/job/McLean-VA/...', '/job/FL---Tampa/...').
    Return that place plus how many others there are, or 'Multiple locations'."""
    parts = path.split("/")
    place = parts[2] if len(parts) > 2 else ""
    place = " - ".join(piece.replace("-", " ").strip() for piece in place.split("---"))
    place = re.sub(r"\s+", " ", place).strip()
    if not place or place.lower() == "multiple locations":
        return "Multiple locations"
    return f"{place} (+{count - 1} more)" if count > 1 else place


def convert_workday(posting, params, run_date):
    path = posting["externalPath"]
    bullets = posting.get("bulletFields") or []
    source_id = bullets[0] if bullets else path.rsplit("_", 1)[-1]
    location = posting.get("locationsText") or ""
    many = re.fullmatch(r"(\d+) Locations?", location.strip())
    if many:
        location = workday_primary_location(path, int(many.group(1)))
    t, n, site = params["tenant"], params["wd"], params["site"]
    return {
        "source_id": source_id,
        "title": (posting.get("title") or "").strip(),
        "location": location.strip(),
        "department": "",
        "posted_date": workday_posted_date(posting.get("postedOn"), run_date),
        "url": f"https://{t}.wd{n}.myworkdayjobs.com/en-US/{site}{path}",
    }


def convert_oracle(posting, params, run_date):
    return {
        "source_id": str(posting["Id"]),
        "title": (posting.get("Title") or "").strip(),
        "location": (posting.get("PrimaryLocation") or "").strip(),
        "department": (posting.get("JobFamily") or posting.get("Department") or "").strip(),
        "posted_date": (posting.get("PostedDate") or "")[:10],
        "url": f"https://{params['host']}/hcmUI/CandidateExperience/en/sites/"
               f"{params['site']}/job/{posting['Id']}",
    }


def convert_ultipro(posting, params, run_date):
    places = []
    for loc in posting.get("Locations") or []:
        addr = loc.get("Address") or {}
        city = addr.get("City") or ""
        state = (addr.get("State") or {}).get("Code") or ""
        text = ", ".join(x for x in (city, state) if x) or loc.get("LocalizedDescription") or ""
        if text and text not in places:
            places.append(text)
    return {
        "source_id": posting["Id"],
        "title": (posting.get("Title") or "").strip(),
        "location": "; ".join(places),
        "department": (posting.get("JobCategoryName") or "").strip(),
        "posted_date": (posting.get("PostedDate") or "")[:10],
        "url": f"{params['base']}/OpportunityDetail?opportunityId={posting['Id']}",
    }


def convert_jibe(posting, params, run_date):
    data = posting.get("data") or posting
    cats = data.get("categories") or []
    department = data.get("department") or (cats[0].get("name") if cats else "") or ""
    location = data.get("full_location") or ", ".join(
        x for x in (data.get("city"), data.get("state")) if x)
    return {
        "source_id": str(data.get("req_id") or data["slug"]),
        "title": (data.get("title") or "").strip(),
        "location": (location or "").strip(),
        "department": department.strip(),
        "posted_date": (data.get("posted_date") or "")[:10],
        "url": f"https://{params['host']}/jobs/{data['slug']}",
    }


def convert_greenhouse(posting, params, run_date):
    depts = posting.get("departments") or []
    return {
        "source_id": str(posting["id"]),
        "title": (posting.get("title") or "").strip(),
        "location": (posting.get("location") or "").strip(),
        "department": (depts[0] if depts else "").strip(),
        "posted_date": (posting.get("first_published") or posting.get("updated_at") or "")[:10],
        "url": posting.get("absolute_url")
               or f"https://job-boards.greenhouse.io/{params['board']}/jobs/{posting['id']}",
    }


CONVERTERS = {"workday": convert_workday, "oracle": convert_oracle,
              "ultipro": convert_ultipro, "jibe": convert_jibe, "greenhouse": convert_greenhouse}


def convert(ats, posting, params, run_date):
    """Convert one raw posting to the common columns (see CONVERTED)."""
    return CONVERTERS[ats](posting, params, run_date)
