# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""The Comparative Fund Analysis: a PDF that compares two funds or ETFs, from any two countries.

  FundFacts   collects what is known about one fund, in the same form for each country
  Analysis    makes the sections of the document: the numbers, the tables and the sentences
  write       makes the PDF

The template `document.typ` has only the look. It gets the sections from here as plain data, and it draws them one
after the other. To add a section, write a method of `Analysis` that returns it, and add the method to `sections`.

This document is for readers in finance, so its words are those of asset managers. The other texts of the tool stay
simple. Each number is one of these:

  Reported   the source printed it
  Derived    the tool calculated it from reported numbers
  n.d.       not disclosed; the tool never guesses
"""

import calendar
import datetime
import hashlib
import importlib.resources
import json
import math
import pathlib
import re
import statistics

import anveshi
from anveshi import core
from anveshi import readers
from anveshi import sources

ND = "n.d."
MONTHS_OF_HISTORY = 60
YEARS_OF_HISTORY = 20
RISK_MONTHS = 36
MAX_JUMP = 2.0  # A NAV does not double or halve in one month. If it does, the units were split or joined.
ALLOTMENT = 10000
TITLE = "Comparative Fund Analysis"
MAX_SHORT_NAME = 18
COUNTRY_NAMES = {
    "AU": "Australia",
    "BE": "Belgium",
    "BM": "Bermuda",
    "BR": "Brazil",
    "CA": "Canada",
    "CH": "Switzerland",
    "CN": "China",
    "DE": "Germany",
    "DK": "Denmark",
    "ES": "Spain",
    "FI": "Finland",
    "FR": "France",
    "GB": "United Kingdom",
    "HK": "Hong Kong",
    "IE": "Ireland",
    "IL": "Israel",
    "IN": "India",
    "IT": "Italy",
    "JE": "Jersey",
    "JP": "Japan",
    "KR": "South Korea",
    "KY": "Cayman Islands",
    "LU": "Luxembourg",
    "MX": "Mexico",
    "NL": "Netherlands",
    "NO": "Norway",
    "PT": "Portugal",
    "SE": "Sweden",
    "SG": "Singapore",
    "TW": "Taiwan",
    "US": "United States",
    "ZA": "South Africa",
}


# -----------------------------------------------------------------------------
# Numbers and dates as text
# -----------------------------------------------------------------------------


def number(value, digits=2, mark=""):
    """Returns a number as text, for example "−0.16%". "n.d." if there is none."""
    if value is None:
        return ND
    text = f"{abs(value):,.{digits}f}{mark}"
    if round(value, digits) < 0:
        text = f"−{text}"
    return text


def percent(value, digits=2):
    """Returns a percentage as text."""
    return number(value, digits, "%")


def signed(value, digits=2, mark=""):
    """Returns a number with its sign, for example "+1.97"."""
    text = number(value, digits, mark)
    if value is not None and round(value, digits) > 0:
        text = f"+{text}"
    return text


def basis_points(value):
    """Returns a difference of percentages in basis points, for example "+139 bps"."""
    if value is None:
        return ND
    return signed(value * 100, 0, " bps")


def indian(value):
    """Returns an amount with the commas of India: 1,44,880."""
    digits = f"{round(value)}"
    if len(digits) <= 3:
        return digits
    start = digits[:-3]
    parts = [digits[-3:]]
    while start:
        parts.insert(0, start[-2:])
        start = start[:-2]
    return ",".join(parts)


def amount(value, currency):
    """Returns an amount of money, without its currency."""
    if currency == "INR":
        return indian(value)
    return f"{round(value):,}"


def long_date(date):
    """Returns 31 August 2026 for 2026-08-31."""
    found = datetime.date.fromisoformat(date)
    return f"{found.day} {found:%B %Y}"


def month_name(month):
    """Returns August 2026 for 2026-08."""
    return f"{calendar.month_name[int(month[5:7])]} {month[:4]}"


def before(month, count):
    """Returns the month that is some months before another one."""
    return core.add_months(month, -count)


def last_day(month):
    """Returns the last day of a month, as a date."""
    year, place = int(month[:4]), int(month[5:7])
    return datetime.date(year, place, calendar.monthrange(year, place)[1])


def place_in_time(month):
    """Returns a month as a number for a chart: the end of June 2026 is 2026.5."""
    return int(month[:4]) + int(month[5:7]) / 12


def plain(name):
    """Returns the name of a company without what it is by law."""
    name = re.sub(r"\s*\b(ltd\.?|limited)$", "", name.strip(), flags=re.I)
    return name.replace("It - ", "IT - ")


def _first(*values):
    """Returns the first value that is not empty."""
    for value in values:
        if value not in (None, ""):
            return value
    return None


# -----------------------------------------------------------------------------
# What is known about one fund
# -----------------------------------------------------------------------------


class FundFacts:
    """What is known about one fund. An attribute is None, "" or empty if no source has it.

    Attributes:
        portfolio: The holdings, from `core.Anveshi.get`.
        name: Name of the fund.
        short: A short name, for the tables.
        month: The month of the holdings, as YYYY-MM.
        currency: For example INR.
        levels: The NAV at the end of a month: {"2026-08": 108.66}. Only for a class that keeps its income.
        direct_levels: The same for the Direct plan of an Indian fund.
        reported: Returns that the fund house printed: {"fund": {...}, "direct": {...}, "benchmark": {...}}.
        reported_at: The date of these returns.
        risk: What the fund house printed about risk, with the words of `readers.LABELS`, as numbers.
        fees: [[name, per cent each year], ...].
        managers: One dict for each manager: name, since and years.
        sources: One dict for each source: title, detail and url.
    """

    def __init__(self, tool, portfolio, scheme, query=""):
        """Takes what the portfolio says. `collect` asks for the other facts."""
        self.tool = tool
        self.portfolio = portfolio
        self.scheme = scheme
        self.query = query
        self.name = portfolio["scheme"]
        self.short = core.short_name(self.name)
        self.country = portfolio.get("country") or core.INDIA
        self.house = portfolio.get("amc") or scheme.amc
        self.category = portfolio.get("category") or ""
        self.as_of = portfolio["as_of"]
        self.month = self.as_of[:7]
        self.currency = "INR"
        self.size = None  # In the currency. India: in crore.
        self.isin = ""
        self.benchmark = ""
        self.additional = ""
        self.start = ""
        self.minimum = ""
        self.exit_load = ""
        self.riskometer = ""
        self.plan = ""
        self.nav = None
        self.levels = {}
        self.direct_levels = {}
        self.period_returns = {}  # Returns that an authority gives: {"1y": 35.05}.
        self.reported = {}
        self.reported_at = ""
        self.risk = {}
        self.volatility = None  # [per cent, its period]
        self.tracking_error = None
        self.fees = []
        self.managers = []
        self.sources = []

    # Collecting.

    def collect(self, is_quick=False, documents=(), tell=None):
        """Asks all sources. A source that does not answer leaves its facts empty, and adds a note.

        Args:
            is_quick: True to leave out the NAV history, which can take some minutes the first time.
            documents: Factsheets, as `readers.FundDocument`.
            tell: Shows a message to the user.
        """
        self._add_portfolio_source()
        if self.country == core.INDIA:
            self._ask_amfi()
            if not is_quick:
                self._ask_nav_history(tell)
        else:
            self._ask_regulator()
        for document in documents:
            self._read_factsheet(document)
        if not self.isin and self.scheme.isins:
            self.isin = self.scheme.isins[0]

    def _note(self, what, problem):
        self.tool.notes.append(f"{self.name}: {what} is not in the document. Reason: {problem}.")

    def _add_portfolio_source(self):
        file = self.portfolio.get("file") or {}
        address = self.portfolio.get("source_url") or ""
        title = f"Portfolio disclosure, {self.portfolio.get('source') or self.house}"
        self.sources.append({
            "title": title,
            "url": address,
            "detail": f"Holdings as at {long_date(self.as_of)}",
            **file,
        })

    def _ask_regulator(self):
        """Gets the facts of a fund that is not from India."""
        country = self.tool.regulator_of(self.scheme)
        try:
            found = country.details(self.scheme, self.month)
        except (sources.RefusedError, readers.ParseError, KeyError, ValueError) as e:
            self._note("other data of the authority", e)
            found = {}
        self.tool.notes.extend(country.notes)
        country.notes.clear()
        self.currency = found.get("currency", "")
        if found.get("size"):
            self.size = found["size"] / 1_000_000
        self.isin = found.get("isin", "")
        self.benchmark = found.get("benchmark", "")
        self.fees = found.get("fees", [])
        self.period_returns = found.get("returns", {})
        self.volatility = found.get("volatility")
        self.tracking_error = found.get("tracking_error")
        self.levels = {date[:7]: nav for date, nav in found.get("navs", {}).items()}
        self.nav = self.levels.get(self.month)

    def _ask_amfi(self):
        """Gets the facts that AMFI publishes, and selects the plan."""
        plans = self.scheme.plans_for(self.query)
        regular = [plan for plan in plans if plan["plan"] == "Regular"]
        self.plans = regular or plans
        if self.plans:
            self.plan = self.plans[0]["plan"] or ""
            self.isin = self.plans[0]["isins"][0]
        notes = []
        facts = sources.AmfiFacts(self.tool.client, self.scheme, self.tool.today, notes)
        found = facts.published(plans)
        if notes:
            reason = notes[0].split("Reason: ", 1)[-1].rstrip(".")
            self._note("what AMFI says about the expense ratio, the size or the benchmark", reason)
        self.size = found["size"]
        self.benchmark = found["benchmark"]
        self.riskometer = found["risk"]
        if found["returns"]:
            self.reported = {
                "fund": found["returns"].get(self.plan or "Direct"),
                "benchmark": found["benchmark_returns"],
            }
            self.reported["direct"] = found["returns"].get("Direct")
            self.reported_at = found["report_date"]
        for plan in ("Regular", "Direct"):
            if found["expense_ratio"].get(plan):
                self.fees.append([f"Total Expense Ratio, {plan} Plan", found["expense_ratio"][plan]])
        if found["is_used"]:
            self.sources.append({"title": "Fund performance and expense ratios, AMFI", "url": sources.AMFI_SITE})

    def _ask_nav_history(self, tell):
        """Gets the NAV at the end of each month of the last years, and of each year before."""
        history = sources.NavHistory(self.tool.client, self.tool.store, tell)
        days = [last_day(before(self.month, count)) for count in range(MONTHS_OF_HISTORY + 1)]
        few_days = [last_day(before(self.month, 12 * years)) for years in (0, 1, 3, 5)]
        first_year = int(self.month[:4])
        for year in range(first_year, first_year - YEARS_OF_HISTORY, -1):
            for place in (3, 12):  # The financial year of India ends in March, and that of a calendar in December.
                day = datetime.date(year, place, 31)
                if day < days[-1]:
                    days.append(day)
        try:
            navs = history.of(self.scheme, days, few_days)
            self.levels = self._months_of(navs, self.plan)
            self.direct_levels = self._months_of(navs, "Direct")
            self.nav = self.levels.get(self.month)
        except sources.RefusedError as e:
            self._note("the performance from NAVs", e)
            return
        self.sources.append({"title": "NAV history, AMFI", "url": sources.AMFI_NAV_HISTORY})
        try:
            found = history.start_of(self.scheme)
            self.start = found["start"]
            if found["minimum"]:
                value = readers.number(found["minimum"])
                self.minimum = f"INR {found['minimum']}"
                if value is not None:
                    self.minimum = f"INR {indian(value)}"
        except sources.RefusedError:
            return

    def _months_of(self, navs, plan):
        """Returns the NAVs of one plan by month, newest part only if the units were split."""
        found = {}
        for item in self.scheme.plans:
            if item["option"] == "IDCW" or (plan and item["plan"] and item["plan"] != plan):
                continue
            for date, nav in navs.get(item["isins"][0], {}).items():
                found.setdefault(date[:7], nav)
        return without_splits(found)

    # Factsheets.

    def _read_factsheet(self, document):
        """Takes the facts of a factsheet, if it is about this fund."""
        found = document.read(self.name)
        if not found.get("facts") and "funds" in found:
            found = document.read(readers.plain_name(self.name))
        fund = found.get("fund") or ""
        if "facts" not in found or readers.loose_key(core.short_name(self.name)) not in readers.loose_key(fund):
            return
        values = {name: fact["value"] for name, fact in found["facts"].items()}
        self.benchmark = _first(values.get("Benchmark"), self.benchmark) or ""
        self.exit_load = values.get("Exit load", "")
        self.minimum = _first(self.minimum, values.get("Minimum investment")) or ""
        self.riskometer = _first(self.riskometer, values.get("Risk")) or ""
        started = readers.dates_in(values.get("Start date"))
        if started and not self.start:
            self.start = started[0].isoformat()
        for name in ("Standard deviation", "Beta", "Sharpe ratio", "Information ratio", "Tracking error"):
            value = _number_in(values.get(name))
            if value is not None:
                self.risk[name] = value
        turnover = _number_in(values.get("Portfolio turnover"))
        if turnover is not None:
            self.risk["Portfolio turnover"] = turnover
        self._add_size(values.get("Fund size"))
        self._add_expenses(values)
        self._add_reported_returns(found)
        managers = found["facts"].get("Fund manager")
        if managers:
            page = document.pages[managers["page"] - 1]
            self.managers = read_managers(managers["value"]) or find_managers(managers["value"], page.text)
        self._add_risk_free(document)
        date = found.get("date") or ""
        if date < before(self.month, 18):  # Then it is another date in the text, for example the start of the fund.
            date = ""
        self.reported_at = date
        file = readers.file_mark(document.name, document.data)
        detail = f"{found['pages']} page{_choose(found['pages'] > 1, 's', '')}"
        if date:
            detail = f"{detail}, {long_date(date)}"
        self.sources.append({"title": f"Factsheet of {fund}", "detail": detail, "url": "", **file})

    def _add_size(self, value):
        if self.size is not None or not value:
            return
        found = re.search(r"([\d,]+(?:\.\d+)?)\s*(?:cr|crore)", value, re.I)
        if found and self.currency == "INR":
            self.size = readers.number(found[1])

    def _add_expenses(self, values):
        """Takes the expense ratios. The base ratio has no taxes, so it must never be next to a total ratio."""
        for name, label in (("Base expense ratio", "Base Expense Ratio"), ("Expense ratio", "Total Expense Ratio")):
            for plan, words in (("Regular", r"regular|other"), ("Direct", r"direct")):
                found = re.search(rf"\b(?:{words})\b[^\d]{{0,25}}(\d+(?:\.\d+)?)\s*%", values.get(name, ""), re.I)
                row = f"{label}, {plan} Plan"
                if found and all(row != fee[0] for fee in self.fees):
                    self.fees.append([row, float(found[1])])

    def _add_reported_returns(self, found):
        if not found.get("returns"):
            return
        self.reported = {}
        for line in found["returns"]["lines"]:
            name = line["name"].lower()
            kind = "fund"
            is_own = readers.loose_key(core.short_name(self.name)) in readers.loose_key(name)
            if is_own and "direct" in name:
                kind = "direct"
            elif is_own:
                kind = "fund"
            elif re.search(r"additional|\bcrisil|t-bill|treasury", name):
                kind = "additional"
            elif re.search(r"\btri\b|index|nifty|sensex|\bbse\b|benchmark|s&p|msci", name):
                kind = "benchmark"
                if "benchmark" in self.reported:
                    kind = "additional"
            elif "direct" in name:
                kind = "direct"
            if kind not in self.reported:
                self.reported[kind] = line["values"]
                if kind == "additional":
                    self.additional = re.sub(r"\s*\(.*", "", line["name"])

    def _add_risk_free(self, document):
        text = " ".join(readers.text(page.text) for page in document.pages)
        found = re.search(r"risk[- ]free (?:rate|return)[^%]{0,160}?(\d+\.\d+)\s*%", text, re.I)
        if found:
            self.risk["Risk-free rate"] = float(found[1])

    # Answers.

    def size_text(self):
        """Returns the size of the fund with its currency."""
        if self.size is None:
            return ""
        if self.currency == "INR":
            return f"INR {indian(self.size)} crore"
        return f"{self.currency} {self.size:,.0f} million"

    def growth(self, years, levels=None):
        """Returns the return per year over some years until the month of the holdings, in per cent, or None."""
        levels = levels or self.levels
        return yearly_growth(levels, self.month, years)

    def monthly_returns(self, months=RISK_MONTHS, end=""):
        """Returns the returns of the last months by month, or an empty dict if one of them is not there."""
        end = end or self.month
        found = {}
        for count in range(months):
            month = before(end, count)
            now = self.levels.get(month)
            old = self.levels.get(before(month, 1))
            if not now or not old:
                return {}
            found[month] = now / old - 1
        return found


def without_splits(levels):
    """Returns the newest part of a history in which the units were not split or joined."""
    months = sorted(levels, reverse=True)
    kept = {}
    newer = None
    for month in months:
        if newer is not None:
            distance = place_in_time(newer) - place_in_time(month)
            limit = MAX_JUMP * (1 + distance)
            ratio = levels[newer] / levels[month]
            if ratio > limit or ratio < 1 / limit:
                break
        kept[month] = levels[month]
        newer = month
    return kept


def yearly_growth(levels, end, years):
    """Returns the growth per year, in per cent. None if one of the two NAVs is not there."""
    start = before(end, 12 * years)
    if not levels.get(end) or not levels.get(start):
        return None
    return 100 * ((levels[end] / levels[start]) ** (1 / years) - 1)


def sip(levels, end, years, instalment=ALLOTMENT):
    """Calculates a monthly investment: each month one instalment at the NAV of the end of the month.

    Returns:
        [invested, value, return per year in per cent], or None if a NAV is not there.
    """
    count = 12 * years
    units = 0.0
    for number_of_months in range(1, count + 1):
        nav = levels.get(before(end, number_of_months))
        if not nav:
            return None
        units += instalment / nav
    if not levels.get(end):
        return None
    value = units * levels[end]
    low, high = -0.9, 1.0  # The return per month that gives this value is between these two.
    for _ in range(80):
        middle = (low + high) / 2
        total = sum(instalment * (1 + middle) ** age for age in range(1, count + 1))
        if total > value:
            high = middle
        else:
            low = middle
    return [instalment * count, value, 100 * ((1 + low) ** 12 - 1)]


def drawdown(levels, months):
    """Returns the largest fall from a month-end to a later one, in per cent, or None if there are no NAVs."""
    values = [levels[month] for month in sorted(months) if month in levels]
    if not values:
        return None
    highest = values[0]
    deepest = 0.0
    for value in values:
        highest = max(highest, value)
        deepest = min(deepest, value / highest - 1)
    return 100 * deepest


def read_managers(value=""):
    """Reads the managers in a factsheet, for example "Ms. A Rao (Managing this fund since Feb 2026)"."""
    people = []
    name = r"(?:(?:Mr|Ms|Mrs|Dr|Shri|Smt)\.?\s+)?((?:[A-Z][\w.'’-]*\s?){2,4})"
    since = r"(?:(\d{1,2})[-/ ])?([A-Z][a-z]{2,8})[-,. ]+(\d{4})"
    for found in re.finditer(rf"{name}[^A-Z]{{0,6}}[^\d;]{{0,45}}?[Ss]ince:?\s+{since}", value):
        month = found[3][:3].lower()
        if month not in readers.MONTHS:
            continue
        rest = value[found.end() : found.end() + 70]
        years = re.search(r"(\d{1,2})\s+years", rest)
        person = re.sub(r"\s+(Managing|Managed|Manager)$", "", found[1].strip())
        manager = {"name": person, "since": f"{found[4]}-{readers.MONTHS.index(month) + 1:02}", "years": None}
        if years:
            manager["years"] = int(years[1])
        people.append(manager)
    return people


def find_managers(value="", page=""):
    """Returns the managers if their dates are not next to their names: then another column of the page has them."""
    text = readers.text(page)
    people = []
    for name in re.split(r",|&|/|\band\b", value):
        found = re.fullmatch(r"(?:(?:Mr|Ms|Mrs|Dr|Shri|Smt)\.?\s+)?((?:[A-Z][\w.'’-]*\s?){2,4})", name.strip())
        if found is None:
            continue
        person = {"name": found[1].strip(), "since": "", "years": None}
        for place in re.finditer(re.escape(person["name"]), text):
            near = read_managers(text[place.start() : place.end() + 120])
            if near and near[0]["name"] == person["name"]:
                person = near[0]
                break
        people.append(person)
    return people


def _number_in(value):
    """Returns the first number in a text, or None."""
    found = re.search(r"-?\d+(?:\.\d+)?", value or "")
    if found is None:
        return None
    return float(found[0])


# -----------------------------------------------------------------------------
# The sections
# -----------------------------------------------------------------------------


class Analysis:
    """Makes the sections of the document for two funds.

    Attributes:
        funds: Two `FundFacts`.
        result: The comparison of their holdings, from `core.Comparison`.
        month: The month of the performance: the last one for which both funds have holdings.
        references: The sources, in the order of their numbers in the document.
    """

    def __init__(self, funds, result, today):
        """Takes the two funds and the comparison.

        Args:
            funds: Two `FundFacts`.
            result: See `core.Comparison.result`.
            today: The date of the document.
        """
        self.funds = funds
        self.result = result
        self.today = today
        self.pair = result["pairs"][0]
        self.month = min(fund.month for fund in funds)
        self.is_one_currency = funds[0].currency == funds[1].currency
        self.is_one_country = funds[0].country == funds[1].country
        self.references = []
        self.marks = []
        for fund in funds:
            marks = []
            for source in fund.sources:
                if source not in self.references:
                    self.references.append(source)
                marks.append(f"[{self.references.index(source) + 1}]")
            self.marks.append(marks)
        self._set_short_names()
        self.has_returns = all(self._returns(fund) for fund in funds)
        self.years = self._yearly_returns()

    def _set_short_names(self):
        """Gives each fund a name that fits in a table: its fund house, if that is enough to tell them apart."""
        names = []
        for fund in self.funds:
            house = re.sub(r"\s+mutual fund.*$", "", fund.house, flags=re.I)
            starts = house and fund.name.lower().startswith(house.lower())
            names.append(fund.short)
            if starts:
                names[-1] = house
        if names[0].lower() == names[1].lower():
            names = core.short_names([fund.name for fund in self.funds])
        for fund, name in zip(self.funds, names, strict=True):
            fund.short = name
            if len(name) > MAX_SHORT_NAME:  # Keep whole words.
                fund.short = name[: MAX_SHORT_NAME + 1].rsplit(" ", 1)[0].strip(" -,")
        if self.funds[0].short.lower() == self.funds[1].short.lower():
            for place, fund in enumerate(self.funds, 1):
                fund.short = f"{fund.short} ({place})"

    def document(self):
        """Returns the document as plain data, for the template."""
        groups = [
            ["Overview", [self.summary, self.key_facts]],
            ["Performance", [self.performance, self.growth, self.each_year, self.sip_returns]],
            ["Risk, Cost and Management", [self.risk, self.expenses, self.management]],
            ["Portfolio Analysis", [self.concentration, self.overlap, self.common, self.different, self.industries]],
            ["Appendices", [self.limitations, self.data_sources, self.methodology, self.important]],
        ]
        parts = []
        for name, makers in groups:
            sections = []
            for make in makers:
                section = make()
                if section is not None:
                    sections.append(section)
            if sections:
                parts.append({"name": name, "sections": sections})
        parts = rounded(parts)
        text = json.dumps(parts, sort_keys=True)
        code = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8].upper()
        return {
            "title": TITLE,
            "names": [fund.name for fund in self.funds],
            "short": self._short(),
            "date": long_date(last_day(self.month).isoformat()),
            "code": f"ANV-{self.month}-{code}",
            "overlap": self.pair["overlap_pct"],
            "information": self._information(f"ANV-{self.month}-{code}"),
            "parts": parts,
        }

    # Small parts.

    def _short(self):
        return [fund.short for fund in self.funds]

    def _source(self, *kinds):
        """Returns the names and the numbers of the sources, for the line below a table.

        Args:
            *kinds: Only sources whose title has one of these words. None given: all.
        """
        parts = []
        for fund, marks in zip(self.funds, self.marks, strict=True):
            numbers = []
            for source, mark in zip(fund.sources, marks, strict=True):
                if not kinds or any(kind in source["title"] for kind in kinds):
                    numbers.append(mark)
            if numbers:
                parts.append(f"{fund.short} {', '.join(numbers)}")
        return f"{'; '.join(parts)}."

    def _rows(self, values):
        """Returns only the rows in which at least one fund has a value, with "n.d." for the other one."""
        rows = []
        for label, first, second, *more in values:
            if first in ("", None, ND) and second in ("", None, ND):
                continue
            rows.append([label, first or ND, second or ND, *more])
        return rows

    def _pair_of(self, get):
        """Returns one value for each fund."""
        return [get(fund) for fund in self.funds]

    def _information(self, code):
        rows = [["Document", TITLE]]
        for place, fund in enumerate(self.funds, 1):
            rows.append([f"Fund {place}", f"{fund.name} (“{fund.short}”), {fund.country}"])
        for fund in self.funds:
            rows.append([f"Holdings of {fund.short}", f"As at {long_date(fund.as_of)}"])
        plans = {fund.plan for fund in self.funds if fund.plan}
        if plans:
            rows.append(["Share class", f"{' and '.join(sorted(plans))} Plan, Growth Option, unless otherwise stated"])
        rows.append(["Reporting currency", " and ".join(dict.fromkeys(fund.currency for fund in self.funds))])
        rows.append(["Date of preparation", long_date(self.today.isoformat())])
        rows.append(["Document reference", code])
        rows.append(["Prepared with", f"Anveshi {anveshi.__version__}"])
        return rows

    def _returns(self, fund):
        """Returns the returns of a fund until the month of the document: {"1y": 3.4}."""
        found = {}
        for years in (1, 3, 5):
            value = yearly_growth(fund.levels, self.month, years)
            if value is None and fund.month == self.month:
                value = fund.period_returns.get(f"{years}y")
            if value is None and not fund.levels and fund.reported_at[:7] == self.month:
                value = (fund.reported.get("fund") or {}).get(f"{years}y")
            if value is not None:
                found[f"{years}y"] = value
        return found

    def _higher(self, values):
        """Returns the short name of the fund with the larger value."""
        if values[0] > values[1]:
            return self.funds[0].short
        return self.funds[1].short

    def _currency_note(self):
        if self.is_one_currency:
            return ""
        return (
            f"Returns are stated in {self.funds[0].currency} and {self.funds[1].currency} respectively. They are not"
            " adjusted for exchange rates and are not directly comparable."
        )

    # Overview.

    def summary(self):
        """Returns the section Executive Summary."""
        overlap = self.pair["overlap_pct"]
        finding = (
            f"Portfolio overlap is {percent(overlap, 1)} by weight."
            f" Number of common holdings: {self.pair['shared_count']}."
        )
        if self.has_returns and self.is_one_currency:
            finding = f"{self._performance_sentence()} {finding}"
        blocks = [{"kind": "tiles", "items": self._tiles()}, {"kind": "order", "text": " | ".join(self._short())}]
        rows = self._rows(self._key_metrics())
        blocks.append({
            "kind": "table",
            "head": ["Key metrics", *self._short()],
            "widths": ["1fr", "40mm", "40mm"],
            "right": [1, 2],
            "rows": rows,
        })
        blocks.append({"kind": "source", "from": self._source(), "notes": self._currency_note() or "See each section."})
        blocks.append({"kind": "findings", "items": self._findings()})
        return {
            "title": "Executive Summary",
            "finding": finding,
            "objective": "To summarise the principal findings on performance, risk, cost and portfolio composition.",
            "blocks": blocks,
        }

    def _performance_sentence(self):
        """Says which fund had the higher return, for the longest period and for one year."""
        first, second = self._pair_of(self._returns)
        common = [period for period in ("5y", "3y", "1y") if period in first and period in second]
        if not common:
            return ""
        words = {"1y": "the trailing twelve months", "3y": "three years", "5y": "five years"}
        winners = {}
        for period in common:
            winners.setdefault(self._higher([first[period], second[period]]), []).append(words[period])
        parts = []
        for name, periods in winners.items():
            parts.append(f"{name} over {_listed(periods)}")
        return f"The higher return was generated by {', and by '.join(parts)}."

    def _tiles(self):
        returns = self._pair_of(self._returns)
        tiles = []
        for period, name in (("5y", "5Y"), ("3y", "3Y"), ("1y", "1Y")):
            if not tiles and all(period in found for found in returns):
                pair = " | ".join(number(found[period]) for found in returns)
                tiles.append([f"Annualised return, {name}", pair, "% p.a., net of fees"])
        volatility = self._pair_of(self._volatility)
        if None not in volatility:
            tiles.append(["Standard deviation", " | ".join(number(item) for item in volatility), "% p.a., 36 months"])
        if self._fee_pair():
            label, first, second = self._fee_pair()
            tiles.append(["Expense ratio", f"{number(first)} | {number(second)}", label])
        count = self.pair["shared_count"]
        tiles.append(["Portfolio overlap", percent(self.pair["overlap_pct"], 1), f"Common holdings: {count}"])
        same = self.pair["same_industries_pct"]
        if len(tiles) < 4 and same is not None:
            tiles.append(["Industry overlap", percent(same, 1), "By weight"])
        top = [self._top(fund, 10) for fund in self.funds]
        if len(tiles) < 4:
            tiles.append(["Ten largest holdings", " | ".join(number(item, 1) for item in top), "% of net assets"])
        positions = [len(fund.portfolio["holdings"]) for fund in self.funds]
        if len(tiles) < 4:
            tiles.append(["Number of holdings", f"{positions[0]} | {positions[1]}", "Identified by ISIN"])
        return tiles[:4]

    def _volatility(self, fund):
        returns = fund.monthly_returns(RISK_MONTHS, self.month)
        if not returns:
            return None
        return 100 * statistics.stdev(returns.values()) * math.sqrt(12)

    def _fee_pair(self):
        """Returns the name and the two values of the first fee that both funds have."""
        known = dict(self.funds[1].fees)
        for name, value in self.funds[0].fees:
            if name in known:
                return [name, value, known[name]]
        return None

    def _key_metrics(self):
        rows = [["Country of registration", *self._pair_of(lambda fund: fund.country)]]
        rows.append(["Benchmark index", *self._pair_of(lambda fund: fund.benchmark[:60])])
        rows.append(["Net assets", *self._pair_of(lambda fund: fund.size_text())])
        returns = self._pair_of(self._returns)
        names = {"1y": "Return, 1 year", "3y": "Annualised return, 3 years", "5y": "Annualised return, 5 years"}
        for period, name in names.items():
            rows.append([name, *[percent(found.get(period)) for found in returns]])
        rows.append(["Standard deviation, 36 months", *[percent(self._volatility(fund)) for fund in self.funds]])
        for name in ("Sharpe ratio", "Beta"):
            rows.append([f"{name}, as reported", *[number(fund.risk.get(name)) for fund in self.funds]])
        for name, first, second in self._fee_rows():
            rows.append([name, first, second])
        rows.append(["Number of holdings", *[str(len(fund.portfolio["holdings"])) for fund in self.funds]])
        rows.append(["Weight of ten largest holdings", *[percent(self._top(fund, 10), 1) for fund in self.funds]])
        return rows

    def _findings(self):
        items = []
        returns = self._pair_of(self._returns)
        both = [period for period in ("5y", "3y", "1y") if period in returns[0] and period in returns[1]]
        if both and self.is_one_currency:
            gap = basis_points(abs(returns[0][both[0]] - returns[1][both[0]])).lstrip("+")
            years = {"1y": "one year", "3y": "three years", "5y": "five years"}[both[0]]
            name = self._higher([found[both[0]] for found in returns])
            items.append(["Performance", f"Over {years}, {name} generated the higher return, by {gap} per annum."])
        elif both:
            items.append(["Performance", self._currency_note()])
        volatility = self._pair_of(self._volatility)
        if None not in volatility:
            text = (
                f"The standard deviation of monthly returns was {percent(volatility[0])} and {percent(volatility[1])}"
            )
            correlation = self._correlation()
            if correlation is not None:
                text = f"{text}, and the correlation between the funds was {number(correlation)}"
            items.append(["Risk", f"{text}, over 36 months."])
        fees = self._fee_pair()
        if fees:
            gap = basis_points(abs(fees[1] - fees[2])).lstrip("+")
            lower = self._higher([-fees[1], -fees[2]])
            items.append(["Cost", f"{lower} has the lower ratio, by {gap} ({fees[0]})."])
        items.append(["Diversification", self._diversification()])
        return items

    def _diversification(self):
        overlap = self.pair["overlap_pct"]
        same = self.pair["same_industries_pct"]
        text = f"Common holdings represent {percent(overlap, 1)} of net assets"
        if same is not None:
            text = f"{text}, and industry overlap is {percent(same, 1)}"
        return f"{text}. The remainder represents exposure that is specific to one of the two funds."

    def key_facts(self):
        """Returns the section Key Facts."""
        first, second = self.funds
        values = [
            ["Fund house", *self._pair_of(lambda fund: fund.house)],
            ["Country of registration", *self._pair_of(lambda fund: fund.country)],
            ["Scheme classification", *self._pair_of(lambda fund: fund.category)],
            ["ISIN", *self._pair_of(lambda fund: fund.isin)],
            ["Symbol", *self._pair_of(lambda fund: ", ".join(fund.scheme.symbols[:4]))],
            ["Inception date", *self._pair_of(_start_text)],
            ["Benchmark index", *self._pair_of(lambda fund: fund.benchmark)],
            ["Additional benchmark", *self._pair_of(lambda fund: fund.additional)],
            ["Net assets", *self._pair_of(lambda fund: fund.size_text())],
            ["NAV per unit", *self._pair_of(_nav_text)],
            ["Minimum investment", *self._pair_of(lambda fund: fund.minimum[:120])],
            ["Exit load", *self._pair_of(lambda fund: fund.exit_load[:160])],
            ["Riskometer", *self._pair_of(lambda fund: fund.riskometer)],
            ["Reporting currency", *self._pair_of(lambda fund: fund.currency)],
            ["Holdings as at", *self._pair_of(lambda fund: long_date(fund.as_of))],
        ]
        finding = f"{first.name} is registered in {first.country} and {second.name} in {second.country}."
        if self.is_one_country:
            finding = f"Both funds are registered in {first.country}."
            if first.category and first.category == second.category:
                finding = f"{finding} They share the classification {first.category}."
        if first.benchmark and second.benchmark:
            same = first.benchmark.lower() == second.benchmark.lower()
            finding = f"{finding} {_choose(same, 'The benchmark index is the same.', 'The benchmark indices differ.')}"
        words = [
            [
                "Net asset value (NAV) per unit",
                "the value of assets less liabilities, divided by the units outstanding.",
            ],
            ["Benchmark index", "the index against which the performance of a fund is measured."],
        ]
        if any(fund.exit_load for fund in self.funds):
            words.append(["Exit load", "a charge deducted from redemption proceeds within a specified holding period."])
        if any(fund.riskometer for fund in self.funds):
            words.append(["Riskometer", "the risk classification prescribed by SEBI, from Low to Very High."])
        return {
            "title": "Key Facts",
            "finding": finding,
            "objective": "To establish the comparability of the two funds.",
            "blocks": [
                {
                    "kind": "table",
                    "head": ["", first.name, second.name],
                    "widths": ["42mm", "1fr", "1fr"],
                    "right": [],
                    "rows": self._rows(values),
                },
                {"kind": "source", "from": self._source(), "notes": "Reported."},
                {"kind": "words", "title": "Definitions", "items": words},
            ],
        }

    # Performance.

    def performance(self):
        """Returns the section Annualised Performance, or None if no source has returns."""
        returns = self._pair_of(self._returns)
        blocks = []
        if any(returns):
            blocks.extend(self._performance_blocks(returns))
        reported = [self._reported_table(fund) for fund in self.funds if fund.reported.get("fund")]
        if reported:
            notes = "Reported; active return is derived. Index returns do not reflect fees or transaction costs."
            blocks.extend(reported)
            blocks.append({"kind": "source", "from": self._source("Factsheet", "AMFI"), "notes": notes})
        if not blocks:
            return None
        finding = self._currency_note()
        if self.is_one_currency:
            finding = self._performance_sentence()
        sentences = [finding, *[self._benchmark_sentence(fund) for fund in self.funds]]
        finding = " ".join(sentence for sentence in sentences if sentence)
        if not finding:
            finding = "Returns are available for one of the two funds only."
        return {
            "title": "Annualised Performance",
            "finding": finding,
            "objective": "To assess absolute and benchmark-relative returns over standard reporting periods.",
            "blocks": blocks,
        }

    def _benchmark_sentence(self, fund):
        """Says in which periods a fund was above its benchmark, from the returns that its fund house printed."""
        own = fund.reported.get("fund") or {}
        benchmark = fund.reported.get("benchmark") or {}
        names = {"1y": "one year", "3y": "three years", "5y": "five years", "start": "the period since inception"}
        above = [name for period, name in names.items() if own.get(period, 0) > benchmark.get(period, math.inf)]
        known = [name for period, name in names.items() if period in own and period in benchmark]
        if not known:
            return ""
        if not above:
            return f"{fund.short} did not outperform its benchmark index in any reported period."
        return f"{fund.short} outperformed its benchmark index over {_listed(above)}."

    def _performance_blocks(self, returns):
        names = {"1y": "1 year", "3y": "3 years p.a.", "5y": "5 years p.a."}
        periods = [period for period in names if period in returns[0] or period in returns[1]]
        groups = []
        for period in periods:
            groups.append([names[period], [found.get(period) for found in returns]])
        rows = []
        for fund, found in zip(self.funds, returns, strict=True):
            plan = ""
            if fund.plan:
                plan = f", {fund.plan} Plan"
            rows.append([f"{fund.short}{plan}", *[number(found.get(period)) for period in periods]])
            if fund.plan != "Direct" and fund.direct_levels:
                direct = [yearly_growth(fund.direct_levels, self.month, int(period[0])) for period in periods]
                rows.append([f"{fund.short}, Direct Plan", *[number(value) for value in direct]])
        end = long_date(last_day(self.month).isoformat())
        blocks = []
        if all(returns):
            blocks.append({
                "kind": "columns",
                "title": "Return, net of fees",
                "unit": f"%; to {end}; annualised for periods exceeding one year",
                "legend": self._legend(),
                "groups": groups,
                "height": 50,
                "digits": 2,
                "gap": 0.5,
            })
        return [
            *blocks,
            {
                "kind": "table",
                "head": [f"Performance to {end} (%)", *[names[period] for period in periods]],
                "widths": ["1fr", *["28mm" for _ in periods]],
                "right": list(range(1, len(periods) + 1)),
                "rows": rows,
            },
            {
                "kind": "source",
                "from": self._source("NAV", "Portfolio", "SEC"),
                "notes": f"Derived from reported unit values or periodic returns. {self._currency_note()}".strip(),
            },
        ]

    def _reported_table(self, fund):
        """Returns the table with the returns that the fund house or AMFI printed, next to the benchmark."""
        names = {"1y": "1 year", "3y": "3 years p.a.", "5y": "5 years p.a.", "start": "Since inception p.a."}
        periods = [period for period in names if period in fund.reported["fund"]]
        labels = {
            "fund": f"{fund.short}{_choose(fund.plan, f', {fund.plan} Plan', '')}",
            "direct": f"{fund.short}, Direct Plan",
            "benchmark": f"{fund.benchmark or 'Benchmark index'} (benchmark)",
            "additional": f"{fund.additional or 'Additional benchmark'} (additional benchmark)",
        }
        rows = []
        for kind, label in labels.items():
            values = fund.reported.get(kind) or {}
            if kind == "direct" and fund.plan == "Direct":
                continue
            if values:
                rows.append([label[:64], *[number(values.get(period)) for period in periods]])
        benchmark = fund.reported.get("benchmark") or {}
        if benchmark:
            active = []
            for period in periods:
                value = None
                if period in benchmark:
                    value = fund.reported["fund"][period] - benchmark[period]
                active.append(basis_points(value))
            rows.append(["Active return", *active])
        return {
            "kind": "table",
            "title": f"{fund.name}: reported performance",
            "unit": _reported_unit(fund),
            "head": ["", *[names[period] for period in periods]],
            "widths": ["1fr", *["31mm" for _ in periods]],
            "right": list(range(1, len(periods) + 1)),
            "rows": rows,
            "total": bool(benchmark),
        }

    def _legend(self):
        return [["ink", self.funds[0].short], ["gold", self.funds[1].short]]

    def _common_months(self):
        """Returns the months for which both funds have a NAV, oldest first."""
        first, second = self._pair_of(lambda fund: set(fund.levels))
        return sorted(month for month in first & second if month <= self.month)

    def growth(self):
        """Returns the section Growth of a Hypothetical Investment, or None if the history is too short."""
        months = self._common_months()
        ends = [month for month in months if month[5:] == self._year_end()]
        if len(ends) < 3 or months[-1] != self.month:
            return None
        points = [*ends]
        if points[-1] != self.month:
            points.append(self.month)
        start = points[0]
        finals = []
        series = []
        for fund, colour in zip(self.funds, ("ink", "gold"), strict=True):
            values = []
            for month in points:
                values.append([place_in_time(month), ALLOTMENT * fund.levels[month] / fund.levels[start]])
            finals.append(values[-1][1])
            series.append([fund.short, colour, values, amount(values[-1][1], fund.currency)])
        years = place_in_time(self.month) - place_in_time(start)
        rates = [100 * ((value / ALLOTMENT) ** (1 / years) - 1) for value in finals]
        texts = [
            f"{fund.currency} {amount(value, fund.currency)}" for fund, value in zip(self.funds, finals, strict=True)
        ]
        blocks = [
            _lines(
                "Growth of a hypothetical 10,000",
                f"{self._currencies()}; {month_name(start)} to {month_name(self.month)}; annual observations",
                series,
                self.funds[0].currency == "INR" and self.is_one_currency,
            ),
            {
                "kind": "source",
                "from": self._source("NAV", "Portfolio"),
                "notes": "Derived from reported unit values. The base date is the first year-end for which both funds"
                f" have a value. Annualised growth: {percent(rates[0])} and {percent(rates[1])}."
                f" {self._currency_note()}".strip(),
            },
        ]
        blocks.extend(self._recent_trend(months))
        return {
            "title": "Growth of a Hypothetical Investment",
            "finding": f"An investment of 10,000 in {month_name(start)} would have grown to {texts[0]} in"
            f" {self.funds[0].short} and to {texts[1]} in {self.funds[1].short}.",
            "objective": "To present long-term capital growth from a common base date, and the recent trend.",
            "blocks": blocks,
        }

    def _currencies(self):
        return " and ".join(dict.fromkeys(fund.currency for fund in self.funds))

    def _year_end(self):
        """Returns the last month of a year: March for two Indian funds, December for others."""
        if all(fund.country == core.INDIA for fund in self.funds):
            return "03"
        return "12"

    def _recent_trend(self, months):
        """Returns the chart of the last five years, if both funds have a NAV for each month."""
        recent = [before(self.month, count) for count in range(MONTHS_OF_HISTORY, -1, -1)]
        recent = [month for month in recent if month in months]
        if len(recent) < 13:
            return []
        series = []
        text = []
        for fund, colour in zip(self.funds, ("ink", "gold"), strict=True):
            values = {month: 100 * fund.levels[month] / fund.levels[recent[0]] for month in recent}
            last = values[self.month]
            highest = max(values, key=values.get)
            series.append([
                fund.short,
                colour,
                [[place_in_time(month), value] for month, value in values.items()],
                number(last, 0),
            ])
            fall = 100 * (1 - last / values[highest])
            sentence = f"{fund.short} recorded its highest month-end value at the reporting date."
            if highest != self.month:
                sentence = (
                    f"{fund.short} recorded its highest month-end value in {month_name(highest)}; the value at the"
                    f" reporting date was {percent(fall, 1)} below it."
                )
            text.append(sentence)
        return [
            _lines("Indexed unit value", f"{month_name(recent[0])} = 100; month-end observations", series),
            {"kind": "source", "from": self._source("NAV", "Portfolio"), "notes": "Rebased from reported unit values."},
            {"kind": "text", "title": "Commentary", "text": " ".join(text)},
        ]

    def _yearly_returns(self):
        """Returns the return of each year that both funds have, oldest first: [[name, first, second], ...]."""
        end = self._year_end()
        rows = []
        for year in range(int(self.month[:4]) - YEARS_OF_HISTORY, int(self.month[:4]) + 1):
            month = f"{year}-{end}"
            if month > self.month:
                break
            values = [yearly_growth(fund.levels, month, 1) for fund in self.funds]
            name = str(year)
            if end == "03":
                name = f"FY{(year - 1) % 100:02}-{year % 100:02}"
            if None not in values:
                rows.append([name, *values])
        return rows

    def each_year(self):
        """Returns the section Financial Year Performance or Calendar Year Performance, or None."""
        if len(self.years) < 3:
            return None
        kind = {"03": "Financial", "12": "Calendar"}[self._year_end()]
        ahead = [row for row in self.years if row[1] > row[2]]
        count = len(self.years)
        finding = f"The analysis covers {count} complete years. {self._currency_note()}"
        if self.is_one_currency:
            finding = (
                f"{self.funds[0].short} outperformed {self.funds[1].short} in {len(ahead)} of {count}"
                f" {kind.lower()} years."
            )
        groups = [[name, [first, second]] for name, first, second in self.years]
        parts = [groups]
        if count > 10:
            middle = math.ceil(count / 2)
            parts = [groups[:middle], groups[middle:]]
        blocks = []
        for place, part in enumerate(parts):
            chart = {"kind": "columns", "groups": part, "height": 54, "digits": 1, "gap": 0.24}
            if place == 0:
                unit = {"03": "%; April to March", "12": "%; January to December"}[self._year_end()]
                chart.update(title=f"Return by {kind.lower()} year", unit=unit, legend=self._legend())
            blocks.append(chart)
        notes = "Derived from the last reported unit value of each year."
        if len(parts) > 1:
            notes = f"{notes} The vertical scales of the two panels differ."
        blocks.append({"kind": "source", "from": self._source("NAV", "Portfolio"), "notes": notes})
        blocks.append({
            "kind": "table",
            "head": [f"Distribution of annual returns, {count} years", *self._short()],
            "widths": ["1fr", "40mm", "40mm"],
            "right": [1, 2],
            "rows": self._distribution(),
        })
        return {
            "title": f"{kind} Year Performance",
            "finding": finding,
            "objective": "To evaluate the consistency of returns and the dispersion of outcomes across market cycles.",
            "blocks": blocks,
        }

    def _distribution(self):
        columns = []
        for place in (1, 2):
            values = {row[0]: row[place] for row in self.years}
            best = max(values, key=values.get)
            worst = min(values, key=values.get)
            columns.append([
                f"{percent(values[best], 1)} ({best})",
                f"{percent(values[worst], 1)} ({worst})",
                percent(statistics.median(values.values()), 1),
                str(len([value for value in values.values() if value < 0])),
            ])
        labels = ["Maximum", "Minimum", "Median", "Years with a negative return"]
        return [list(row) for row in zip(labels, *columns, strict=True)]

    def sip_returns(self):
        """Returns the section Systematic Investment Performance, or None without a NAV for each month."""
        found = []
        for years in (1, 3, 5):
            pair = [sip(fund.levels, self.month, years) for fund in self.funds]
            if None not in pair:
                found.append([f"{years} year{_choose(years > 1, 's', '')}", *pair])
        if not found:
            return None
        rows = []
        for name, first, second in found:
            cells = [name, amount(first[0], self.funds[0].currency)]
            for fund, item in zip(self.funds, (first, second), strict=True):
                cells.extend([amount(item[1], fund.currency), number(item[2])])
            rows.append(cells)
        name, first, second = found[-1]
        values = [amount(item[1], fund.currency) for fund, item in zip(self.funds, (first, second), strict=True)]
        return {
            "title": "Systematic Investment Performance",
            "finding": f"Monthly investments of 10,000 over {name}, {rows[-1][1]} in aggregate, had a market value of"
            f" {values[0]} in {self.funds[0].short} and {values[1]} in {self.funds[1].short}.",
            "objective": "To assess money-weighted returns under periodic investment.",
            "blocks": [
                {
                    "kind": "columns",
                    "title": "Return on periodic investment (XIRR)",
                    "unit": "% p.a.",
                    "legend": self._legend(),
                    "groups": [[name, [first[2], second[2]]] for name, first, second in found],
                    "height": 50,
                    "digits": 2,
                    "gap": 0.5,
                },
                {
                    "kind": "table",
                    "title": "Market value and return",
                    "unit": f"Monthly instalment of 10,000; values in {self._currencies()}; returns in % p.a.",
                    "head": ["Period", "Invested", self.funds[0].short, "XIRR", self.funds[1].short, "XIRR"],
                    "widths": ["24mm", "1fr", "1fr", "20mm", "1fr", "20mm"],
                    "right": [1, 2, 3, 4, 5],
                    "rows": rows,
                },
                {
                    "kind": "source",
                    "from": self._source("NAV", "Portfolio"),
                    "notes": "Derived. Each instalment is invested at the last unit value of a month, and the holding"
                    f" is valued at the reporting date. {self._currency_note()}".strip(),
                },
                {
                    "kind": "words",
                    "title": "Definitions",
                    "items": [
                        [
                            "Extended internal rate of return (XIRR)",
                            "the annualised discount rate at which the present value of all dated cash flows equals"
                            " zero. It is a money-weighted measure.",
                        ]
                    ],
                },
            ],
        }

    # Risk, cost and management.

    def _correlation(self):
        """Returns the correlation of the monthly returns of the two funds, or None."""
        first, second = self._pair_of(lambda fund: fund.monthly_returns(RISK_MONTHS, self.month))
        if not first or not second:
            return None
        if statistics.stdev(first.values()) == 0 or statistics.stdev(second.values()) == 0:
            return None
        return statistics.correlation(list(first.values()), list(second.values()))

    def risk(self):
        """Returns the section Risk Statistics and Risk-Adjusted Performance, or None if there is nothing."""
        rows = [*self._derived_risk(), *self._reported_risk()]
        rows = [row for row in rows if row[1] != ND or row[2] != ND]
        if not rows:
            return None
        volatility = self._pair_of(self._volatility)
        finding = "The sources disclose the following measures of risk. Their reference periods may differ."
        if None not in volatility:
            finding = (
                f"Annualised volatility over 36 months was {percent(volatility[0])} for {self.funds[0].short} and"
                f" {percent(volatility[1])} for {self.funds[1].short}."
            )
        correlation = self._correlation()
        if correlation is not None:
            finding = f"{finding} The correlation of monthly returns was {number(correlation)}."
        blocks = [
            {"kind": "measures", "head": ["Measure", *self._short(), "Basis"], "rows": rows},
            {
                "kind": "source",
                "from": self._source(),
                "notes": f"Derived measures use 36 month-end values to {month_name(self.month)}. Reported measures use"
                " the benchmark, the period and the risk-free rate of each source and are not strictly comparable."
                f" {self._currency_note()}".strip(),
            },
        ]
        returns = [yearly_growth(fund.levels, self.month, 3) for fund in self.funds]
        if None not in volatility and None not in returns and self.is_one_currency:
            points = [[fund.short, x, y] for fund, x, y in zip(self.funds, volatility, returns, strict=True)]
            blocks.append({
                "kind": "scatter",
                "title": "Risk and return profile",
                "unit": "Three years; annualised return and standard deviation, %",
                "points": points,
            })
            blocks.append({"kind": "source", "from": self._source("NAV"), "notes": "Derived. The axes are truncated."})
        return {
            "title": "Risk Statistics and Risk-Adjusted Performance",
            "finding": finding,
            "objective": "To evaluate returns in relation to total, systematic and active risk.",
            "blocks": blocks,
        }

    def _derived_risk(self):
        """Returns the measures that come from the month-end NAVs."""
        months = [before(self.month, count) for count in range(RISK_MONTHS + 1)]
        columns = []
        for fund in self.funds:
            returns = fund.monthly_returns(RISK_MONTHS, self.month)
            if not returns:
                columns.append([ND] * 5)
                continue
            volatility = self._volatility(fund)
            growth = yearly_growth(fund.levels, self.month, 3)
            ratio = None
            if volatility:
                ratio = growth / volatility
            positive = [value for value in returns.values() if value > 0]
            columns.append([
                percent(volatility),
                number(ratio),
                percent(drawdown(fund.levels, months)),
                percent(100 * min(returns.values())),
                percent(100 * len(positive) / len(returns), 0),
            ])
        names = [
            ["Standard deviation", "Dispersion of monthly returns around their mean, annualised; total volatility."],
            ["Return per unit of risk", "Annualised return divided by standard deviation."],
            ["Maximum drawdown", "Largest decline from a month-end peak to a later month-end."],
            ["Weakest month", "Lowest return of a single month."],
            ["Share of positive months", "Months with a positive return, in relation to all months."],
        ]
        return [[name, first, second, "Derived"] for name, first, second in zip(names, *columns, strict=True)]

    def _reported_risk(self):
        """Returns the measures that a fund house or an authority printed, and those that follow from them."""
        definitions = {
            "Standard deviation": "Dispersion of periodic returns around their mean, as reported.",
            "Beta": "Sensitivity of the fund's returns to movements in its benchmark index.",
            "Sharpe ratio": "Excess return over the risk-free rate per unit of total volatility.",
            "Information ratio": "Active return per unit of tracking error.",
            "Tracking error": "Standard deviation of the difference between fund and benchmark returns.",
            "Portfolio turnover": "Trading activity in relation to average net assets.",
        }
        rows = []
        for name, meaning in definitions.items():
            values = []
            for fund in self.funds:
                own = {"Standard deviation": fund.volatility, "Tracking error": fund.tracking_error}.get(name)
                value = ND
                if name in fund.risk:
                    mark = {"Standard deviation": "%", "Tracking error": "%"}.get(name, "")
                    value = number(fund.risk[name], 2, mark)
                elif own:
                    value = f"{percent(own[0])} ({own[1]})"
                values.append(value)
            label = name
            if name == "Standard deviation":
                label = "Standard deviation, as reported"
            rows.append([[label, meaning], *values, "Reported"])
        alphas = self._pair_of(self._alpha)
        treynors = self._pair_of(self._treynor)
        rows.append([
            ["Jensen's alpha", "Annualised return in excess of that implied by the capital asset pricing model."],
            *[signed(value, 2, "%") for value in alphas],
            "Derived",
        ])
        rows.append([
            ["Treynor ratio", "Excess return over the risk-free rate per unit of systematic risk (beta)."],
            *[number(value) for value in treynors],
            "Derived",
        ])
        return rows

    def _model(self, fund):
        """Returns the 3-year return, that of the benchmark, the risk-free rate and beta, all from the factsheet."""
        values = [
            (fund.reported.get("fund") or {}).get("3y"),
            (fund.reported.get("benchmark") or {}).get("3y"),
            fund.risk.get("Risk-free rate"),
            fund.risk.get("Beta"),
        ]
        if None in values or not values[3]:
            return None
        return values

    def _alpha(self, fund):
        found = self._model(fund)
        if found is None:
            return None
        fund_return, benchmark, risk_free, beta = found
        return fund_return - (risk_free + beta * (benchmark - risk_free))

    def _treynor(self, fund):
        found = self._model(fund)
        if found is None:
            return None
        return (found[0] - found[2]) / found[3]

    def _fee_rows(self):
        """Returns one row for each kind of fee, with "n.d." if a fund does not have it."""
        names = []
        for fund in self.funds:
            for name, _ in fund.fees[:6]:
                if name not in names:
                    names.append(name)
        rows = []
        for name in names:
            rows.append([name, *[percent(dict(fund.fees).get(name)) for fund in self.funds]])
        return rows

    def expenses(self):
        """Returns the section Fees and Expenses, or None if no source has a fee."""
        rows = self._fee_rows()
        if not rows:
            return None
        pair = self._fee_pair()
        finding = "The two sources disclose different measures of cost, which are not directly comparable."
        if pair:
            lower = self._higher([-pair[1], -pair[2]])
            finding = f"{lower} has the lower ratio on a like-for-like basis ({pair[0]})."
        elif any(not fund.fees for fund in self.funds):
            finding = "Expense ratios are disclosed for one of the two funds only."
        blocks = []
        common = [row for row in rows if ND not in row]
        if common:
            groups = []
            for name, *_ in common:
                groups.append([name, [dict(fund.fees)[name] for fund in self.funds]])
            blocks.append({
                "kind": "columns",
                "title": "Recurring expenses",
                "unit": "% of average net assets p.a.",
                "legend": self._legend(),
                "groups": groups,
                "height": 44,
                "digits": 2,
                "gap": 0.6,
            })
        blocks.append({
            "kind": "table",
            "head": ["Expense ratio (% p.a.)", *self._short()],
            "widths": ["1fr", "40mm", "40mm"],
            "right": [1, 2],
            "rows": rows,
        })
        blocks.append({
            "kind": "source",
            "from": self._source(),
            "notes": "Reported. A base expense ratio, a management fee and a total expense ratio include different"
            " charges and must not be compared with one another.",
        })
        blocks.extend(self._plan_cost())
        blocks.append({"kind": "words", "title": "Definitions", "items": self._fee_words(rows)})
        return {
            "title": "Fees and Expenses",
            "finding": finding,
            "objective": "To compare recurring charges and their effect on terminal value.",
            "blocks": blocks,
        }

    def _plan_cost(self):
        """Returns the table with the difference between the Regular and the Direct plan over some years."""
        rows = []
        for years in (5, 3, 1):
            for fund in self.funds:
                regular = yearly_growth(fund.levels, self.month, years)
                direct = yearly_growth(fund.direct_levels, self.month, years)
                if fund.plan != "Regular" or regular is None or direct is None:
                    continue
                values = [100_000 * (1 + rate / 100) ** years for rate in (regular, direct)]
                rows.append([
                    fund.short,
                    *[amount(value, fund.currency) for value in values],
                    indian(values[1] - values[0]),
                ])
            if rows:
                head = [f"Terminal value of INR 1,00,000 after {years} year{_choose(years > 1, 's', '')}"]
                return [
                    {
                        "kind": "table",
                        "head": [*head, "Regular Plan", "Direct Plan", "Difference"],
                        "widths": ["1fr", "30mm", "30mm", "30mm"],
                        "right": [1, 2, 3],
                        "rows": rows,
                    },
                    {"kind": "source", "from": self._source("NAV"), "notes": "Derived from reported unit values."},
                ]
        return []

    def _fee_words(self, rows):
        known = {
            "Base Expense Ratio": "recurring scheme expenses, excluding statutory levies.",
            "Total Expense Ratio": "aggregate recurring expenses charged to the scheme.",
            "Total expense ratio": "the sum of the ratios reported for the last four quarters.",
            "Management fee": "the fixed annual charge of the fund manager.",
            "Regular Plan": "units distributed through an intermediary, whose commission is borne by the scheme.",
            "Direct Plan": "units subscribed directly with the fund house. The underlying portfolio is the same.",
        }
        text = " ".join(row[0] for row in rows)
        return [[word, meaning] for word, meaning in known.items() if word in text]

    def management(self):
        """Returns the section Portfolio Management, or None if no factsheet names a manager."""
        if not any(fund.managers for fund in self.funds):
            return None
        people = []
        rows = []
        for fund, colour in zip(self.funds, ("ink", "gold"), strict=True):
            for person in fund.managers:
                since = ND
                if person["since"]:
                    since = month_name(person["since"])
                    people.append([fund.short, colour, person["name"], place_in_time(person["since"])])
                years = ND
                if person["years"] is not None:
                    years = f"{person['years']} years"
                rows.append([person["name"], fund.short, since, years])
        parts = []
        for fund in self.funds:
            if fund.managers:
                latest = max(person["since"] for person in fund.managers)
                count = len(fund.managers)
                text = (
                    f"{fund.short} has {_choose(count > 1, f'{count} named portfolio managers', 'one named manager')}"
                )
                if latest and count > 1:
                    text = f"{text}; the most recent appointment dates from {month_name(latest)}"
                elif latest:
                    text = f"{text}, appointed in {month_name(latest)}"
                parts.append(f"{text}.")
        blocks = []
        if people:
            blocks.append({
                "kind": "tenure",
                "title": "Portfolio manager tenure",
                "unit": f"To {month_name(self.month)}",
                "people": people,
                "end": place_in_time(self.month),
            })
        blocks.append({
            "kind": "table",
            "head": ["Portfolio manager", "Fund", "Managing since", "Total experience"],
            "widths": ["1fr", "40mm", "36mm", "34mm"],
            "right": [],
            "rows": rows,
        })
        blocks.append({
            "kind": "source",
            "from": self._source("Factsheet"),
            "notes": "Reported. Performance before the date of appointment is attributable to former managers,"
            " whom a factsheet does not always name.",
        })
        return {
            "title": "Portfolio Management",
            "finding": " ".join(parts),
            "objective": "To assess the continuity of portfolio management and the attribution of the track record.",
            "blocks": blocks,
        }

    # Portfolio.

    def _weights(self, fund):
        """Returns the weights of the holdings with an ISIN, largest first."""
        weights = [holding["weight_pct"] for holding in fund.portfolio["holdings"]]
        return sorted(weights, reverse=True)

    def _top(self, fund, count):
        return sum(self._weights(fund)[:count])

    def _half(self, fund):
        """Returns how many holdings make half of the net assets, or None if all of them make less."""
        total = 0.0
        for count, weight in enumerate(self._weights(fund), 1):
            total += weight
            if total >= 50:
                return count
        return None

    def _kind_weight(self, fund, kind):
        return sum(holding["weight_pct"] for holding in fund.portfolio["holdings"] if holding["type"] == kind)

    def concentration(self):
        """Returns the section Portfolio Characteristics and Concentration."""
        counts = [len(fund.portfolio["holdings"]) for fund in self.funds]
        halves = self._pair_of(self._half)
        finding = f"{self.funds[0].short} holds {counts[0]} positions and {self.funds[1].short} holds {counts[1]}."
        if None not in halves:
            finding = (
                f"{finding} Fifty per cent of net assets is concentrated in {halves[0]} and {halves[1]} respectively."
            )
        groups = []
        for count, name in ((1, "Largest"), (5, "Top 5"), (10, "Top 10"), (20, "Top 20")):
            groups.append([name, [self._top(fund, count) for fund in self.funds]])
        tables = []
        for fund in self.funds:
            holdings = sorted(fund.portfolio["holdings"], key=lambda holding: -holding["weight_pct"])[:10]
            rows = [[plain(holding["name"])[:44], number(holding["weight_pct"])] for holding in holdings]
            rows.append(["Total", number(self._top(fund, 10))])
            tables.append(_weight_table(f"Top 10 holdings, {fund.short}", "% of net assets", "Issuer", rows))
        values = [["Number of holdings", *[str(count) for count in counts]]]
        values.append(["Holdings representing 50% of net assets", *[_choose(half, str(half), "") for half in halves]])
        for kind, name in (("equity", "Equity"), ("debt", "Debt"), ("fund", "Units of other funds")):
            weights = [self._kind_weight(fund, kind) for fund in self.funds]
            if any(weight > 0.05 for weight in weights):
                values.append([f"{name}, % of net assets", *[number(weight, 1) for weight in weights]])
        rest = [fund.portfolio["residual_pct"] for fund in self.funds]
        values.append(["Cash and unidentified, % of net assets", *[number(value, 1) for value in rest]])
        return {
            "title": "Portfolio Characteristics and Concentration",
            "finding": finding,
            "objective": "To assess diversification and single-issuer concentration.",
            "blocks": [
                {
                    "kind": "columns",
                    "title": "Cumulative weight of the largest holdings",
                    "unit": "% of net assets",
                    "legend": self._legend(),
                    "groups": groups,
                    "height": 46,
                    "digits": 1,
                    "gap": 0.5,
                },
                {"kind": "side", "blocks": tables},
                {
                    "kind": "source",
                    "from": self._source("Portfolio"),
                    "notes": "Weights are reported; totals are derived.",
                },
                {
                    "kind": "table",
                    "head": ["Portfolio characteristics", *self._short()],
                    "widths": ["1fr", "40mm", "40mm"],
                    "right": [1, 2],
                    "rows": self._rows(values),
                },
            ],
        }

    def overlap(self):
        """Returns the section Portfolio Overlap Analysis."""
        overlap = self.pair["overlap_pct"]
        splits = []
        for fund, row, colour in zip(self.funds, self.result["funds"], ("ink", "soft"), strict=True):
            fresh = min(row["new_pct"], max(0.0, 100 - overlap))
            splits.append([fund.short, colour, overlap, fresh, max(0.0, 100 - overlap - fresh)])
        shared = sorted(self.result["shared"], key=_smaller, reverse=True)[:12]
        rows = [[plain(item["name"])[:38], item["weights_pct"]["A"], item["weights_pct"]["B"]] for item in shared]
        notes = (
            "Derived. Overlap is the sum of the lower of the two weights for each common security, identified by ISIN."
            " Unidentified: positions without an ISIN."
        )
        if not self.is_one_country:
            notes = f"{notes} An issuer with several ISINs, such as a share and its depositary receipt, is not matched."
        if self.funds[0].month != self.funds[1].month:
            notes = f"{notes} The portfolios are of different dates, which affects the result."
        blocks = [
            {
                "kind": "split",
                "title": "Composition by commonality",
                "unit": "% of net assets",
                "rows": splits,
                "legend": [
                    ["gold", "Common"],
                    ["ink", f"Non-common, {self.funds[0].short}"],
                    ["soft", f"Non-common, {self.funds[1].short}"],
                    ["line", "Cash and unidentified"],
                ],
            },
            {"kind": "source", "from": self._source("Portfolio"), "notes": notes},
        ]
        if rows:
            blocks.append({
                "kind": "bars",
                "title": "Principal common holdings",
                "unit": "Largest by overlap contribution; % of net assets",
                "legend": self._legend(),
                "rows": rows,
                "label": 58,
            })
            blocks.append({"kind": "source", "from": self._source("Portfolio"), "notes": "Reported weights."})
        count = self.pair["shared_count"]
        finding = f"Overlap amounts to {percent(overlap)} by weight. Number of common securities: {count}."
        if count == 0:
            finding = "The two portfolios have no security in common."
        return {
            "title": "Portfolio Overlap Analysis",
            "finding": finding,
            "objective": "To quantify the commonality of holdings and the diversification of a combined allocation.",
            "blocks": blocks,
        }

    def common(self):
        """Returns the section Schedule of Common Holdings, or None if there are none."""
        shared = sorted(self.result["shared"], key=_smaller, reverse=True)
        if not shared:
            return None
        shown = shared[:80]
        rows = []
        for item in shown:
            weights = item["weights_pct"]
            row = [plain(item["name"])[:46], item["isin"], number(weights["A"]), number(weights["B"])]
            rows.append([*row, number(_smaller(item))])
        if len(shared) > len(shown):
            rest = sum(_smaller(item) for item in shared[80:])
            rows.append([f"{len(shared) - len(shown)} further holdings", "", "", "", number(rest)])
        rows.append(["Total overlap", "", "", "", number(sum(_smaller(item) for item in shared))])
        top = sum(_smaller(item) for item in shared[:10])
        return {
            "title": "Schedule of Common Holdings",
            "finding": f"The largest common holdings, up to ten, contribute {number(top, 1)} percentage points"
            f" of the total overlap of {percent(self.pair['overlap_pct'], 1)}.",
            "objective": "To document the constituents of the overlap measure.",
            "blocks": [
                {
                    "kind": "table",
                    "head": ["Security", "ISIN", *self._short(), "Contribution"],
                    "widths": ["1fr", "30mm", "28mm", "28mm", "21mm"],
                    "right": [2, 3, 4],
                    "rows": rows,
                    "total": True,
                },
                {
                    "kind": "source",
                    "from": self._source("Portfolio"),
                    "notes": "% of net assets. Contribution: the lower of the two weights.",
                },
            ],
        }

    def different(self):
        """Returns the section Schedule of Non-Common Holdings."""
        shared = {item["isin"] for item in self.result["shared"]}
        tables = []
        counts = []
        for fund in self.funds:
            own = [holding for holding in fund.portfolio["holdings"] if holding["isin"] not in shared]
            own.sort(key=lambda holding: -holding["weight_pct"])
            counts.append(len(own))
            rows = [[plain(holding["name"])[:44], number(holding["weight_pct"])] for holding in own[:20]]
            rows.append(["Total", number(sum(holding["weight_pct"] for holding in own[:20]))])
            unit = f"Largest {min(20, len(own))} of {len(own)}; % of net assets"
            tables.append(_weight_table(f"Held exclusively by {fund.short}", unit, "Security", rows))
        if counts == [0, 0]:
            return None
        return {
            "title": "Schedule of Non-Common Holdings",
            "finding": f"Exclusive holdings number {counts[0]} in {self.funds[0].short} and {counts[1]} in"
            f" {self.funds[1].short}.",
            "objective": "To identify positions that differentiate the two portfolios.",
            "blocks": [
                {"kind": "side", "blocks": tables},
                {
                    "kind": "source",
                    "from": self._source("Portfolio"),
                    "notes": "Differences in the weight of common securities are part of the overlap analysis and are"
                    " not included here.",
                },
            ],
        }

    def industries(self):
        """Returns the section Industry and Geographic Exposure, or None if nothing is known."""
        rows = []
        found = sorted(self.result["industries"], key=lambda item: -max(item["weights_pct"].values()))
        for item in found[:14]:
            weights = item["weights_pct"]
            rows.append([plain(item["industry"])[:48], weights.get("A", 0.0), weights.get("B", 0.0)])
        same = self.pair["same_industries_pct"]
        blocks = []
        finding = ""
        if rows and same is not None:
            finding = f"Industry overlap is {percent(same)}."
            largest = [max(rows, key=lambda row, place=place: row[place]) for place in (1, 2)]
            texts = [f"{row[0]} ({percent(row[place], 1)})" for place, row in enumerate(largest, 1)]
            finding = (
                f"{finding} The largest allocation is {texts[0]} in {self.funds[0].short} and {texts[1]} in"
                f" {self.funds[1].short}."
            )
            blocks.append({
                "kind": "bars",
                "title": "Industry allocation",
                "unit": "Largest industries; % of net assets",
                "legend": self._legend(),
                "rows": rows,
                "label": 71,
            })
            notes = "Derived from reported holdings; equity only. Classifications are those of the sources."
            if not self.is_one_country:
                notes = f"{notes} The classifications of the two countries are mapped to eleven common groups."
            blocks.append({"kind": "source", "from": self._source("Portfolio"), "notes": notes})
        places = self._places()
        if places:
            blocks.append({
                "kind": "bars",
                "title": "Geographic allocation",
                "unit": "Country code of the ISIN; % of net assets",
                "legend": self._legend(),
                "rows": places,
                "label": 58,
            })
            blocks.append({
                "kind": "source",
                "from": self._source("Portfolio"),
                "notes": "Derived. The ISIN states where a security is registered, not where the issuer operates.",
            })
        if not blocks:
            return None
        return {
            "title": "Industry and Geographic Exposure",
            "finding": finding or "The sources do not classify the holdings of both funds by industry.",
            "objective": "To compare allocation and identify shared systematic exposures.",
            "blocks": blocks,
        }

    def _places(self):
        """Returns the largest countries by the start of the ISIN. Empty if both funds are almost only in one."""
        totals = {}
        for place, fund in enumerate(self.funds):
            for holding in fund.portfolio["holdings"]:
                code = holding["isin"][:2]
                totals.setdefault(code, [0.0, 0.0])[place] += holding["weight_pct"]
        rows = sorted(totals.items(), key=lambda item: -max(item[1]))
        if len(rows) < 2 or max(rows[1][1]) < 5:
            return []
        return [[COUNTRY_NAMES.get(code, f"Code {code}"), *weights] for code, weights in rows[:10]]

    # Appendices.

    def limitations(self):
        """Returns the section Data Limitations: what this document does not have, and what it would need."""
        rows = []
        for fund in self.funds:
            if not fund.levels and not fund.period_returns:
                rows.append([f"Performance, {fund.short}", "Return over standard periods", _need_of_returns(fund)])
            elif len(fund.levels) < 13:
                rows.append([
                    f"Monthly values, {fund.short}",
                    "Volatility, drawdown and periodic investment",
                    _need_of_months(fund),
                ])
            if not fund.benchmark:
                rows.append([
                    f"Benchmark index, {fund.short}",
                    "Basis of relative performance",
                    "Factsheet of the fund",
                ])
            if not fund.fees:
                rows.append([
                    f"Expense ratio, {fund.short}",
                    "Recurring cost",
                    "Factsheet or website of the fund house",
                ])
            if "Beta" not in fund.risk:
                needs = "Factsheet of the fund, if it discloses them"
                rows.append([f"Beta and Sharpe ratio, {fund.short}", "Systematic and risk-adjusted return", needs])
            if not fund.managers:
                rows.append([f"Portfolio managers, {fund.short}", "Continuity of management", "Factsheet of the fund"])
        rows.append([
            "Benchmark history",
            "Tracking error, R-squared and capture ratios",
            "Licence of the index provider",
        ])
        rows.append([
            "Peer group comparison",
            "Relative standing within the category",
            "Data for all funds of the category",
        ])
        rows.append(["Taxation", "After-tax return", "Circumstances of the investor and prevailing law"])
        return {
            "title": "Data Limitations",
            "finding": "Certain measures customary in fund analysis are not available from the sources.",
            "objective": "To delimit the scope of the analysis.",
            "blocks": [
                {
                    "kind": "table",
                    "head": ["Measure or item", "Analytical purpose", "Data requirement"],
                    "widths": ["54mm", "1fr", "1fr"],
                    "right": [],
                    "rows": rows,
                },
                *self._warnings(),
            ],
        }

    def _warnings(self):
        """Returns what the comparison says about the data, if there is something."""
        texts = []
        for text in self.result["warnings"]:
            text = re.sub(r" To compare one month, add --month [\d-]+\.", "", text)  # That is for the terminal.
            texts.append(text[:1].upper() + text[1:])
        if not texts:
            return []
        return [
            {
                "kind": "text",
                "title": "Observations on the data",
                "text": " ".join(f"{text.rstrip('.')}." for text in texts),
            }
        ]

    def data_sources(self):
        """Returns the section Data Sources and Verification."""
        return {
            "title": "Data Sources and Verification",
            "finding": "The analysis is based on the following disclosures.",
            "objective": "To permit independent verification of the data.",
            "blocks": [
                {"kind": "references", "items": self.references},
                {
                    "kind": "text",
                    "title": "Verification of source files",
                    "text": "The SHA-256 value is a cryptographic digest of a source file; any alteration of the file"
                    " produces a different value. It may be recomputed with sha256sum (Linux), shasum -a 256 (macOS) or"
                    " certutil -hashfile FILE SHA256 (Windows). Sources without a digest were consulted online.",
                },
            ],
        }

    def methodology(self):
        """Returns the section Methodology and Glossary."""
        formulas = [["overlap", f"{self.pair['shared_count']} common securities: {percent(self.pair['overlap_pct'])}"]]
        fund = self.funds[0]
        if len(self.funds[0].levels) > 1 or len(self.funds[1].levels) > 1:
            formulas.append(["growth", "From the unit value at the start and at the end of a period"])
        if None not in self._pair_of(self._volatility):
            values = " and ".join(percent(self._volatility(fund)) for fund in self.funds)
            formulas.append(["volatility", f"36 monthly returns: {values}"])
        for fund in self.funds:
            model = self._model(fund)
            if model:
                fund_return, benchmark, free, beta = [number(value) for value in model]
                text = f"{fund.short}: {fund_return} − [{free} + {beta} × ({benchmark} − {free})]"
                formulas.append(["alpha", f"{text} = {number(self._alpha(fund))}"])
                formulas.append([
                    "treynor",
                    f"{fund.short}: ({fund_return} − {free}) ÷ {beta} = {number(self._treynor(fund))}",
                ])
        words = [
            ["Basis point (bp)", "One hundredth of one percentage point (0.01%)."],
            [
                "Depositary receipt",
                "A security that represents shares listed in another country, with an ISIN of its own.",
            ],
            ["ISIN", "International Securities Identification Number (ISO 6166)."],
            [
                "Net assets",
                "The value of all assets of a fund less its liabilities; also assets under management (AUM).",
            ],
            ["Risk-free rate", "The return of an instrument with negligible credit and market risk."],
            [
                "Systematic risk",
                "The component of risk attributable to the overall market, which cannot be diversified away.",
            ],
        ]
        if any(fund.currency == "INR" for fund in self.funds):
            words.append(["Crore, lakh", "Units of the Indian numbering system: 10 million and 100,000."])
            words.append(["Growth Option", "A unit class in which income is retained and reflected in the NAV."])
        return {
            "title": "Methodology and Glossary",
            "finding": "Derived measures are computed from reported data in accordance with the formulae below.",
            "objective": "To document the calculation basis and define the terminology applied.",
            "blocks": [
                {"kind": "formulas", "title": "Derived measures", "rows": formulas},
                {"kind": "glossary", "title": "Glossary", "items": sorted(words)},
            ],
        }

    def important(self):
        """Returns the section Important Information."""
        return {
            "title": "Important Information",
            "finding": "This document is provided for information purposes only. It does not constitute investment"
            " advice.",
            "objective": "To set out the terms on which this document is provided.",
            "blocks": [{"kind": "clauses"}],  # They are the same in each document, so the template has them.
        }


def rounded(value):
    """Rounds all numbers in the data, because versions of Python do not agree on the last digits of a sum."""
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, (list, tuple)):
        return [rounded(item) for item in value]
    if isinstance(value, dict):
        return {name: rounded(item) for name, item in value.items()}
    return value


def _choose(condition, yes, no):
    """Returns one of two values."""
    if condition:
        return yes
    return no


def _listed(names):
    """Returns names as in a sentence: "one year, three years and five years"."""
    if len(names) == 1:
        return names[0]
    return f"{', '.join(names[:-1])} and {names[-1]}"


def _smaller(item):
    """Returns what a shared holding adds to the overlap."""
    return min(item["weights_pct"]["A"], item["weights_pct"]["B"])


def _start_text(fund):
    if not fund.start:
        return ""
    return long_date(fund.start)


def _nav_text(fund):
    if not fund.nav:
        return ""
    return f"{fund.currency} {fund.nav:,.4f}"


def _reported_unit(fund):
    if not fund.reported_at:
        return "%; at the date of the factsheet"
    return f"%; as at {long_date(fund.reported_at)}"


def _need_of_returns(fund):
    if fund.country == core.INDIA:
        return "NAV history of AMFI"
    return "Factsheet of the fund; the authority does not publish returns for it"


def _need_of_months(fund):
    if fund.country == core.INDIA:
        return "NAV history of AMFI for each month"
    return "Unit values for each month; the authority publishes them by quarter, in large files"


def _weight_table(title, unit, heading, rows):
    return {
        "kind": "table",
        "title": title,
        "unit": unit,
        "head": [heading, "Weight"],
        "widths": ["1fr", "15mm"],
        "right": [1],
        "rows": rows,
        "total": True,
    }


def _lines(title, unit, series, is_indian=False):
    """Returns a chart with lines. The horizontal lines are at round numbers."""
    points = []
    for line in series:
        points.extend(line[2])
    values = [point[1] for point in points]
    lowest, highest = min(values), max(values)
    if lowest < 0.4 * highest:  # The chart of an amount starts at zero. An index around 100 does not.
        lowest = 0
    step = _round_step((highest - lowest) / 5)
    low = math.floor(lowest / step) * step
    high = math.ceil(highest / step) * step
    ticks = []
    value = low
    while value <= high + step / 1000:
        ticks.append([value, _choose(is_indian, indian(value), f"{value:,.0f}")])
        value += step
    places = [point[0] for point in points]
    return {
        "kind": "lines",
        "title": title,
        "unit": unit,
        "series": series,
        "ticks": ticks,
        "from": min(places),
        "to": max(places),
    }


def _round_step(size):
    """Returns the next round number: 1, 2, 5, 10, 20, 50 and so on."""
    power = 10 ** math.floor(math.log10(size))
    for part in (1, 2, 5, 10):
        if size <= part * power:
            return part * power
    return 10 * power


# -----------------------------------------------------------------------------
# The PDF
# -----------------------------------------------------------------------------


def file_name(names=()):
    """Returns the usual name of the file, for example comparative-fund-analysis-icici-prudential-and-sbi.pdf."""
    parts = [re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") for name in names]
    return f"comparative-fund-analysis-{'-and-'.join(parts)}.pdf"


def write(content=None):
    """Makes the PDF. The same content always gives the same PDF, byte for byte.

    Args:
        content: See `Analysis.document`.

    Returns:
        The PDF, as bytes.
    """
    import typst  # Not at the top: it is large, and the other commands do not need it.

    folder = importlib.resources.files("anveshi")
    with importlib.resources.as_file(folder) as place:
        place = pathlib.Path(place)
        return typst.compile(
            place / "document.typ",
            sys_inputs={"data": json.dumps(content)},
            font_paths=[place / "fonts"],
            ignore_system_fonts=True,
        )
