# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""Gets data from the internet: funds, their files, their facts and prices.

  SchemeRegistry    AMFI's list of funds; finds the fund that a name means
  AmcSource         base class: finds the monthly files of one fund house
  AmfiFacts         expense ratio, size, benchmark, risk and returns
  Exchange          prices, splits and bonus issues from NSE and BSE
  WebClient         makes every request, politely

How to add a fund house:

  1. First try without code. If the official page in amcs.json has plain links
     to the files, `PageSource` finds them.
  2. If not, write a subclass of `AmcSource` with one method, `files`.
     `HdfcSource` is a short example.
  3. Add the class to `SOURCES`, and a made-up answer to `CASES` in the tests.

Rules for every source:

  * Use official addresses of the fund house, AMFI or an exchange only.
  * Say honestly what the tool is, obey robots.txt, and wait between requests.
  * Do not imitate a browser, go around a bot check, or use keys from the code
    of a site. If a site refuses, the user does that one step by hand.
  * If a name fits several funds, give the user the choice. Never guess.
"""

import calendar
import csv
import datetime
import difflib
import html
import importlib.resources
import io
import json
import pathlib
import re
import time
import urllib.parse
import uuid

import anveshi
from anveshi import readers

# -----------------------------------------------------------------------------
# Errors. Each one means a different thing to the user, so keep them separate.
# -----------------------------------------------------------------------------


class RefusedError(RuntimeError):
    """A website does not permit, or does not answer, an automated request."""


class EmailNeededError(RefusedError):
    """The SEC wants to know who asks, and the user did not give an address yet."""

    def __init__(self):
        super().__init__(
            "The SEC of the USA gives data only to programs that send a contact email address. Give yours one time:"
            " anveshi email you@example.com. Anveshi saves it only on this computer, and sends it only to the SEC."
        )


class NotFoundError(LookupError):
    """No fund has this name, or several do.

    Attributes:
        options: Names to offer to the user. Can be empty.
        has_several: True if several funds have all the words. False if the options are only similar.
    """

    def __init__(self, message="", options=None, has_several=False):
        super().__init__(message)
        self.options = options or []
        self.has_several = has_several


MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# What the website calls the file, if its page has many files. {month} is, for example, Nov 2026.
FILE_TITLES = {"Nippon India Mutual Fund": "Monthly portfolio for the month of {month}"}


class UserStepError(RuntimeError):
    """The official file exists, but only the user can get it.

    The message has numbered steps in short sentences (ASD-STE100 style).

    Attributes:
        amc: Name of the fund house.
        month: Month of the file, as YYYY-MM.
        reason: Why the tool could not get the file.
        page: Address of the official page, or None.
        scheme: Name of the fund.
        file: Which file to download, for the user.
        link: Address of the file itself, if the official page shows it. Programs may not get it, but the user can.
    """

    def __init__(self, amc="", month="", reason="", page="", scheme="", link=""):
        self.amc = amc
        self.link = link
        self.scheme = scheme
        self.month = month
        self.reason = reason
        self.page = page
        self.file = f"the monthly portfolio file for {month}. It is an Excel file. A PDF is another document"
        if amc in FILE_TITLES:
            day = datetime.date.fromisoformat(f"{month}-01")
            title = FILE_TITLES[amc].replace("{month}", f"{MONTH_NAMES[day.month - 1]} {day.year}")
            self.file = f"“{title}”. It is an Excel file. A PDF, such as a factsheet, is another document"
        first = f"Open the website of {amc}."
        if page:
            first = f"Open this page: {page}"
        second = f"Download {self.file}."
        if link:
            first = f"Open this address in your browser, and the download starts: {link}"
            second = f"If it does not start, open {page} and download {self.file}."
        super().__init__(
            f"The tool did not get the file from {amc}.\n"
            f"Reason: {reason}.\n"
            f"1. {first}\n"
            f"2. {second}\n"
            "3. Run this command: anveshi import FILE"
        )


class SeveralStepsError(RefusedError):
    """The user must get more than one file.

    Attributes:
        steps: A `UserStepError` for each file.
    """

    def __init__(self, steps=()):
        self.steps = steps
        text = "\n\n".join(str(step) for step in steps)
        super().__init__(f"The tool needs {len(steps)} files that it did not get.\n\n{text}")


# -----------------------------------------------------------------------------
# The list of funds, and how a typed name finds one of them
# -----------------------------------------------------------------------------


NAV_FILE = "https://portal.amfiindia.com/spages/NAVAll.txt"

# Fund house: its official page with the portfolio files. Edit amcs.json to add
# or correct one.
AMC_PAGES = json.loads(importlib.resources.files("anveshi").joinpath("amcs.json").read_text("utf-8"))

# Short names of fund houses. Necessary only if AMFI's list is not available.
AMC_SHORT_NAMES = {
    "franklin": "Franklin Templeton Mutual Fund",
    "icici": "ICICI Prudential Mutual Fund",
    "jm": "JM Financial Mutual Fund",
    "kotak": "Kotak Mahindra Mutual Fund",
    "mirae": "Mirae Asset Mutual Fund",
    "motilal": "Motilal Oswal Mutual Fund",
    "nippon": "Nippon India Mutual Fund",
    "parag": "PPFAS Mutual Fund",
    "whiteoak": "WhiteOak Capital Mutual Fund",
}


class Scheme:
    """One fund.

    Attributes:
        name: Official name, without the plan.
        amc: Name of the fund house.
        category: SEBI category, for example "Equity Scheme - Flexi Cap Fund".
        isins: ISINs of all its plans.
        plans: One dict for each NAV: isins, plan, option, nav and date.
        country: "" for India. Other countries have only a name, a fund house, a code and symbols.
        code: How the authority of that country identifies the fund.
        symbols: Its symbols on the exchange, for example VOO.
    """

    def __init__(self, name="", amc="", category="", isins=(), plans=(), country="", code="", symbols=()):
        self.name = name
        self.amc = amc
        self.category = category
        self.isins = list(isins)
        self.plans = list(plans)
        self.country = country
        self.code = code
        self.symbols = list(symbols)

    def plans_for(self, query=""):
        """Returns the plans that a question is about.

        An ISIN means exactly one plan. The word direct or regular means that
        plan. If not, the answer has both, because many people do not know
        which one they have. Growth is the default option.

        Args:
            query: The name or ISIN that the user typed.
        """
        isin = query.strip().upper()
        for plan in self.plans:
            if isin in plan["isins"]:
                return [plan]
        wanted_plan, wanted_option = plan_and_option(query)
        if wanted_option is None:
            wanted_option = "Growth"
        same_plan = []
        same_plan_and_option = []
        for plan in self.plans:
            # ETFs have one plan, without a name.
            if wanted_plan and plan["plan"] and plan["plan"] != wanted_plan:
                continue
            same_plan.append(plan)
            if plan["option"] == wanted_option:
                same_plan_and_option.append(plan)
        if same_plan_and_option:
            return same_plan_and_option
        return same_plan


class SchemeRegistry:
    """All funds of one country. For India, they come from AMFI's daily NAV file."""

    def __init__(self, schemes=(), is_india=True):
        """Sets the list and how to compare names.

        Args:
            schemes: The funds.
            is_india: In India, Growth and Direct are options of each fund, so they do not help to find it. In other
                countries, they are a part of the name.
        """
        self.schemes = schemes
        self.key = readers.key
        self.loose_key = readers.loose_key
        self.quiet_words = ("fund", "plan", "direct", "growth")
        if not is_india:
            self.key = readers.plain_key
            self.loose_key = readers.loose_plain_key
            self.quiet_words = ("fund",)

    def find(self, query=""):
        """Finds the one fund that a name or an ISIN means.

        Args:
            query: What the user typed.

        Returns:
            The fund.

        Raises:
            NotFoundError: No fund agrees, or several do. The error has
                the names to offer.
        """
        query = query.strip()
        code = query.upper()
        if code.startswith("INF") and readers.is_isin(code):
            return self._find_isin(code)
        if not self.key(query):
            raise NotFoundError("Give the name of a fund.")
        exact = self.find_exact(query)
        if exact is not None:
            return exact
        almost_same_name = [s for s in self.schemes if self.loose_key(s.name) == self.loose_key(query)]
        if len(almost_same_name) == 1:
            return almost_same_name[0]
        return self._find_words(query)

    def find_exact(self, query=""):
        """Returns the one fund with exactly this name, ISIN or symbol, or None. Capital letters do not matter."""
        symbol = query.strip().upper()
        for scheme in self.schemes:
            if symbol in scheme.symbols or symbol in scheme.isins:
                return scheme
        for scheme in self.schemes:  # First letter for letter: "Optimal" and "Optimal +" are two funds.
            if scheme.name.lower() == query.strip().lower():
                return scheme
        same_name = [scheme for scheme in self.schemes if self.key(scheme.name) == self.key(query)]
        if len(same_name) == 1:
            return same_name[0]
        return None

    def _find_isin(self, isin):
        for scheme in self.schemes:
            if isin in scheme.isins:
                return scheme
        raise NotFoundError(f"AMFI's list does not contain the ISIN {isin}.")

    def _find_words(self, query):
        """Finds the fund that has all the words, or raises with choices."""
        words = []
        for word in re.findall(r"[a-z0-9]+", readers.plain_name(query).lower()):
            if word not in self.quiet_words:
                words.append(word)
        hits = [scheme for scheme in self.schemes if _has_words(self.key(scheme.name), words)]
        if len(hits) == 1:
            return hits[0]
        short_query = query[:80]
        if hits:
            names = [scheme.name for scheme in hits]
            names.sort()
            names.sort(key=len)  # The shortest name is usually the best one.
            raise NotFoundError(f"More than one fund agrees with “{short_query}”. Select one.", names[:10], True)
        names = {self.key(scheme.name): scheme.name for scheme in self.schemes}
        similar_keys = difflib.get_close_matches(self.key(query), names, n=5, cutoff=0.6)
        similar_names = [names[key] for key in similar_keys]
        raise NotFoundError(f"The tool did not find a fund with the name “{short_query}”.", similar_names)


def _has_words(key, words):
    """Returns True if the key of a name has all the words. False if there are no words."""
    if not words:
        return False
    for word in words:
        if word not in key:
            return False
    return True


def read_nav_file(body=""):
    """Reads AMFI's NAV file, which lists the funds below each fund house.

    A line with one cell is a heading: a category or a fund house. Each other
    line is one NAV, with the columns that the header line names.

    Args:
        body: Text of the file.

    Returns:
        The list of funds, as a SchemeRegistry.

    Raises:
        readers.ParseError: The file does not have the expected layout.
    """
    columns = None
    schemes = {}  # By fund house and name.
    amc = ""
    category = ""
    for line in body.splitlines():
        cells = [cell.strip() for cell in line.split(";")]
        if columns is None:
            columns = _nav_columns(cells)
            continue
        if len(cells) == 1:
            category_name = re.search(r"schemes?\s*\((.*)\)\s*$", cells[0], re.I)
            if re.search(r"mutual fund(\s*\(.*\))?$", cells[0], re.I):
                amc = cells[0]
            elif category_name:
                category = category_name[1].strip()
            continue
        if not amc or len(cells) <= columns["last"]:
            continue
        name = re.split(r"\s*-\s*(?=(?:direct|regular)\b)", cells[columns["name"]], flags=re.I)[0].strip()
        key = (amc, readers.key(name))
        if key not in schemes:
            schemes[key] = Scheme(name, amc, category)
        _add_plan(schemes[key], cells, columns)
    if not schemes:
        raise readers.ParseError("AMFI's NAV file does not have the expected layout")
    return SchemeRegistry(list(schemes.values()))


def _nav_columns(cells):
    """Returns the number of each column, or None if this is not the header line."""
    columns = {"name": None, "nav": None, "isins": [], "labels": []}
    for number, cell in enumerate(cells):
        cell = cell.lower()
        if cell == "scheme name":
            columns["name"] = number
        elif "net asset value" in cell:
            columns["nav"] = number
        elif "isin" in cell:
            columns["isins"].append(number)
        elif cell in ("plan", "option"):
            columns["labels"].append(number)
    if columns["name"] is None or columns["nav"] is None:
        return None
    columns["last"] = max([columns["name"], columns["nav"], *columns["isins"], *columns["labels"]])
    return columns


def _add_plan(scheme, cells, columns):
    """Adds the plan in one line of the NAV file to its fund."""
    isins = []
    for number in columns["isins"]:
        if readers.FUND_ISIN_RE.fullmatch(cells[number]):
            isins.append(cells[number])
    for isin in isins:
        if isin not in scheme.isins:
            scheme.isins.append(isin)
    nav = readers.number(cells[columns["nav"]])
    if not isins or not nav:
        return
    label = cells[columns["name"]]
    for number in columns["labels"]:
        label += "; " + cells[number]
    plan, option = plan_and_option(label)
    scheme.plans.append({"isins": isins, "plan": plan, "option": option, "nav": nav, "date": cells[-1]})


def plan_and_option(label=""):
    """Reads the plan and the option from a name.

    Args:
        label: For example "X Fund - Direct Plan - IDCW".

    Returns:
        ("Direct", "IDCW") for the example. None for a part that the name does
        not give. "Growth" in the name of a fund is not an option.
    """
    label = label.lower()
    plan = None
    option = None
    if re.search(r"\bdirect\b", label):
        plan = "Direct"
    elif re.search(r"\bregular\b", label):
        plan = "Regular"
    if re.search(r"idcw|dividend|payout|reinvest", label):
        option = "IDCW"
    elif re.search(r"\bgrowth (option|plan)\b|[-;]\s*growth\b|^growth$", label):
        option = "Growth"
    return plan, option


def amc_from_name(name=""):
    """Finds the fund house from the first words of a fund name.

    Use this only if AMFI's list is not available.
    """
    brands = dict(AMC_SHORT_NAMES)
    for amc in AMC_PAGES:
        brand = re.sub(r"\bmutual fund\b.*$", "", amc, flags=re.I)
        brand = readers.key(brand)
        if brand not in brands:
            brands[brand] = amc
    best = ""  # The longest brand is the best one: "quantum", not "quant".
    for brand in brands:
        if readers.key(name).startswith(brand) and len(brand) > len(best):
            best = brand
    return brands.get(best)


# -----------------------------------------------------------------------------
# Websites of the fund houses
# -----------------------------------------------------------------------------


USER_AGENT = f"anveshi/{anveshi.__version__} (personal portfolio research; https://github.com/pavankubair/anveshi)"
SEC_HOST = "www.sec.gov"
ROBOT_NAME = "anveshi"  # The name that a robots.txt file can use for this tool.
MAX_DOWNLOAD_BYTES = 300_000_000
MAX_CRAWL_DELAY = 30  # Seconds.


class WebClient:
    """Makes web requests: https only, robots.txt obeyed, one each second."""

    def __init__(self, delay=1.0):
        import requests  # Not at the top: `anveshi doctor` must also work if this package is missing.

        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.delay = delay
        self.last_request = 0.0
        self.email = ""  # Only for the SEC. See `EmailNeededError`.
        self.delays = {SEC_HOST: 0.2}  # The SEC permits 10 requests each second.
        self.robots = {}
        self.pages = {}
        self.down = {}  # Host: why it could not be reached.

    def request(self, method="", url="", **kwargs):
        """Makes one request.

        Args:
            method: GET or POST.
            url: An https address.
            **kwargs: Passed to `requests`.

        Returns:
            The answer. A web page is read only once for each run.

        Raises:
            RefusedError: The site does not permit or answer it.
        """
        cacheable = method == "GET" and not kwargs
        if cacheable and url in self.pages:
            return self.pages[url]
        host = urllib.parse.urlparse(url).netloc
        if not url.startswith("https://"):
            raise RefusedError(f"not an https address: {url}")
        if not self.is_allowed(url):
            raise RefusedError(f"{host} does not permit automated access to this address (robots.txt)")
        answer = self._send(method, url, timeout=(15, 120), **kwargs)
        if not answer.url.startswith("https://"):
            raise RefusedError(f"{host} sent the tool to an address that is not secure")
        if answer.status_code in (401, 403):  # The site knows the request and says no.
            raise RefusedError(f"{host} does not permit this automatic download (HTTP {answer.status_code})")
        if answer.status_code == 404:
            raise RefusedError(f"{host} does not have this file (HTTP 404)")
        if answer.status_code >= 500:
            raise RefusedError(self._server_problem(host, answer))
        if not answer.ok:
            raise RefusedError(f"{host} answered HTTP {answer.status_code}")
        if len(answer.content) > MAX_DOWNLOAD_BYTES:
            raise RefusedError(f"file is larger than expected: {url}")
        if cacheable and "html" in answer.headers.get("Content-Type", ""):
            self.pages[url] = answer
        return answer

    def json(self, method="", url="", **kwargs):
        """Makes one request and reads the answer as JSON.

        Args:
            method: GET or POST.
            url: An https address.
            **kwargs: Passed to `requests`.

        Returns:
            The data in the answer.

        Raises:
            RefusedError: The site refuses, or the answer is not JSON.
        """
        try:
            return self.request(method, url, **kwargs).json()
        except ValueError as e:
            host = urllib.parse.urlparse(url).netloc
            raise RefusedError(f"{host} did not return the expected data") from e

    def is_allowed(self, url=""):
        """Returns True if robots.txt of the site permits this address."""
        parts = urllib.parse.urlparse(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self.robots:
            answer = self._send("GET", f"{base}/robots.txt", timeout=(15, 30))
            if answer.status_code >= 500:
                # The standard for robots.txt says: then assume that nothing is permitted.
                raise RefusedError(self._server_problem(parts.netloc, answer))
            self.robots[base] = []  # No robots.txt means that there are no rules.
            if answer.ok:
                self.robots[base] = read_robots(answer.text)
                pause = re.search(r"^crawl-delay:\s*(\d+)", answer.text, re.I | re.M)
                if pause:  # Not in the standard, but some sites ask for more time between two requests.
                    self.delays[parts.netloc] = min(MAX_CRAWL_DELAY, max(self.delay, int(pause[1])))
        path = parts.path or "/"
        if parts.query:
            path = f"{path}?{parts.query}"
        return robots_permit(self.robots[base], path)

    def _server_problem(self, host, answer):
        return f"{host} has a problem at this moment (HTTP {answer.status_code}). Try again later"

    def _send(self, method, url, **kwargs):
        """Waits for the next free second, then sends the request.

        If a site does not answer one time, the tool does not try it again in
        this run. If not, one question without internet can take many minutes.
        A busy server (HTTP 502 to 504) gets one more try after some seconds.
        """
        import requests

        host = urllib.parse.urlparse(url).netloc
        if host == SEC_HOST:
            if not self.email:
                raise EmailNeededError()
            # The form that the SEC asks for: https://www.sec.gov/os/accessing-edgar-data
            kwargs["headers"] = {**kwargs.get("headers", {}), "User-Agent": f"anveshi {self.email}"}
        if host in self.down:
            raise RefusedError(self.down[host])
        pause = self.delays.get(host, self.delay)
        if not self.delay:  # In the tests.
            pause = 0
        wait = self.last_request + pause - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.last_request = time.monotonic()
        try:
            answer = self.session.request(method, url, **kwargs)
            if answer.status_code in (502, 503, 504):
                time.sleep(5 * self.delay)
                answer = self.session.request(method, url, **kwargs)
            return answer
        except requests.RequestException as e:
            self.down[host] = f"{host} could not be reached ({type(e).__name__})"
            raise RefusedError(self.down[host]) from e


def read_robots(text=""):
    """Reads the rules of a robots.txt file for this tool.

    Python has a reader for this too, but it uses only the first group for all
    robots, and it does not know the signs * and $. Some fund houses have more
    than one group. The standard (RFC 9309) says: put them together.

    Args:
        text: Content of the file.

    Returns:
        For each rule: True for Allow or False for Disallow, and the path.
    """
    groups = {}
    agents = []
    is_group_open = False  # Some lines in a row can name a robot for one group.
    for line in text.splitlines():
        name, _, value = line.split("#")[0].partition(":")
        name = name.strip().lower()
        value = value.strip()
        if name == "user-agent":
            if not is_group_open:
                agents = []
            is_group_open = True
            agents.append(value.lower())
        elif name in ("allow", "disallow"):
            is_group_open = False
            if not value:  # "Disallow:" without a path forbids nothing.
                continue
            for agent in agents:
                groups.setdefault(agent, []).append((name == "allow", value))
    if ROBOT_NAME in groups:
        return groups[ROBOT_NAME]
    return groups.get("*", [])


def robots_permit(rules=(), path="/"):
    """Returns True if the rules permit a path. The longest rule that fits decides.

    Args:
        rules: See `read_robots`.
        path: The part of the address after the host.
    """
    path = urllib.parse.unquote(path)
    longest = -1
    is_permitted = True
    for is_allowed, rule in rules:
        pattern = re.escape(urllib.parse.unquote(rule)).replace(r"\*", ".*")
        if pattern.endswith(r"\$"):
            pattern = pattern.removesuffix(r"\$") + "$"
        if not re.match(pattern, path):
            continue
        if len(rule) > longest or (len(rule) == longest and is_allowed):
            longest = len(rule)
            is_permitted = is_allowed
    return is_permitted


class AmcSource:
    """Finds the portfolio files of one fund house.

    Attributes:
        amc: Name of the fund house, as in AMFI's list.
        fund: Name of the fund. Only a source with one file for each fund needs it.
        max_files: The tool does not get more files than this for one question.
        is_exact: True if `files` gave the one file of this fund. The name in
            the file is then not important.
    """

    def __init__(self, client, amc=""):
        self.client = client
        self.amc = amc
        self.fund = ""
        self.max_files = 12
        self.is_exact = False

    def files(self, year=2026, month=1):
        """Finds the files for one month.

        Args:
            year: Year of the statement date, for example 2026.
            month: Month of the statement date, 1 to 12.

        Returns:
            The address and the title of each file. An empty list if the month
            is not published yet.

        Raises:
            RefusedError: The site does not permit or answer a request.
        """
        raise NotImplementedError


class HdfcSource(AmcSource):
    """HDFC lists one file for each fund."""

    def files(self, year=2026, month=1):
        """See base class."""
        api = "https://cms.hdfcfund.com/en/hdfc/api/v2/disclosures/monthfortportfolio"
        form = {"year": (None, str(year)), "type": (None, "monthly"), "month": (None, str(month))}
        answer = self.client.json("POST", api, files=form)
        data = answer.get("data") or {}
        found = []
        for entry in data.get("files") or []:
            file = entry.get("file") or {}
            url = readers.text(file.get("url"))
            title = readers.text(entry.get("title"))
            if not url:
                continue
            if not title:
                title = file_name(url)
            found.append((url, title))
        return found


class IciciSource(AmcSource):
    """ICICI Prudential lists one zip for each month, newest first."""

    def files(self, year=2026, month=1):
        """See base class."""
        for page_number in range(1, 21):
            page = self._read_page(page_number)
            found = []
            for entry in page.get("files") or []:
                title = self._read_title(entry)
                if "fortnight" in title.lower():
                    continue
                if entry.get("url") and _is_month(title, year, month):
                    url = urllib.parse.urljoin("https://www.icicipruamc.com/", entry["url"])
                    url = url.replace(".com/downloads/", ".com/blob/downloads/")
                    found.append((url, title))
            if found:
                return found
            if not page.get("isNext"):
                return []
        return []

    def _read_page(self, page_number):
        answer = self.client.json(
            "POST",
            "https://apps.digital.icicipruamc.com/nms/v1/downloads/files",
            headers={"env": "api", "requestAPIId": str(uuid.uuid4())},
            json={
                "categoryId": "26a073d7-08d2-4a95-95fa-f83a4ee51e40",
                "schemeCategory": "",
                "userType": "Investor",
                "fileType": "All",
                "page": str(page_number),
                "size": "50",
                "filter": [],
                "categoryName": "OTHERS",
            },
        )
        success = answer.get("success") or {}
        return success.get("data") or {}

    def _read_title(self, entry):
        title = entry.get("title")
        if isinstance(title, dict):
            title = title.get("text") or title.get("code")
        return readers.text(title)


class InvescoSource(AmcSource):
    """Invesco lists the funds of a year, with one column for each month."""

    def files(self, year=2026, month=1):
        """See base class."""
        api = "https://invescomutualfund.com/api"
        classes = self.client.json("GET", f"{api}/ClassificationCompleteMonthlyHoldings", params={"page": "Holding"})
        column = f"{calendar.month_abbr[month]}Url"
        found = {}
        for entry in classes:
            name = readers.text(entry.get("FunClassificationValue"))
            if not name:
                continue
            rows = self.client.json(
                "GET", f"{api}/CompleteMonthlyHoldings", params={"year": year, "classification": name}
            )
            for row in rows:
                if row.get(column):
                    found[row[column].strip()] = readers.text(row.get("Name"))
        return list(found.items())


class MotilalSource(AmcSource):
    """Motilal Oswal lists the files of all months together."""

    def files(self, year=2026, month=1):
        """See base class."""
        site = "https://www.motilaloswalmf.com"
        api = f"{site}/content/aem-cloud-dept-backend-motilal-oswal/api/search-documents.json"
        answer = self.client.json(
            "GET", api, params={"year": "", "category": "month end portfolio", "month": "", "type": "mf"}
        )
        found = []
        for entry in answer.get("results") or []:
            path = entry.get("path") or entry.get("url")
            if not path:
                continue
            title = readers.text(entry.get("title"))
            if not title:
                title = file_name(path)
            if "fortnight" in title.lower() or "fortnight" in path.lower():
                continue
            if _is_month(title, year, month) or _is_month(file_name(path), year, month):
                found.append((_join(site, path), title))
        return found


class NipponSource(AmcSource):
    """Nippon India links one file for each month on a web page."""

    def files(self, year=2026, month=1):
        """See base class."""
        site = "https://mf.nipponindiaim.com"
        page = f"{site}/investor-service/downloads/factsheet-portfolio-and-other-disclosures"
        body = self.client.request("GET", page).text
        links = re.findall(r'href="([^"]*MONTHLY-PORTFOLIO[^"]*\.xlsx?)"', body, re.I)
        found = []
        for link in dict.fromkeys(links):  # Each link one time, in the same order.
            title = file_name(link)
            if _is_month(title, year, month):
                found.append((urllib.parse.urljoin(site, link), title))
        return found


class QuantSource(AmcSource):
    """Quant gives the files of one year as a piece of web page."""

    def files(self, year=2026, month=1):
        """See base class."""
        site = "https://quantmutual.com"
        api = f"{site}/statutorydisclosures.aspx/displaydisclouser"
        answer = self.client.json(
            "POST",
            api,
            headers={"Content-Type": "application/json; charset=utf-8"},
            data=json.dumps({"id": str(year), "cat": "MONTHLY PORTFOLIO"}),
        )
        body = answer.get("d") or ""
        links = re.findall(r"""<a\b[^>]*?href=['"]([^'"]+\.xlsx?)['"][^>]*>(.*?)(?=</a>|<a\b|$)""", body, re.I | re.S)
        # The text of a link is "November 2026". The file names change their style:
        # Monthly_Portfolio_Nov_30112026.xlsx, Monthly_Portfolio_July26.xlsx.
        month_name = calendar.month_abbr[month]
        name_and_year = rf"{month_name}[a-z]*[ _-]*(20)?{year % 100}(?!\d)"
        only_numbers = rf"(?<!\d)\d\d{month:02d}{year}(?!\d)"
        this_month = re.compile(f"{name_and_year}|{only_numbers}", re.I)
        found = []
        for link, label in links:
            label = readers.text(re.sub(r"<[^>]+>", " ", label))
            title = f"{label} {file_name(link)}".strip()
            if this_month.search(title):
                found.append((urllib.parse.urljoin(site, link), title))
        return found


class JmSource(AmcSource):
    """JM Financial has one file for each fund, and its page builds the list with a script.

    The titles of the files are regular, so the tool asks for the usual ones:
    Monthly Portfolio - JM Flexi cap Fund - Nov 30, 2026.xlsx. The file itself
    then shows if it is the correct fund and month.

    Attributes:
        names: How the titles write a name, if AMFI's list can write it in another way.
    """

    def __init__(self, client, amc=""):
        super().__init__(client, amc)
        self.names = [
            "JM ELSS - Tax Saver Fund",
            "JM Flexi cap Fund",
            "JM Large Cap Fund",
            "JM Large and Midcap Fund",
            "JM Mid cap Fund",
            "JM Small Cap Fund",
        ]

    def files(self, year=2026, month=1):
        """See base class."""
        folder = "https://www.jmfinancialmf.com/CMS/downloads/Portfolio Disclosure/Monthly Portfolio of Schemes"
        fund = self.fund
        for name in self.names:
            if self._letters(name) == self._letters(self.fund):
                fund = name
        last_day = calendar.monthrange(year, month)[1]
        found = []
        # Some titles have a short month and some have a long one: Jul and July.
        for month_name in dict.fromkeys([calendar.month_abbr[month], calendar.month_name[month]]):
            date = f"{month_name} {last_day}, {year}"
            for title in (
                f"Monthly Portfolio - {fund} - {date}.xlsx",
                f"Monthly Portfolio- {fund} - {date}.xlsx",
                f"Monthly Portfolio - {fund}- {date}.xlsx",
                f"Monthly Portfolio - {fund} {date}.xlsx",
            ):
                found.append((urllib.parse.quote(f"{folder}/{title}", safe=":/"), title))
        return found

    def _letters(self, name):
        """Returns only the letters of a name, so that "Flexi cap" and "Flexicap" agree."""
        return re.sub(r"[^a-z]", "", name.lower().replace("&", "and"))


class PageSource(AmcSource):
    """Any other fund house: reads the links on its official page."""

    def __init__(self, client, amc=""):
        super().__init__(client, amc)
        spreadsheet = r"\.(?:xlsx?|xlsm|zip)(?:\?[^\s\"'<>]*)?"
        self.spreadsheet_link = re.compile(f"{spreadsheet}$", re.I)
        self.link = re.compile(r"""<a\b[^>]*?href\s*=\s*["']([^"']+)["'][^>]*>(.*?)</a>""", re.I | re.S)
        self.link_in_script = re.compile(rf"""["']((?:https?:/)?/[^"'<>]+?{spreadsheet})["']""", re.I)
        self.other_report = re.compile(
            r"fortnight|weekly|half[\s_-]*year|annual|fact\s*-?sheet|risk|dividend"
            r"|idcw|expense|\bter\b|voting|aum",
            re.I,
        )

    def files(self, year=2026, month=1):
        """See base class."""
        page = AMC_PAGES.get(self.amc)
        if not page:
            return []
        address = page.split("#")[0]
        body = self.client.request("GET", address).text
        found = []
        for url, title in self._links(body, page):
            if self.other_report.search(title):
                continue
            if _is_month(title, year, month):
                found.append((url, title))
        return found

    def _links(self, body, page):
        """Returns each spreadsheet that a page links to.

        Many pages keep the addresses in a script. For this reason, the second
        search looks at all text in quotation marks.
        """
        body = body.replace("\\/", "/").replace("\\u002F", "/").replace('\\"', '"')
        body = html.unescape(body)
        labels = {}
        for link, label in self.link.findall(body):
            if self.spreadsheet_link.search(link):
                url = _join(page, link.strip())
                label = re.sub(r"<[^>]+>", " ", label)  # Remove the tags.
                labels[url] = readers.text(label)
        for link in self.link_in_script.findall(body):
            url = _join(page, link.strip())
            labels.setdefault(url, "")
        links = []
        for url, label in labels.items():
            title = f"{label} {file_name(url)}"
            links.append((url, title.strip()))
        return links


class SbiSource(AmcSource):
    """SBI answers with a piece of web page that has the files of one month."""

    def files(self, year=2026, month=1):
        """See base class."""
        site = "https://www.sbimf.com"
        month_name = calendar.month_name[month]
        question = {"FundId": 0, "PSYear": str(year), "PSMonth": month_name, "PSFrequency": "Monthly"}
        body = self.client.request("POST", f"{site}/ajaxcall/CMS/GetSchemePortfolioSheets", json=question).text
        body = html.unescape(body.replace("\\/", "/").replace('\\"', '"'))
        this_month = re.compile(rf"\b{month_name[:3]}[a-z]*\s+{year}\b", re.I)
        found = {}
        for link, label in re.findall(r"""<a\s[^>]*?href="([^"]+\.xlsx?[^"]*)"[^>]*>(.*?)</a>""", body, re.I | re.S):
            label = readers.text(re.sub(r"<[^>]+>", " ", label))
            if this_month.search(label):  # The second link of each file is only a button.
                # The robots.txt of SBI does not permit addresses with "?". The part after it is only a version.
                url = urllib.parse.urljoin(site, link.partition("?")[0])
                found[url] = label
        return list(found.items())


class ZerodhaSource(PageSource):
    """Zerodha has one file for each fund, and the file can have a code instead of the name of the fund.

    For example: ZLIQD - Monthly Portfolio November 2026.xlsx.

    Attributes:
        codes: The fund of each code, without "Zerodha" and "CASE". Add a new fund here.
    """

    def __init__(self, client, amc=""):
        super().__init__(client, amc)
        self.codes = {
            "ZBSEN": "BSE SENSEX Index Fund",
            "ZE100": "Nifty 100 ETF",
            "ZE150": "Nifty Midcap 150 ETF",
            "ZELSS": "ELSS Tax Saver Nifty LargeMidcap 250 Index Fund",
            "ZEN50": "Nifty 50 ETF",
            "ZESML": "Nifty Smallcap 100 ETF",
            "ZGFOF": "Gold ETF FoF",
            "ZGOLD": "Gold ETF",
            "ZLC36": "Life Cycle Fund 2036",
            "ZLC41": "Life Cycle Fund 2041",
            "ZLIQD": "Nifty 1D Rate Liquid ETF",
            "ZLTGC": "Nifty 8-13 Yr G-Sec ETF",
            "ZMIDS": "Nifty MidSmallcap400 50:50 Index Fund",
            "ZMLTI": "Multi Asset Passive FoF",
            "ZN250": "Nifty LargeMidcap 250 Index Fund",
            "ZNFTY": "Nifty 50 Index Fund",
            "ZNH73": "Nifty LargeMidcap250 Plus 8-13 Yr G-Sec 70:30 Index Fund",
            "ZNSDG": "Nifty Short Duration G-Sec Index Fund",
            "ZOVER": "Overnight Fund",
            "ZSFOF": "Silver ETF FoF",
            "ZSLVR": "Silver ETF",
        }

    def files(self, year=2026, month=1):
        """See base class."""
        name = re.sub(r"^zerodha\s+(case\s+)?", "", self.fund, flags=re.I)
        code = ""
        for known_code, known_name in self.codes.items():
            if readers.key(known_name) == readers.key(name):
                code = known_code
        found = []
        for url, title in super().files(year, month):
            if "portfolio" not in title.lower():  # The page also has the NAV, the largest holdings and so on.
                continue
            if code and re.search(rf"\b{code}\b", title):
                self.is_exact = True
                return [(url, title)]
            found.append((url, title))
        return found


class ManualSource(AmcSource):
    """A fund house whose terms need written consent for robots.

    The tool does not contact the site. The user gets the steps to download the
    file.
    """

    def files(self, year=2026, month=1):
        """See base class."""
        raise RefusedError(f"the terms of {self.amc} do not permit automatic downloads without written consent")


# Name of the fund house, exactly as in AMFI's list, and the class that finds its files.
SOURCES = {
    "HDFC Mutual Fund": HdfcSource,
    # See https://www.assetmanagement.hsbc.co.in/en/terms-and-conditions.
    "HSBC Mutual Fund": ManualSource,
    "ICICI Prudential Mutual Fund": IciciSource,
    "Invesco Mutual Fund": InvescoSource,
    "JM Financial Mutual Fund": JmSource,
    "Motilal Oswal Mutual Fund": MotilalSource,
    "Nippon India Mutual Fund": NipponSource,
    "quant Mutual Fund": QuantSource,
    "SBI Mutual Fund": SbiSource,
    "Zerodha CASE Mutual Fund": ZerodhaSource,
    "Zerodha Mutual Fund": ZerodhaSource,
}


def source_for(client, amc="", fund=""):
    """Returns the source of a fund house, by its name in AMFI's list."""
    source = SOURCES.get(amc, PageSource)(client, amc)
    source.fund = fund
    return source


def is_manual(amc=""):
    """Returns True if the user must download the files of this fund house."""
    return SOURCES.get(amc) is ManualSource


def file_name(url=""):
    """Returns the name of the file at the end of an address."""
    path = urllib.parse.urlparse(url).path
    return urllib.parse.unquote(pathlib.PurePosixPath(path).name)


def _join(base, link):
    return urllib.parse.urljoin(base, link.replace(" ", "%20"))


def _is_month(title, year, month):
    """Returns True if the date in a title is in this month."""
    title = title.replace("_", " ").replace("%20", " ")
    # Some names have a short year: 31-Aug-26.xls.
    title = re.sub(r"([A-Za-z]{3,}[ -])(\d\d)(?=\.xls|$)", r"\g<1>20\2", title)
    found = readers.find_date([title])
    if found is None:
        return False
    return found.year == year and found.month == month


# -----------------------------------------------------------------------------
# Facts from AMFI, and files from NSE and BSE. Each fact can fail alone: a
# missing fact becomes a note, never a guess.
# -----------------------------------------------------------------------------


AMFI_SITE = "https://www.amfiindia.com"
AMFI_API = "https://www.amfiindia.com/api"
AMFI_PERFORMANCE = "https://www.amfiindia.com/gateway/pollingsebi/api/amfi"
AMFI_NAV_HISTORY = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx"
AMFI_SCHEMES = "https://portal.amfiindia.com/DownloadSchemeData_Po.aspx"
NSE = "https://nsearchives.nseindia.com"
BSE = "https://www.bseindia.com"

# One address of each website that the tool uses, for `anveshi doctor`.
WEBSITES = {
    "AMFI, list of funds": NAV_FILE,
    "AMFI, facts": AMFI_API,
    "FI, Sweden": "https://www.fi.se/sv/vara-register/fondinnehav/fondinnehav-per-kvartal/",
    "SEC, USA": "https://www.sec.gov/files/company_tickers_mf.json",
    "CNMV, Spain": "https://www.cnmv.es/Portal/Publicaciones/Descarga-Informacion-Individual",
    "CVM, Brazil": "https://dados.cvm.gov.br/dataset/fi-doc-cda",
    "NSE": NSE,
    "BSE": BSE,
    "HDFC": "https://cms.hdfcfund.com/en/hdfc/api/v2/disclosures/monthfortportfolio",
    "ICICI Prudential": "https://apps.digital.icicipruamc.com/nms/v1/downloads/files",
    "Invesco": "https://invescomutualfund.com/api",
    "JM Financial": "https://www.jmfinancialmf.com/CMS/downloads",
    "Motilal Oswal": "https://www.motilaloswalmf.com",
    "Nippon India": "https://mf.nipponindiaim.com/InvestorServices/FactsheetsDocuments",
    "quant": "https://quantmutual.com/Admin/disclouser",
    "SBI": "https://www.sbimf.com/ajaxcall/CMS/GetSchemePortfolioSheets",
    "Zerodha": "https://www.zerodhacasefunds.com/resources/disclosures",
}

AMFI_DATE = "%d-%b-%Y"

# AMFI's number for the large fund houses. `NavHistory` makes sure that a number is correct before it uses it.
AMFI_HOUSES = {
    "Aditya Birla Sun Life": "3",
    "Axis": "53",
    "Bandhan": "48",
    "Baroda BNP Paribas": "4",
    "Canara Robeco": "32",
    "DSP": "6",
    "Edelweiss": "47",
    "Franklin Templeton": "27",
    "HDFC": "9",
    "HSBC": "37",
    "ICICI Prudential": "20",
    "Invesco": "42",
    "ITI": "70",
    "JM Financial": "16",
    "Kotak": "17",
    "LIC": "18",
    "Mahindra Manulife": "69",
    "Mirae Asset": "45",
    "Motilal Oswal": "55",
    "Nippon India": "21",
    "PGIM India": "58",
    "PPFAS": "64",
    "Quantum": "41",
    "quant": "13",
    "SBI": "22",
    "Sundaram": "33",
    "Tata": "25",
    "Taurus": "26",
    "Union": "61",
    "UTI": "28",
}

# First word of a SEBI category: the number that AMFI uses for it.
CATEGORY_NUMBERS = {"equity": 1, "debt": 2, "hybrid": 3, "solution": 4, "other": 5, "index": 5}

NO_MANAGER = "The tool cannot find the fund manager by itself. If you have the factsheet, use: anveshi read FILE"


class AmfiFacts:
    """Collects what AMFI publishes about one fund."""

    def __init__(self, client, scheme, today, notes):
        """Prepares the questions; `about` asks them.

        Args:
            client: Makes the web requests.
            scheme: The fund.
            today: The date of the question.
            notes: A note is added here for each part that is not available.
        """
        self.client = client
        self.scheme = scheme
        self.today = today
        self.notes = notes

    def about(self, plans=()):
        """Returns the facts of a fund, for each plan where they differ.

        Args:
            plans: The plans to show, from `Scheme.plans_for`.
        """
        amc_id = self._attempt("AMFI fund house number", self.amc_id)
        ratio = {}
        if amc_id:
            ratio = self._attempt("expense ratio", self.expense_ratio, amc_id) or {}
        performance = self._attempt("fund size, benchmark and risk", self.performance) or {}
        returns = performance.get("returns") or {}
        source = "AMFI fund performance"
        if not returns:
            returns = self._attempt("returns", self.returns_from_navs, amc_id, plans) or {}
            source = "calculated from AMFI's NAV history"
        if not returns:
            source = None

        rows = []
        for plan in plans:
            name = plan["plan"]
            if not name:
                name = "Direct"  # ETFs have one plan, without a name.
            row = dict(plan)
            row["expense_ratio_pct"] = ratio.get(name)
            row["returns_pct"] = returns.get(plan["isins"][0])
            if not row["returns_pct"] and plan["option"] != "IDCW":
                row["returns_pct"] = returns.get(name)
            rows.append(row)
        return {
            "scheme": self.scheme.name,
            "amc": self.scheme.amc,
            "category": self.scheme.category,
            "plans": rows,
            "expense_ratio_date": ratio.get("date"),
            "returns_source": source,
            "returns_note": "Returns for more than 1 year are per year.",
            "fund_manager": None,
            "fund_manager_note": NO_MANAGER,
            "aum_crore": performance.get("aum_crore"),
            "benchmark": performance.get("benchmark"),
            "benchmark_returns_pct": performance.get("benchmark_returns_pct"),
            "risk": performance.get("risk"),
            "benchmark_risk": performance.get("benchmark_risk"),
            "information_ratio": performance.get("information_ratio"),
            "report_date": performance.get("report_date"),
        }

    def published(self, plans=()):
        """Returns only what AMFI publishes, without a calculation, for the document that compares two funds.

        Returns:
            A dict with size (in crore), benchmark, risk, returns and benchmark_returns (by plan and period),
            report_date, expense_ratio, and is_used: True if AMFI answered.
        """
        amc_id = self._attempt("AMFI fund house number", self.amc_id)
        ratio = {}
        if amc_id:
            ratio = self._attempt("expense ratio", self.expense_ratio, amc_id) or {}
        performance = {}
        if amc_id:  # If the website does not answer, one question is enough.
            performance = self._attempt("fund size, benchmark and risk", self.performance) or {}
        if "Direct" in ratio and not any(plan["plan"] for plan in plans):
            ratio = {"Direct": ratio["Direct"]}  # An ETF has one plan.
        return {
            "size": performance.get("aum_crore"),
            "benchmark": performance.get("benchmark") or "",
            "risk": performance.get("risk") or "",
            "returns": performance.get("returns") or {},
            "benchmark_returns": (performance.get("benchmark_returns_pct") or {}),
            "report_date": performance.get("report_date") or "",
            "expense_ratio": ratio,
            "is_used": bool(ratio or performance),
        }

    def _attempt(self, label, ask, *values):
        """Asks one question. If there is no answer, adds a note and returns None.

        Args:
            label: What the question is about, for the note.
            ask: The method that finds the answer.
            *values: Passed to the method.
        """
        try:
            return ask(*values)
        except RefusedError as e:
            reason = str(e)
        except (ValueError, KeyError, TypeError, AttributeError):
            reason = "AMFI changed the data layout"
        self.notes.append(f"Not available: {label}. Reason: {reason}.")
        return None

    # Expense ratio.

    def amc_id(self):
        """Returns AMFI's number for the fund house."""
        rows = self.client.json("GET", f"{AMFI_API}/populate-mf")
        if isinstance(rows, dict):
            rows = rows.get("data", [])
        for row in rows:
            if readers.key(row["mfName"]) == readers.key(self.scheme.amc):
                return str(row["mfId"])
        raise RefusedError(f"AMFI's list does not contain {self.scheme.amc}")

    def expense_ratio(self, amc_id=""):
        """Returns the newest expense ratio of both plans, and its date."""
        last_month = self.today.replace(day=1) - datetime.timedelta(days=1)
        for month in (self.today, last_month):
            rows = self._expense_rows(amc_id, month)
            if rows:
                newest = max(rows, key=lambda row: row["TER_Date"])
                # 0.0000 means that the plan does not exist.
                return {
                    "Regular": readers.number(newest["R_TER"]) or None,
                    "Direct": readers.number(newest["D_TER"]) or None,
                    "date": newest["TER_Date"][:10],
                }
        raise RefusedError("AMFI's expense ratio list does not contain this fund")

    def _expense_rows(self, amc_id, month):
        """Finds the rows of the fund in a long list.

        The list has one row for each fund and day, in order of name, with 100
        rows on a page. Read the middle page, then the middle of the half that
        can have the fund, and so on.
        """
        first_page = self._expense_page(amc_id, month, 1)
        last_page = int(first_page["meta"]["pageCount"] or 0)
        low = 1
        high = last_page
        while low <= high:
            middle = (low + high) // 2
            rows = self._expense_page(amc_id, month, middle)["data"]
            if not rows:
                return []
            found = self._rows_of_fund(rows)
            if found:
                if middle < last_page:  # Later days can be on the next page.
                    next_rows = self._expense_page(amc_id, month, middle + 1)["data"]
                    found.extend(self._rows_of_fund(next_rows))
                return found
            first_name = rows[0]["Scheme_Name"]
            if self.scheme.name.lower() < first_name.lower():
                high = middle - 1
            else:
                low = middle + 1
        return []

    def _expense_page(self, amc_id, month, page):
        return self.client.json(
            "GET",
            f"{AMFI_API}/populate-te-rdata-revised",
            params={"MF_ID": amc_id, "Month": month.strftime("%m-%Y"), "page": page, "pageSize": 100},
        )

    def _rows_of_fund(self, rows):
        wanted = readers.key(self.scheme.name)
        return [row for row in rows if readers.key(row["Scheme_Name"]) == wanted]

    # Performance. AMFI does not document this source, so the code finds the
    # fields by the words in their names.

    def performance(self):
        """Returns the size, benchmark, risk and returns of the fund."""
        category_name = self.scheme.category or ""
        group, _, name = category_name.partition(" - ")
        category = None
        for word, number in CATEGORY_NUMBERS.items():
            if group.lower().startswith(word):
                category = number
        if category is None:
            raise RefusedError("AMFI does not give performance for this category")
        subcategory = self._subcategory(category, name)
        for days_ago in range(1, 8):  # There is no report for weekends and holidays.
            day = self.today - datetime.timedelta(days=days_ago)
            if day.weekday() >= 5:
                continue
            answer = self.client.json(
                "POST",
                f"{AMFI_PERFORMANCE}/fundperformance",
                json={
                    "maturityType": 1,
                    "category": category,
                    "subCategory": subcategory,
                    "mfid": 0,
                    "reportDate": day.strftime(AMFI_DATE),
                },
            )
            rows = _records(answer)
            for row in rows:
                found = readers.text(_field(row, "scheme", "name"))
                if readers.key(found) == readers.key(self.scheme.name):
                    return read_performance(row, day)
            if rows:
                break
        raise RefusedError("AMFI's performance list does not contain this fund")

    def _subcategory(self, category, name):
        """Returns AMFI's number for a category such as "Flexi Cap Fund"."""
        answer = self.client.json("POST", f"{AMFI_PERFORMANCE}/getsubcategory", json={"category": category})
        for row in _records(answer):
            found = readers.text(_field(row, "name"))
            if readers.loose_key(found) == readers.loose_key(name):
                return _field(row, "id")
        raise RefusedError(f"AMFI's performance list does not contain the category {name}")

    # Returns from NAVs, if the performance list is not available.

    def returns_from_navs(self, amc_id=None, plans=()):
        """Calculates the return per year from the NAV now and before.

        Args:
            amc_id: AMFI's number for the fund house. Without it, AMFI sends the
                NAVs of all fund houses: a larger file, but the same answer.
            plans: The plans to calculate. Those with the IDCW option are left
                out, because their NAV falls when they pay out income.

        Returns:
            For each ISIN, the return in per cent by period, such as "3y".
        """
        growth_plans = [plan for plan in plans if plan["option"] != "IDCW"]
        if not growth_plans:
            return {}
        end = datetime.datetime.strptime(growth_plans[0]["date"], AMFI_DATE).date()
        day = end.day
        if end.month == 2 and day == 29:  # 29 February does not exist in most years.
            day = 28
        returns = {}
        for years in (1, 3, 5):
            start = end.replace(year=end.year - years, day=day)
            old_navs = self._navs_near(amc_id, start)
            for plan in growth_plans:
                isin = plan["isins"][0]
                if isin not in old_navs:
                    continue
                growth = plan["nav"] / old_navs[isin]
                per_year = growth ** (1 / years) - 1
                if isin not in returns:
                    returns[isin] = {}
                returns[isin][f"{years}y"] = round(100 * per_year, 2)
        return returns

    def _navs_near(self, amc_id, day):
        return navs_near(self.client, amc_id, day)


def navs_near(client, house="", day=None):
    """Returns the last NAV of each ISIN on or before a day.

    Args:
        client: Makes the web requests.
        house: AMFI's number for the fund house. Without it, AMFI sends the NAVs of all fund houses.
        day: The date.
    """
    week_before = day - datetime.timedelta(days=7)
    dates = {"frmdt": week_before.strftime(AMFI_DATE), "todt": day.strftime(AMFI_DATE)}
    if house:
        dates["mf"] = house
    body = client.request("GET", AMFI_NAV_HISTORY, params=dates).text
    navs = {}
    nav_dates = {}
    place = -2  # The NAV stands before the date. In one layout of AMFI there are two other prices between them.
    for line in body.splitlines():
        cells = [cell.strip() for cell in line.split(";")]
        if len(cells) < 6:
            continue
        if cells[0] == "Scheme Code" and "Net Asset Value" in cells:
            place = cells.index("Net Asset Value")
            continue
        nav = readers.number(cells[place])
        dates = readers.dates_in(cells[-1])
        if not nav or not dates or dates[0] > day:
            continue
        for cell in cells:
            if not readers.FUND_ISIN_RE.fullmatch(cell):
                continue
            if cell not in navs or dates[0] > nav_dates[cell]:
                navs[cell] = nav
                nav_dates[cell] = dates[0]
    return navs


class NavHistory:
    """The NAVs of Indian funds on many days, from AMFI. The store keeps them, so the tool asks for each day once.

    AMFI gives the NAVs of one fund house for some days at a time. Each fund house has a number. The tool knows the
    numbers below from the address of AMFI's own page. They can change, so the answer must have the fund.
    """

    def __init__(self, client, store, tell=None):
        """Prepares the questions.

        Args:
            client: Makes the web requests.
            store: A `core.Store`.
            tell: Shows a message to the user, because this can take some minutes. Not necessary.
        """
        self.client = client
        self.store = store
        self.tell = tell or (lambda message: None)
        self.seconds_each = 1.5

    def of(self, scheme, days=(), few_days=()):
        """Returns the NAVs of all plans of a fund: {ISIN: {"2026-08-31": 108.66}}.

        Args:
            scheme: The fund.
            days: The dates.
            few_days: The most important of these. The tool asks only for them if it does not know the number of the
                fund house, because then AMFI sends the NAVs of all funds.

        Raises:
            RefusedError: AMFI does not answer, and there are no saved NAVs.
        """
        house = self._number_of(scheme, max(days))
        if not house:
            days = few_days
        file = f"navs-{house or 'all'}.json"
        saved = readers.read_json(self.store.root / file)
        if not isinstance(saved, dict):
            saved = {}
        missing = [day for day in sorted(days, reverse=True) if day.isoformat() not in saved]
        if len(missing) > 5:
            minutes = max(1, round(len(missing) * self.seconds_each / 60))
            self.tell(f"Reading the NAV history of {scheme.amc}. The first time, this takes about {minutes} min.")
        problem = self._ask(house, missing, saved, file)
        navs = {}
        for day in days:
            for isin in scheme.isins:
                nav = saved.get(day.isoformat(), {}).get(isin)
                if nav:
                    navs.setdefault(isin, {})[day.isoformat()] = nav
        if problem is not None and not navs:
            raise problem
        return navs

    def _ask(self, house, days, saved, file):
        """Adds the NAVs of some days to the saved ones. Returns the problem, or None if AMFI answers.

        It saves often. If the user stops the tool, the next run continues from there.
        """
        empty = 0
        for count, day in enumerate(days, 1):
            try:
                found = navs_near(self.client, house, day)
            except RefusedError as e:
                return e
            empty += 1
            if found:
                saved[day.isoformat()] = found
                empty = 0
            if empty == 3:  # AMFI's history starts in 2006, and a young fund house has no older NAVs.
                break
            if count % 10 == 0:
                self.store.write(file, saved)
        if days:
            self.store.write(file, saved)
        return None

    def _number_of(self, scheme, day):
        """Returns AMFI's number for the fund house, or "" if the tool cannot find it."""
        known = readers.read_json(self.store.root / "fund-houses.json")
        if not isinstance(known, dict):
            known = {}
        if scheme.amc in known:
            return known[scheme.amc]
        numbers = []
        for name, number in AMFI_HOUSES.items():
            if readers.key(name) in readers.key(scheme.amc):
                numbers.append(number)
        for number in numbers:
            navs = navs_near(self.client, number, day)
            if any(isin in navs for isin in scheme.isins):
                known[scheme.amc] = number
                self.store.write("fund-houses.json", known)
                return number
        try:
            return AmfiFacts(self.client, scheme, day, []).amc_id()
        except (RefusedError, KeyError, TypeError):
            return ""

    def start_of(self, scheme):
        """Returns when a fund started and its smallest investment: {"start": "2008-05-23", "minimum": "100"}.

        Both are "" if AMFI's list of schemes does not have them.
        """
        house = self._number_of(scheme, datetime.date.today())
        body = self.client.request("GET", AMFI_SCHEMES, params={"mf": house or "0"}).text
        lines = csv.reader(io.StringIO(body, newline=""))
        columns = [_plain(heading) for heading in next(lines, [])]
        found = {"start": "", "minimum": ""}
        for cells in lines:
            row = dict(zip(columns, cells, strict=False))
            line = " ".join(cells)
            if not any(isin in line for isin in scheme.isins):
                continue
            dates = readers.dates_in(_field(row, "launch", "date"))
            if dates and (not found["start"] or dates[0].isoformat() < found["start"]):
                found["start"] = dates[0].isoformat()
            found["minimum"] = found["minimum"] or readers.text(_field(row, "minimum"))
        return found


def read_performance(row, day):
    """Reads one fund in AMFI's performance list.

    Args:
        row: The fields of the fund, as AMFI names them.
        day: The date of the report.

    Returns:
        The facts, with None for each one that is not there.
    """
    returns = {}
    ratios = {}
    for plan in ("Direct", "Regular"):
        plan_returns = _per_period(row, plan.lower(), "return")
        plan_ratios = _per_period(row, plan.lower(), "ratio")
        if plan_returns:
            returns[plan] = plan_returns
        if plan_ratios:
            ratios[plan] = plan_ratios
    benchmark = _field(row, "benchmark", without="return|risk|year|ratio|launch|nav|id$")
    return {
        "report_date": day.isoformat(),
        "aum_crore": _marked_number(_field(row, "aum")),
        "benchmark": readers.text(benchmark) or None,
        "returns": returns,
        "benchmark_returns_pct": _per_period(row, "benchmark", "return"),
        "information_ratio": ratios or None,
        "risk": readers.text(_field(row, "risk", without="bench")) or None,
        "benchmark_risk": readers.text(_field(row, "risk", "bench")) or None,
    }


def _records(answer):
    """Returns the first list of records in a JSON answer, at any depth."""
    if isinstance(answer, dict):
        parts = list(answer.values())
    elif isinstance(answer, list):
        parts = answer
        only_records = all(isinstance(part, dict) for part in parts)
        if parts and only_records:
            return parts
    else:
        return []
    for part in parts:
        found = _records(part)
        if found:
            return found
    return []


def _plain(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _field(row, *words, without="(?!)"):
    """Returns the first value whose name has all the words.

    Args:
        row: The fields of one fund.
        *words: The name must have all of these.
        without: The name must not have this pattern. "(?!)" is never true.
    """
    for name, value in row.items():
        name = _plain(name)
        has_all_words = all(word in name for word in words)
        if has_all_words and not re.search(without, name):
            return value
    return None


def _per_period(row, who, kind):
    """Returns the values of one kind by period, such as {"1y": 2.0}."""
    found = {}
    for name, value in row.items():
        name = _plain(name)
        # The test for a digit keeps "1year" apart from "10year".
        period = re.search(r"(?<!\d)(1|3|5|10)y(?:ea)?r", name)
        amount = _marked_number(value)
        if period and kind in name and who in name and amount is not None:
            found[f"{period[1]}y"] = amount
    return found or None


def _marked_number(value):
    """Reads a number that can have AMFI's footnote mark, such as 582.4^."""
    return readers.number(readers.text(value).replace("^", ""))


class Exchange:
    """The daily files that NSE and BSE offer for download.

    The files stay in memory for one question. They are not saved or passed on.

    Attributes:
        problem: Why a file is not available, or "" if all is well.
        actions_read: Number of lines in the lists of corporate actions.
    """

    def __init__(self, client=None, today=None):
        self.client = client
        self.today = today
        self.problem = ""
        self.actions_read = 0
        self.price_files = {}
        self.series = ["EQ", "BE", "BZ", "SM", "ST", "SZ"]  # Shares and ETFs, the most usual first.
        self.columns = {"ISIN", "TckrSymb", "SctySrs", "ClsPric", "PrvsClsgPric", "TradDt"}

    def prices(self, exchange="NSE"):
        """Returns the newest daily price file.

        Args:
            exchange: "NSE" or "BSE".

        Returns:
            One dict for each share. Empty if there is no file for the last
            week; `problem` then tells why.
        """
        if exchange in self.price_files:
            return self.price_files[exchange]
        self.price_files[exchange] = []
        problem = f"{exchange} has no price file for the last week"
        for days_ago in range(8):
            day = self.today - datetime.timedelta(days=days_ago)
            if day.weekday() >= 5:  # Weekends have no file.
                continue
            name = f"BhavCopy_{exchange}_CM_0_0_0_{day.strftime('%Y%m%d')}_F_0000"
            url = f"{NSE}/content/cm/{name}.csv.zip"
            if exchange == "BSE":
                url = f"{BSE}/download/BhavCopy/Equity/{name}.CSV"
            rows, file_problem = self._read_file(url, "")
            if rows and self.columns.issubset(rows[0]):
                self.price_files[exchange] = rows
                return rows
            if rows:
                file_problem = f"{exchange} changed the layout of its price file"
            if file_problem:
                problem = file_problem
        self.problem = problem
        return []

    def _read_file(self, url, name_start):
        """Downloads a CSV file, or a zip with CSV files.

        Args:
            url: Address of the file.
            name_start: Start of the file name in the zip. "" means any file.

        Returns:
            Two values: the rows as dicts, and the problem as text.
        """
        try:
            data = self.client.request("GET", url).content
            for name, content in readers.expand_zip(file_name(url), data):
                if name.lower().startswith(name_start):
                    return _rows_as_dicts(content), ""
        except (RefusedError, readers.ParseError) as e:
            return [], str(e)
        return [], ""

    def quote(self, isin_or_symbol=""):
        """Finds a closing price on NSE, or on BSE if NSE does not have it.

        Args:
            isin_or_symbol: For example "INE090A01021" or "ICICIBANK".

        Returns:
            The price, or None if there is none.
        """
        best_row = None
        for row in self.prices("NSE"):
            if not _is_price_of(row, isin_or_symbol) or row["SctySrs"] not in self.series:
                continue
            if best_row is None:
                best_row = row
            elif self.series.index(row["SctySrs"]) < self.series.index(best_row["SctySrs"]):
                best_row = row
        if best_row:
            return _read_quote("NSE", best_row)
        for row in self.prices("BSE"):
            if _is_price_of(row, isin_or_symbol):
                return _read_quote("BSE", row)
        return None

    def is_down(self):
        """Returns True if there are no prices from NSE. BSE is only an addition."""
        return len(self.prices("NSE")) == 0

    def actions(self, start, end):
        """Finds the splits and bonus issues on NSE.

        Each daily file lists what is due in the next one to two weeks. For this
        reason, one file a week is sufficient.

        Args:
            start: Actions after this day.
            end: Actions up to and including this day.

        Returns:
            For each symbol, its actions with ex_date, purpose and factor.
        """
        found = {}
        day = start
        while day <= end:
            rows = self._actions_file(day)
            self.actions_read += len(rows)
            for row in rows:
                action = _read_action(row)
                if action is None:
                    continue
                if action["ex_date"] <= start.isoformat() or action["ex_date"] > end.isoformat():
                    continue
                symbol = row.get("SYMBOL", "")
                if symbol not in found:
                    found[symbol] = []
                if action not in found[symbol]:
                    found[symbol].append(action)
            day += datetime.timedelta(days=7)
        return found

    def _actions_file(self, day):
        """Returns the rows of the file of a day, or of a day just before it."""
        problem = ""
        for days_ago in range(4):  # Weekends and holidays have no file.
            file_day = day - datetime.timedelta(days=days_ago)
            url = f"{NSE}/archives/equities/bhavcopy/pr/PR{file_day.strftime('%d%m%y')}.zip"
            rows, problem = self._read_file(url, "bc")
            if problem:
                continue
            columns = []
            if rows:
                columns = list(rows[0])
            if not {"SYMBOL", "EX_DT", "PURPOSE"}.issubset(columns):
                problem = f"NSE changed its list of corporate actions. Columns: {', '.join(columns) or 'none'}"
                continue
            if not any(_action_date(row) for row in rows):
                problem = f"NSE changed the dates in its list of corporate actions: {rows[0]['EX_DT']}"
                continue
            return rows
        self.problem = problem
        return []

    def explain(self, holdings, start, end):
        """Marks each jump in quantity that a split or bonus issue explains.

        Args:
            holdings: Holdings with isin and quantity_change_pct. The method
                adds symbol, exchange_record and confirmed to each one.
            start: Date of the older portfolio.
            end: Date of the newer portfolio.
        """
        actions = self.actions(start, end)
        symbols = {}
        # A split gives the share a new ISIN. The first seven characters, which
        # are the company, do not change.
        company_symbols = {}
        for row in self.prices("NSE"):
            symbols[row["ISIN"]] = row["TckrSymb"]
            company_symbols[row["ISIN"][:7]] = row["TckrSymb"]
        for holding in holdings:
            isin = holding["isin"]
            symbol = symbols.get(isin)
            if symbol is None:
                symbol = company_symbols.get(isin[:7])
            found = actions.get(symbol, [])
            expected = 1.0
            for action in found:
                if action["factor"]:
                    expected *= action["factor"]
            real = 1 + holding["quantity_change_pct"] / 100
            holding["symbol"] = symbol
            holding["exchange_record"] = found
            holding["confirmed"] = len(found) > 0 and abs(real / expected - 1) < 0.03


def _rows_as_dicts(data):
    """Reads CSV data whose first line has the column names."""
    rows = readers.read_csv(readers.decode(data))
    if not rows:
        return []
    names = [name.strip() for name in rows[0]]
    result = []
    for row in rows[1:]:
        values = [value.strip() for value in row]
        if not any(values):
            continue
        # A line can have more values than names, for example a comma at the end, or fewer.
        rest = " ".join(values[len(names) - 1 :]).strip()
        values = values[: len(names) - 1] + [rest]
        while len(values) < len(names):
            values.append("")
        result.append(dict(zip(names, values, strict=True)))
    return result


def _is_price_of(row, isin_or_symbol):
    if isin_or_symbol not in (row["ISIN"], row["TckrSymb"]):
        return False
    return readers.number(row["ClsPric"]) is not None


def _read_quote(exchange, row):
    close = readers.number(row["ClsPric"])
    before = readers.number(row["PrvsClsgPric"])
    change = None
    if before:
        change = round(100 * (close / before - 1), 2)
    return {
        "exchange": exchange,
        "symbol": row["TckrSymb"],
        "isin": row["ISIN"],
        "name": row.get("FinInstrmNm"),
        "date": row["TradDt"],
        "close": close,
        "day_change_pct": change,
    }


def _read_action(row):
    """Reads a split or a bonus issue. None for other actions."""
    purpose = row.get("PURPOSE", "")
    date = _action_date(row)
    if date is None or not re.search(r"bonus|spli?t|sub-?division", purpose, re.I):
        return None
    return {"ex_date": date.isoformat(), "purpose": purpose, "factor": share_factor(purpose)}


def _action_date(row):
    """Returns the ex-date of an action. If NSE leaves it empty, the record date. None if there is no date.

    NSE changed the style from 23/12/2026 to 2026-12-23. The tool reads both.
    """
    for name in ("EX_DT", "RECORD_DT"):
        cell = row.get(name, "")
        year_first = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", cell)
        if year_first:
            cell = f"{year_first[3]}/{year_first[2]}/{year_first[1]}"
        dates = readers.dates_in(cell)
        if dates:
            return dates[0]
    return None


def share_factor(purpose=""):
    """Returns the number of new shares for each old one.

    Args:
        purpose: NSE's text. "BONUS 1:1" gives 2, and "FVSPLT FRM RS 10 TO RS 2"
            gives 5.

    Returns:
        The factor, or None if the text does not have the numbers. If a text has
        a split and a bonus issue, both count.
    """
    factor = None
    bonus = re.search(r"bonus\D*(\d+)\s*:\s*(\d+)", purpose, re.I)
    if bonus:
        new_shares = int(bonus[1])
        old_shares = int(bonus[2])
        if old_shares == 0:
            return None
        factor = 1 + new_shares / old_shares
    number = r"(\d+(?:\.\d+)?)"
    split = re.search(rf"spli?t.*?{number}\D+?{number}", purpose, re.I)
    if split:
        old_value = float(split[1])
        new_value = float(split[2])
        if new_value == 0:
            return None
        factor = (factor or 1) * old_value / new_value
    return factor
