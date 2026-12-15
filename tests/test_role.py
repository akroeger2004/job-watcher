import pytest

from jobwatcher.role import in_role, is_internship


@pytest.mark.parametrize(
    "title",
    [
        "Associate, FP&A Tech & Ops",
        "Associate, Financial Planning & Analysis - Private Markets",
        "Financial Planning & Analytics (FP&A) Analyst",
        "Finance (FP&A) Analyst - 12 month fixed-term contract",
        "Financial Analyst (Hybrid - NYC, Newark, NJ, Edgewood, NY)",
        "Wealth Associate",
        "Associate Wealth Advisor - Salal Credit Union",
        "Financial Advisor Development Program",
        "2027 STARs Analyst (Full Time)",
        "Investment Analyst/Associate, Secondaries",
        "Finance Analyst Level 2",
        "Financial Analyst II",
        "2027 Investment Banking Analyst Program",
        "Corporate Banking Associate",
        "Capital Markets Analyst",
        "Credit Analyst I",
        "Valuation Analyst",
        "Corporate Development Analyst",
        "Equity Research Associate",
        "Finance Leadership Development Program - Analyst",
        "Intern - Corporate Treasury",
        "2027 Finance Summer Internship - Early Careers",
        "2027 Summer Analyst (Internship)",
        "Summer 2027 Undergraduate Internship - Finance",
        "Credit Risk Analytics Intern - Summer 2027 - Irving, TX",
        "Valuations Intern, Summer 2027 - Dallas",
        "Commercial Lending Intern",
        "Credit Risk Analytics Intern - Summer 2027 - Irving, TX",
        "2027 Corporate Analyst Development Program - Summer Analyst",
    ],
)
def test_entry_level_finance_titles_and_finance_internships_match(title):
    assert in_role(title)


@pytest.mark.parametrize(
    "title",
    [
        "Sr. Finance Analyst-FinOps",
        "Sr Financial Analyst - Financial Reporting",
        "Senior Financial Analyst, GM Energy",
        "Lead Financial Analyst - FP&A",
        "Lead Portfolio Investment Analyst - Equities",
        "Principal Financial Analyst",
        "Manager, Financial Planning & Analysis - Capital One Auto",
        "Vice President, Portfolio Finance - GIP",
        "Associate Regional Consultant, Model Portfolios - US Wealth, AVP",
        "Financial Analyst, Level 3",
        "Finance Analyst Senior - Level 3",
        "Staff Financial Analyst Level 4",
        "Investment Analyst MBA Intern, Robinhood Ventures (Summer 2027)",
        "Software Engineer, Wealth Platform",
        "Finance Leadership Development Program - Internship (MBA)",
        "Summer 2027 Intern, Government Grants",
        "Technology Intern",
        "Technology, Application Development, Summer Analyst, Irving - USA, 2027",
        "Functions - Internal Audit, Summer Analyst, Dallas - USA, 2027",
        "2027 Human Resources Analyst Development Program - Summer Analyst",
        "Dallas Commercial Real Estate Investment Sales Intern",
        "Cybersecurity Intern",
        "Software Engineering Intern - Investment Platform",
        "Senior Capital Markets Analyst",
        "Investment Banking Vice President",
        "Wealth Management Director",
        "Wealth Advisor",
        "Claims Quality Improvement Analyst",
        "Packer Labor 1st shift",
        "",
        None,
    ],
)
def test_senior_unrelated_mba_and_non_finance_internship_titles_do_not_match(title):
    assert not in_role(title)


def test_rule_is_case_insensitive():
    assert in_role("FINANCIAL ANALYST")
    assert not in_role("SR FINANCIAL ANALYST")


def test_sr_with_period_is_senior():
    # the abbreviation followed by a period and a space must still be caught
    assert not in_role("Sr. Associate, Financial Analyst")


@pytest.mark.parametrize("title,expected", [
    ("Finance Intern", True), ("2027 Summer Analyst", True), ("Accounting Co-op", True),
    ("Internal Audit Analyst", False), ("International Wealth Associate", False), ("", False), (None, False),
])
def test_is_internship(title, expected):
    assert is_internship(title) is expected
