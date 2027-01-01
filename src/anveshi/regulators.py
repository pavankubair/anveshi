# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""Gets funds of countries other than India. There, one authority publishes the holdings of all funds.

  Regulator          base class: what each authority must be able to do
  FiRegulator        Sweden: Finansinspektionen (FI)
  SecRegulator       the USA: Securities and Exchange Commission (SEC)
  CnmvRegulator      Spain: Comisión Nacional del Mercado de Valores (CNMV)
  CvmRegulator       Brazil: Comissão de Valores Mobiliários (CVM)
  PortfolioBuilder   puts the holdings of a fund in the form that all other files of the tool use

How to add a country:

  1. Make sure that its authority permits programs to read the data. Read its terms and its robots.txt.
  2. Write a subclass of `Regulator`. `FiRegulator` is an example of one file with all funds, and `SecRegulator` is an
     example of one file for each fund.
  3. Add the class to `REGULATORS`, and a made-up file to the tests.

India is in `sources.py`, because there each fund house publishes its own files.
"""

import calendar
import collections
import csv
import datetime
import html
import io
import re
import urllib.parse
import zipfile

import defusedxml.ElementTree

from anveshi import readers
from anveshi import sources


class Regulator:
    """Gets data of the funds of one country.

    Attributes:
        name: Name of the country, for the user.
        words: What the user can write before the name of a fund, for example "usa: voo".
        months_between: Months from one public portfolio to the next.
        days_until_old: After this number of days, there must be a newer portfolio.
        needs_email: True if the authority wants the email address of the user.
        has_sectors: True if the files give the industry of each company.
        is_large: True if the list of funds needs a large download. Then the user must name the country the first time.
        notes: Messages for the user about the last question.
        list_file: Where the store saves the list of funds.
    """

    def __init__(self, client, store, today=None):
        """Prepares the questions.

        Args:
            client: A `sources.WebClient`.
            store: A `core.Store`. It saves the files, so the tool gets each one only one time.
            today: The date of the question.
        """
        self.client = client
        self.store = store
        self.today = today or datetime.date.today()
        self.name = ""
        self.words = ()
        self.months_between = 3
        self.days_until_old = 120
        self.needs_email = False
        self.has_sectors = False
        self.is_large = False
        self.list_file = ""
        self.notes = []

    # Each authority needs these three.

    def schemes(self, year=2026):
        """Returns all funds, as a list of `sources.Scheme`.

        Args:
            year: This year. Some addresses have it.

        Raises:
            sources.RefusedError: The authority does not answer, and there is no saved file.
        """
        raise NotImplementedError

    def portfolio(self, scheme, month=""):
        """Returns a portfolio of a fund, and saves it.

        Args:
            scheme: The fund, from `schemes`.
            month: Month as YYYY-MM. If not given, the newest one.

        Returns:
            The portfolio, or None if there is none for this month.

        Raises:
            sources.RefusedError: The authority does not answer.
        """
        raise NotImplementedError

    def about(self, scheme):
        """Returns other facts about a fund, as a dict with as_of and facts: a name and a value for each fact."""
        raise NotImplementedError

    def details(self, scheme, month=""):
        """Returns facts as numbers, for the document that compares two funds.

        Args:
            scheme: The fund.
            month: The month of its portfolio, as YYYY-MM.

        Returns:
            A dict. Each part is there only if the authority publishes it:

              currency, size      the size of the fund in this currency
              isin, benchmark
              fees                [[name, per cent of the fund each year], ...]
              returns             per cent, by period: {"1y": 2.0}
              navs                the price of a unit by date, without paid-out income: {"2026-06-30": 30.66}
              volatility          [per cent, its period]
              tracking_error      [per cent, its period]
        """
        del scheme, month
        return {}

    # Only an authority that has one file for all funds needs these.

    def save_all(self):
        """Saves the portfolios of all funds in the files that are here. It does not download a file."""

    def can_read(self, file_name="", data=b""):
        """Returns True if this is a file that the user can get from the authority."""
        del file_name, data
        return False

    def import_file(self, file_name="", data=b""):
        """Saves a file that the user downloaded.

        Returns:
            The funds in it, in the same form as `core.Anveshi.import_bytes`.

        Raises:
            readers.ParseError: The file does not have funds of this country.
        """
        raise NotImplementedError

    def sectors(self):
        """Returns the industry of each security in the funds: {ISIN: industry}. Empty if the tool does not have it."""
        return {}


class PortfolioBuilder:
    """Collects the holdings of one fund.

    Attributes:
        holdings: The holdings with an ISIN: {ISIN: holding}.
        other: Cash, derivatives, and what has no ISIN.
    """

    def __init__(self, reason=""):
        """Starts without holdings.

        Args:
            reason: Why the holdings of a fund in this country can add up to more than 100%, for the warning.
        """
        self.reason = reason
        self.holdings = {}
        self.other = []

    def add(self, isin="", name="", industry=None, kind="equity", quantity=None, value=None, weight_pct=0.0):
        """Adds a holding with an ISIN. The same ISIN can come again, for example for a part that is on loan."""
        if isin in self.holdings:
            known = self.holdings[isin]
            known["quantity"] = (known["quantity"] or 0.0) + (quantity or 0.0)
            known["value"] = (known["value"] or 0.0) + (value or 0.0)
            known["weight_pct"] = round(known["weight_pct"] + weight_pct, 6)
            return
        self.holdings[isin] = {
            "isin": isin,
            "name": name,
            "industry": industry,
            "type": kind,
            "quantity": quantity,
            "value": value,
            "weight_pct": round(weight_pct, 6),
        }

    def add_other(self, name="", kind="unidentified", weight_pct=0.0):
        """Adds cash, a derivative or a holding without an ISIN."""
        self.other.append({"name": name, "kind": kind, "weight_pct": round(weight_pct, 6)})

    def result(self, scheme="", as_of="", country="", source=""):
        """Returns a portfolio with the same fields as `readers.PortfolioSheet.result`, largest holding first."""
        rows = sorted(self.holdings.values(), key=lambda holding: holding["weight_pct"], reverse=True)
        total = sum(holding["weight_pct"] for holding in rows)
        return {
            "scheme": scheme,
            "as_of": as_of,
            "country": country,
            "source": source,
            "holdings": rows,
            "other": self.other,
            "isin_weight_pct": round(total, 4),
            "residual_pct": round(100 - total, 4),
            "warnings": self._warnings(total),
        }

    def _warnings(self, total):
        """Returns what the user must know before he uses this portfolio."""
        warnings = []
        if total > 102:
            warnings.append(f"the holdings add up to {total:.1f}%, because the fund uses {self.reason}")
        unknown = sum(abs(row["weight_pct"]) for row in self.other if row["kind"] == "unidentified")
        if unknown > 1:
            warnings.append(f"{unknown:.2f}% of the fund has no ISIN, so the tool cannot compare it")
        return warnings


def _text(element, path):
    """Returns the text of an XML element, or "" if it is not there. In a path, {*} means any namespace."""
    return (element.findtext(path) or "").strip()


# -----------------------------------------------------------------------------
# Sweden
# -----------------------------------------------------------------------------


class FiRegulator(Regulator):
    """Sweden: Finansinspektionen (FI), the authority for financial markets.

    FI publishes one zip file for each quarter, about two months after the quarter. It has one XML file for each fund.
    This data is free to use, if you name FI and the date.

    FI does not publish special funds ("specialfonder"), or funds that are registered in Ireland or Luxembourg, such as
    most ETFs.
    """

    def __init__(self, client, store, today=None):
        """See base class."""
        super().__init__(client, store, today)
        self.name = "Sweden"
        self.words = ("sweden", "se")
        self.has_sectors = True
        self.list_file = "schemes-sweden.json"
        self.sector_file = "sectors-sweden.json"
        self.page = "https://www.fi.se/sv/vara-register/fondinnehav/fondinnehav-per-kvartal/"
        # FI uses the first two digits of an international standard for the industry of a company.
        self.sector_names = {
            "10": "Energy",
            "15": "Materials",
            "20": "Industrials",
            "25": "Consumer goods and services",
            "30": "Daily goods",
            "35": "Health care",
            "40": "Financials",
            "45": "Information technology",
            "50": "Communication",
            "55": "Utilities",
            "60": "Real estate",
        }

    # The files of FI.

    def can_read(self, file_name="", data=b""):
        """See base class."""
        return re.search(r"fondinnehav.*20\d\dQ[1-4].*\.zip$", file_name, re.I) is not None

    def import_file(self, file_name="", data=b""):
        """See base class."""
        funds = self.read_list(data)
        if not funds:
            raise readers.ParseError(f"{file_name} does not have the holdings of Swedish funds")
        quarter = re.search(r"20\d\dQ[1-4]", file_name, re.I)[0].upper()
        self.store.write_bytes(f"sweden-{quarter}.zip", data)
        year, number = quarter.split("Q")
        months = {"1": "03-31", "2": "06-30", "3": "09-30", "4": "12-31"}
        saved = []
        for fund in funds:
            saved.append({"scheme": fund.name, "as_of": f"{year}-{months[number]}", "holdings": None, "warnings": []})
        return saved

    def _addresses(self):
        """Returns the address of the zip file for each quarter, for example {"2026Q3": "https://..."}."""
        page = self.client.request("GET", self.page)
        found = {}
        for link in re.findall(r'href="([^"]+\.zip)"', page.text):
            link = html.unescape(link)
            quarter = re.search(r"20\d\dQ[1-4]", link)
            if quarter:
                found.setdefault(quarter[0], urllib.parse.urljoin(page.url, link.replace(" ", "%20")))
        if not found:
            raise sources.RefusedError("FI changed its page, and the tool cannot find the files")
        return found

    def _zip(self, quarter):
        """Returns the zip file of a quarter, or None if FI does not have it."""
        file = self.store.root / f"sweden-{quarter}.zip"
        if not file.exists():
            address = self._addresses().get(quarter)
            if address is None:
                return None
            data = self.client.request("GET", address).content
            if not data.startswith(b"PK"):
                raise sources.RefusedError("FI did not send a zip file")
            self.store.write_bytes(file.name, data)
        return file.read_bytes()

    def _saved_quarters(self):
        """Returns the quarters that are saved here, newest first."""
        return sorted((file.name[7:13] for file in self.store.root.glob("sweden-20??Q?.zip")), reverse=True)

    # Answers.

    def schemes(self, year=2026):
        """See base class. These are the funds of the newest quarter."""
        try:
            newest = max(self._addresses())
            data = self._zip(newest)
        except sources.RefusedError:
            if not self._saved_quarters():
                raise
            data = self._zip(self._saved_quarters()[0])
        self.store.write(self.sector_file, self.read_sectors(data))
        return self.read_list(data)

    def sectors(self):
        """See base class."""
        saved = readers.read_json(self.store.root / self.sector_file)
        if isinstance(saved, dict):
            return saved
        return {}

    def portfolio(self, scheme, month=""):
        """See base class."""
        root = self._read(scheme, month)
        if root is None:
            return None
        found = self.read_portfolio(root)
        if found is None:
            return None
        found["scheme"] = scheme.name
        found["source_url"] = self.page
        year, place = found["as_of"][:4], int(found["as_of"][5:7]) // 3
        found["file"] = readers.file_mark(f"sweden-{year}Q{place}.zip", self._zip(f"{year}Q{place}"))
        self.store.save(found)
        return found

    def save_all(self):
        """See base class. It reads the two newest zip files."""
        for quarter in self._saved_quarters()[:2]:
            data = self._zip(quarter)
            marker = f"sweden-{quarter}-all.json"  # It says that this file was read.
            if readers.read_json(self.store.root / marker) == {"bytes": len(data)}:
                continue
            for root in self._funds_in(data):
                found = self.read_portfolio(root)
                found["source_url"] = self.page
                self.store.save(found)
            self.store.write(marker, {"bytes": len(data)})

    def about(self, scheme):
        """See base class. FI has the fee, the size, the benchmark and the risk."""
        return self.read_facts(self._read(scheme, ""))

    def _read(self, scheme, month):
        """Returns the XML data of a fund, or None if it is not there."""
        if month:
            year, number = month.split("-")
            if int(number) % 3 != 0:
                return None
            quarter = f"{year}Q{int(number) // 3}"
        else:
            quarter = self._saved_quarters()[0]  # `schemes` got the newest one.
        data = self._zip(quarter)
        if data is None:
            return None
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for name in archive.namelist():
                if f"_{scheme.code}_VPFO_" in name:
                    return self._parse(archive.read(name))
        return None

    # Reading a zip file.

    def _parse(self, data):
        try:
            return defusedxml.ElementTree.fromstring(data)
        except defusedxml.ElementTree.ParseError as e:
            raise readers.ParseError("a file of FI is damaged") from e

    def _funds_in(self, data):
        """Gives the XML data of each fund in a zip file. Leaves out funds that are closed or not open yet."""
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as e:
            raise readers.ParseError("the file is not a zip file") from e
        with archive:
            for name in archive.namelist():
                if not name.lower().endswith(".xml"):
                    continue
                root = self._parse(archive.read(name))
                fund = root.find("{*}Fondinformation")
                if fund is not None and self._number(fund, "{*}Fondförmögenhet") > 0:
                    yield root

    def read_list(self, data=b""):
        """Returns the funds in a zip file of FI, as a list of `sources.Scheme`."""
        schemes = []
        for root in self._funds_in(data):
            fund = root.find("{*}Fondinformation")
            scheme = sources.Scheme(_text(fund, "{*}Fond_namn"), _text(root, "{*}Bolagsinformation/{*}Fondbolag_namn"))
            scheme.country = self.name
            scheme.code = _text(fund, "{*}Fond_institutnummer")
            isin = _text(fund, "{*}Fond_ISIN-kod")
            if isin:
                scheme.isins = [isin]
            schemes.append(scheme)
        return schemes

    def read_sectors(self, data=b""):
        """Returns the industry of each security in a zip file. If funds do not agree, the most frequent one counts."""
        votes = collections.defaultdict(collections.Counter)
        for root in self._funds_in(data):
            for item in root.iterfind(".//{*}FinansielltInstrument"):
                sector = self._sector(item)
                if sector:
                    votes[_text(item, "{*}ISIN-kod_instrument")][sector] += 1
        return {isin: votes[isin].most_common(1)[0][0] for isin in votes}

    # Reading one fund.

    def read_portfolio(self, root):
        """Reads the holdings of a fund.

        Args:
            root: The XML data of the fund.

        Returns:
            See `PortfolioBuilder.result`. None if the fund is closed.
        """
        fund = root.find("{*}Fondinformation")
        size = self._number(fund, "{*}Fondförmögenhet")
        if size <= 0:
            return None
        found = PortfolioBuilder("borrowed money or derivatives")
        found.add_other("Cash", "cash", 100 * self._number(fund, "{*}Likvida_medel") / size)
        for item in root.iterfind(".//{*}FinansielltInstrument"):
            name = _text(item, "{*}Instrumentnamn")
            isin = _text(item, "{*}ISIN-kod_instrument").upper()
            group = _text(item, "{*}Tillgångsslag_enligt_LVF_5_kap")
            value = self._number(item, "{*}Marknadsvärde_instrument")
            weight_pct = 100 * value / size  # FI rounds its percentages to two decimals.
            if group.startswith("Derivat"):
                found.add_other(name, "derivative", weight_pct)
                continue
            if not readers.is_isin(isin):
                found.add_other(name, "unidentified", weight_pct)
                continue
            quantity = self._number(item, "{*}Antal") or self._number(item, "{*}Nominellt_belopp")
            found.add(isin, name, self._sector(item), self._kind(item, group), quantity, value, weight_pct)
        date = root.findtext("{*}Rapportinformation/{*}Kvartalsslut")
        return found.result(_text(fund, "{*}Fond_namn"), date, self.name, f"Finansinspektionen (FI), {date}")

    def read_facts(self, root):
        """Reads what FI publishes about a fund, other than its holdings. Returns the same as `about`."""
        fund = root.find("{*}Fondinformation")
        facts = [["Fund house", _text(root, "{*}Bolagsinformation/{*}Fondbolag_namn")]]
        facts.append(["ISIN", _text(fund, "{*}Fond_ISIN-kod") or "one for each class"])
        facts.append(["Fund size", f"SEK {self._number(fund, '{*}Fondförmögenhet') / 1_000_000:,.0f} million"])
        for item in fund.iterfind("{*}Förvaltningsavgift/{*}MedAndelsklasser/{*}Förvaltningsavgift"):
            facts.append([f"Fee, {_text(item, '{*}Andelsklass_namn')}", self._fee(item)])
        for item in fund.iterfind("{*}Förvaltningsavgift/{*}UtanAndelsklasser"):
            facts.append(["Fee", self._fee(item)])
        for item in fund.iterfind("{*}Jämförelseindex/{*}Jämförelseindex"):
            facts.append(["Benchmark", (item.text or "").strip()])
        for label, path in (("Active risk", "{*}Aktiv_risk"), ("Risk, 24 months", "{*}Standardavvikelse_24_månader")):
            if _text(fund, path):
                facts.append([label, f"{_text(fund, path)}%"])
        return {"as_of": root.findtext("{*}Rapportinformation/{*}Kvartalsslut"), "facts": facts}

    def details(self, scheme, month=""):
        """See base class."""
        root = self._read(scheme, month)
        if root is None:
            return {}
        fund = root.find("{*}Fondinformation")
        found = {
            "currency": "SEK",
            "size": self._number(fund, "{*}Fondförmögenhet"),
            "isin": _text(fund, "{*}Fond_ISIN-kod"),
            "fees": [],
        }
        names = [(item.text or "").strip() for item in fund.iterfind("{*}Jämförelseindex/{*}Jämförelseindex")]
        found["benchmark"] = "; ".join(name for name in names if name)
        for item in fund.iterfind("{*}Förvaltningsavgift/*"):
            parts = item.findall("{*}Förvaltningsavgift") or [item]
            for part in parts:
                fee = readers.number(_text(part, ".//{*}Förvaltningsavgift_fast"))
                label = _text(part, "{*}Andelsklass_namn")
                name = "Management fee"
                if label:
                    name = f"Management fee, {label}"
                if fee is not None:
                    found["fees"].append([name, fee])
        if len(found["fees"]) == 1:  # The name of the class is only necessary if there are several.
            found["fees"][0][0] = "Management fee"
        for name, path in (("tracking_error", "{*}Aktiv_risk"), ("volatility", "{*}Standardavvikelse_24_månader")):
            value = readers.number(_text(fund, path))
            if value is not None:
                found[name] = [value, "24 months"]
        return found

    def _number(self, element, path):
        return readers.number(_text(element, path)) or 0.0

    def _sector(self, item):
        return self.sector_names.get(item.findtext("{*}Bransch/{*}Branschkod_instrument") or "")

    def _kind(self, item, group):
        """Returns equity, debt or fund. A bond has a nominal amount, and a share has a number of shares."""
        if group == "Fondandel":
            return "fund"
        if group == "Penningmarknadsinstrument" or _text(item, "{*}Nominellt_belopp"):
            return "debt"
        return "equity"

    def _fee(self, item):
        """Returns the fee of a fund, or of one class of it."""
        fixed = _text(item, ".//{*}Förvaltningsavgift_fast")
        fee = "not given"
        if fixed:
            fee = f"{fixed}% each year"
        if item.find(".//{*}Förvaltningsavgift_Prestationsbaserad") is not None:
            fee += ", and a part of the profit"
        return fee


# -----------------------------------------------------------------------------
# USA
# -----------------------------------------------------------------------------


class SecRegulator(Regulator):
    """The USA: Securities and Exchange Commission (SEC). It permits programs to read this data.

    How it gets from a name to a portfolio:

      1. Two files of the SEC give the name, the symbols, the trust and the series ID of each fund.
      2. A trust is a company with one fund or many. For each quarter, the SEC has an index of all documents.
      3. Form NPORT-P is a portfolio. The index does not say which fund it is for, so the tool reads the small header
         file of each one until it finds the series ID. It saves what it read, so this is necessary only one time.

    The SEC asks each program to send a contact email address: see `sources.EmailNeededError`.

    A fund publishes a portfolio for each quarter, about two months after the end of the quarter.
    """

    def __init__(self, client, store, today=None):
        """See base class."""
        super().__init__(client, store, today)
        self.name = "USA"
        self.words = ("usa", "us")
        self.needs_email = True
        self.list_file = "schemes-usa.json"
        self.header_file = "headers-usa.json"
        self.symbols_address = "https://www.sec.gov/files/company_tickers_mf.json"
        self.names_address = (  # It has the year.
            "https://www.sec.gov/files/investment/data/other/investment-company-series-class-information"
            "/investment-company-series-class-{year}.csv"
        )
        self.documents_address = "https://www.sec.gov/Archives/edgar/data"
        self.max_documents = 80  # Of one trust and quarter. See `details`.
        self.index_address = "https://www.sec.gov/Archives/edgar/full-index"
        # N-PORT writes the kind of asset as a code. Codes that are not here are derivatives, loans of some days, or
        # cash.
        self.kinds = {
            "EC": "equity",
            "EP": "equity",
            "DBT": "debt",
            "LON": "debt",
            "ABS-MBS": "debt",
            "ABS-APCP": "debt",
            "ABS-CBDO": "debt",
            "ABS-O": "debt",
        }

    # The list of funds.

    def schemes(self, year=2026):
        """See base class."""
        funds = {}
        for file_year in (year, year - 1):  # The file of this year comes in the course of the year.
            if funds:
                break
            try:
                answer = self.client.request("GET", self.names_address.replace("{year}", str(file_year)))
                funds = self.read_names(answer.content.decode("utf-8-sig", "replace"))
            except sources.RefusedError:  # The next file has the symbols, and they are sufficient to find a fund.
                continue
        for trust, series, _, symbol in self.client.json("GET", self.symbols_address)["data"]:
            if not symbol:
                continue
            # A new fund is not in the file with the names. Then its symbol is also its name.
            fund = funds.setdefault(
                series, {"name": symbol, "trust": str(trust), "trust_name": "", "series": series, "symbols": []}
            )
            if symbol not in fund["symbols"]:
                fund["symbols"].append(symbol)
        return self._with_different_names(funds.values())

    def read_names(self, body=""):
        """Reads the SEC's list of funds. Each line is one class of a fund, for example its ETF shares.

        Returns:
            For each series ID: name, trust, trust_name and symbols.

        Raises:
            sources.RefusedError: The file has other columns.
        """
        lines = csv.reader(io.StringIO(body, newline=""))
        columns = {}
        for number, heading in enumerate(next(lines, [])):
            columns[re.sub(r"[^a-z]", "", heading.lower())] = number
        places = []
        for words in (("cik",), ("entityname", "nameofinvestmentcompany"), ("seriesid",), ("seriesname",)):
            found = None
            for name, number in columns.items():
                if found is None and any(word in name for word in words):
                    found = number
            places.append(found)
        symbol_place = next((number for name, number in columns.items() if "ticker" in name), None)
        if None in places or symbol_place is None:
            raise sources.RefusedError("the SEC changed its list of funds, and the tool cannot read it")
        funds = {}
        for line in lines:
            if len(line) <= max(*places, symbol_place):
                continue
            trust, trust_name, series, name = [line[place].strip() for place in places]
            if not re.fullmatch(r"S\d{9}", series) or not trust.isdecimal():
                continue
            fund = funds.setdefault(
                series, {"name": name, "trust": trust, "trust_name": trust_name, "series": series, "symbols": []}
            )
            symbol = line[symbol_place].strip()
            if symbol:
                fund["symbols"].append(symbol)
        return funds

    def _with_different_names(self, funds):
        """Returns the funds as schemes. Many trusts have a "Growth Fund", so these names also get the trust."""
        count = {}
        for fund in funds:
            key = readers.plain_key(fund["name"])
            count[key] = count.get(key, 0) + 1
        schemes = []
        used = set()
        for fund in funds:
            name = fund["name"]
            if count[readers.plain_key(name)] > 1:
                name = f"{name} ({fund['trust_name']})"
            if name in used:
                name = f"{name} {fund['series']}"
            used.add(name)
            scheme = sources.Scheme(name, fund["trust_name"])
            scheme.country = self.name
            scheme.code = f"{fund['trust']}/{fund['series']}"
            scheme.symbols = fund["symbols"]
            schemes.append(scheme)
        return schemes

    # Answers.

    def portfolio(self, scheme, month=""):
        """See base class."""
        trust, series = scheme.code.split("/")
        trust = str(int(trust))  # The list of funds can have 0000036405, and the index has 36405.
        for quarter in self._quarters(month):
            for number in self._documents(quarter).get(trust, []):
                document = self._header(trust, number)
                if document["series"] != series or not document["date"].startswith(month):
                    continue
                saved = self.store.find(scheme.name, document["date"][:7])
                if saved is not None and saved.get("country") == self.name:
                    return saved
                address = f"{self._folder(trust, number)}/primary_doc.xml"
                data = self.client.request("GET", address).content
                found = self.read_portfolio(data)
                found["file"] = readers.file_mark("primary_doc.xml", data)
                found["scheme"] = scheme.name
                found["source_url"] = address
                self.store.save(found)
                return found
        return None

    def about(self, scheme):
        """See base class. This is what the list of the SEC says. The SEC does not have the fees in this data."""
        symbols = ", ".join(scheme.symbols) or "none"
        return {"as_of": "", "facts": [["Trust", scheme.amc], ["Symbols", symbols], ["Series ID", scheme.code[-10:]]]}

    # The documents of the SEC.

    def _quarters(self, month):
        """Returns the quarters in which a portfolio can be published, newest first, for example 2026Q4.

        A portfolio comes about two months after its date. Without a month, these are this quarter and the two before.
        """
        year, number = self.today.year, self.today.month
        if month:
            year, number = int(month[:4]), int(month[5:]) + 3
        now = (self.today.year * 12 + self.today.month - 1) // 3
        last = (year * 12 + number - 1) // 3
        quarters = []
        for quarter in (last, last - 1, last - 2):
            if quarter <= now:
                quarters.append(f"{quarter // 4}Q{quarter % 4 + 1}")
        return quarters

    def _documents(self, quarter):
        """Returns the portfolios that all trusts published in a quarter: {trust: [number, ...]}, newest first.

        The SEC has one index of all documents for each quarter. It is a large file, so the tool saves the lines about
        portfolios. The index of this quarter changes each day, and the tool gets it again after a week.
        """
        file = f"documents-usa-{quarter}.json"
        saved = readers.read_json(self.store.root / file)
        year, number = quarter.split("Q")
        if isinstance(saved, dict):
            saved_in = f"{saved['date'][:4]}Q{(int(saved['date'][5:7]) + 2) // 3}"
            is_new = saved["date"] >= (self.today - datetime.timedelta(days=7)).isoformat()
            if saved_in != quarter or is_new:  # After its quarter, an index does not change.
                return saved["trusts"]
        try:
            body = self.client.request("GET", f"{self.index_address}/{year}/QTR{number}/master.idx").content
        except sources.RefusedError as e:
            if "404" in str(e):  # On the first days of a quarter there is no index yet.
                return {}
            raise
        trusts = self.read_index(body.decode("latin-1"))
        self.store.write(file, {"date": self.today.isoformat(), "trusts": trusts})
        return trusts

    def read_index(self, body=""):
        """Reads the index of all documents of a quarter.

        Each line is: trust|name|form|date|edgar/data/36405/0001-26-000001.txt

        Returns:
            The portfolios of each trust, newest first: {"36405": ["0001-26-000001", ...]}. Corrected portfolios
            (NPORT-P/A) are not in it, because a correction of an old portfolio can come after a new one.
        """
        found = {}
        for line in body.splitlines():
            parts = line.split("|")
            if len(parts) == 5 and parts[2] == "NPORT-P":
                number = parts[4].rsplit("/", 1)[-1].removesuffix(".txt")
                found.setdefault(parts[0], []).append((parts[3], number))
        trusts = {}
        for trust, documents in found.items():
            trusts[trust] = [number for _, number in sorted(documents, reverse=True)]
        return trusts

    def _folder(self, trust, number):
        return f"{self.documents_address}/{int(trust)}/{number.replace('-', '')}"

    def _header(self, trust, number):
        """Returns which fund a document is for, and the date of its portfolio: {"series": ..., "date": YYYY-MM-DD}."""
        known = readers.read_json(self.store.root / self.header_file)
        if not isinstance(known, dict):
            known = {}
        if number not in known:
            text = self.client.request("GET", f"{self._folder(trust, number)}/{number}-index-headers.html").text
            series = re.search(r"SERIES-ID(?:>|&gt;)\s*(S\d{9})", text)
            date = re.search(r"PERIOD(?:>|&gt;)\s*(\d{4})(\d\d)(\d\d)", text)
            known[number] = {"series": "", "date": ""}
            if series and date:
                known[number] = {"series": series[1], "date": "-".join(date.groups())}
            self.store.write(self.header_file, known)
        return known[number]

    # Reading one portfolio.

    def read_portfolio(self, data=b""):
        """Reads a portfolio from Form N-PORT.

        Args:
            data: The XML file.

        Returns:
            See `PortfolioBuilder.result`. The form does not give an industry.

        Raises:
            sources.RefusedError: The file is not a portfolio.
        """
        try:
            root = defusedxml.ElementTree.fromstring(data)
        except defusedxml.ElementTree.ParseError as e:
            raise sources.RefusedError("the SEC sent a damaged file") from e
        date = _text(root, ".//{*}genInfo/{*}repPdDate")
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", date):
            raise sources.RefusedError("the document of the SEC is not a portfolio")
        found = PortfolioBuilder("borrowed money or short positions")
        for item in root.iterfind(".//{*}invstOrSec"):
            weight_pct = readers.number(_text(item, "{*}pctVal")) or 0.0
            isin = self._isin(item)
            name = _text(item, "{*}title")
            if name in ("", "N/A"):
                name = _text(item, "{*}name")
            kind = self._kind(item)
            if not isin or kind == "":
                found.add_other(name, self._other_kind(item), weight_pct)
                continue
            quantity = readers.number(_text(item, "{*}balance"))
            value = readers.number(_text(item, "{*}valUSD"))
            found.add(isin, name, None, kind, quantity, value, weight_pct)
        if not found.holdings and not found.other:
            raise sources.RefusedError("the document of the SEC does not have holdings")
        portfolio = found.result(
            _text(root, ".//{*}genInfo/{*}seriesName"), date, self.name, f"SEC, Form N-PORT, {date}"
        )
        portfolio["size"] = readers.number(_text(root, ".//{*}fundInfo/{*}netAssets"))
        portfolio["monthly_returns_pct"] = self._monthly_returns(root)
        return portfolio

    def _monthly_returns(self, root):
        """Returns the returns of the three months before the date of the portfolio, or an empty list.

        A fund gives them for each class of shares. The classes differ only by their costs. This is the first class.
        """
        for item in root.iterfind(".//{*}monthlyTotReturn"):
            returns = [readers.number(item.get(f"rtn{month}")) for month in (1, 2, 3)]
            if None not in returns:
                return returns
        return []

    def details(self, scheme, month=""):
        """See base class. The return of one year needs the portfolios of four quarters."""
        found = {"currency": "USD"}
        returns = []
        date = datetime.date.fromisoformat(f"{month}-01")
        trust = str(int(scheme.code.split("/")[0]))
        for quarter in range(4):
            months = date.year * 12 + date.month - 1 - 3 * quarter
            wanted = f"{months // 12}-{months % 12 + 1:02}"
            if quarter and len(self._documents(self._quarters(wanted)[0]).get(trust, [])) > self.max_documents:
                break  # The tool must open each one to find the fund. A very large trust has hundreds.
            portfolio = self.portfolio(scheme, wanted)
            if portfolio is None or not portfolio.get("monthly_returns_pct"):
                break
            if quarter == 0:
                found["size"] = portfolio["size"]
            returns.extend(portfolio["monthly_returns_pct"])
        growth = 1.0
        for number, value in enumerate(returns, 1):
            growth *= 1 + value / 100
            if number in (3, 12):
                found.setdefault("returns", {})[{3: "3m", 12: "1y"}[number]] = round(100 * (growth - 1), 2)
        return found

    def _isin(self, item):
        """Returns the ISIN of a holding, or "". For an American security, its CUSIP is a part of the ISIN."""
        found = item.find("{*}identifiers/{*}isin")
        if found is not None and readers.is_isin(found.get("value", "")):
            return found.get("value")
        cusip = _text(item, "{*}cusip").upper()
        if _text(item, "{*}invCountry") != "US" or not re.fullmatch(r"\d[A-Z0-9]{8}", cusip) or set(cusip) == {"0"}:
            return ""
        for digit in range(10):
            if readers.has_valid_check_digit(f"US{cusip}{digit}"):
                return f"US{cusip}{digit}"
        return ""

    def _kind(self, item):
        """Returns equity, debt or fund. "" for a derivative, a loan of some days or cash."""
        code = _text(item, "{*}assetCat")
        if code == "STIV":  # A money market fund: this is where a fund keeps its cash.
            return ""
        if _text(item, "{*}issuerCat") in ("RF", "PF"):  # A registered or a private fund.
            return "fund"
        return self.kinds.get(code, "")

    def _other_kind(self, item):
        code = _text(item, "{*}assetCat")
        if code in ("STIV", "RA"):
            return "cash"
        if code in self.kinds:
            return "unidentified"
        if code.startswith("D"):
            return "derivative"
        return "unidentified"


# -----------------------------------------------------------------------------
# Spain
# -----------------------------------------------------------------------------


class CnmvRegulator(Regulator):
    """Spain: Comisión Nacional del Mercado de Valores (CNMV). Its legal notice permits private use of the data.

    CNMV publishes one zip file for each month. The holdings are only in the files of March, June, September and
    December, which come some months later:

      FONDREGISTRO_202606.xml   the names, the fund house and the ISINs of each fund
      FONDTRIM_202606.xml       the size, the costs and the returns of each class
      FONDCART_202606.xml       the holdings, with ISINs and values, but without the number of shares
      FONDMENS_202606.xml       the size in euros for each day

    A fund can have compartments, which are funds of their own, and classes, which have the same holdings. The tool
    shows each compartment. The zip file also has investment companies (SICAV). They are not funds, so the tool leaves
    them out.
    """

    def __init__(self, client, store, today=None):
        """See base class."""
        super().__init__(client, store, today)
        self.name = "Spain"
        self.words = ("spain", "es")
        self.days_until_old = 270
        self.list_file = "schemes-spain.json"
        self.page = "https://www.cnmv.es/Portal/Publicaciones/Descarga-Informacion-Individual"
        self.month_names = {  # The page can be in Spanish or in English.
            "marzo": "03",
            "march": "03",
            "junio": "06",
            "june": "06",
            "septiembre": "09",
            "september": "09",
            "diciembre": "12",
            "december": "12",
        }
        self.funds = {}  # What the tool read already: {month: {code: fund}}.

    # The files of CNMV.

    def can_read(self, file_name="", data=b""):
        """See base class. The names of the zip files are not known, so this looks at what is in the file."""
        return file_name.lower().endswith(".zip") and self._month_of(data) != ""

    def import_file(self, file_name="", data=b""):
        """See base class."""
        month = self._month_of(data)
        self.store.write_bytes(self._file(month).name, data)
        saved = []
        for fund in self._read_month(month).values():
            saved.append({"scheme": fund["scheme"].name, "as_of": fund["as_of"], "holdings": None, "warnings": []})
        return saved

    def _month_of(self, data):
        """Returns the month of a zip file with holdings, or "" if it is another file."""
        try:
            names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        except zipfile.BadZipFile:
            return ""
        for name in names:
            found = re.search(r"FONDCART_(20\d\d)(\d\d)\.xml$", name, re.I)
            if found:
                return f"{found[1]}-{found[2]}"
        return ""

    def _file(self, month):
        return self.store.root / f"spain-{month}.zip"

    def _saved_months(self):
        """Returns the months that are saved here, newest first."""
        return sorted((file.name[6:13] for file in self.store.root.glob("spain-20??-??.zip")), reverse=True)

    def _addresses(self, year):
        """Returns the address of each file with holdings of a year, for example {"2026-06": "https://..."}."""
        page = self.client.request("GET", f"{self.page}?ejercicio={year}")
        found = {}
        for row in re.split(r"<tr\b", page.text)[1:]:
            link = re.search(r'href="([^"]*verdocumento[^"]*)"', row, re.I)
            words = set(re.findall(r"[a-z]+", row.lower()))
            for name, number in self.month_names.items():
                if link and name in words:
                    found[f"{year}-{number}"] = urllib.parse.urljoin(page.url, html.unescape(link[1]))
        return found

    def _get_file(self, month):
        """Gets the zip file of a month, if it is not here. Returns False if CNMV does not have it."""
        if self._file(month).exists():
            return True
        address = self._addresses(int(month[:4])).get(month)
        if address is None:
            return False
        data = self.client.request("GET", address).content
        if self._month_of(data) != month:
            raise sources.RefusedError("CNMV did not send the file with the holdings")
        self.store.write_bytes(self._file(month).name, data)
        return True

    def _newest_month(self):
        """Returns the newest month with holdings. The files of the last year are on another page."""
        year = self.today.year
        try:
            found = self._addresses(year) or self._addresses(year - 1)
            if not found:
                raise sources.RefusedError("CNMV changed its page, and the tool cannot find the files")
            month = max(found)
            self._get_file(month)
        except sources.RefusedError:
            if not self._saved_months():
                raise
            month = self._saved_months()[0]
        return month

    # Answers.

    def schemes(self, year=2026):
        """See base class. These are the funds of the newest quarter."""
        return [fund["scheme"] for fund in self._read_month(self._newest_month()).values()]

    def portfolio(self, scheme, month=""):
        """See base class."""
        if not month:
            month = self._saved_months()[0]  # `schemes` got the newest one.
        if month[5:] not in self.month_names.values() or not self._get_file(month):
            return None
        fund = self._read_month(month).get(scheme.code)
        if fund is None:
            return None
        found = self.read_portfolio(fund)
        if found is not None:
            found["source_url"] = self.page
            found["file"] = readers.file_mark(self._file(month).name, self._file(month).read_bytes())
            self.store.save(found)
        return found

    def save_all(self):
        """See base class. It reads the two newest zip files."""
        for month in self._saved_months()[:2]:
            size = self._file(month).stat().st_size
            marker = f"spain-{month}-all.json"  # It says that this file was read.
            if readers.read_json(self.store.root / marker) == {"bytes": size}:
                continue
            for fund in self._read_month(month).values():
                found = self.read_portfolio(fund)
                if found is not None:
                    self.store.save(found)
            self.store.write(marker, {"bytes": size})

    def about(self, scheme):
        """See base class. CNMV has the kind of fund, the size, the costs, the return and the price of each class."""
        month = self._saved_months()[0]
        fund = self._read_month(month)[scheme.code]
        facts = [["Fund house", scheme.amc]]
        if scheme.category:  # CNMV gives no kind for a fund that follows an index.
            facts.append(["Kind", scheme.category])
        facts.append(["Fund size", f"EUR {fund['size'] / 1_000_000:,.1f} million"])
        for item in fund["classes"]:
            label = _text(item, "ISIN")
            names = [name for isin, name in fund["class_names"] if isin == label and name]
            if names:
                label = f"{names[0]}, {label}"
            facts.append([label, self._facts_of(item)])
        return {"as_of": fund["as_of"], "facts": facts}

    def _facts_of(self, item):
        """Returns the price, the costs and the return of one class, as one line."""
        parts = [f"price {_text(item, 'CodigoDivisa')} {self._number(item, 'ValorLiquidativo'):,.4f}"]
        costs = [_text(quarter, ".") for quarter in item.iterfind("RatioTotalGastos/*")]
        if len(costs) == 4 and all(costs):
            total = sum(readers.number(cost) for cost in costs)
            parts.append(f"costs {total:.2f}% in the last year")
        returns = [_text(quarter, ".") for quarter in item.iterfind("Rentabilidad/*")]
        if len(returns) == 4 and all(returns):
            growth = 1.0
            for quarter in returns:
                growth *= 1 + readers.number(quarter) / 100
            parts.append(f"return {100 * (growth - 1):+.2f}% in the last year")
        return "; ".join(parts)

    def details(self, scheme, month=""):
        """See base class. These are the numbers of the largest class. A return of several years needs older files."""
        if not self._get_file(month):
            return {}
        fund = self._read_month(month).get(scheme.code)
        if fund is None:
            return {}
        item = max(fund["classes"], key=lambda part: self._number(part, "Patrimonio"))
        isin = _text(item, "ISIN")
        found = {"currency": "EUR", "size": fund["size"], "isin": isin, "fees": [], "returns": {}}
        costs = self._four_quarters(item, "RatioTotalGastos")
        if costs:
            found["fees"].append(["Total expense ratio, last four quarters", round(sum(costs), 2)])
        returns = self._four_quarters(item, "Rentabilidad")
        if returns:
            growth = 1.0
            for value in returns:
                growth *= 1 + value / 100
            found["returns"]["1y"] = round(100 * (growth - 1), 2)
        volatility = self._four_quarters(item, "Volatilidad_VL")
        if volatility:
            found["volatility"] = [volatility[0], "last quarter"]
        found["navs"] = self._old_navs(scheme.code, isin, month)
        return found

    def _four_quarters(self, item, name):
        """Returns the values of the last four quarters, newest first. Empty if one of them is not there."""
        values = [readers.number(_text(quarter, ".")) for quarter in item.iterfind(f"{name}/*")]
        if len(values) != 4 or None in values:
            return []
        return values

    def _old_navs(self, code, isin, month):
        """Returns the price of a class in this month, and 1, 3 and 5 years before: {date: price}.

        A class that pays out income falls at that moment, so its prices do not show its return. They are left out.
        """
        navs = {}
        for years in (0, 1, 3, 5):
            old = f"{int(month[:4]) - years}{month[4:]}"
            try:
                if not self._get_file(old):
                    break
            except sources.RefusedError as e:
                self.notes.append(f"The price of a unit in {old} and before is not available ({e}).")
                break
            fund = self._read_month(old).get(code)
            for item in (fund or {"classes": []})["classes"]:
                if _text(item, "ISIN") == isin:
                    if self._number(item, "Beneficio_Dividendo_Bruto") > 0:
                        return {}
                    navs[fund["as_of"]] = self._number(item, "ValorLiquidativo")
        return navs

    # Reading the files.

    def _xml(self, archive, kind):
        """Returns the XML data of one file in the zip file, or None if it is not there."""
        for name in archive.namelist():
            if re.search(rf"{kind}_20\d{{4}}\.xml$", name, re.I):
                try:
                    return defusedxml.ElementTree.fromstring(archive.read(name))
                except defusedxml.ElementTree.ParseError as e:
                    raise readers.ParseError("a file of CNMV is damaged") from e
        return None

    def _compartments(self, root):
        """Gives the code, the entity and each compartment in an XML file. The code is "11/0": the fund, the part."""
        if root is None:
            return
        for entity in root.iterfind("Entidad"):
            for part in entity.iterfind("Compartimento"):
                yield f"{_text(entity, 'NumeroRegistro')}/{_text(part, 'NumeroCompartimento')}", entity, part

    def _read_month(self, month):
        """Reads the zip file of a month.

        Returns:
            {code: fund}. A fund is a dict with scheme, as_of, size (in euros), classes and holdings (XML data), and
            class_names. Funds without holdings are not in it.
        """
        if month in self.funds:
            return self.funds[month]
        year, number = month.split("-")
        as_of = f"{month}-{calendar.monthrange(int(year), int(number))[1]}"
        with zipfile.ZipFile(self._file(month)) as archive:
            names = {
                code: (entity, part) for code, entity, part in self._compartments(self._xml(archive, "FONDREGISTRO"))
            }
            facts = {code: part for code, _, part in self._compartments(self._xml(archive, "FONDTRIM"))}
            days = {code: part for code, _, part in self._compartments(self._xml(archive, "FONDMENS"))}
            holdings = {code: part for code, _, part in self._compartments(self._xml(archive, "FONDCART"))}
        funds = {}
        used = set()
        for code, part in holdings.items():
            if code not in names or code not in facts:
                continue
            scheme = self._scheme(code, *names[code])
            if scheme.name.lower() in used:
                scheme.name = f"{scheme.name} {code}"
            used.add(scheme.name.lower())
            scheme.category = _text(facts[code], "VocacionInversora")
            classes = facts[code].findall("Clase")
            class_names = []
            for item in names[code][1].iterfind("Clase"):
                if _text(item, "NumeroClase") != "0":
                    class_names.append((_text(item, "ISIN"), _text(item, "DenominacionClase")))
            funds[code] = {
                "scheme": scheme,
                "as_of": as_of,
                "size": self._size(classes, days.get(code)),
                "classes": classes,
                "class_names": class_names,
                "holdings": part.findall("InversionesFinancieras"),
            }
        self.funds[month] = funds
        return funds

    def _scheme(self, code, entity, part):
        """Returns the `sources.Scheme` of a compartment. A fund without compartments has the number 0."""
        name = _text(entity, "Denominacion")
        if _text(part, "NumeroCompartimento") != "0":
            start = re.split(r",|\bFI\b", name)[0].strip()
            part_name = _text(part, "DenominacionCompartimento")
            if part_name.lower().startswith(start.lower()):  # "DUX UMBRELLA, FI" has "DUX UMBRELLA/AVANTI".
                name = part_name
            else:
                name = f"{name}, {part_name}"
        scheme = sources.Scheme(name, _text(entity, "Gestora/DenominacionGestora"))
        scheme.country = self.name
        scheme.code = code
        scheme.isins = [_text(item, "ISIN") for item in part.iterfind("Clase")]
        return scheme

    def _size(self, classes, days):
        """Returns the size of a fund in euros, the sum of its classes.

        Some classes have another currency in FONDTRIM. FONDMENS has euros for all, so this uses it if it is there.
        """
        total = 0.0
        if days is not None:
            for item in days.iterfind("Clase"):
                values = [_text(day, ".") for day in item.iterfind("PatrimonioDiario/*")]
                values = [value for value in values if value]
                if values:
                    total += readers.number(values[-1])
        if total > 0:
            return total
        return sum(self._number(item, "Patrimonio") for item in classes)

    def _number(self, element, path):
        return readers.number(_text(element, path)) or 0.0

    def read_portfolio(self, fund):
        """Reads the holdings of a fund.

        Args:
            fund: One value from `_read_month`.

        Returns:
            See `PortfolioBuilder.result`. None if the fund has no money or no positions.
        """
        positions = sum(self._number(item, "ValorMercado") for item in fund["holdings"])
        if fund["size"] <= 0 or positions <= 0:
            return None
        listed_pct = 100 * positions / fund["size"]
        size = fund["size"]
        if listed_pct > 110:  # A fund cannot borrow so much: the size and the positions do not agree.
            size = positions
        found = PortfolioBuilder("borrowed money or derivatives")
        for item in fund["holdings"]:
            value = self._number(item, "ValorMercado")
            weight_pct = 100 * value / size
            isin = _text(item, "CodigoISIN").upper()
            group = _text(item, "DescripcionIF")
            kind = self._kind(group)
            name = self._name_of(_text(item, "DescripcionValor"))
            if kind in ("cash", "unidentified"):
                found.add_other(name, kind, weight_pct)
            elif readers.is_isin(isin):
                found.add(isin, name, None, kind, None, value, weight_pct)
            else:
                found.add_other(name, "unidentified", weight_pct)
        source = f"Comisión Nacional del Mercado de Valores (CNMV), {fund['as_of']}"
        result = found.result(fund["scheme"].name, fund["as_of"], self.name, source)
        if listed_pct > 110:
            result["warnings"].insert(
                0,
                f"the positions in the files of CNMV are {listed_pct:.0f}% of the size of the fund. The two do not"
                " agree, so the percentages here are parts of the positions, not of the fund",
            )
        if listed_pct < 75:  # The money in the bank is not in the file, so a small difference is normal.
            result["warnings"].append(
                f"the file lists only {listed_pct:.0f}% of the fund. The rest is in the bank, or not in the file"
            )
        result["source_url"] = self.page
        return result

    def _kind(self, group):
        """Returns equity, debt, fund, cash or unidentified."""
        if group.startswith("Renta Variable"):
            return "equity"
        if group.startswith(("Renta Fija", "Deuda")):
            return "debt"
        if group in ("IIC", "Entidades de Capital Riesgo"):
            return "fund"
        if group.startswith(("Adquisicion Temporal", "Deposit")):  # Money lent for some days, or in a bank.
            return "cash"
        return "unidentified"  # What will perhaps not be paid back (InversionesDudosas).

    def _name_of(self, description):
        """Returns the name of a holding: "ACCIONES|INDITEX" is INDITEX, and a bond also gets its interest and date."""
        parts = [" ".join(part.split()) for part in description.split("|")]
        if len(parts) == 1:
            return parts[0]
        name = parts[1]
        if len(parts) == 4:
            name = f"{name} {parts[2].replace(',', '.')}% {parts[3]}"
        return name


# -----------------------------------------------------------------------------
# Brazil
# -----------------------------------------------------------------------------


class CvmRegulator(Regulator):
    """Brazil: Comissão de Valores Mobiliários (CVM). Its open data has a licence that permits use: ODbL.

    CVM publishes one zip file for each month, with the positions of about 25,000 funds as CSV files:

      cda_fi_PL_202609.csv       the name and the size of each fund
      cda_fi_BLC_1 to 8          the positions, one file for each kind
      cda_fi_CONFID_202609.csv   what a fund hides: only the sum for each kind of position, and until when
      cda_fie_202609.csv         funds on the exchange. ETFs are the class FIIM. They have symbols, but no ISINs.

    Three things are different from other countries:

      1. A manager can hide positions for 90 days, or for 180 days if CVM agrees. The tool uses the newest month in
         which the fund hides nothing. CVM puts the hidden positions in the file later, so the tool gets a file again.
      2. Many funds only own other funds. Those have a number (CNPJ) and no ISIN, so the tool opens them here.
      3. The amounts that a fund owes are positive numbers in the files. See `owed`.

    The file is large, so the tool gets it only if the user writes the country, or has the list of its funds already.
    """

    def __init__(self, client, store, today=None):
        """See base class."""
        super().__init__(client, store, today)
        self.name = "Brazil"
        self.words = ("brazil", "br")
        self.months_between = 1
        self.is_large = True
        self.list_file = "schemes-brazil.json"
        self.page = "https://dados.cvm.gov.br/dataset/fi-doc-cda"
        self.address = "https://dados.cvm.gov.br/dados/FI/DOC/CDA/DADOS/cda_fi_{month}.zip"
        self.prices_address = "https://dados.cvm.gov.br/dados/FI/DOC/INF_DIARIO/DADOS/inf_diario_fi_{month}.zip"
        self.max_hidden_pct = 1.0
        self.max_levels = 6  # A fund that owns a fund that owns a fund, and so on.
        self.days_of_changes = 190  # After this, no position in a file is hidden, and the file does not change.
        self.absent = set()  # Months that CVM does not have.
        self.funds = {}  # What the tool read already: {month: {code: fund}}.
        # The first words of the kinds of position (TP_APLIC).
        self.owed = (
            "Valores a pagar",
            "DIFERENCIAL DE SWAP A PAGAR",
            "Obrigações por",
            "Opções - Posições lançadas",
            "Outras operações passivas",
        )
        self.cash = (
            "Disponibilidades",
            "Operações Compromissadas",  # Money lent for some days, with bonds as security.
            "Outras operações passivas",
            "Valores a",
        )
        self.derivatives = (
            "Compras a termo",
            "DIFERENCIAL DE SWAP",
            "Mercado Futuro",
            "Obrigações por",
            "Opções",
            "Vendas a termo",
        )
        self.debt = ("Debêntures", "Títulos")
        self.shares = ("Ações", "Brazilian Depository Receipt", "Certificado ou recibo")

    # The files of CVM.

    def can_read(self, file_name="", data=b""):
        """See base class."""
        return re.search(r"cda_fi_20\d{4}.*\.zip$", file_name, re.I) is not None

    def import_file(self, file_name="", data=b""):
        """See base class."""
        digits = re.search(r"20\d{4}", file_name)[0]
        month = f"{digits[:4]}-{digits[4:]}"
        try:
            names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        except zipfile.BadZipFile as e:
            raise readers.ParseError("the file is not a zip file") from e
        if not any(name.startswith("cda_fi_PL_") for name in names):
            raise readers.ParseError(f"{file_name} does not have the positions of Brazilian funds")
        self._save(month, data)
        saved = []
        for fund in self.read_list(month):
            saved.append({"scheme": fund.name, "as_of": self._last_day(month), "holdings": None, "warnings": []})
        return saved

    def _file(self, month):
        return self.store.root / f"brazil-{month}.zip"

    def _save(self, month, data):
        self.store.write_bytes(self._file(month).name, data)
        self.store.write(f"brazil-{month}.json", {"date": self.today.isoformat()})
        self.funds.pop(month, None)

    def _last_day(self, month):
        year, number = int(month[:4]), int(month[5:])
        return f"{month}-{calendar.monthrange(year, number)[1]}"

    def _days_since(self, month):
        """Returns how many days ago a month ended."""
        return (self.today - datetime.date.fromisoformat(self._last_day(month))).days

    def _month_before(self, days):
        """Returns the newest month that ended at least this number of days ago."""
        date = self.today - datetime.timedelta(days=days)
        if (date + datetime.timedelta(days=1)).day != 1:  # The month of this date was not complete.
            date = date.replace(day=1) - datetime.timedelta(days=1)
        return date.isoformat()[:7]

    def _get_file(self, month):
        """Gets the zip file of a month, if it is not here or if CVM can have a newer one.

        Returns:
            False if there is no file for this month.
        """
        saved = readers.read_json(self.store.root / f"brazil-{month}.json")
        is_here = self._file(month).exists() and isinstance(saved, dict)
        if is_here:
            age = self.today - datetime.date.fromisoformat(saved["date"])
            was_final = self._days_since(month) - age.days >= self.days_of_changes
            if was_final or age.days <= 7:
                return True
        if month in self.absent:
            return is_here
        try:
            data = self.client.request("GET", self.address.replace("{month}", month.replace("-", ""))).content
        except sources.RefusedError as e:
            if is_here:
                return True
            if "404" in str(e):
                self.absent.add(month)
                return False
            raise
        if not data.startswith(b"PK"):
            raise sources.RefusedError("CVM did not send a zip file")
        self._save(month, data)
        return True

    def _newest_month(self):
        """Returns the newest month that CVM has. The file of a month comes in the first days of the next one."""
        month = self._month_before(0)
        for _ in range(3):
            if self._get_file(month):
                return month
            month = self._last_day_before(month)[:7]
        raise sources.RefusedError("CVM does not have a file for the last three months")

    def _last_day_before(self, month):
        return (datetime.date.fromisoformat(f"{month}-01") - datetime.timedelta(days=1)).isoformat()

    # Answers.

    def schemes(self, year=2026):
        """See base class. These are the funds and the ETFs of the newest month."""
        return self.read_list(self._newest_month())

    def portfolio(self, scheme, month=""):
        """See base class.

        Raises:
            ValueError: The fund hides a part of this month.
        """
        months = [month]
        if not month:  # The newest file, then the newest ones without what is hidden for 90 or for 180 days.
            months = [self._newest_month(), self._month_before(97), self._month_before(187)]
        hidden = None
        for candidate in months:
            if not self._get_file(candidate):
                continue
            found = self.read_portfolio(scheme.code, candidate)
            if found is None:
                continue
            if found["hidden_pct"] > self.max_hidden_pct:
                hidden = hidden or found
                continue
            if hidden:
                self.notes.append(
                    f"The manager hides {hidden['hidden_pct']:.0f}% of the portfolio of {hidden['as_of'][:7]}, until"
                    f" {hidden['hidden_until']}. This is a complete portfolio of an earlier month."
                )
            found["source_url"] = self.page
            found["file"] = readers.file_mark(self._file(candidate).name, self._file(candidate).read_bytes())
            self.store.save(found)
            return found
        if hidden:
            raise ValueError(
                f"The manager hides {hidden['hidden_pct']:.0f}% of the portfolio of {scheme.name} for"
                f" {hidden['as_of'][:7]}, until {hidden['hidden_until']}. A part is not sufficient for a correct"
                " answer. Leave out the month, or give one that ended more than 90 days ago."
            )
        return None

    def about(self, scheme):
        """See base class. CVM's file has the size of the fund. The fees are not in it."""
        month = self._newest_month()
        fund = self._read_funds(month, {scheme.code}).get(scheme.code)
        facts = [["Fund number (CNPJ)", scheme.symbols[0]], ["Kind", scheme.category]]
        if fund is None:
            return {"as_of": self._last_day(month), "facts": facts}
        facts.append(["Fund size", f"BRL {fund['size'] / 1_000_000:,.1f} million"])
        if fund["hidden"] > 0:
            hidden_pct = 100 * fund["hidden"] / fund["size"]
            facts.append(["Hidden by the manager", f"{hidden_pct:.0f}% of the portfolio, until {fund['hidden_until']}"])
        return {"as_of": fund["as_of"], "facts": facts}

    def save_all(self):
        """See base class. It saves only the funds that own shares themselves and hide nothing.

        The others own bonds or other funds. There are more than 20,000 of them, and they are not the answer to the
        question which funds own a company.
        """
        months = sorted((file.name[7:14] for file in self.store.root.glob("brazil-20??-??.zip")), reverse=True)
        for month in months[:3]:
            size = self._file(month).stat().st_size
            marker = f"brazil-{month}-all.json"  # It says that this file was read.
            if readers.read_json(self.store.root / marker) == {"bytes": size}:
                continue
            owners = self._owners_of_shares(month)
            funds = self._read_funds(month, owners)
            for code in owners:
                fund = funds.get(code)
                if fund is None or 100 * fund["hidden"] > self.max_hidden_pct * fund["size"]:
                    continue
                found = self._build({code: fund}, code)
                found["source_url"] = self.page
                self.store.save(found)
            self.store.write(marker, {"bytes": size})

    # Reading the CSV files.

    def details(self, scheme, month=""):
        """See base class. CVM has the price of a unit for each day, in one file for each month."""
        found = {"currency": "BRL", "navs": {}}
        fund = None
        if self._get_file(month):
            fund = self._read_funds(month, {scheme.code}).get(scheme.code)
        if fund is not None:
            found["size"] = fund["size"]
        for years in (0, 1, 3, 5):
            old = f"{int(month[:4]) - years}{month[4:]}"
            try:
                found["navs"].update(self._last_price(scheme.code, old))
            except sources.RefusedError as e:
                self.notes.append(f"The price of a unit in {old} and before is not available ({e}).")
                break
        return found

    def _last_price(self, code, month):
        """Returns the last price of a unit in a month: {date: price}. The tool saves only this, not the large file."""
        file = f"brazil-prices-{month}.json"
        saved = readers.read_json(self.store.root / file)
        if not isinstance(saved, dict):
            saved = {}
        if code not in saved:
            data = self.client.request("GET", self.prices_address.replace("{month}", month.replace("-", ""))).content
            saved[code] = self.read_last_price(data, code)
            self.store.write(file, saved)
        return saved[code]

    def read_last_price(self, data=b"", code=""):
        """Reads the last price of a unit in a zip file with daily prices.

        Raises:
            sources.RefusedError: The file has another layout.
        """
        wanted = _cnpj(code).encode()
        last = {}
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive, archive.open(archive.namelist()[0]) as file:
                columns = file.readline().decode("latin-1").strip().split(";")
                day_place = columns.index("DT_COMPTC")
                price_place = columns.index("VL_QUOTA")
                for line in file:
                    if wanted not in line:
                        continue
                    cells = line.decode("latin-1").split(";")
                    price = readers.number(cells[price_place])
                    if price and cells[day_place] > max(last, default=""):
                        last = {cells[day_place]: price}
        except (zipfile.BadZipFile, ValueError, IndexError) as e:
            raise sources.RefusedError("CVM changed its file with the prices") from e
        return last

    def _rows(self, month, part, codes=None):
        """Gives the rows of a CSV file, as dicts.

        Args:
            month: The month of the zip file, as YYYY-MM.
            part: The start of the name of the CSV file, for example "cda_fi_PL_".
            codes: Only the rows of these funds. None for all.
        """
        wanted = None
        if codes is not None:
            wanted = {_cnpj(code).encode() for code in codes}
        with zipfile.ZipFile(self._file(month)) as archive:
            for name in archive.namelist():
                if not re.match(rf"{part}20\d{{4}}\.csv$", name):
                    continue
                with archive.open(name) as file:
                    columns = file.readline().decode("latin-1").strip().split(";")
                    place = columns.index("CNPJ_FUNDO_CLASSE")
                    for line in file:
                        if wanted is not None and line.split(b";", place + 1)[place] not in wanted:
                            continue
                        cells = line.decode("latin-1").rstrip("\r\n").split(";")
                        yield dict(zip(columns, cells, strict=False))

    def _rows_of_etfs(self, month, part, codes=None):
        """Gives the rows of ETFs. The same file has other funds of the exchange. Its name changed in 2025."""
        for row in self._rows(month, part, codes):
            if "FIIM" in row["TP_FUNDO_CLASSE"]:
                yield row

    def read_list(self, month):
        """Returns the funds in a file, as a list of `sources.Scheme`."""
        schemes = {}
        for row in self._rows(month, "cda_fi_PL_"):
            schemes[row["CNPJ_FUNDO_CLASSE"]] = (row["DENOM_SOCIAL"], "Fund")
        for part in ("cda_fie_", "cda_fiim_"):
            for row in self._rows_of_etfs(month, part):
                schemes[row["CNPJ_FUNDO_CLASSE"]] = (row["DENOM_SOCIAL"], "ETF")
        found = []
        used = set()
        for number, (name, category) in schemes.items():
            name = " ".join(name.split())
            if name.lower() in used:
                name = f"{name} {number}"
            used.add(name.lower())
            scheme = sources.Scheme(name, "", category)
            scheme.country = self.name
            scheme.code = re.sub(r"\D", "", number)
            scheme.symbols = [number, scheme.code]
            found.append(scheme)
        return found

    def _owners_of_shares(self, month):
        """Returns the codes of the funds that own shares themselves."""
        codes = set()
        for part in ("cda_fi_BLC_4_", "cda_fi_BLC_8_", "cda_fie_", "cda_fiim_"):
            rows = self._rows(month, part)
            if not part.startswith("cda_fi_"):
                rows = self._rows_of_etfs(month, part)
            for row in rows:
                if row["TP_APLIC"].startswith(self.shares):
                    codes.add(re.sub(r"\D", "", row["CNPJ_FUNDO_CLASSE"]))
        return codes

    def _read_funds(self, month, codes):
        """Reads funds with all their positions, without the funds in them.

        Returns:
            {code: fund}. A fund is a dict with name, size, as_of, positions, hidden (the sum of what the manager hides)
            and hidden_until.
        """
        known = self.funds.setdefault(month, {})
        new = set(codes) - set(known)
        if not new:
            return known
        for row in self._rows(month, "cda_fi_PL_", new):
            self._add_fund(known, row)
        for number in range(1, 9):
            for row in self._rows(month, f"cda_fi_BLC_{number}_", new):
                self._add_position(known, row)
        for row in self._rows(month, "cda_fi_CONFID_", new):
            self._add_hidden(known, row)
        missing = new - set(known)
        if missing:  # They can be ETFs.
            for part in ("cda_fie_", "cda_fiim_"):
                for row in self._rows_of_etfs(month, part, missing):
                    self._add_fund(known, row)
                    self._add_position(known, row)
                for row in self._rows_of_etfs(month, f"{part}CONFID_", missing):
                    self._add_fund(known, row)
                    self._add_hidden(known, row)
            self._find_isins(known, missing, month)
        for code in new:
            known.setdefault(code, None)  # Not in this file. Do not look again.
        return known

    def _add_fund(self, funds, row):
        code = re.sub(r"\D", "", row["CNPJ_FUNDO_CLASSE"])
        fund = funds.setdefault(
            code, {"name": "", "size": 0.0, "as_of": "", "positions": [], "hidden": 0.0, "hidden_until": ""}
        )
        fund["name"] = " ".join(row["DENOM_SOCIAL"].split())
        fund["as_of"] = row["DT_COMPTC"]
        fund["size"] = readers.number(row.get("VL_PATRIM_LIQ")) or fund["size"]

    def _value_of(self, row):
        """Returns the value of a position. What the fund owes is negative."""
        value = readers.number(row["VL_MERC_POS_FINAL"]) or 0.0
        if row["TP_APLIC"].startswith(self.owed):
            return -abs(value)
        return value

    def _add_hidden(self, funds, row):
        fund = funds.get(re.sub(r"\D", "", row["CNPJ_FUNDO_CLASSE"]))
        if fund is None or row["TP_APLIC"].startswith(self.cash):
            return
        fund["hidden"] += abs(self._value_of(row))
        fund["hidden_until"] = max(fund["hidden_until"], row["DT_CONFID_APLIC"])

    def _add_position(self, funds, row):
        fund = funds.get(re.sub(r"\D", "", row["CNPJ_FUNDO_CLASSE"]))
        value = self._value_of(row)
        if fund is None or value == 0:
            return
        text = f"{row.get('CD_ATIVO') or ''} {row.get('DS_ATIVO') or ''}"
        symbol = re.search(r"\b[A-Z][A-Z0-9]{3}\d{1,2}\b", text)  # For example PETR4 or B3SA3.
        isin = row.get("CD_ISIN") or ""
        if not isin and re.search(r"\bBR[A-Z0-9]{9}\d\b", text):
            isin = re.search(r"\bBR[A-Z0-9]{9}\d\b", text)[0]
        inside = re.sub(r"\D", "", row.get("CNPJ_FUNDO_CLASSE_COTA") or "")
        if row["TP_APLIC"].startswith("Cotas de") and not inside:
            inside = re.sub(r"\D", "", row.get("CPF_CNPJ_EMISSOR") or "")
        fund["positions"].append({
            "name": self._name_of(row),
            "kind": self._kind(row),
            "isin": isin,
            "symbol": symbol and symbol[0],
            "fund": inside,
            "quantity": readers.number(row["QT_POS_FINAL"]),
            "value": value,
        })

    def _kind(self, row):
        """Returns equity, debt, fund, cash, derivative or unidentified."""
        kind = row["TP_APLIC"]
        if kind.startswith(self.cash):
            return "cash"
        if kind.startswith(self.derivatives) or "derivativo" in row["TP_ATIVO"]:
            return "derivative"
        if kind.startswith(self.debt):
            return "debt"
        if row["TP_ATIVO"] in ("BDR de ETF", "Fundos de Índice"):
            return "fund"
        if kind.startswith(self.shares) or row["TP_ATIVO"] == "Recibo de subscrição":
            return "equity"
        return "unidentified"

    def _name_of(self, row):
        """Returns the name of a position, for example "PETROBRAS PN (PETR4)"."""
        symbol = row.get("CD_ATIVO") or ""
        name = row.get("DS_ATIVO") or ""
        share = re.match(r"(.+?)\s+(ON|PN[A-H]?|UNT|DRN|DR\d)\b", name)  # After this come marks of the exchange.
        if share:
            name = f"{share[1]} {share[2]}"
        if row["TP_APLIC"].startswith("Debêntures") and symbol:
            name = "Debenture"
        if name and symbol and symbol not in name:
            return f"{' '.join(name.split())} ({symbol})"
        for field in ("NM_FUNDO_CLASSE_SUBCLASSE_COTA", "DS_ATIVO_EXTERIOR", "TP_TITPUB", "DS_ATIVO", "EMISSOR"):
            if row.get(field):
                name = " ".join(row[field].split())
                break
        if row["TP_APLIC"].startswith(("Títulos Públicos", "Depósitos")) and row.get("DT_VENC"):
            name = f"{name} {row['DT_VENC']}"
        return name or symbol or row["TP_APLIC"]

    def _find_isins(self, funds, codes, month):
        """Adds the ISINs that ETFs do not have. Other funds in this file give the symbol and the ISIN of a share."""
        names = {}
        isins = {}
        for row in self._rows(month, "cda_fi_BLC_4_"):
            symbol = row["CD_ATIVO"]
            if row["TP_APLIC"].startswith(self.shares) and symbol:
                isins.setdefault(symbol, collections.Counter())[row["CD_ISIN"]] += 1
                names[symbol] = self._name_of(row)
        for code in codes:
            fund = funds.get(code)
            if fund is None:
                continue
            for position in fund["positions"]:
                symbol = position["symbol"]
                if position["kind"] == "equity" and not position["isin"] and symbol in isins:
                    position["isin"] = isins[symbol].most_common(1)[0][0]
                    position["name"] = names[symbol]

    # Reading one fund.

    def read_portfolio(self, code, month):
        """Reads the holdings of a fund, with the holdings of the funds in it.

        Args:
            code: The number of the fund (CNPJ), only its digits.
            month: The month, as YYYY-MM. Its file must be here.

        Returns:
            See `PortfolioBuilder.result`. It has two more fields: hidden_pct and hidden_until. None if the file does
            not have this fund, or if the fund has no money.
        """
        funds = {}
        new = {code}
        for _ in range(self.max_levels):
            known = self._read_funds(month, new)
            for number in new:
                funds[number] = known[number]
            inside = set()
            for number in new:
                if known[number] is not None:
                    inside.update(position["fund"] for position in known[number]["positions"] if position["fund"])
            new = inside - set(funds)
            if not new:
                break
        return self._build(funds, code)

    def _build(self, funds, code):
        """Returns the portfolio of a fund. It opens the funds in it that are in `funds`."""
        top = funds[code]
        if top is None or top["size"] <= 0:
            return None
        found = PortfolioBuilder("borrowed money or derivatives")
        found.hidden = 0.0
        found.hidden_until = ""
        self._open(found, funds, code, 1.0, [])
        source = f"Comissão de Valores Mobiliários (CVM), {top['as_of']}"
        result = found.result(top["name"], top["as_of"], self.name, source)
        result["hidden_pct"] = round(100 * found.hidden / top["size"], 2)
        result["hidden_until"] = found.hidden_until
        missing_pct = 100 - result["isin_weight_pct"] - sum(row["weight_pct"] for row in found.other)
        if abs(missing_pct - result["hidden_pct"]) > 3:
            result["warnings"].append(
                f"the positions in the file add up to {100 - missing_pct:.0f}% of the fund, so the file is not complete"
            )
        return result

    def _open(self, found, funds, code, part, path):
        """Adds the positions of a fund.

        Args:
            found: The `PortfolioBuilder`.
            funds: All funds that the tool read.
            code: The fund to open.
            part: How much of this fund the first fund owns, from 0 to 1.
            path: The funds that are open now. Two funds can own each other, and this stops an endless loop.
        """
        fund = funds[code]
        path = [*path, code]
        size = funds[path[0]]["size"]
        found.hidden += fund["hidden"] * part
        found.hidden_until = max(found.hidden_until, fund["hidden_until"])
        for position in fund["positions"]:
            value = position["value"] * part
            weight_pct = 100 * value / size
            inside = funds.get(position["fund"])
            if inside is not None and inside["size"] > 0 and position["fund"] not in path:
                self._open(found, funds, position["fund"], value / inside["size"], path)
                continue
            kind = position["kind"]
            has_isin = kind in ("equity", "debt", "fund") and readers.is_isin(position["isin"])
            if has_isin and value > 0:
                quantity = (position["quantity"] or 0.0) * part
                found.add(position["isin"], position["name"], None, kind, quantity, value, weight_pct)
                continue
            if kind not in ("cash", "derivative"):
                kind = "unidentified"
            found.add_other(position["name"], kind, weight_pct)


def _cnpj(code):
    """Returns the number of a Brazilian fund as people write it: 00017024000153 becomes 00.017.024/0001-53."""
    return f"{code[:2]}.{code[2:5]}.{code[5:8]}/{code[8:12]}-{code[12:]}"


# The order in which the tool searches.
REGULATORS = (FiRegulator, SecRegulator, CnmvRegulator, CvmRegulator)
