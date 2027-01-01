# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""Answers the questions: a fund name in, official information out.

  Anveshi       one method for each question; the CLI and MCP server use it
  Store         the portfolios that the tool already read, saved as JSON
  FileWait      waits for a file that only the user can download, and reads it
  LookThrough   what the user owns through all funds and shares together
  Comparison    what two to five funds have in common
  Owners        which saved funds own a company, and which funds were not searched
  overlap       the overlap percentage of one pair of funds
  changes       what a fund manager bought and sold between two dates
  check_requirements   are the necessary packages and tools on this computer?
  check_setup   what works now, and which other tools can add something

Example:
  tool = Anveshi(Store())
  print(tool.get("hdfc flexi cap")["holdings"][0])
"""

import collections
import datetime
import difflib
import importlib
import importlib.metadata
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys

import anveshi
from anveshi import document
from anveshi import readers
from anveshi import regulators
from anveshi import sources

SUFFIXES = (".xlsx", ".xlsm", ".xls", ".csv", ".zip")
MONTHS_TO_TRY = 3  # Files usually appear about ten days after the month ends.
LIST_FILE = "schemes.json"
SETTINGS_FILE = "settings.json"
PARTS = (".crdownload", ".part", ".tmp", ".download")  # Files that a browser did not complete yet.
MIN_PYTHON = (3, 10)
INDIA = "India"
MAX_FOREIGN_OPTIONS = 5  # Names to select from, for each country other than India.
MAX_COMPARED = 5  # More funds do not fit on a screen.
MUCH_MORE_OWNERS = 5  # If a company has this many times more owners than the others, `who` answers for that one.
DAYS_UNTIL_OLD = 120  # The files of a quarter come about two months later.
FUND_OF_FUNDS_PCT = 50  # With more than this in other funds, `compare` opens those funds.


class Anveshi:
    """Answers questions about funds.

    Attributes:
        client: Makes the web requests.
        exchange: Prices and corporate actions of NSE and BSE.
        notes: Messages for the user about the last questions.
        store: The saved portfolios.
        today: The date of the question.
    """

    def __init__(self, store=None, client=None, today=None):
        if store is None:
            store = Store()
        if client is None:
            client = sources.WebClient()
        if today is None:
            today = datetime.date.today()
        self.store = store
        self.client = client
        self.today = today
        self.client.email = store.email()
        self.exchange = sources.Exchange(client, today)
        self.notes = []
        self.fund_list = None
        self.countries = [regulator(client, store, today) for regulator in regulators.REGULATORS]  # Without India.
        self.foreign_lists = {}  # Name of the country: its list of funds.
        self.refused_link = ""  # The last file that a website does not give to programs.
        self.without_date = []  # Funds in the last file that have no date, so they are not saved.

    def set_email(self, address=""):
        """Saves the email address that the SEC asks for. "" removes it.

        Raises:
            ValueError: This is not an email address.
        """
        address = address.strip()
        if address and not re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", address, re.ASCII):
            raise ValueError("This is not an email address. Write it like this: you@example.com")
        self.store.write(SETTINGS_FILE, {"email": address})
        self.client.email = address
        self.foreign_lists.clear()  # Try the SEC again.
        self.notes.clear()

    # Names.

    def registry(self):
        """Returns AMFI's list of funds. It is downloaded once a day.

        If AMFI is not available, this is the saved list. If there is no saved
        list, it is empty.
        """
        if self.fund_list is not None:
            return self.fund_list
        today = self.today.isoformat()
        saved = self.store.read_list()
        self.fund_list = sources.SchemeRegistry(saved["schemes"])
        if saved["date"] == today:
            return self.fund_list
        try:
            body = self.client.request("GET", sources.NAV_FILE).text
            self.fund_list = sources.read_nav_file(body)
        except (sources.RefusedError, readers.ParseError) as e:
            self.notes.append(f"AMFI's scheme list is not available ({e}).")
            if saved["date"]:
                self.notes.append(f"The tool used the list from {saved['date']}.")
            else:
                self.notes.append("The tool used the fund name as you gave it.")
            return self.fund_list
        self.store.save_list(today, self.fund_list.schemes)
        return self.fund_list

    def foreign_registry(self, country, is_download_ok=True):
        """Returns the list of funds of another country. The tool gets it one time each week.

        Args:
            country: One of `countries`.
            is_download_ok: False to look only in the saved data.
        """
        if country.name in self.foreign_lists:
            return self.foreign_lists[country.name]
        saved = self.store.read_list(country.list_file)
        week_ago = (self.today - datetime.timedelta(days=7)).isoformat()
        if saved["date"] < week_ago:
            if not is_download_ok:
                return sources.SchemeRegistry(saved["schemes"], False)
            try:
                saved["schemes"] = country.schemes(self.today.year)
                self.store.save_list(self.today.isoformat(), saved["schemes"], country.list_file)
            except sources.EmailNeededError:
                self.notes.append(
                    "The list of funds, USA, needs your email address. To add American funds, write the country before"
                    " the name, for example USA:voo."
                )
            except (sources.RefusedError, KeyError, ValueError, TypeError) as e:
                self.notes.append(f"The list of funds, {country.name}, is not available ({e}).")
        self.foreign_lists[country.name] = sources.SchemeRegistry(saved["schemes"], False)
        return self.foreign_lists[country.name]

    def find(self, name=""):
        """Finds the fund that a name, an ISIN or a symbol means, in all countries.

        If several funds agree, the error has a list of them, with the country after each name. The user can give such a
        name back: "Avanza Zero (Sweden)". "Sweden:avanza zero" means the same.

        Args:
            name: What the user typed.

        Returns:
            The fund.

        Raises:
            sources.NotFoundError: No fund agrees, or several do.
        """
        name, country = self.country_in(name)
        if country == INDIA:
            return self._find_in_india(name)
        if country is not None:
            return self._find_in(country, name)
        exact = self.registry().find_exact(name)
        for country in self.countries:  # The full name of a foreign fund, as the tool shows it.
            if exact is None:
                exact = self.foreign_registry(country, False).find_exact(name)
        if exact is not None:
            return exact
        code = name.strip().upper()
        if readers.is_isin(code) and not code.startswith("IN"):
            return self._find_foreign_isin(code)
        try:
            return self._find_in_india(name)
        except sources.NotFoundError as e:
            if readers.is_isin(code):
                raise
            in_india = e
        return self._find_in_all(name, in_india)

    def country_in(self, name):
        """Returns a name without its country, and the country: INDIA, one of `countries`, or None."""
        known = [(INDIA, INDIA.lower())]
        for country in self.countries:
            for word in country.words:
                known.append((country, word))
        text = name.strip()
        for country, word in known:
            if text.lower().startswith(f"{word}:"):
                return text[len(word) + 1 :].strip(), country
            if text.lower().endswith(f" ({word})"):
                return text[: -len(word) - 2].strip(), country
        return name, None

    def _find_in_all(self, name, in_india):
        """Finds a fund if India does not have exactly one that agrees.

        Args:
            name: What the user typed.
            in_india: The error with the funds of India: several that agree, or some that are similar.
        """
        options = []
        if in_india.has_several:
            options = [f"{option} ({INDIA})" for option in in_india.options]
        found = []
        for country in self.countries:
            try:
                found.append((country, self._find_in(country, name, not country.is_large)))
            except sources.NotFoundError as e:
                if e.has_several:
                    options.extend(e.options[:MAX_FOREIGN_OPTIONS])
            except sources.EmailNeededError:  # The notes say it. The user did not ask for this country.
                continue
        if len(found) == 1 and not options:
            return found[0][1]
        for country, scheme in found:
            options.append(f"{scheme.name} ({country.name})")
        if options:
            raise sources.NotFoundError(f"More than one fund agrees with “{name[:80]}”. Select one.", options, True)
        missing = [note for note in self.notes if note.startswith("The list of funds,")]
        for country in self.countries:
            if country.is_large and not self.foreign_registry(country, False).schemes:
                missing.append(f"To search in {country.name} too, write the country first: {country.name}:{name[:80]}")
        raise sources.NotFoundError(" ".join([str(in_india), *missing]), in_india.options)

    def _find_in(self, country, name, is_download_ok=True):
        """Finds a fund of one country. The names to select from have the country."""
        registry = self.foreign_registry(country, is_download_ok)
        if country.needs_email and not self.client.email and not registry.schemes:
            raise sources.EmailNeededError()
        if not registry.schemes:
            raise sources.NotFoundError(" ".join(self.notes))  # The reason why there is no list.
        try:
            return registry.find(name)
        except sources.NotFoundError as e:
            options = [f"{option} ({country.name})" for option in e.options]
            raise sources.NotFoundError(str(e), options, e.has_several) from e

    def _find_foreign_isin(self, isin):
        for country in self.countries:
            found = self.foreign_registry(country, not country.is_large).find_exact(isin)
            if found is not None:
                return found
        raise sources.NotFoundError(f"The tool did not find a fund with the ISIN {isin}. Give its name.")

    def _find_in_india(self, name):
        registry = self.registry()
        if registry.schemes:
            isin = self._isin_of_symbol(name, registry)
            if isin:
                return registry.find(isin)
            return registry.find(name)
        amc = sources.amc_from_name(name)
        if not amc:
            raise sources.NotFoundError(f"The tool could not identify the fund house of “{name}”.")
        return sources.Scheme(name, amc)

    def _isin_of_symbol(self, name, registry):
        """Returns the ISIN of an ETF from its symbol, for example NIFTYBEES. "" if it is not a symbol.

        The exchange file is a download, so this looks there only for one word
        that is not a part of the name of a fund.
        """
        symbol = name.strip().upper()
        if not re.fullmatch(r"[A-Z0-9&\-]{3,20}", symbol) or readers.is_isin(symbol):
            return ""
        key = readers.key(name)
        for scheme in registry.schemes:
            if key in readers.key(scheme.name):
                return ""
        quote = self.exchange.quote(symbol)
        if quote and quote["isin"].startswith("INF"):  # INF is a fund. A share has another start.
            return quote["isin"]
        return ""

    # Questions about one fund.

    def get(self, name="", month=""):
        """Returns the holdings and the sectors of a fund.

        Args:
            name: Name or ISIN of the fund.
            month: Month as YYYY-MM. If not given, the newest one.

        Returns:
            The portfolio (see `readers.PortfolioSheet.result`), with amc,
            category and sectors.

        Raises:
            sources.NotFoundError: No fund agrees with the name, or several do.
            sources.UserStepError: The user must download the file.
            ValueError: The month is not correct.
        """
        scheme = self.find(name)
        if scheme.country:
            return self._get_foreign(scheme, month)
        months = self._months_to_try(month)
        self.refused_link = ""
        first_problem = ""
        for candidate in months:
            found = self.store.find(scheme.name, candidate)
            # If the site said no, do not ask again for an older month.
            is_refused = "permit" in first_problem
            if found is None and not is_refused:
                found, problem = self._download(scheme, candidate)
                if self.refused_link:  # This month is published, and only a person can get its file.
                    month = candidate
                if first_problem == "":
                    first_problem = problem
            if found is None:
                continue
            if first_problem:
                self.notes.append(f"A newer file was not available: {first_problem}.")
            found["amc"] = scheme.amc
            found["category"] = scheme.category
            found["sectors"] = sectors(found["holdings"])
            return found
        if first_problem == "":
            first_problem = "the official page does not show a file for this fund that the tool can read"
        page = sources.AMC_PAGES.get(scheme.amc)
        raise sources.UserStepError(scheme.amc, month or months[0], first_problem, page, scheme.name, self.refused_link)

    def _get_foreign(self, scheme, month):
        """Returns the portfolio of a fund of another country."""
        if month:
            check_month(month)
        country = self.regulator_of(scheme)
        try:
            found = country.portfolio(scheme, month or "")
        except sources.RefusedError as e:
            found = self.store.find(scheme.name, month)
            if found is None or found.get("country") != country.name:
                raise
            self.notes.append(f"The tool used a saved portfolio, because a newer one was not available: {e}.")
        self.notes.extend(country.notes)
        country.notes.clear()
        if found is None:
            wanted = ""
            if month:
                period = {1: "month", 3: "quarter"}[country.months_between]
                wanted = f" for {month}. There is one for each {period}"
            raise ValueError(f"{scheme.name} ({country.name}) does not have a public portfolio{wanted}.")
        self._add_industries(found)
        found["amc"] = scheme.amc
        found["category"] = scheme.category
        found["sectors"] = sectors(found["holdings"])
        return found

    def _add_industries(self, found):
        """Adds industries that the source does not give. The Swedish files have them for many companies."""
        if any(holding["industry"] for holding in found["holdings"]):
            return
        known = {}
        for country in self.countries:
            if country.has_sectors:
                self.foreign_registry(country)  # This gets the file, if it is not here.
                known.update(country.sectors())
        for holding in found["holdings"]:
            if holding["type"] == "equity":
                holding["industry"] = known.get(holding["isin"])

    def regulator_of(self, scheme):
        """Returns the authority that publishes the data of a fund. Not for India."""
        for country in self.countries:
            if country.name == scheme.country:
                return country
        raise ValueError(f"The tool does not have funds of this country: {scheme.country}.")

    def _months_to_try(self, month):
        this_month = self.today.isoformat()[:7]
        if month:
            check_month(month)
            if month > this_month:
                raise ValueError(f"{month} is in the future.")
            return [month]
        months = []
        for months_ago in range(1, MONTHS_TO_TRY + 1):
            months.append(add_months(this_month, -months_ago))
        return months

    def _keep_link(self, url, problem):
        """Keeps the address of the first file that only a person can get."""
        if "permit" in problem and url.startswith("https://") and self.refused_link == "":
            self.refused_link = url

    def _download(self, scheme, month):
        """Downloads files until one contains the fund.

        Args:
            scheme: The fund.
            month: Month as YYYY-MM.

        Returns:
            Two values: the portfolio or None, and the problem as text. If the
            month is not published yet, there is no portfolio and no problem.
        """
        year, month_number = month.split("-")
        source = sources.source_for(self.client, scheme.amc, scheme.name)
        try:
            files = _best_first(scheme.name, source.files(int(year), int(month_number)))
        except sources.RefusedError as e:
            return None, str(e)
        except (ValueError, KeyError, TypeError, AttributeError):
            return None, f"{scheme.amc} changed its website, and the tool cannot read it"
        first_problem = ""
        names = []
        for url, _ in files[: source.max_files]:
            try:
                data = self.client.request("GET", url).content
                scheme_name = ""
                if source.is_exact:
                    scheme_name = scheme.name
                saved = self.import_bytes(sources.file_name(url), data, url, scheme_name)
            except (sources.RefusedError, readers.ParseError) as e:
                if first_problem == "":
                    first_problem = str(e)
                self._keep_link(url, str(e))
                continue
            found = self.store.find(scheme.name, month)
            if found is not None:
                return found, ""
            for item in saved:
                if item["as_of"].startswith(month):
                    names.append(item["scheme"])
        if not names:
            return None, first_problem
        # The AMC can still use an old name. Show it, but do not guess.
        problem = f"the AMC's files for {month} do not contain the name “{scheme.name}”"
        similar = difflib.get_close_matches(scheme.name, names, n=3, cutoff=0.5)
        if similar:
            problem += f". Similar names: {'; '.join(similar)}"
        return None, problem

    def about(self, name=""):
        """Returns NAV, expense ratio, size, benchmark, returns and risk.

        Args:
            name: Name or ISIN. The word direct or regular selects one plan.

        Returns:
            See `sources.AmfiFacts.about`.

        Raises:
            sources.NotFoundError: No fund agrees with the name, or several do.
        """
        scheme = self.find(name)
        if scheme.country:
            answer = self.regulator_of(scheme).about(scheme)
            return {"scheme": scheme.name, "country": scheme.country, **answer}
        facts = sources.AmfiFacts(self.client, scheme, self.today, self.notes)
        return facts.about(scheme.plans_for(name))

    def price(self, name=""):
        """Returns the last closing price of an ETF or a share.

        Args:
            name: Name of an ETF, or ISIN or symbol of an ETF or a share.

        Returns:
            See `sources.Exchange.quote`. For an ETF by name or ISIN, also its
            NAV and the difference.

        Raises:
            sources.NotFoundError: The exchanges do not list it.
            sources.RefusedError: The exchanges did not give a file.
        """
        code = name.strip().upper()
        is_code = re.fullmatch(r"[A-Z0-9&\-]{1,20}", code)
        if is_code and not code.startswith("INF"):  # INF is the ISIN of a fund.
            quote = self.exchange.quote(code)
            if quote:
                return quote
            if self.exchange.is_down():
                raise sources.RefusedError(self.exchange.problem)
        scheme = self.find(name)
        for isin in scheme.isins:
            quote = self.exchange.quote(isin)
            if quote:
                quote["scheme"] = scheme.name
                self._add_nav(quote, scheme)
                return quote
        if self.exchange.is_down():
            raise sources.RefusedError(self.exchange.problem)
        raise sources.NotFoundError(
            f"{scheme.name} is not in the price files of NSE and BSE. Only ETFs and shares have an exchange price."
        )

    def _add_nav(self, quote, scheme):
        """Adds the NAV of an ETF to its price, and the difference."""
        for plan in scheme.plans:
            if quote["isin"] in plan["isins"]:
                ratio = quote["close"] / plan["nav"]
                quote["nav"] = plan["nav"]
                quote["nav_date"] = plan["date"]
                quote["above_nav_pct"] = round(100 * (ratio - 1), 2)

    # Questions that need more than one portfolio.

    def changes(self, name="", old="", new=""):
        """Returns what the fund manager bought and sold.

        Args:
            name: Name or ISIN of the fund.
            old: First month as YYYY-MM. If not given, the one before `new`.
            new: Second month. If not given, the newest one.

        Returns:
            See `changes`.

        Raises:
            sources.NotFoundError: No fund agrees with the name, or several do.
            sources.UserStepError: The user must download a file.
        """
        after = self.get(name, new)
        if not old:
            months = 1
            for country in self.countries:
                if after.get("country") == country.name:
                    months = country.months_between
            old = add_months(after["as_of"][:7], -months)
        before = self.get(name, old)
        if before["as_of"] >= after["as_of"]:
            raise ValueError(f"The first month must be before the second: {before['as_of']}, {after['as_of']}.")
        result = changes(before, after)
        jumps = result["possible_split_or_bonus"]
        if jumps:
            start = datetime.date.fromisoformat(before["as_of"])
            end = datetime.date.fromisoformat(after["as_of"])
            self.exchange.explain(jumps, start, end)
            if self.exchange.problem:
                self.notes.append(f"The tool could not confirm all splits and bonus issues: {self.exchange.problem}.")
        return result

    def compare(self, names=(), month=""):
        """Returns the overlap of each pair of funds, and the shared holdings.

        Args:
            names: Two to five names or ISINs.
            month: Month as YYYY-MM. If not given, the newest for each fund.

        Returns:
            See `Comparison.result`.

        Raises:
            ValueError: The number of funds is not correct, or two names mean
                the same fund. `get` can raise other errors.
        """
        if len(names) < 2 or len(names) > MAX_COMPARED:
            raise ValueError(
                f"Give 2 to {MAX_COMPARED} funds, not {len(names)}. Put the name of each fund in quotation marks."
            )
        funds = []
        schemes = []
        missing = []
        for name in names:
            try:
                fund = self.get(name, month)
            except sources.UserStepError as e:
                missing.append(e)  # Try the others too, so that the user sees all the steps at one time.
                continue
            if fund["scheme"] in schemes:
                raise ValueError(f"Two names mean the same fund: {fund['scheme']}. Give different funds.")
            schemes.append(fund["scheme"])
            funds.append(self.prepare(fund, month))
        if len(missing) == 1:
            raise missing[0]
        if missing:
            raise sources.SeveralStepsError(missing)
        return Comparison(funds).result()

    def document(self, names=(), month="", files=(), is_quick=False, tell=None):
        """Makes the Comparative Fund Analysis of two funds: a PDF with performance, risk, cost and holdings.

        Args:
            names: Two names, ISINs or symbols. The funds can be from different countries.
            month: Month as YYYY-MM. If not given, the newest for each fund.
            files: Factsheets that the user has, as paths or `readers.FundDocument`. They add, for example, the managers
                and the benchmark returns.
            is_quick: True to leave out the history of NAVs. It takes some minutes the first time.
            tell: Shows a message to the user during the work.

        Returns:
            A dict with pdf (bytes), file (the usual name), code, funds and sections (the titles in the document).

        Raises:
            ValueError: There are not two funds. `get` can raise other errors.
        """
        if len(names) != 2:
            raise ValueError(f"The document compares two funds. You gave {len(names)}.")
        portfolios = [self.get(name, month) for name in names]
        if portfolios[0]["scheme"] == portfolios[1]["scheme"]:
            raise ValueError(f"Two names mean the same fund: {portfolios[0]['scheme']}. Give different funds.")
        prepared = [self.prepare(portfolio, month) for portfolio in portfolios]
        documents = []
        for file in files:
            if not isinstance(file, readers.FundDocument):
                file = readers.FundDocument(file)
            documents.append(file)
        funds = []
        for name, portfolio in zip(names, prepared, strict=True):
            facts = document.FundFacts(self, portfolio, self.find(name), name)
            facts.collect(is_quick, documents, tell)
            funds.append(facts)
        used = []
        for fund in funds:
            used.extend(source.get("file") for source in fund.sources)
        for paper in documents:
            if paper.name not in used:
                self.notes.append(f"{paper.name} is not about these two funds, so the document does not use it.")
        content = document.Analysis(funds, Comparison(prepared).result(), self.today).document()
        titles = []
        for part in content["parts"]:
            titles.extend(section["title"] for section in part["sections"])
        return {
            "pdf": document.write(content),
            "file": document.file_name(content["short"]),
            "code": content["code"],
            "funds": content["names"],
            "sections": titles,
        }

    def who(self, company=""):
        """Returns the saved funds that own a company, and what was not searched. It does not download portfolios.

        Args:
            company: Name of the company, or ISIN of its share. "Sweden:volvo" searches only the funds of Sweden.

        Returns:
            See `Owners.result`.

        Raises:
            sources.NotFoundError: The saved funds do not own such a company, or several companies agree.
            ValueError: There are no saved funds.
        """
        name, wanted = self.country_in(company)
        lists = []
        if wanted in (None, INDIA):
            lists.append((INDIA, self.registry().schemes))
        for country in self.countries:
            if wanted in (None, country):
                country.save_all()
                lists.append((country.name, self.foreign_registry(country, False).schemes))
        names = [country for country, _ in lists]
        funds = []
        for files in self.store.newest_files():
            if files[0].get("country", INDIA) in names:
                funds.append(files)
        days = {country.name: country.days_until_old for country in self.countries}
        return Owners(funds, lists, self.today, days).result(name)

    def prepare(self, fund, month=""):
        """Makes a portfolio ready for a `Comparison`.

        Args:
            fund: A portfolio from `get`.
            month: The month that you used for `get`.

        Returns:
            A copy that shows what is really in the fund: the holdings of the
            funds in a fund of funds, and one holding for all bars of a metal.
        """
        fund = self._open_fund_of_funds(fund, month)
        return _with_one_code_for_metal(fund)

    def _open_fund_of_funds(self, fund, month):
        """Returns a fund of funds with the holdings of the funds in it. Other funds do not change.

        Without this, a gold fund and the gold ETF that it owns have no overlap.
        """
        in_funds = sum(holding["weight_pct"] for holding in fund["holdings"] if holding["type"] == "fund")
        if in_funds <= FUND_OF_FUNDS_PCT:
            return fund
        positions = []
        for holding in fund["holdings"]:
            if holding["weight_pct"] > 0:
                positions.append({**holding, "value": holding["weight_pct"]})
        inside = self.lookthrough(positions, month)
        opened = {**fund, "holdings": [], "warnings": list(fund["warnings"])}
        for holding in inside["holdings"]:
            opened["holdings"].append({**holding, "weight_pct": holding["value"]})
        for holding in inside["not_covered"]:
            weight_pct = holding["weight_pct"] * inside["total_value"] / 100
            opened["holdings"].append({
                "isin": holding["isin"],
                "name": holding["fund"],
                "industry": None,
                "type": "fund",
                "weight_pct": weight_pct,
            })
            opened["warnings"].append(f"the tool could not open {holding['fund']}, so it is one holding here")
        return opened

    def lookthrough(self, positions=(), month=""):
        """Returns the combined exposure of holdings that the user shared.

        Args:
            positions: Holdings from `readers.normalise_positions`.
            month: Month as YYYY-MM. If not given, the newest for each fund.

        Returns:
            See `LookThrough.result`, with the problems of the funds
            that the tool could not get.
        """
        problems = []
        checked = []
        for position in positions:
            position = dict(position)  # Do not change the list of the caller.
            if is_fund(position):
                problem = self._find_fund_of(position, month)
                if problem:
                    problems.append({"fund": position["name"], "message": problem})
            elif not position["isin"]:
                quote = self.exchange.quote(position["name"])
                if quote:
                    position["isin"] = quote["isin"]
                elif self.exchange.is_down():
                    self.notes.append(
                        f"The tool could not find the ISIN of {position['name']}: {self.exchange.problem}."
                    )
            checked.append(position)
        result = LookThrough(self.store, month).result(checked)
        result["problems"] = problems
        return result

    def _find_fund_of(self, position, month):
        """Gets the portfolio of a fund that the user owns, and corrects its name.

        Returns:
            The problem as text, or "" if there is none.
        """
        query = position["name"]
        if position["isin"] and self.registry().schemes:
            query = position["isin"]
        try:
            position["name"] = self.get(query, month)["scheme"]
        except (sources.UserStepError, sources.NotFoundError) as e:
            return str(e)
        return ""

    # Files.

    def import_bytes(self, name="", data=b"", url="", scheme_name=""):
        """Reads a portfolio file and saves each scheme in it.

        Args:
            name: File name.
            data: Content of the file.
            url: Address of the file, if the tool downloaded it.
            scheme_name: The fund, if the file has one fund and can give it another name.

        Returns:
            For each scheme: scheme, as_of, holdings (a count) and warnings.

        Raises:
            readers.ParseError: The file does not have a portfolio.
        """
        for country in self.countries:
            if country.can_read(name, data):
                saved = country.import_file(name, data)
                self.foreign_lists.pop(country.name, None)
                self.store.save_list("", [], country.list_file)  # The tool makes the list again from the new file.
                return saved
        saved = []
        self.without_date = []
        portfolios = list(readers.PortfolioReader().read(name, data))
        if scheme_name and len(portfolios) == 1:
            portfolios[0]["scheme"] = scheme_name
        for found in portfolios:
            if not found["as_of"]:  # For example, a part of a fund that was closed. The others are good.
                self.without_date.append(found["scheme"])
                continue
            if url:
                found["source_url"] = url
            found["file"] = readers.file_mark(name, data)
            self.store.save(found)
            saved.append({
                "scheme": found["scheme"],
                "as_of": found["as_of"],
                "holdings": len(found["holdings"]),
                "warnings": found["warnings"],
            })
        if self.without_date and not saved:
            raise readers.ParseError(f"{self.without_date[0]}: the file does not give a statement date")
        if not saved:
            raise readers.ParseError(f"{name} does not contain a portfolio table with ISINs and weights")
        return saved

    def import_paths(self, paths=()):
        """Reads files that the user downloaded.

        Args:
            paths: Files or folders.

        Returns:
            The saved schemes, and a message for each file with a problem. One
            bad file does not stop the others.
        """
        files = []
        saved = []
        errors = []
        for path in paths:
            path = pathlib.Path(path).expanduser()
            if not path.is_dir():
                files.append(path)
                continue
            inside = [file for file in sorted(path.rglob("*")) if file.suffix.lower() in SUFFIXES]
            if not inside:
                errors.append(f"The folder {path} does not have Excel, CSV or zip files.")
            files.extend(inside)
        for file in files:
            try:
                name, data = readers.read_file(file)
                saved.extend(self.import_bytes(name, data))
                for scheme in self.without_date:
                    errors.append(f"{name}, {scheme}: the file does not give a statement date")
            except readers.ParseError as e:
                errors.append(str(e))
        return saved, errors


class Store:
    """The saved data: plain JSON files, one for each fund and month.

      ~/.anveshi/2026-11/hdfc-flexi-cap-fund.json
      ~/.anveshi/schemes.json

    Only this class knows how the data is saved. To use a database instead,
    change this class and nothing else.

    Attributes:
        root: The data folder.
    """

    def __init__(self, root=""):
        """Opens the data folder.

        Args:
            root: The folder. If not given, $ANVESHI_DATA or ~/.anveshi.
        """
        if not root:
            root = os.environ.get("ANVESHI_DATA")
        if not root:
            root = pathlib.Path.home() / ".anveshi"
        self.root = pathlib.Path(root)

    def problem(self):
        """Returns why the data folder cannot be used, or "" if it can."""
        folder = self.root
        while not folder.exists():  # The tool makes the folder later. Look at the one above it.
            folder = folder.parent
        if not folder.is_dir():
            return f"{folder} is a file, not a folder"
        if not os.access(folder, os.W_OK):
            return f"you do not have permission to write in {folder}"
        return ""

    def write(self, name="", content=None):
        """Writes a file in the data folder.

        Args:
            name: Name of the file.
            content: Plain data: dicts, lists, text and numbers.

        Raises:
            ValueError: The folder cannot be used.
        """
        problem = self.problem()
        if problem:
            raise ValueError(
                f"The tool cannot save in the data folder: {problem}. Use --data to select another folder."
            )
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write a new file, then rename it. If the tool stops, the old file stays.
        new_path = path.with_name(f"{path.name}.{os.getpid()}.new")
        new_path.write_text(json.dumps(content, indent=1, ensure_ascii=False) + "\n", "utf-8")
        new_path.replace(path)

    def write_bytes(self, name="", data=b""):
        """Saves a file as it is."""
        self.write(f"{name}.json", {"bytes": len(data)})  # This checks and makes the folder.
        (self.root / f"{name}.json").unlink()
        new_path = self.root / f"{name}.new"
        new_path.write_bytes(data)
        new_path.replace(self.root / name)

    def email(self):
        """Returns the email address for the SEC, or "" if the user did not give one."""
        saved = readers.read_json(self.root / SETTINGS_FILE)
        if isinstance(saved, dict):
            return saved.get("email", "")
        return ""

    # The list of funds.

    def read_list(self, file=LIST_FILE):
        """Returns a saved list of funds: its date and its schemes.

        If there is no list, the date is "" and there are no schemes.
        """
        saved = readers.read_json(self.root / file)
        # A list from another version of the tool can have other fields.
        if not isinstance(saved, dict) or saved.get("version") != anveshi.__version__:
            return {"date": "", "schemes": []}
        schemes = []
        for item in saved["schemes"]:
            schemes.append(sources.Scheme(**item))
        return {"date": saved["date"], "schemes": schemes}

    def save_list(self, date="", schemes=(), file=LIST_FILE):
        """Saves the list of funds.

        Args:
            date: Today, as YYYY-MM-DD.
            schemes: The funds.
            file: Name of the file. Each country has one.
        """
        items = [vars(scheme) for scheme in schemes]
        self.write(file, {"version": anveshi.__version__, "date": date, "schemes": items})

    # The portfolios.

    def save(self, portfolio):
        """Saves a portfolio.

        Raises:
            readers.ParseError: The portfolio does not have a date.
        """
        if not portfolio["as_of"]:
            raise readers.ParseError(f"{portfolio['scheme']}: the file does not give a statement date")
        month = portfolio["as_of"][:7]
        file = _file_name_of(portfolio["scheme"])
        if portfolio.get("country"):
            name = readers.plain_name(portfolio["scheme"]).replace("+", " plus")  # “Optimal” and “Optimal +”.
            file = _file_name_of(f"{portfolio['country']} {name}")
        self.write(f"{month}/{file}.json", portfolio)

    def find(self, name="", month=""):
        """Finds a saved portfolio.

        Args:
            name: Name of the fund. The spelling can be a little different.
            month: Month as YYYY-MM. If not given, the newest one.

        Returns:
            The portfolio, or None.
        """
        months = [month]
        if not month:
            months = self._months()
        for candidate in months:
            portfolio = self._find_in_month(name, candidate)
            if portfolio is not None:
                return portfolio
        return None

    def _find_in_month(self, name, month):
        same_name = []
        almost_same_name = []
        for portfolio in self._read_month(month):
            saved_name = portfolio["scheme"]
            if saved_name.lower() == name.lower():  # Some ETFs have a file for Growth and one for IDCW.
                return portfolio
            if portfolio.get("country"):  # In other countries, a name that is almost the same is another fund.
                continue
            if readers.key(saved_name) == readers.key(name):
                same_name.append(portfolio)
            if readers.loose_key(saved_name) == readers.loose_key(name):
                almost_same_name.append(portfolio)
        if same_name:
            return same_name[-1]
        if len(almost_same_name) == 1:
            return almost_same_name[0]
        return None

    def newest_files(self):
        """Returns the newest portfolio of each fund, and the one before it if it is saved: [[new, old], [new], ...]."""
        funds = {}
        for month in self._months():
            for portfolio in self._read_month(month):
                name = readers.key(portfolio["scheme"])
                if portfolio.get("country"):
                    name = portfolio["scheme"].lower()
                files = funds.setdefault((portfolio.get("country"), name), [])
                if len(files) == 2:
                    continue
                if files and files[-1]["as_of"] == portfolio["as_of"]:  # Some ETFs have a file for Growth and for IDCW.
                    continue
                files.append(portfolio)
        return list(funds.values())

    def _months(self):
        """Returns the months in the data folder, newest first."""
        months = []
        for folder in self.root.glob("20??-??"):
            if folder.is_dir():
                months.append(folder.name)
        return sorted(months, reverse=True)

    def _read_month(self, month):
        """Returns the portfolios of a month. Leaves out damaged files."""
        check_month(month)
        needed = {"scheme", "as_of", "holdings", "residual_pct", "warnings"}
        portfolios = []
        for file in sorted((self.root / month).glob("*.json")):
            portfolio = readers.read_json(file)
            if isinstance(portfolio, dict) and needed.issubset(portfolio):
                portfolios.append(portfolio)
        return portfolios

    def check_files(self):
        """Looks at the saved files, without a change.

        Returns:
            A dict with months, portfolios (how many) and damaged (the files
            that the tool cannot read).
        """
        months = self._months()
        portfolios = 0
        damaged = []
        for month in months:
            files = list((self.root / month).glob("*.json"))
            for file in files:
                if readers.read_json(file) is None:
                    damaged.append(str(file))
                else:
                    portfolios += 1
        return {"months": months, "portfolios": portfolios, "damaged": damaged}


class FileWait:
    """Waits for a portfolio file that the user downloads in a browser, and reads it.

    There are two places. `web.DownloadWindow` saves files in a folder of Anveshi, so there each new file counts. If the
    user has another browser, the file comes to the usual folder for downloads. There, only new Excel, CSV and zip files
    count. A portfolio goes from there to the folder of Anveshi, and other files stay where they are.

    Attributes:
        folder: The usual folder for downloads, or `own_folder` if Anveshi cannot look there.
        own_folder: The folder `files` in the data folder of Anveshi.
        message: What happened to the last file, for the user. "" if there was none.
    """

    def __init__(self, tool, step, window_folder=None):
        """Remembers the files that are there now.

        Args:
            tool: The Anveshi object.
            step: The `sources.UserStepError` that says which file is necessary.
            window_folder: Where the window of Anveshi saves files. If not given, `own_folder`.
        """
        self.tool = tool
        self.step = step
        self.message = ""
        self.own_folder = tool.store.root / "files"
        self.window_folder = window_folder or self.own_folder
        self.own_folder.mkdir(parents=True, exist_ok=True)
        self.window_folder.mkdir(parents=True, exist_ok=True)
        self.folder = downloads_folder()
        try:
            list(self.folder.iterdir())
        except OSError:  # It is not there, or macOS does not permit it.
            self.folder = self.own_folder
        self.old_folders = {item for item in self.folder.iterdir() if item.is_dir()}
        self.seen = self._files()
        self.before = self.seen  # The files at the last look.

    def look(self):
        """Looks one time for new files, and reads them. Returns True if the portfolio is there now."""
        files = self._files()
        found = False
        for file, state in files.items():
            if self.seen.get(file) == state or found:
                continue
            if self.before.get(file) != state:  # It is new, so the browser can still be busy. Read it at the next look.
                self.message = f"Anveshi sees {file.name}, and reads it now."
                continue
            self.seen[file] = state
            found = self._read(file)
        self.before = files
        return found

    def _files(self):
        """Returns the size and the time of each file that can be a portfolio."""
        items = []
        for item in self.folder.iterdir():
            if item.suffix.lower() in SUFFIXES:
                items.append(item)
            if item.is_dir() and item not in self.old_folders:  # Safari opens a zip file itself, and makes a folder.
                items.extend(file for file in item.iterdir() if file.suffix.lower() in SUFFIXES)
        for folder in {self.own_folder, self.window_folder}:
            items.extend(folder.iterdir())
        files = {}
        for item in items:
            is_part = item.suffix.lower() in PARTS or item.name.startswith(".")
            is_busy = item.with_name(f"{item.name}.part").exists()  # Firefox.
            if is_part or is_busy or item.is_symlink() or not item.is_file():
                continue
            try:
                state = item.stat()
            except OSError:  # The browser gave the file another name in the meantime.
                continue
            if state.st_size > 0:
                files[item] = (state.st_size, state.st_mtime_ns)
        return files

    def _read(self, file):
        try:
            name, data = readers.read_file(file)
            if readers.is_pdf(data):  # Most fund houses have a factsheet next to the portfolio.
                self.message = f"{name} is a PDF, probably a factsheet. Download {self.step.file}."
                return False
            saved = self.tool.import_bytes(name, data)
        except readers.ParseError as e:
            self.message = f"Anveshi cannot use this file: {e}"
            return False
        self._move(file)
        if self.tool.store.find(self.step.scheme, self.step.month) is not None:
            return True
        names = ", ".join(f"{item['scheme']} of {item['as_of']}" for item in saved[:3])
        if len(saved) > 3:
            names = f"{names} and {len(saved) - 3} more funds"
        self.message = (
            f"Anveshi saved {names} from {name}. But it needs {self.step.scheme} for {self.step.month}, and that is not"
            " in this file."
        )
        return False

    def _move(self, file):
        """Moves a file to the folder of Anveshi. If there is a file with this name, the new one gets a number."""
        if file.parent == self.own_folder:
            return
        place = self.own_folder / file.name
        number = 2
        while place.exists():
            place = self.own_folder / f"{file.stem} {number}{file.suffix}"
            number += 1
        try:
            shutil.move(file, place)
        except OSError:  # On Windows, another program can still use the file. The portfolio is saved already.
            return
        state = place.stat()
        self.seen[place] = (state.st_size, state.st_mtime_ns)


def downloads_folder(home=None, system=""):
    """Returns the folder where browsers save files. Its name can be in another language.

    Args:
        home: Home folder of the user.
        system: For tests. If not given, the system of this computer, for example "win32".
    """
    if home is None:
        home = pathlib.Path.home()
    if not system:
        system = sys.platform
    if system == "win32":
        import winreg  # Only Windows has it.

        folders = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, folders) as key:
                return pathlib.Path(winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")[0])
        except OSError:
            return home / "Downloads"
    settings = home / ".config/user-dirs.dirs"  # Linux: XDG_DOWNLOAD_DIR="$HOME/Hämtningar"
    if settings.exists():
        found = re.search(r'^XDG_DOWNLOAD_DIR="(.+)"', settings.read_text("utf-8", "replace"), re.M)
        if found:
            return pathlib.Path(found[1].replace("$HOME", str(home)))
    return home / "Downloads"


def check_month(month=""):
    """Returns the month if it has the form YYYY-MM.

    The month becomes part of a path, so other text is not permitted.

    Raises:
        ValueError: The month has another form.
    """
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        raise ValueError(f"Write the month like this: 2026-11. You gave: {month}")
    return month


def add_months(month="", count=1):
    """Returns the month that is `count` months after a month (YYYY-MM)."""
    year, number = month.split("-")
    months = int(year) * 12 + int(number) - 1 + count
    return f"{months // 12}-{months % 12 + 1:02d}"


def _best_first(name, files):
    """Puts the files whose title has the name of the fund first.

    If there is such a file, the others are probably of no use. Three of them
    stay, because a title can be wrong.
    """
    named = []
    others = []
    for url, title in files:
        short_title = re.sub(r"\.\w+$", "", title)  # Without ".xlsx".
        has_name = readers.key(name) in readers.key(short_title)
        has_almost_name = readers.loose_key(name) in readers.loose_key(title)
        if has_name or has_almost_name:
            named.append((url, title))
        else:
            others.append((url, title))
    if named:
        return named + others[:3]
    return others


def _file_name_of(scheme_name):
    """Returns a file name for a fund: letters, digits and hyphens only."""
    name = re.sub(r"\(.*?\)", "", scheme_name.lower())
    name = re.sub(r"[^a-z0-9]+", "-", name)
    name = name.strip("-")[:100]
    if not name:
        return "fund"
    return name


# -----------------------------------------------------------------------------
# Answers that need more than one portfolio. No downloads and no files here.
# -----------------------------------------------------------------------------


MAX_DEPTH = 3  # A fund of funds of funds.


class LookThrough:
    """Opens each fund that the user owns, and adds up the shares in them."""

    def __init__(self, store=None, month=""):
        """Prepares the answer.

        Args:
            store: The saved portfolios.
            month: Month as YYYY-MM. If not given, the newest for each fund.
        """
        self.store = store
        self.month = month
        self.holdings = {}  # The combined holdings, by ISIN.
        self.cash = 0.0
        self.opened = []  # Funds that the tool could open.
        self.not_covered = []  # Funds that the tool could not open.

    def result(self, positions=()):
        """Returns the combined exposure.

        Args:
            positions: Holdings from `readers.normalise_positions`.

        Returns:
            A dict with total_value, covered_pct, funds, not_covered,
            cash_derivatives_other_pct, holdings, sectors and notes. In
            holdings, `via` gives the part that comes through each fund.

        Raises:
            ValueError: The positions have no value.
        """
        total = sum(position["value"] for position in positions)
        if total <= 0:
            raise ValueError("The holdings have no value.")
        for position in positions:
            self._add_position(position, total)
        not_covered_pct = sum(fund["weight_pct"] for fund in self.not_covered)
        exact_weights = []  # Not rounded, so that the sectors add up correctly.
        for holding in self.holdings.values():
            weight_pct = 100 * holding["value"] / total
            exact_weights.append({"industry": holding["industry"], "weight_pct": weight_pct})
        return {
            "total_value": round(total, 2),
            "covered_pct": round(100 - not_covered_pct, 2),
            "funds": self.opened,
            "not_covered": self.not_covered,
            "cash_derivatives_other_pct": round(100 * self.cash / total, 2),
            "holdings": self._combined(total),
            "sectors": sectors(exact_weights),
            "notes": self._notes(positions),
        }

    def _add_position(self, position, total):
        """Adds one holding of the user: a fund or a share."""
        name = position["name"]
        value = position["value"]
        weight_pct = round(100 * value / total, 2)
        fund = self.store.find(name, self.month)
        if fund is not None:
            self.opened.append({
                "fund": name,
                "filed_as": fund["scheme"],
                "as_of": fund["as_of"],
                "value": round(value, 2),
                "weight_pct": weight_pct,
                "warnings": fund["warnings"],
            })
            self._open(fund, value, name, 1, [position["isin"]])
        elif is_fund(position):
            self.not_covered.append({"fund": name, "isin": position["isin"], "weight_pct": weight_pct})
        else:
            share = {"isin": position["isin"], "name": name, "industry": None, "type": "equity"}
            self._add(share, value, "direct")

    def _open(self, fund, value, via, depth, open_isins):
        """Adds the holdings of a fund, and of the funds in it.

        Args:
            fund: The portfolio to open.
            value: Money that the user has in it.
            via: Name of the fund that the user owns.
            depth: 1 for that fund, 2 for a fund in it, and so on.
            open_isins: Funds that are open now. Two funds can own each other,
                and this stops an endless loop.
        """
        for holding in fund["holdings"]:
            part = value * holding["weight_pct"] / 100
            isin = holding["isin"]
            inner_fund = None
            if holding["type"] == "fund" and depth < MAX_DEPTH and isin not in open_isins:
                inner_fund = self.store.find(holding["name"], self.month)
            if inner_fund is None or inner_fund["scheme"] == fund["scheme"]:
                self._add(holding, part, via)
            else:
                self._open(inner_fund, part, via, depth + 1, [*open_isins, isin])
        self.cash += value * fund["residual_pct"] / 100

    def _add(self, holding, value, via):
        """Adds an amount of one share, bond or fund to the combined holdings."""
        key = holding["isin"]
        if not key:
            key = holding["name"]
        if key not in self.holdings:
            self.holdings[key] = {
                "isin": holding["isin"],
                "name": holding["name"],
                "industry": holding["industry"],
                "type": holding["type"],
                "value": 0.0,
                "via": {},
            }
        known = self.holdings[key]
        if not known["industry"]:
            known["industry"] = holding["industry"]
        known["value"] += value
        known["via"][via] = known["via"].get(via, 0.0) + value

    def _combined(self, total):
        """Returns the holdings as per cent of the total, largest first."""
        combined = []
        for holding in _largest_first(self.holdings.values(), "value"):
            via = {}
            for fund in sorted(holding["via"], key=holding["via"].get, reverse=True):
                via[fund] = round(100 * holding["via"][fund] / total, 4)
            combined.append({
                "isin": holding["isin"],
                "name": holding["name"],
                "industry": holding["industry"],
                "type": holding["type"],
                "weight_pct": round(100 * holding["value"] / total, 4),
                "value": round(holding["value"], 2),
                "via": via,
            })
        return combined

    def _notes(self, positions):
        notes = ["Fund weights are from each fund's statement date, not today."]
        dates = {fund["as_of"] for fund in self.opened}
        if len(dates) > 1:
            notes.append("Funds have different statement dates; see as_of on each.")
        without_isin = []
        for position in positions:
            if not position["isin"] and position["name"] in self.holdings:
                without_isin.append(position["name"])
        if without_isin:
            notes.append(
                f"No ISIN given for direct holdings {', '.join(without_isin)};"
                " they are not merged with the same stock held through funds."
            )
        return notes


def _largest_first(items, field):
    """Sorts dicts by one number, without its sign."""
    return sorted(items, key=lambda item: abs(item[field]), reverse=True)


def is_fund(position):
    """Returns True if a holding is a fund or an ETF, not a share."""
    if position.get("type"):
        kind = str(position["type"]).lower()
        return kind in ("fund", "etf", "mf", "mutual fund")
    if position["isin"]:
        return position["isin"].startswith("INF")
    name = position["name"].lower()
    return " fund" in name or " etf" in name or "fof" in name


def sectors(holdings=()):
    """Adds up the weights of holdings by industry, largest first. Empty if the source does not give industries."""
    total = {}
    if not any(holding["industry"] for holding in holdings):
        return []
    for holding in holdings:
        industry = holding["industry"]
        if not industry:
            industry = "Unclassified"
        total[industry] = total.get(industry, 0.0) + holding["weight_pct"]
    result = []
    for industry in sorted(total, key=total.get, reverse=True):
        result.append({"industry": industry, "weight_pct": round(total[industry], 2)})
    return result


# Long names of fund houses, for places without space.
SHORT_HOUSES = {
    "Aditya Birla Sun Life": "Aditya Birla",
    "Baroda BNP Paribas": "Baroda BNP",
    "Canara Robeco": "Canara",
    "Franklin India": "Franklin",
    "Länsförsäkringar": "LF",
    "ICICI Prudential": "ICICI",
    "Mirae Asset": "Mirae",
    "Motilal Oswal": "Motilal",
    "Nippon India": "Nippon",
    "Swedbank Robur": "Robur",
}


def short_name(name=""):
    """Returns a name without the words that say nothing: Fund, Ltd or Limited at the end, and what it is by law."""
    return re.sub(r"(?<!of)\s+(fund|ltd\.?|limited\.?)$", "", readers.without_legal_words(name), flags=re.I)


def short_names(schemes=()):
    """Returns a short name for each of these funds, for tables that show them together.

    Words that all names have at the start or at the end do not help to see the
    difference: "SBI Large Cap" and "DSP Large Cap" become "SBI" and "DSP".
    """
    names = [short_name(scheme).split() for scheme in schemes]
    for place in (0, -1):  # The first word, then the last word.
        while min(len(words) for words in names) > 1 and len({words[place].lower() for words in names}) == 1:
            for words in names:
                words.pop(place)
    result = []
    for words in names:
        name = " ".join(words)
        for house, short_house in SHORT_HOUSES.items():
            name = name.replace(house, short_house)
        result.append(name)
    return result


class Comparison:
    """What two to five funds have in common.

    Each fund gets a letter: A, B, C, D or E. The letters keep the tables small.
    """

    def __init__(self, funds=()):
        """Sets the letters.

        Args:
            funds: Portfolios from `Anveshi.get`.
        """
        if len({fund.get("country", "") for fund in funds}) > 1:
            funds = [_with_large_industries(fund) for fund in funds]
        self.funds = funds
        self.letters = "ABCDE"[: len(funds)]

    def result(self):
        """Returns the comparison as plain data.

        Returns:
            A dict with funds, pairs (highest overlap first), shared (holdings
            that two or more funds have), in_all_count, industries, sources (only
            for countries other than India) and warnings.
        """
        industries = self._industries()
        shared = self._shared()
        in_all = [holding for holding in shared if holding["fund_count"] == len(self.funds)]
        return {
            "funds": self._funds(),
            "pairs": self._pairs(industries),
            "shared": shared,
            "in_all_count": len(in_all),
            "industries": industries,
            "sources": sorted({fund["source"] for fund in self.funds if fund.get("source")}),
            "warnings": self._warnings(),
        }

    def _funds(self):
        rows = []
        names = short_names([fund["scheme"] for fund in self.funds])
        for letter, name, fund in zip(self.letters, names, self.funds, strict=True):
            rows.append({
                "letter": letter,
                "scheme": fund["scheme"],
                "short_name": name,
                "as_of": fund["as_of"],
                "holdings_count": len(fund["holdings"]),
                "new_pct": self._new_pct(fund),
            })
        return rows

    def _new_pct(self, fund):
        """Returns the part of a fund that no other fund here has.

        If A has 5% of a share, and the largest weight in the others is 3%, then
        2% is new.
        """
        largest = {}
        for other in self.funds:
            if other is fund:
                continue
            for holding in other["holdings"]:
                isin = holding["isin"]
                largest[isin] = max(largest.get(isin, 0.0), holding["weight_pct"])
        new_pct = 0.0
        for holding in fund["holdings"]:
            new_pct += max(0.0, holding["weight_pct"] - largest.get(holding["isin"], 0.0))
        return round(new_pct, 2)

    def _pairs(self, industries):
        pairs = []
        for second in range(1, len(self.funds)):
            for first in range(second):
                both = overlap(self.funds[first], self.funds[second])
                same_industries = self._same_industries(industries, self.letters[first], self.letters[second])
                pairs.append({
                    "pair": f"{self.letters[first]} + {self.letters[second]}",
                    "first": both["a"],
                    "second": both["b"],
                    "overlap_pct": both["overlap_pct"],
                    "shared_count": both["common_count"],
                    "same_industries_pct": same_industries,
                })
        pairs.sort(key=lambda pair: (-pair["overlap_pct"], pair["pair"]))
        return pairs

    def _industries(self):
        """Returns the weight of each industry in each fund, and its largest share. Largest industry first.

        Only shares have an industry. For a bond, the files give a rating.
        """
        name_of = {}  # Fund houses write one name in different ways: "IT - Software", "It - Software".
        industry_of = {}  # A few shares have another industry in another file. The first one counts.
        found = {}
        for letter, fund in zip(self.letters, self.funds, strict=True):
            for holding in _largest_first(fund["holdings"], "weight_pct"):
                name = holding["industry"] or ""
                key = re.sub(r"[^a-z]", "", name.lower().replace("&", "and"))
                if holding["type"] != "equity" or not key or holding["weight_pct"] <= 0:
                    continue
                key = industry_of.setdefault(holding["isin"], key)
                name = name_of.setdefault(key, name)
                if key not in found:
                    found[key] = {"industry": name, "weights_pct": {}, "largest": {}}
                weights = found[key]["weights_pct"]
                weights[letter] = weights.get(letter, 0.0) + holding["weight_pct"]
                found[key]["largest"].setdefault(letter, holding["name"])
        industries = sorted(found.values(), key=lambda item: -sum(item["weights_pct"].values()))
        for industry in industries:
            for letter, weight_pct in industry["weights_pct"].items():
                industry["weights_pct"][letter] = round(weight_pct, 2)
        return industries

    def _same_industries(self, industries, first, second):
        """Returns the overlap of industries: the smaller weight of each one, added up.

        None if one of the funds has no shares, or if its source does not give industries.
        """
        same = 0.0
        total = {first: 0.0, second: 0.0}
        for industry in industries:
            weights = industry["weights_pct"]
            same += min(weights.get(first, 0.0), weights.get(second, 0.0))
            for letter in total:
                total[letter] += weights.get(letter, 0.0)
        if total[first] == 0 or total[second] == 0:
            return None
        return round(same, 2)

    def _shared(self):
        """Returns the holdings of two or more funds. Those that all the funds have come first."""
        found = {}
        for letter, fund in zip(self.letters, self.funds, strict=True):
            for holding in fund["holdings"]:
                isin = holding["isin"]
                if isin not in found:
                    found[isin] = {
                        "isin": isin,
                        "name": holding["name"],
                        "type": holding["type"],
                        "fund_count": 0,
                        "weights_pct": {},
                    }
                found[isin]["fund_count"] += 1
                found[isin]["weights_pct"][letter] = holding["weight_pct"]
        shared = [holding for holding in found.values() if holding["fund_count"] > 1]
        shared.sort(key=lambda holding: (-holding["fund_count"], -sum(holding["weights_pct"].values())))
        return shared

    def _warnings(self):
        warnings = []
        months = {fund["as_of"][:7] for fund in self.funds}
        # India has each month. Other countries have only some months, so the month to compare is one of theirs.
        foreign_months = {fund["as_of"][:7] for fund in self.funds if fund.get("country")}
        if len(months) > 1:
            warnings.append(
                "The funds have data from different months, so the overlap is not exact."
                f" To compare one month, add --month {min(foreign_months or months)}."
            )
        if len({fund.get("country", "") for fund in self.funds}) > 1:
            warnings.append(
                "The funds are from different countries, so the industries are in 11 large groups. A company can have"
                " a code for each country, for example Infosys in India and in the USA. The tool does not count such a"
                " company as the same."
            )
        for fund in self.funds:
            compared = sum(holding["weight_pct"] for holding in fund["holdings"] if holding["weight_pct"] > 0)
            if compared < 10:
                warnings.append(
                    f"{fund['scheme']} keeps almost all its money in cash and loans of some days, not in shares."
                    " For this reason, an overlap of 0% is normal."
                )
            elif compared < 80:
                warnings.append(
                    f"The tool could compare only {compared:.0f}% of {fund['scheme']}."
                    " The remainder is cash, derivatives or items without an ISIN."
                )
            for warning in fund["warnings"]:
                warnings.append(f"{fund['scheme']}: {warning}")
        return warnings


# Each country has its own list of industries. To compare countries, the tool uses the 11 groups in the Swedish files.
# The first line that agrees counts.
LARGE_INDUSTRIES = (
    ("Real estate", r"realty|real estate|reit"),
    ("Health care", r"pharma|health|biotech|drug|medical|life science"),
    (
        "Information technology",
        r"software|semicond|computer|it - |^it |information|technology hardware|electronic comp",
    ),
    ("Utilities", r"^power|^gas$|electric util|other util|utilities"),
    ("Communication", r"telecom|media|entertain|interactive|cable|wireless|film|communication"),
    ("Financials", r"bank|financ|insur|capital market|payment|holdings$|asset manage"),
    ("Energy", r"petrol|^oil|fuel|coal|energy|exploration"),
    (
        "Daily goods",
        r"food|beverage|fmcg|household prod|personal prod|tobacco|cigar|staples|non durables|drink|distill",
    ),
    ("Materials", r"cement|metal|chemical|fertili|paper|mineral|mining|industrial gases|^gold|^silver|material"),
    (
        "Industrials",
        r"industrial|capital goods|aerospace|construct|electrical|commercial|transport|railroad|^road|diversified",
    ),
    (
        "Consumer goods and services",
        r"auto|consumer|retail|leisure|hotel|restaurant|textile|apparel|footwear|appliance",
    ),
)


def large_industry(name=""):
    """Returns which of the 11 groups an industry is in, or None if the tool does not know."""
    for group, _ in LARGE_INDUSTRIES:
        if name == group:
            return name
    for group, words in LARGE_INDUSTRIES:
        if re.search(words, name.lower()):
            return group
    return None


def _with_large_industries(fund):
    holdings = []
    for holding in fund["holdings"]:
        holdings.append({**holding, "industry": large_industry(holding["industry"] or "")})
    return {**fund, "holdings": holdings}


def _with_one_code_for_metal(fund):
    """Returns a fund whose bars of gold are one holding, and also its bars of silver.

    Bars do not have a usual ISIN: each fund house has its own code for them.
    Without this, two gold ETFs have no overlap.
    """
    holdings = []
    bars = {}
    for holding in fund["holdings"]:
        isin = holding["isin"]
        metal = re.search(r"\b(gold|silver)\b", holding["name"].lower())
        if metal is None or not (isin.startswith("IDIA") or re.search("GOLD|SILVER", isin)):
            holdings.append(holding)
            continue
        code = metal[1].upper()
        if code not in bars:
            bars[code] = {**holding, "isin": code, "name": code.capitalize(), "weight_pct": 0.0}
            holdings.append(bars[code])
        bars[code]["weight_pct"] += holding["weight_pct"]
    return {**fund, "holdings": holdings}


class Owners:
    """Finds the funds that own a company, and says which funds were not searched.

    A company can have more than one ISIN, for example after a split. See `issuer`.
    """

    def __init__(self, funds=(), lists=(), today=None, days_until_old=None):
        """Sets where to search.

        Args:
            funds: For each fund, its newest portfolio and, if it is saved, the one before: [[new, old], [new]].
            lists: The names of the countries, and all their funds as `sources.Scheme`.
            today: The date of the question.
            days_until_old: For each country that is not India, how old a file can be without a newer one.
        """
        self.funds = funds
        self.lists = lists
        self.today = today
        self.days_until_old = days_until_old or {}
        self.companies = {}  # The code from `issuer`: how often each name of the company is used.
        self.owners = {}  # The code: the funds that own its shares now.
        for files in funds:
            for portfolio in files:
                self._add_companies(portfolio, portfolio is files[0])

    def _add_companies(self, portfolio, is_newest):
        for holding in portfolio["holdings"]:
            if not _is_share(holding):
                continue
            code = issuer(holding["isin"])
            self.companies.setdefault(code, collections.Counter())[holding["name"]] += 1
            owners = self.owners.setdefault(code, set())
            if is_newest:
                owners.add((portfolio.get("country"), portfolio["scheme"]))

    def result(self, name=""):
        """Finds the owners of a company.

        Args:
            name: Name of the company, or ISIN of its share.

        Returns:
            A dict with
              company, isins
              funds: the owners, the largest percentage first: scheme, country, as_of, weight_pct, change, and
                quantity_change_pct. The change is one of new, added, cut, same, possible_split_or_bonus, or None if
                there is no older portfolio.
              sold: funds that owned it in their older portfolio, and do not own it now
              bonds_only: how many funds own bonds of the company, but no shares
              funds_of_funds: how many funds mostly own other funds, which the tool did not open
              others: other companies that agree with the name
              searched_count, searched (each fund), coverage (for each fund house of India and each other country)
              not_searched: fund_houses and countries without a saved fund, funds_of_these_houses, and has_list: False
                if AMFI's list is not here, because then the missing fund houses are not known
              missing: funds of India that are not saved, although other funds of the same fund house are
              warnings
        """
        if not self.funds:
            raise ValueError(
                "There are no saved funds to search. First get some funds, for example:"
                " anveshi get parag parikh flexi cap"
            )
        code, others = self._find(name)
        isins = set()
        rows = []
        sold = []
        bonds_only = 0
        funds_of_funds = 0
        for files in self.funds:
            for holding in files[0]["holdings"]:
                if issuer(holding["isin"]) == code and _is_share(holding):
                    isins.add(holding["isin"])
            row = self._row(files, code)
            if row["change"] == "exited":
                sold.append(row)
            elif row["weight_pct"] is not None:
                rows.append(row)
            elif any(issuer(holding["isin"]) == code for holding in files[0]["holdings"]):
                bonds_only += 1
            elif sum(item["weight_pct"] for item in files[0]["holdings"] if item["type"] == "fund") > FUND_OF_FUNDS_PCT:
                funds_of_funds += 1
        answer = {
            "company": self._name(code),
            "isins": sorted(isins),
            "funds": _largest_first(rows, "weight_pct"),
            "sold": _largest_first(sold, "old_weight_pct"),
            "bonds_only": bonds_only,
            "funds_of_funds": funds_of_funds,
            "others": others,
        }
        answer.update(self._coverage(rows))
        return answer

    # The company.

    def _name(self, code):
        """Returns the name that most funds use."""
        return self.companies[code].most_common(1)[0][0]

    def _find(self, name):
        """Returns the code of the company that a name means, and the names of the others that agree."""
        code = issuer(name.strip().upper())
        if readers.is_isin(name.strip().upper()) and code in self.companies:
            return code, []
        codes = self._codes_with(name)
        if not codes:
            raise sources.NotFoundError(self._not_found(name), self._similar(name))
        codes.sort(key=lambda code: len(self.owners[code]), reverse=True)
        code = self._best(name, codes)
        if code == "":
            names = [self._name(code) for code in codes]
            raise sources.NotFoundError(f"More than one company agrees with “{name}”. Select one.", names[:10], True)
        return code, [self._name(other) for other in codes if other != code]

    def _best(self, name, codes):
        """Returns the code of the company that the user probably means, or "" if this is not clear.

        Args:
            name: What the user typed.
            codes: The companies that agree. The one with the most owners is the first.
        """
        most = max(1, len(self.owners[codes[0]]))
        for code in codes:
            known_name = self._name(code)
            if _letters(known_name) == _letters(name) and _letters(name) != "".join(company_words(name)):
                return code  # The full name, with a word such as Ltd or Inc.
        for code in codes:
            # “Reliance” is also an American steel company, but almost all people mean the Indian one.
            is_large = most < MUCH_MORE_OWNERS * len(self.owners[code])
            if is_large and company_words(self._name(code)) == company_words(name):
                return code
        if len(codes) == 1 or most >= MUCH_MORE_OWNERS * max(1, len(self.owners[codes[1]])):
            return codes[0]
        return ""

    def _codes_with(self, name):
        """Returns the companies that have all the words, or whose short form is the same: TCS, HDFCBANK."""
        words = company_words(name)
        if not words:
            return []
        short_form = "".join(words).replace("&", "")
        is_short = len(short_form) < 3  # Then only for names with this sign: L&T is Larsen & Toubro.
        codes = []
        for code, names in self.companies.items():
            for used in names:
                if names[used] < names.total() / 10:  # A few funds still use the old name of a company.
                    continue
                used_words = company_words(used)
                initials = "".join(word[0] for word in used_words)
                if is_short and not ("&" in name and " & " in used):
                    initials = ""
                has_words = set(words).issubset(used_words)
                has_short_form = short_form in (initials, "".join(used_words))
                if has_words or has_short_form:
                    codes.append(code)
                    break
        return codes

    def _similar(self, name):
        """Returns names that are almost the same. The companies with the most owners come first."""
        text = " ".join(company_words(name))
        starts = []
        names = {}
        for code in sorted(self.companies, key=lambda code: len(self.owners[code]), reverse=True):
            key = " ".join(company_words(self._name(code)))
            names.setdefault(key, self._name(code))
            if len(text) > 2 and key.startswith(text):
                starts.append(key)
        close = difflib.get_close_matches(text, names, 3, 0.7)
        first_words = {key.split(" ")[0]: key for key in reversed(names) if key}
        close += [first_words[word] for word in difflib.get_close_matches(text, first_words, 3, 0.8)]
        return [names[key] for key in dict.fromkeys(starts + close)][:5]

    def _not_found(self, name):
        coverage = self._coverage([])
        places = [row["place"] for row in coverage["coverage"]]
        return (
            f"No company agrees with “{name}” in the {len(self.funds)} funds that the tool searched"
            f" ({', '.join(places)}). Other funds can own it. Use the name of the company or the ISIN of its share."
        )

    # The funds.

    def _row(self, files, code):
        """Returns what one fund has of a company, and what its manager did."""
        new = _only(files[0], code)
        row = {"scheme": new["scheme"], "country": new.get("country", INDIA), "as_of": new["as_of"]}
        row["weight_pct"] = None
        row["change"] = None
        if new["holdings"]:
            row["weight_pct"] = new["holdings"][0]["weight_pct"]
        if len(files) == 1:
            return row
        old = _only(files[1], code)
        row["compared_with"] = old["as_of"]
        found = changes(old, new)
        if new["holdings"]:
            row["change"] = "same"
        for change in ("new", "exited", "added", "cut", "possible_split_or_bonus", "quantity_unknown"):
            if found[change]:
                row["change"] = change
                row["quantity_change_pct"] = found[change][0].get("quantity_change_pct")
        if row["change"] == "exited":
            row["old_weight_pct"] = old["holdings"][0]["weight_pct"]
        return row

    # What was searched, and what was not.

    def _coverage(self, owners):
        """Counts the funds for each fund house of India, and for each other country."""
        all_funds = {}  # A fund house or a country: the names of all its funds.
        house_of = {}
        for country, schemes in self.lists:
            for scheme in schemes:
                place = country
                if country == INDIA:
                    place = scheme.amc
                    house_of[readers.key(scheme.name)] = place
                all_funds.setdefault(place, []).append(scheme.name)
        owner_names = [(row["country"], row["scheme"]) for row in owners]
        places = {}
        searched = []
        found_names = set()
        for files in self.funds:
            fund = files[0]
            country = fund.get("country", INDIA)
            place = country
            if country == INDIA:
                key = readers.key(fund["scheme"])
                place = house_of.get(key) or sources.amc_from_name(fund["scheme"]) or "Fund house not known"
                found_names.update((key, readers.loose_key(fund["scheme"])))
            row = places.setdefault(
                place, {"place": place, "country": country, "searched": 0, "owners": 0, "dates": []}
            )
            row["searched"] += 1
            row["dates"].append(fund["as_of"])
            searched.append({"scheme": fund["scheme"], "country": country, "as_of": fund["as_of"]})
            if (country, fund["scheme"]) in owner_names:
                row["owners"] += 1
        coverage = []
        missing = []
        for row in places.values():
            dates = row.pop("dates")
            row["oldest"] = min(dates)
            row["newest"] = max(dates)
            row["all"] = len(all_funds.get(row["place"], [])) or None
            if row["country"] == INDIA and row["all"]:
                names = self._missing(all_funds[row["place"]], found_names)
                row["all"] = row["searched"] + len(names)  # A file can have a fund that is not in AMFI's list.
                missing += names
            coverage.append(row)
        coverage.sort(key=lambda row: (row["country"] != INDIA, -row["searched"], row["place"]))
        return {
            "searched_count": len(self.funds),
            "searched": sorted(searched, key=lambda row: row["scheme"]),
            "coverage": coverage,
            "not_searched": self._not_searched(places, all_funds),
            "missing": sorted(missing),
            "warnings": self._warnings(coverage),
        }

    def _not_searched(self, places, all_funds):
        """Returns the fund houses of India and the other countries that do not have a saved fund."""
        houses = []
        countries = []
        has_list = True
        for country, schemes in self.lists:
            if country != INDIA:
                if country not in places:
                    countries.append(country)
                continue
            has_list = len(schemes) > 0
            houses = sorted({scheme.amc for scheme in schemes if scheme.amc not in places})
        funds = sum(len(all_funds[house]) for house in houses)
        return {"fund_houses": houses, "funds_of_these_houses": funds, "countries": countries, "has_list": has_list}

    def _missing(self, names, found_names):
        """Returns the names that are not in the saved funds. The spelling can be a little different."""
        missing = []
        for name in names:
            if readers.key(name) not in found_names and readers.loose_key(name) not in found_names:
                missing.append(name)
        return missing

    def _warnings(self, coverage):
        old = []
        for row in coverage:
            days = self.days_until_old.get(row["place"], DAYS_UNTIL_OLD)
            if row["oldest"] < (self.today - datetime.timedelta(days=days)).isoformat():
                old.append(row["place"])
        if not old:
            return []
        return [f"Some files are old, so the answer can be out of date: {', '.join(old)}. Get these funds again."]


def issuer(isin=""):
    """Returns the part of an ISIN that is the same for all shares and bonds of a company.

    India: INE002A01018 -> INE002A. USA and Canada: US02079K3059 -> US02079K. Brazil: BRPETRACNPR6 -> BRPETR. In other
    countries the ISIN does not show the company, so this is the full ISIN.
    """
    if isin.startswith("IN9"):  # Shares with other rights, or not fully paid.
        isin = "INE" + isin[3:]
    if isin.startswith("INE"):
        return isin[:7]
    if isin.startswith(("US", "CA")):
        return isin[:8]
    if isin.startswith("BR"):
        return isin[:6]
    return isin


def company_words(name=""):
    """Returns the words of the name of a company, without the words that many companies have."""
    words = re.findall(r"[\w&]+", name.lower().replace(".", "").replace("'", ""))
    common = ("ltd", "limited", "inc", "corp", "corporation", "co", "company", "plc", "the", "of", "and", "&")
    return [word for word in words if word not in common]


def _letters(text):
    return re.sub(r"[^\w&]", "", text.lower())


def _is_share(holding):
    """Returns False for bonds and for funds of India."""
    return holding["type"] != "debt" and not holding["isin"].startswith("INF")


def _only(portfolio, code):
    """Returns a portfolio that has only the shares of one company, as one holding."""
    holdings = [item for item in portfolio["holdings"] if issuer(item["isin"]) == code and _is_share(item)]
    result = {**portfolio, "holdings": []}
    if not holdings:
        return result
    together = {**holdings[0], "isin": code}
    together["weight_pct"] = round(sum(holding["weight_pct"] for holding in holdings), 2)
    if all(holding["quantity"] is not None for holding in holdings):
        together["quantity"] = sum(holding["quantity"] for holding in holdings)
    result["holdings"] = [together]
    return result


def overlap(a, b):
    """Compares two funds.

    The overlap is a sum over the shared holdings. For each one, it adds the
    smaller of the two weights. This is the method in Annexure A of SEBI's
    circular of 26 February 2026 on the categories of mutual fund schemes.

    Args:
        a: The first fund.
        b: The second fund.

    Returns:
        A dict with overlap_pct and the common holdings, most important first.
    """
    weights_in_b = {holding["isin"]: holding["weight_pct"] for holding in b["holdings"]}
    shared = []
    overlap_pct = 0.0
    for holding in a["holdings"]:
        isin = holding["isin"]
        if isin not in weights_in_b:
            continue
        a_pct = holding["weight_pct"]
        b_pct = weights_in_b[isin]
        shared.append({"isin": isin, "name": holding["name"], "a_pct": a_pct, "b_pct": b_pct})
        smaller = min(a_pct, b_pct)
        if smaller > 0:
            overlap_pct += smaller
    shared.sort(key=lambda item: min(item["a_pct"], item["b_pct"]), reverse=True)
    return {
        "a": a["scheme"],
        "b": b["scheme"],
        "a_as_of": a["as_of"],
        "b_as_of": b["as_of"],
        "overlap_pct": round(overlap_pct, 2),
        "common_count": len(shared),
        "common": shared,
    }


def changes(old, new, min_change_pct=1.0):
    """Finds what the fund manager did between two dates.

    The test is the quantity of shares, because weights also move with prices.

    Args:
        old: The fund at the first date.
        new: The fund at the second date.
        min_change_pct: A smaller change in quantity is not listed.

    Returns:
        A dict with lists of holdings: new, exited, added, cut,
        possible_split_or_bonus and quantity_unknown.
    """
    before = {holding["isin"]: holding for holding in old["holdings"]}
    after = {holding["isin"]: holding for holding in new["holdings"]}
    bought = [_brief(holding) for holding in new["holdings"] if holding["isin"] not in before]
    sold = [_brief(holding) for holding in old["holdings"] if holding["isin"] not in after]
    added = []
    cut = []
    split_or_bonus = []
    unknown = []
    for isin, holding in after.items():
        if isin not in before:
            continue
        old_holding = before[isin]
        row = _brief(holding)
        row["old_weight_pct"] = old_holding["weight_pct"]
        if not old_holding["quantity"] or holding["quantity"] is None:
            unknown.append(row)
            continue
        ratio = holding["quantity"] / old_holding["quantity"]
        change_pct = 100 * (ratio - 1)
        row["quantity_change_pct"] = round(change_pct, 2)
        if _looks_like_split(ratio, row):
            split_or_bonus.append(row)
        elif abs(change_pct) < min_change_pct:
            continue
        elif change_pct > 0:
            added.append(row)
        else:
            cut.append(row)
    return {
        "scheme": new["scheme"],
        "from": old["as_of"],
        "to": new["as_of"],
        "new": bought,
        "exited": sold,
        "added": _largest_first(added, "quantity_change_pct"),
        "cut": _largest_first(cut, "quantity_change_pct"),
        "possible_split_or_bonus": split_or_bonus,
        "quantity_unknown": unknown,
        "warnings": old["warnings"] + new["warnings"],
    }


def _brief(holding):
    return {"isin": holding["isin"], "name": holding["name"], "weight_pct": holding["weight_pct"]}


def _looks_like_split(ratio, row):
    """Returns True if many more shares have almost the same weight.

    A split or bonus issue multiplies the quantity by 1.5, 2, 2.5 and so on, and
    does not change the value.
    """
    nearest_half = round(ratio * 2) / 2
    # 0.01 keeps the ratio of two very small weights near 1.
    weight_ratio = (row["weight_pct"] + 0.01) / (row["old_weight_pct"] + 0.01)
    many_more_shares = ratio >= 1.45
    exact_multiple = abs(ratio - nearest_half) < 0.02
    same_weight = 0.6 < weight_ratio < 1.6
    return many_more_shares and exact_multiple and same_weight


# -----------------------------------------------------------------------------
# First-run check
# -----------------------------------------------------------------------------


def check_requirements():
    """Checks the Python version, the packages and the other software.

    The list of packages comes from pyproject.toml, through the installed package.

    Returns:
        One dict for each requirement, with these fields:
          check: Name of the requirement.
          ok: True if it is here, and new enough.
          required: False if the tool works without it.
          detail: What the tool found.
          package: What to give to pip, or "" if pip cannot install it.
    """
    python_version = ".".join(str(part) for part in sys.version_info[:3])
    python = {"check": "Python", "ok": True, "required": True, "detail": python_version, "package": ""}
    if sys.version_info < MIN_PYTHON:
        python["ok"] = False
        python["detail"] = f"{python_version} is too old. Install Python 3.10 or newer."
    rows = [python]
    for package in _declared_packages():
        rows.append(_check_package(package))

    claude = {"check": "Claude Code", "ok": True, "required": False, "detail": "found", "package": ""}
    if shutil.which("claude") is None:
        claude["ok"] = False
        claude["detail"] = "not found; necessary only to use Anveshi as an MCP server in Claude Code"
    rows.append(claude)
    return rows


def missing_requirements():
    """Returns the requirements that are not here, or are too old."""
    missing = []
    for row in check_requirements():
        if row["required"] and not row["ok"]:
            missing.append(row)
    return missing


def command_text(words=(), system=""):
    """Returns a command as text that the user can copy into the terminal. On Windows, that is PowerShell.

    Args:
        words: The words of the command.
        system: For tests. If not given, the system of this computer, for example "win32".
    """
    if not (system or sys.platform).startswith("win"):
        return shlex.join(words)
    parts = []
    for word in words:
        if not re.fullmatch(r"[\w.:\\/=-]+", word):  # For example, ">" would write to a file.
            word = f'"{word}"'
        parts.append(word)
    text = " ".join(parts)
    if text.startswith('"'):  # PowerShell shows a text in quotation marks. With "&", it runs it.
        text = f"& {text}"
    return text


def install_command(missing=()):
    """Returns the command that installs the missing packages, as a list of words.

    The list is empty if pip cannot install what is missing, for example Python.
    """
    packages = [row["package"] for row in missing if row["package"]]
    if not packages:
        return []
    return [sys.executable, "-m", "pip", "install", *packages]


def install(missing=()):
    """Installs the missing packages. Ask the user first.

    Returns:
        True if nothing is missing after that.
    """
    # The results of the tool go to the output stream, so the text of pip goes to the error stream.
    subprocess.run(install_command(missing), stdout=sys.stderr, check=False)
    importlib.invalidate_caches()  # Python must look again for the new packages.
    return missing_requirements() == []


def _declared_packages():
    """Returns the packages in pyproject.toml: name, lowest version, and if it is required."""
    lines = []
    for distribution in importlib.metadata.distributions(name="anveshi"):
        lines = distribution.requires or []
        break
    packages = []
    for line in lines:  # For example: mcp>=1.2; extra == 'mcp'
        found = re.match(r"([\w.-]+)\s*>=\s*([\d.]+)", line)
        if not found or "extra == 'dev'" in line or 'extra == "dev"' in line:
            continue
        packages.append({"name": found[1], "version": found[2], "required": "extra" not in line})
    return packages


def _check_package(package):
    name = package["name"]
    needed = package["version"]
    row = {"check": name, "ok": True, "required": package["required"], "detail": "", "package": f"{name}>={needed}"}
    version = installed_version(name)
    row["detail"] = f"{version} (needs {needed} or newer)"
    if not version:
        row["ok"] = False
        row["detail"] = f"not installed; needs {needed} or newer"
    elif _version_numbers(version) < _version_numbers(needed):
        row["ok"] = False
        row["detail"] = f"{version} is too old; needs {needed} or newer"
    return row


def problem_with_package(name=""):
    """Returns why Python cannot load an installed package, or "" if it can.

    A package can be there and still not work, for example after an update of
    the operating system.
    """
    try:
        importlib.import_module(name)
    except Exception as e:  # A package can fail in any way.
        return f"{type(e).__name__}: {e}"
    return ""


def installed_version(name=""):
    """Returns the version of an installed package, or "" if it is not installed."""
    for distribution in importlib.metadata.distributions(name=name):
        return distribution.version
    return ""


def _version_numbers(version):
    """Changes "2.31" to [2, 31, 0], because the text "2.4" is not less than "2.31"."""
    numbers = [int(part) for part in re.findall(r"\d+", version)[:3]]
    while len(numbers) < 3:
        numbers.append(0)
    return numbers


REPOSITORY = "pavankubair/anveshi"  # On GitHub.


def newest_version(client):
    """Asks GitHub for the newest version. This installs nothing.

    Args:
        client: A `sources.WebClient`.

    Returns:
        A dict with these fields:
          installed: The version on this computer.
          newest: The newest version on GitHub.
          is_newer: True if GitHub has a newer one.
          changes: What is new, as text.
          page: Page of the newest version.

    Raises:
        ValueError: There is no public version, or its name is not a version.
        sources.RefusedError: GitHub does not answer.
    """
    try:
        release = client.json("GET", f"https://api.github.com/repos/{REPOSITORY}/releases/latest")
    except sources.RefusedError as e:
        if "HTTP 404" in str(e):
            raise ValueError(
                f"GitHub has no release of Anveshi yet, so there is nothing to compare. You have {anveshi.__version__}."
                " To get the newest version, do the installation again: https://github.com/pavankubair/anveshi#installation"
            ) from e
        raise
    # The name becomes a part of an address for pip, so accept only the usual form: v0.13.0.
    name = readers.text(release.get("tag_name"))
    if not re.fullmatch(r"v\d+\.\d+\.\d+", name):
        raise ValueError(f"The newest version on GitHub has an unusual name: {name[:40]}")
    newest = name.removeprefix("v")
    lines = []
    for line in str(release.get("body") or "").splitlines():
        lines.append("".join(letter for letter in line if letter.isprintable()))  # No codes that change the terminal.
    return {
        "installed": anveshi.__version__,
        "newest": newest,
        "is_newer": _version_numbers(newest) > _version_numbers(anveshi.__version__),
        "changes": "\n".join(lines).strip(),
        "page": f"https://github.com/{REPOSITORY}/releases/tag/{name}",
    }


def update_command(version=""):
    """Returns the command that installs a version from GitHub, as a list of words."""
    address = f"https://github.com/{REPOSITORY}/archive/refs/tags/v{version}.zip"
    return [sys.executable, "-m", "pip", "install", "--upgrade", f"anveshi @ {address}"]


def update(version=""):
    """Installs a version from GitHub. Ask the user first.

    Returns:
        True if this version is here after that.
    """
    # The results of the tool go to the output stream, so the text of pip goes to the error stream.
    subprocess.run(update_command(version), stdout=sys.stderr, check=False)
    importlib.invalidate_caches()  # Python must look again for the new version.
    return installed_version("anveshi") == version


def is_development_copy():
    """Returns True if the tool runs from a folder with its source code, after `pip install -e`."""
    folders = pathlib.Path(__file__).parts
    return "site-packages" not in folders and "dist-packages" not in folders


# What Anveshi can answer. The help, the terminal and the AI assistants show these, so a user learns what is possible.
# Each line: the question, an example, the command, and the tool of the MCP server.
QUESTIONS = (
    ("What is inside a fund?", "anveshi get parag parikh flexi cap", "get", "get_fund"),
    ("Are two funds almost the same?", 'anveshi compare "sbi large cap" "dsp large cap"', "compare", "compare_funds"),
    (
        "Can I have a document that compares two funds?",
        'anveshi compare "sbi large cap" "dsp large cap" --pdf',
        "compare",
        "make_comparison_document",
    ),
    ("What did the manager buy and sell?", "anveshi changes parag parikh flexi cap", "changes", "fund_changes"),
    ("Which funds own a company?", "anveshi who reliance", "who", "who_owns"),
    ("What does a fund cost, and what did it return?", "anveshi about sbi large cap", "about", "about_fund"),
    ("What do I own through all my funds?", "anveshi lookthrough FILE", "lookthrough", "portfolio_lookthrough"),
    ("What does this factsheet say?", "anveshi read FILE", "read", "read_fund_document"),
    ("What was the last price of an ETF?", "anveshi price niftybees", "price", "exchange_price"),
)
NOT_POSSIBLE = "Live prices, news, forecasts and advice. It cannot buy, sell or move money."

# The book with everything about Anveshi: for people, and as text (LaTeX) for programs and AI assistants.
USER_GUIDE = "https://github.com/pavankubair/anveshi/blob/main/docs/anveshi-user-guide.pdf"
USER_GUIDE_TEXT = "https://raw.githubusercontent.com/pavankubair/anveshi/main/docs/manual/anveshi-user-guide.tex"


def other_questions(command=""):
    """Returns two questions that fit after a command: [[question, example], ...]. Empty if there are none."""
    next_tools = {
        "get": ("compare_funds", "fund_changes"),
        "compare": ("make_comparison_document", "fund_changes"),
        "document": ("fund_changes", "who_owns"),
        "changes": ("who_owns", "compare_funds"),
        "who": ("fund_changes", "get_fund"),
        "about": ("get_fund", "compare_funds"),
        "price": ("get_fund", "about_fund"),
        "lookthrough": ("compare_funds", "who_owns"),
    }
    found = []
    for name in next_tools.get(command, ()):
        found.extend([row[0], row[1]] for row in QUESTIONS if row[3] == name)
    return found


def check_setup(tool, available_tools=()):
    """Checks what works now, and what would add something.

    Args:
        tool: The Anveshi object to check.
        available_tools: Names of the MCP servers and tools that the user has.

    Returns:
        A dict with ready, requirements, core, optional and next_step.
    """
    folder = {"check": "Data folder", "ok": True, "detail": str(tool.store.root)}
    problem = tool.store.problem()
    if problem:
        folder = {"check": "Data folder", "ok": False, "detail": problem}

    count = len(tool.registry().schemes)
    fund_list = {"check": "AMFI scheme list", "ok": True, "detail": f"{count} schemes"}
    if count == 0:
        fund_list = {"check": "AMFI scheme list", "ok": False, "detail": " ".join(tool.notes)}

    requirements = check_requirements()
    missing = missing_requirements()
    return {
        "ready": folder["ok"] and fund_list["ok"] and not missing,
        "requirements": requirements,
        "core": [folder, fund_list],
        "optional": optional_tools(available_tools),
        "next_step": "Give the name of a fund. You do not need the optional tools.",
    }


def optional_tools(available=()):
    """Returns each optional need, and the tool the user has for it.

    These are suggestions only: the tool needs nothing but the name of a fund.

    Args:
        available: Names of MCP servers and tools.
    """
    holdings = {
        "capability": "holdings",
        "adds": "Reads your holdings, so that you do not type fund names or values.",
        "found": _names_with(r"kite|zerodha|groww|upstox|angel|dhan|fyers|icici.?direct|indmoney|broker", available),
        "suggestion": "Kite MCP, or the MCP server of your broker if it has one",
    }
    exchange = {
        "capability": "exchange",
        "adds": "Gives live prices. Anveshi itself gives the last closing price.",
        "found": _names_with(r"nse|bse|bhavcopy", available),
        "suggestion": "An NSE or BSE MCP server",
    }
    needs = [holdings, exchange]
    for need in needs:
        if need["found"]:
            need["suggestion"] = None
    return needs


def _names_with(words, names):
    """Returns the names that have one of the words."""
    # No letter before the word: "response" is not "nse".
    pattern = re.compile(rf"(?<![a-z])(?:{words})", re.I)
    return [name for name in names if pattern.search(name)]


def configured_servers(home=None, folder=None):
    """Returns the names of the MCP servers set up on this computer.

    This reads the names only. The settings of a server can have secrets.

    Args:
        home: Home folder of the user.
        folder: Folder of the current project.
    """
    if home is None:
        home = pathlib.Path.home()
    if folder is None:
        folder = pathlib.Path.cwd()
    files = [
        home / ".claude.json",
        home / ".config/Claude/claude_desktop_config.json",
        home / "Library/Application Support/Claude/claude_desktop_config.json",
        home / "AppData/Roaming/Claude/claude_desktop_config.json",
        home / ".cursor/mcp.json",
        folder / ".mcp.json",
    ]
    names = set()
    for file in files:
        settings = readers.read_json(file)
        names.update(_server_names(settings))
        if isinstance(settings, dict) and isinstance(settings.get("projects"), dict):
            project = settings["projects"].get(str(folder))
            names.update(_server_names(project))
    return sorted(names)


def _server_names(settings):
    if not isinstance(settings, dict):
        return []
    servers = settings.get("mcpServers")
    if not isinstance(servers, dict):
        return []
    return list(servers)
