"""The title rule: decides whether a posting is "in my role".

The role is entry-level (new graduate) finance: FP&A and corporate finance, wealth and
asset management, banking (investment, corporate, commercial), capital markets, credit,
valuation and corporate development. Finance internships count too (the search includes
paid internships at strong employers); MBA-only programs do not.

A full-time title is in the role when ALL of these hold:
1. it names a role keyword (FP&A, financial analyst, wealth, investment banking, ...),
2. it carries a junior signal (analyst, associate, trainee, program, level I/II, ...),
3. it carries no senior signal (senior, principal, director, VP, manager, level III+ ...)
   and is not an engineering, MBA or otherwise excluded title.
An internship title is in the role when it is an internship (intern, summer analyst,
co-op) with a finance word in it, no senior signal and no excluded word.
"""
import re

ROLE = re.compile(
    r"fp\s*&\s*a|\bfpa\b|financial planning|planning (?:&|and) analysis"
    r"|financial analyst|finance analyst|finance associate|financial associate"
    r"|business finance|finance business partner|corporate finance|strategic finance"
    r"|financial reporting|treasury analyst|investment analyst|investment associate"
    r"|portfolio analyst|portfolio associate|research analyst|planning analyst"
    r"|wealth|financial advis[eo]r|financial planner|private client|private bank"
    r"|client associate|client service associate|relationship associate"
    r"|advisor associate|advisor development|\bstars analyst\b"
    r"|investment banking|corporate banking|commercial banking|capital markets"
    r"|credit analyst|credit associate|credit risk analyst|underwriting analyst"
    r"|valuation|corporate development|\bm\s*&\s*a\b|mergers|equity research"
    r"|private equity|asset management|sales (?:&|and) trading|leveraged finance"
    r"|finance (?:leadership|development|rotational)|financial (?:leadership|development)"
    r"|summer analyst",
    re.I,
)

JUNIOR = re.compile(
    r"\banalyst\b|\bassociate\b|\btrainee\b|\brotation(?:al)?\b|\bgraduate\b"
    r"|early career|entry[- ]level|\bjunior\b|\bjr\b|development program"
    r"|leadership program|\bstars\b|\blevel (?:1|2|i|ii)\b|\b(?:i|ii)\b$|advisor development",
    re.I,
)

SENIOR = re.compile(
    r"\bsenior\b|\bsr\b|\bprincipal\b|\bdirector\b|\bvp\b|\bsvp\b|\bavp\b|\bevp\b"
    r"|vice president|managing|\bhead\b|\blead\b|\bchief\b|\bstaff\b|executive"
    r"|\bmanager\b|\bmgr\b|\bsupervisor\b|\bpartner\b"
    r"|\blevel (?:3|4|5|6|iii|iv|v|vi)\b|\b(?:iii|iv)\b$",
    re.I,
)

EXCLUDE = re.compile(
    r"software|engineer|developer|data scientist|\bmba\b|\bphd\b|\bjd\b"
    r"|recruit|\bsales analyst\b|\bit analyst\b|security analyst|compliance|\bhr\b",
    re.I,
)

INTERN = re.compile(r"\bintern\b|\binterns\b|\binternship|\bsummer analyst\b|\bco-?op\b", re.I)

INTERN_FIELD = re.compile(
    r"financ|treasury|invest|wealth|bank|capital markets|credit|valuation|fp\s*&\s*a"
    r"|\bm\s*&\s*a\b|equity|portfolio|asset management|corporate development|\bstars\b"
    r"|summer analyst"  # what banks call their finance internships
    r"|lending|\bloans?\b|underwrit",
    re.I,
)

# internships in other fields, even at a bank ("Technology Summer Analyst", "HR Intern")
INTERN_NOT = re.compile(
    r"technology|\btech\b|cyber|security|application development|\bdata\b|\bai\b|analytics engineer"
    r"|human resources|internal audit|\blegal\b|marketing|investment sales|operations intern"
    r"|six sigma|procure",
    re.I,
)


def is_internship(title: str) -> bool:
    return bool(INTERN.search(title or ""))


def in_role(title: str) -> bool:
    """True when the title looks like an entry-level finance role or a finance internship."""
    t = (title or "").strip()
    if not t or SENIOR.search(t) or EXCLUDE.search(t):
        return False
    if INTERN.search(t):
        return bool(INTERN_FIELD.search(t)) and not INTERN_NOT.search(t)
    return bool(ROLE.search(t) and JUNIOR.search(t))
