# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""Reads files: portfolios, factsheets, scheme documents and statements.

  PortfolioReader   the monthly portfolio files of the fund houses
  FundDocument      a factsheet or a Scheme Information Document (SID)
  StatementReader   a statement from a broker, registrar or depository

Rules for every reader:

  * Look at the layout, never at the name of the fund house or the broker.
  * A fact that is not in the file is "not found", never a guess.
  * Statements are personal: do not save, log or send them.

To support a new layout, look at `_field_of` for portfolios, at `LABELS` for
factsheets, and at `COLUMNS` for statements.
"""

import calendar
import csv
import datetime
import hashlib
import io
import itertools
import json
import math
import os
import pathlib
import re
import statistics
import unicodedata
import zipfile
import zlib

MAX_MEMBER_BYTES = 80_000_000
MAX_ZIP_BYTES = 800_000_000

# What the zipfile module raises for a damaged zip, or for one with a password.
ZIP_ERRORS = (zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError, EOFError, zlib.error)


class ParseError(ValueError):
    """A file cannot be read, or does not have the expected content."""


# -----------------------------------------------------------------------------
# Values
# -----------------------------------------------------------------------------

ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")
FUND_ISIN_RE = re.compile(r"INF[A-Z0-9]{9}")

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MONTH = rf"({'|'.join(MONTHS)})[a-z]*"
DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
YEAR = r"(20\d\d)"
GAP = r"[\s,.\-/_]*"
DAY_FIRST = re.compile(rf"\b{DAY}{GAP}{MONTH}{GAP}{YEAR}", re.I)
MONTH_FIRST = re.compile(rf"\b{MONTH}{GAP}{DAY}{GAP}{YEAR}", re.I)
ALL_NUMBERS = re.compile(r"\b(\d{1,2})[./\-](\d{1,2})[./\-](20\d\d)\b")
MONTH_AND_YEAR = re.compile(rf"\b{MONTH}{GAP}{YEAR}", re.I)


def text(value=None):
    """Returns a cell as one line of text, with single spaces."""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def number(value=None):
    """Reads a number such as '1,234.50', '5.4%', '$2', or '(3)' for -3.

    Args:
        value: A cell of a sheet, or text.

    Returns:
        The number, or None if the cell does not contain one.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if math.isfinite(value):
            return float(value)
        return None
    cleaned = re.sub(r"[,%$₹]|^(?:rs\.?|inr)\s", "", text(value), flags=re.I).strip()
    is_negative = cleaned.startswith("(") and cleaned.endswith(")")
    cleaned = cleaned.strip("()")
    if not re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d{1,2})?", cleaned, re.I):
        return None
    if is_negative:
        return -float(cleaned)
    return float(cleaned)


def find_date(cells=()):
    """Finds the latest date in some cells that is not in the future.

    Args:
        cells: Text or datetime values, for example the lines above a table.

    Returns:
        The date. If there is only a month and a year, the last day of that
        month. None if there is no date.
    """
    cells = list(cells)
    today = datetime.date.today()
    dates = []
    for cell in cells:
        for date in dates_in(cell):
            if date.year > 2000 and date <= today:
                dates.append(date)
    if dates:
        return max(dates)
    for cell in cells:
        found = MONTH_AND_YEAR.search(text(cell))
        if found:
            month = _month_number(found[1])
            year = int(found[2])
            last_day = calendar.monthrange(year, month)[1]
            return datetime.date(year, month, last_day)
    return None


def dates_in(cell=None):
    """Returns each full date in one cell, for example 31-Aug-2026 or 31/08/2026."""
    if isinstance(cell, datetime.datetime):
        return [cell.date()]
    line = text(cell)
    parts = []
    for found in DAY_FIRST.finditer(line):
        parts.append((found[3], _month_number(found[2]), found[1]))
    for found in MONTH_FIRST.finditer(line):
        parts.append((found[3], _month_number(found[1]), found[2]))
    for found in ALL_NUMBERS.finditer(line):
        parts.append((found[3], found[2], found[1]))
    dates = []
    for year, month, day in parts:
        year = int(year)
        month = int(month)
        day = int(day)
        if month < 1 or month > 12 or day < 1:
            continue
        if day > calendar.monthrange(year, month)[1]:  # For example, 31 February.
            continue
        dates.append(datetime.date(year, month, day))
    return dates


def _month_number(name):
    return MONTHS.index(name[:3].lower()) + 1


def is_isin(value=""):
    """Returns True if the text has the form of an ISIN."""
    return bool(ISIN_RE.match(value))


def has_valid_check_digit(isin=""):
    """Returns True if the last digit of an ISIN agrees with the others.

    Use this for text that comes from OCR: most misread characters fail it.
    """
    # A letter counts as a number: A is 10, B is 11, and so on.
    digits = ""
    for character in isin:
        digits += str(int(character, 36))
    # From the right, multiply each second digit by 2, and add up all the digits.
    total = 0
    double = False
    for digit in reversed(digits):
        value = int(digit)
        if double:
            value = value * 2
        if value > 9:
            value = value - 9  # The same as the sum of its two digits.
        total += value
        double = not double
    return total % 10 == 0


# -----------------------------------------------------------------------------
# Names. Sources spell one fund in different ways: compare keys, not names.
# -----------------------------------------------------------------------------

# "Dividend" alone is not a plan: "SBI Dividend Yield Fund" is the name of a fund.
PLAN_WORDS = re.compile(
    r"\b(?:direct|regular)\b|\bgrowth (?:option|plan)\b|\bidcw\b"
    r"|\bdividend (?:option|plan|payout|reinvest\w*)|\bdividend\s*$"
    r"|[-–]\s*growth\b|[-–]\s*dividend\b(?! yield)"
)
OPTIONAL_WORDS = re.compile(r"\b(india|prudential|fund|mutual|scheme|the)\b", re.I)
# What a fund is by law stands in each Spanish and Brazilian name. People leave it out.
LEGAL_WORDS = re.compile(
    r"\b(?:FI cotizado armonizado|FI|FIF|FIC|CIC|(?:responsabilidade|resp\.?) limitada"
    r"|(?:fundo|classe) de [ií]ndice|(?:fundo|classe) de investimento(?: financeiro)?)\b",
    re.I,
)


def key(name=""):
    """Returns a name without the plan, brackets, spaces and marks.

    'X Multi Cap Fund - Direct Plan' and 'X Multicap Fund' have the same key.
    """
    name = name.lower().replace("&", " and ")
    name = re.sub(r"\(.*?\)", " ", name)  # Without the text in brackets.
    name = PLAN_WORDS.split(name)[0]
    return re.sub(r"[^a-z0-9]", "", name)


def plain_key(name=""):
    """Returns the letters and digits of a name. For funds of other countries: there, "Growth" is a part of the name.

    Not each keyboard has "å" and "ö", so these become "a" and "o".
    """
    return re.sub(r"[^a-z0-9]", "", plain_name(name).lower().replace("&", " and "))


def without_legal_words(name=""):
    """Returns a name without what the fund is by law: "BESTINVER BOLSA, FI" becomes "BESTINVER BOLSA"."""
    if LEGAL_WORDS.search(name) is None:
        return name
    short = " ".join(LEGAL_WORDS.sub(" ", name).split())
    short = re.sub(r"(?: [,-])+(?= |$)", "", short).strip(" ,-/")
    return short or name


def loose_plain_key(name=""):
    """Returns the letters and digits of a name, without what the fund is by law."""
    return plain_key(without_legal_words(name))


def plain_name(name=""):
    """Returns a name with only the letters a to z, for the name of a file: "Räntefond (B)" becomes "Rantefond B"."""
    letters = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[()]", " ", letters)


def loose_key(name=""):
    """Returns a key without the words that people leave out.

    'ICICI Multicap' and 'ICICI Prudential Multi Cap Fund' have the same one.
    """
    return key(OPTIONAL_WORDS.sub(" ", name))


# -----------------------------------------------------------------------------
# Files
# -----------------------------------------------------------------------------


def read_file(path=""):
    """Reads a file that the user gave.

    Args:
        path: The file. "~" stands for the home folder.

    Returns:
        The name and the content of the file.

    Raises:
        ParseError: The file cannot be read. The message tells the user why.
    """
    file = pathlib.Path(path).expanduser()
    if file.is_dir():
        raise ParseError(f"{file} is a folder. Give the name of a file.")
    if not file.exists():
        raise ParseError(f"The tool did not find the file {file}. Make sure that the name is correct.")
    if not os.access(file, os.R_OK):
        raise ParseError(f"You do not have permission to read the file {file}.")
    size = file.stat().st_size
    if size == 0:
        raise ParseError(f"{file.name} is empty.")
    if size > MAX_ZIP_BYTES:
        raise ParseError(f"{file.name} is too large.")
    return file.name, file.read_bytes()


def file_mark(name="", data=b""):
    """Returns the name, the size and the fingerprint (SHA-256) of a file, so that another person can check it."""
    return {"file": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def read_json(path):
    """Returns the data in a JSON file, or None if it is not there or damaged."""
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def read_sheets(name="", data=b""):
    """Reads a spreadsheet of any supported type.

    The content shows the type, because some files have a wrong extension.

    Args:
        name: File name, for messages and to recognise CSV.
        data: Content of the file.

    Yields:
        The name and the rows of each sheet.

    Raises:
        ParseError: The file is damaged, or is not a supported spreadsheet.
    """
    lower_name = name.lower()
    is_new_excel = data.startswith(b"PK\x03\x04")
    is_old_excel = data.startswith(b"\xd0\xcf\x11\xe0")
    if is_new_excel and lower_name.endswith(".xlsb"):
        raise ParseError(f"{name}: .xlsb is not supported; re-save it as .xlsx")
    if not is_new_excel and not is_old_excel:
        if is_pdf(data):
            raise ParseError(f"{name} is a PDF. The tool needs an Excel or CSV file here.")
        if lower_name.endswith((".csv", ".tsv")):
            yield pathlib.PurePosixPath(name).stem, read_csv(decode(data))
            return
        if data.lstrip().startswith(b"<"):
            raise ParseError(f"{name} is a web page, not an Excel file. Download the file again.")
        raise ParseError(f"{name} is not a PDF, Excel, CSV or zip file.")
    try:
        if is_new_excel:
            yield from _read_xlsx(data)
        else:
            yield from _read_xls(data)
    except Exception as e:  # A damaged file can cause almost any error in the Excel libraries.
        raise ParseError(f"{name} is damaged or has a password. Download it again, or save it without one.") from e


def decode(data=b""):
    """Returns the text of a CSV or JSON file. Excel does not always save as UTF-8."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    body = data.decode("utf-8-sig", "replace")
    if "\ufffd" in body:  # This mark means that the file is not UTF-8.
        return data.decode("cp1252", "replace")
    return body


def read_csv(body=""):
    """Reads CSV text with commas, semicolons or tabs between the cells.

    In many countries of Europe, Excel saves CSV files with semicolons, and with
    a comma in decimal numbers: 1.234,50. These become 1234.50.

    Args:
        body: The text.

    Returns:
        The rows. Each row is a list of cells.
    """
    delimiter = _delimiter_of(body)
    csv.field_size_limit(MAX_MEMBER_BYTES)
    lines = io.StringIO(body.replace("\0", ""), newline="")
    rows = list(csv.reader(lines, delimiter=delimiter))
    if delimiter != ";":
        return rows
    has_comma_in_number = re.search(r"\d,\d", body)
    has_thousands_comma = re.search(r"\d,\d+[.,]\d", body)  # 1,234.50 or 1,23,456
    if has_thousands_comma or not has_comma_in_number:
        return rows
    new_rows = []
    for row in rows:
        new_rows.append([_with_decimal_point(cell) for cell in row])
    return new_rows


def _delimiter_of(body):
    """Returns the mark between the cells: the one that is on the most lines."""
    lines = []
    for line in body.splitlines()[:200]:
        lines.append(re.sub(r'"[^"]*"', "", line))  # Marks in quotation marks do not count.
    best = ","
    best_score = (0, 0)
    for mark in (",", ";", "\t"):
        lines_with_mark = [line for line in lines if mark in line]
        marks = sum(line.count(mark) for line in lines)
        score = (len(lines_with_mark), marks)
        if score > best_score:
            best = mark
            best_score = score
    return best


def _with_decimal_point(cell):
    """Changes 1.234,50 to 1234.50. Other text stays the same."""
    if not re.fullmatch(r"-?(\d{1,3}([. ]\d{3})+|\d+)(,\d+)?%?", cell.strip()):
        return cell
    without_thousands_mark = re.sub(r"[. ]", "", cell)
    return without_thousands_mark.replace(",", ".")


def _read_xlsx(data):
    import openpyxl  # Slow to load, so load it only when necessary.

    book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    for sheet in book.worksheets:
        if hasattr(sheet, "reset_dimensions"):
            sheet.reset_dimensions()  # Some files give a wrong range.
        rows = [list(row) for row in sheet.iter_rows(values_only=True)]
        yield sheet.title, rows


def _read_xls(data):
    import xlrd  # Only for old .xls files.

    book = xlrd.open_workbook(file_contents=data)
    for sheet in book.sheets():
        rows = []
        for row_number in range(sheet.nrows):
            row = []
            for cell in sheet.row(row_number):
                value = cell.value
                if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_ERROR, xlrd.XL_CELL_BLANK):
                    value = None
                elif cell.ctype == xlrd.XL_CELL_DATE and 0 <= value < 2_900_000:  # Up to the year 9839.
                    value = xlrd.xldate_as_datetime(value, book.datemode)
                row.append(value)
            rows.append(row)
        yield sheet.name, rows


def expand_zip(name="", data=b""):
    """Opens a zip in memory. Nothing is written to the disk.

    Args:
        name: File name.
        data: Content of the file.

    Yields:
        The name and content of each spreadsheet in the zip. If the file is not
        a zip, the file itself.

    Raises:
        ParseError: The zip is damaged, or a file in it is too large.
    """
    is_book = name.lower().endswith((".xlsx", ".xlsm", ".xlsb"))
    if is_book or not data.startswith(b"PK\x03\x04"):
        yield name, data
        return
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if "[Content_Types].xml" in archive.namelist():
                yield name, data  # A workbook with a wrong extension.
                return
            members = [member for member in archive.infolist() if _is_spreadsheet(member)]
            total_size = sum(member.file_size for member in members)
            if total_size > MAX_ZIP_BYTES:
                raise ParseError(f"{name}: zip is too large when unpacked")
            for member in members:
                if member.file_size > MAX_MEMBER_BYTES:
                    raise ParseError(f"{name}: {member.filename} is too large")
                # Use only the last part of the path: it can be "../../x".
                short_name = pathlib.PurePosixPath(member.filename).name
                yield short_name, archive.read(member)
    except ZIP_ERRORS as e:
        raise ParseError(f"{name} is damaged or has a password. Download it again.") from e


def _is_spreadsheet(member):
    name = pathlib.PurePosixPath(member.filename).name.lower()
    if member.is_dir() or name.startswith((".", "~")):  # Hidden and temporary files.
        return False
    return name.endswith((".xlsx", ".xlsm", ".xls", ".csv"))


def is_pdf(data=b""):
    """Returns True if the content is a PDF."""
    return data.startswith(b"%PDF-")


def read_pdf_pages(data=b"", password="", ocr=False):
    """Reads the text of a PDF. Spaces keep the columns in their place.

    Everything stays on this computer. Do not set an OCR server here, because
    documents can be personal.

    Args:
        data: Content of the PDF.
        password: Password of a protected PDF.
        ocr: Read the text from images. This is slow: use it only for scans.

    Returns:
        The text of each page.

    Raises:
        ParseError: The password is wrong, or the PDF cannot be read.
    """
    import liteparse  # Slow to load, so load it only when necessary.

    parser = liteparse.LiteParse(output_format="text", quiet=True, password=password or None, ocr_enabled=ocr)
    try:
        return [page.text for page in parser.parse(data).pages]
    except liteparse.ParseError as e:
        reason = str(e).lower()
        if "password" in reason:
            raise ParseError(
                "This PDF has a password, or the password is not correct. Give the password with --ask-password."
            ) from e
        if "tessdata" in reason:
            raise ParseError(
                "This PDF is a scan. To read it, the tool must download a"
                " language file from GitHub once. Connect to the internet, or"
                " set TESSDATA_PREFIX to a folder that has eng.traineddata."
            ) from e
        raise ParseError(f"The tool could not read this PDF ({e})") from e


# -----------------------------------------------------------------------------
# Monthly portfolio files. There is one reader for all fund houses: it finds the
# row that names the ISIN and weight columns, then reads each row with an ISIN.
# -----------------------------------------------------------------------------


MAX_HEADER_ROW = 40  # The column names are always near the top.
MAX_TINY_WEIGHT = 0.02  # Per cent. A missing weight below this is normal.
MIN_CHECKED_WEIGHT = 0.5  # Per cent. Below this, rounding hides the ratio.


# Names of the schemes.
SCHEME_WORD = re.compile(r"\b(fund|etf|fof|bees|scheme|funds)\b", re.I)
SCHEME_LABEL = re.compile(r"^scheme( name)?\s*:\s*", re.I)
SCHEME_INTRO = re.compile(r"^.*?portfolio (statement |details )?(of|for) (?=.*\b(fund|etf|fof)\b)", re.I)
SCHEME_END = re.compile(r"\(|\s+for the (?:month|period)|\s+as (?:on|at|of)\b", re.I)
NOT_A_SCHEME = re.compile(r"mutual fund$|^total\b|registr|regd|trustee|website|asset management", re.I)


class PortfolioReader:
    """Reads a portfolio file of any fund house."""

    def read(self, name="", data=b"", as_of=None):
        """Reads every scheme in a file.

        Args:
            name: File name. Its date is used if the sheet does not have one.
            data: Content of the file: xlsx, xls, csv, or a zip of them.
            as_of: Date to use if the sheet does not have one.

        Yields:
            One portfolio for each scheme.

        Raises:
            ParseError: The file is not a supported spreadsheet.
        """
        for member, content in expand_zip(name, data):
            member_name = pathlib.PurePosixPath(member).stem
            file_name = pathlib.PurePosixPath(name).stem
            date = as_of
            if date is None:
                date = find_date([member_name.replace("_", " "), file_name.replace("_", " ")])
            source = name
            if member != name:
                source = f"{name}/{member}"
            for sheet_name, rows in read_sheets(member, content):
                fallback_name = sheet_name
                if sheet_name.lower().startswith("sheet"):  # "Sheet1" is not the name of a fund.
                    fallback_name = member_name
                for scheme_rows in split_schemes(rows):
                    portfolio = PortfolioSheet(scheme_rows).result(fallback_name, date)
                    if portfolio is not None:
                        portfolio["source_file"] = source
                        yield portfolio


class PortfolioSheet:
    """The portfolio statement of one scheme.

    `result` does the work in three steps:

      1. `_take_rows` keeps the rows between the header and the final total.
      2. `_sort_rows` finds what each row is: a holding, cash, or a derivative.
      3. `_recover_tiny_weights` and `_checks` complete and check the result.
    """

    def __init__(self, rows=()):
        self.rows = rows
        self.columns = {}
        self.body = []
        self.final_total = None
        self.scale = 1.0  # Multiply a printed weight by this for per cent.
        self.holdings = {}  # By ISIN.
        self.other = []
        self.headings = []  # Rows with a weight that are probably the total of a section.
        self.without_weight = set()
        # Words in the rows that are not holdings.
        self.final_total_words = re.compile(
            r"^(grand total\b|total net assets?\b|net assets?\b|total aum\b"
            r"|total \(?net assets?\)?|portfolio total|total\s*:\s*\w)",
            re.I,
        )
        self.subtotal_words = re.compile(r"^(sub[\s-]*total|total)\b", re.I)
        self.cash_words = re.compile(
            r"treps|tri-?party|reverse repo|\brepo\b|net current|net receiv"
            r"|net payable|clearing corp|\bccil\b|\bnca\b|\bcash\b|margin"
            r"|other assets|other current|cblo|bank balance|(term|fixed) deposit",
            re.I,
        )
        self.derivative_words = re.compile(
            r"future|\bfut\b|option|\bswaps?\b|\bput\b|\bcall\b|\bshort\b(?! term)"
            r"|\blong\b(?! term)|derivative",
            re.I,
        )
        self.derivative_section_words = re.compile(r"future|derivative|(index|stock) option", re.I)

    def result(self, fallback_name="", fallback_date=None):
        """Returns the portfolio, or None if this is not a portfolio statement.

        Args:
            fallback_name: Scheme name to use if the sheet does not have one.
            fallback_date: Date to use if the sheet does not have one.

        Returns:
            A dict with these fields:
              scheme: Name of the scheme, as the fund house writes it.
              as_of: Statement date as YYYY-MM-DD, or None.
              holdings: Securities with an ISIN, largest first. A cash ETF can
                have none. Each one has
                isin, name, industry, type, quantity, value and weight_pct.
              other: Cash, derivatives, and rows without an ISIN.
              isin_weight_pct: Sum of the holdings.
              residual_pct: The rest, up to 100.
              warnings: Checks that failed. Empty means that all passed.
        """
        header = find_header(self.rows)
        if not header:
            return None
        header_row, self.columns = header
        self._take_rows(self.rows[header_row + 1 :])
        if not self._find_scale():
            return None
        self._sort_rows()
        if not self.holdings and not self._is_cash_fund():
            return None
        missing = self._recover_tiny_weights()

        above = []  # The filled cells above the table.
        for row in self.rows[:header_row]:
            for cell in row:
                if text(cell):
                    above.append(cell)
        date = find_date(above) or fallback_date
        as_of = None
        if date is not None:
            as_of = date.isoformat()
        holdings = sorted(self.holdings.values(), key=lambda holding: holding["weight_pct"], reverse=True)
        total = sum(holding["weight_pct"] for holding in holdings)
        residual_pct = round(100 - total, 4)
        return {
            "scheme": find_scheme_name(above) or fallback_name,
            "as_of": as_of,
            "holdings": holdings,
            "other": self.other,
            "isin_weight_pct": round(total, 4),
            "residual_pct": residual_pct,
            "warnings": self._checks(as_of, residual_pct, missing),
        }

    # Step 1: the rows that count.

    def _cell(self, row, field):
        column = self.columns.get(field)
        if column is None or column >= len(row):
            return None
        return row[column]

    def _take_rows(self, rows):
        """Keeps (ISIN or "", label, weight, row) up to the final total."""
        for row in rows:
            isin = text(self._cell(row, "isin")).upper()
            if not is_isin(isin):
                isin = ""
            label = self._label(row, isin)
            weight = number(self._cell(row, "weight"))
            if not isin and weight and self.final_total_words.match(label):
                self.final_total = weight
                return  # Tables of derivatives and notes come after this.
            self.body.append((isin, label, weight, row))

    def _label(self, row, isin):
        """Returns the name in a row. Merged cells can move it."""
        label = text(self._cell(row, "name"))
        if label or isin:
            return label
        label = text(self._cell(row, "isin"))
        if label:
            return label
        for cell in row:
            if isinstance(cell, str) and text(cell):
                return text(cell)
        return ""

    def _find_scale(self):
        """Finds if 5.4% is written as 5.4 or as 0.054. The total shows it.

        Returns:
            False if the rows have no weights.
        """
        largest = 0.0
        if self.final_total:
            largest = abs(self.final_total)
        for _, _, weight, _ in self.body:
            if weight is not None:
                largest = max(largest, abs(weight))
        if largest == 0:
            return False
        self.scale = 1.0
        if largest <= 1.6:
            self.scale = 100.0
        return True

    def _is_cash_fund(self):
        """Returns True if a sheet without an ISIN is the portfolio of a cash ETF, and not another table.

        Such a fund lends its money for one night (TREPS), and that has no ISIN.
        """
        if not self.final_total or "isin" not in self.columns:
            return False
        cash_pct = sum(item["weight_pct"] for item in self.other if item["kind"] == "cash")
        return abs(self.final_total * self.scale - 100) <= 1 and abs(cash_pct - 100) <= 5

    # Step 2: what each row is.

    def _sort_rows(self):
        section = ""  # The last heading, for example "Derivatives".
        for isin, label, weight, row in self.body:
            if isin:
                self._add_holding(isin, label, weight, row, section)
            elif weight is not None:
                self._add_other(label, weight, row, section)
            elif label and number(self._cell(row, "value")) is None:
                section = label

    def _add_other(self, label, weight, row, section):
        """Adds a row that has a weight but no ISIN, unless it is a subtotal."""
        if not label or self.subtotal_words.match(label):
            return
        words = [text(cell) for cell in row if isinstance(cell, str)]
        whole_row = " ".join(words)
        if self.cash_words.search(label):
            kind = "cash"
        elif self.derivative_words.search(f"{whole_row} {section}"):
            kind = "derivative"
        elif number(self._cell(row, "quantity")):
            kind = "unidentified"
        else:  # Most probably a heading that shows the total of its section.
            self.headings.append({"name": label, "weight_pct": round(weight * self.scale, 6)})
            return
        weight_pct = round(weight * self.scale, 6)
        self.other.append({"name": label, "kind": kind, "weight_pct": weight_pct})

    def _add_holding(self, isin, label, weight, row, section):
        """Adds a row that has an ISIN, or adds it to the same holding."""
        industry = text(self._cell(row, "industry"))
        weight_pct = 0.0
        if weight is not None:
            weight_pct = weight * self.scale
        if self.derivative_section_words.search(f"{section} {industry}"):
            # Some files give a future the ISIN of its share. That is not a
            # holding of the share.
            self.other.append({"name": label, "kind": "derivative", "isin": isin, "weight_pct": round(weight_pct, 6)})
            return
        if weight is None:
            self.without_weight.add(isin)
        quantity = number(self._cell(row, "quantity"))
        value = number(self._cell(row, "value"))
        if isin in self.holdings:
            holding = self.holdings[isin]
            holding["weight_pct"] = round(holding["weight_pct"] + weight_pct, 6)
            if quantity is not None:
                holding["quantity"] = (holding["quantity"] or 0) + quantity
            if value is not None:
                holding["value"] = (holding["value"] or 0) + value
            return
        self.holdings[isin] = {
            "isin": isin,
            "name": re.sub(r"[\s*^~$#@£]+$", "", label),  # Footnote marks.
            "industry": industry or None,
            "type": asset_type(isin, section),
            "quantity": quantity,
            "value": value,
            "weight_pct": round(weight_pct, 6),
        }

    # Step 3: complete and check.

    def _value_per_weight(self):
        """Returns value divided by weight, for each holding that is not small.

        If the file is read correctly, this is almost the same for all.
        """
        ratios = []
        for holding in self.holdings.values():
            if holding["value"] and holding["weight_pct"] > MIN_CHECKED_WEIGHT:
                ratios.append(holding["value"] / holding["weight_pct"])
        return ratios

    def _recover_tiny_weights(self):
        """Calculates the weights that are printed as "#", "*" or "^".

        Returns:
            The number of holdings that should have a weight but do not.
        """
        ratios = self._value_per_weight()
        middle = None
        if ratios:
            middle = statistics.median(ratios)
        missing = 0
        for isin in self.without_weight:
            holding = self.holdings[isin]
            if holding["weight_pct"] or not holding["value"]:
                continue
            if middle:
                holding["weight_pct"] = round(holding["value"] / middle, 6)
            if not middle or holding["weight_pct"] > MAX_TINY_WEIGHT:
                missing += 1
        return missing

    def _checks(self, as_of, residual_pct, missing):
        """Returns a warning for each sign that the file was misread."""
        warnings = []
        if as_of is None:
            warnings.append("no statement date found")
        if self.final_total:
            total = self.final_total * self.scale
            if abs(total - 100) > 1:
                warnings.append(f"file's own total is {total:.2f}%, not 100%")
        if missing:
            warnings.append(f"{missing} holding(s) have no weight in the file")
        self._check_the_rest(residual_pct, warnings)
        self._check_values(warnings)
        return warnings

    def _check_the_rest(self, residual_pct, warnings):
        """Adds a warning if cash and derivatives do not explain the rest."""
        gap = residual_pct
        unknown = []
        for item in self.other:
            if item["kind"] == "unidentified":
                unknown.append(item)
            else:
                gap = gap - item["weight_pct"]
        if abs(gap) <= 1.5:
            return
        warning = f"{gap:.2f}% of assets is neither an identified holding nor labelled cash/derivatives"
        if unknown:
            unknown.sort(key=lambda item: abs(item["weight_pct"]), reverse=True)
            names = [item["name"][:50] for item in unknown[:3]]
            warning += f" (no ISIN given for: {'; '.join(names)})"
        elif self.headings:
            names = [f"{item['name'][:50]} {item['weight_pct']:.2f}%" for item in self.headings[-5:]]
            warning += f" (rows that the tool did not count: {'; '.join(names)})"
        warnings.append(warning)

    def _check_values(self, warnings):
        """Adds a warning if some weights do not agree with the market values."""
        ratios = self._value_per_weight()
        if len(ratios) < 5:
            return
        middle = statistics.median(ratios)
        bad = [ratio for ratio in ratios if abs(ratio / middle - 1) > 0.05]
        if bad:
            warnings.append(f"{len(bad)} holding(s) have a weight that does not match their market value")


def find_header(rows=(), start=0, limit=MAX_HEADER_ROW):
    """Finds the row that has the column names.

    Args:
        rows: The rows of a sheet.
        start: First row to look at.
        limit: Number of rows to look at.

    Returns:
        The row number and the column number of each field, or None.
    """
    end = min(start + limit, len(rows))
    for row_number in range(start, end):
        columns = {}
        for column, cell in enumerate(rows[row_number]):
            field = _field_of(text(cell).lower())
            if field and field not in columns:
                columns[field] = column
        if "isin" in columns and "weight" in columns and "name" in columns:
            return row_number, columns
    return None


def _field_of(name):
    """Returns the field of a column name. The order of the tests matters."""
    if not name or len(name) > 120:
        return None
    if "isin" in name:
        return "isin"
    if re.fullmatch(r"weight(age)?( ?\(?%\)?)?", name):
        return "weight"
    has_percent = "%" in name or "percent" in name
    has_assets = re.search(r"nav|net|aum|asset", name)
    has_derivatives = re.search(r"derivative|hedged", name)
    if has_percent and has_assets and not has_derivatives:
        return "weight"
    if "hedged" not in name and re.search(r"quantity|^qty|^shares$", name):
        return "quantity"
    if re.search(r"market|fair value|exposure|^value", name):
        return "value"
    if re.search(r"industry|rating|sector", name):
        return "industry"
    if re.search(r"name|instrument|issuer|company|security", name):
        return "name"
    return None


def split_schemes(rows=()):
    """Splits a sheet that has several schemes, each with its own header."""
    headers = []
    header = find_header(rows)
    while header is not None:
        row_number = header[0]
        headers.append(row_number)
        header = find_header(rows, row_number + 1, len(rows))

    # A repeated header starts a new scheme only if a scheme name is just above
    # it. If not, it is the header of the next page.
    starts = [0]
    for previous, current in itertools.pairwise(headers):
        first = max(previous, current - 8)
        for row_number in range(current - 1, first, -1):
            if find_scheme_name(rows[row_number]):
                starts.append(row_number)
                break

    parts = []
    for start, end in itertools.pairwise([*starts, len(rows)]):
        parts.append(rows[start:end])
    return parts


def find_scheme_name(cells=()):
    """Finds the name of the scheme in the lines above a table."""
    for cell in cells:
        name, has_label = SCHEME_LABEL.subn("", text(cell))
        name = SCHEME_INTRO.sub("", name)
        name = SCHEME_END.split(name)[0].strip(" -:*")
        if has_label and name:
            return name
        if SCHEME_WORD.search(name) and len(name) <= 120 and not NOT_A_SCHEME.search(name):
            return name
    return None


def asset_type(isin="", section=""):
    """Returns equity, debt, fund or reit/invit.

    An Indian ISIN has the type of security in characters 8 and 9. For other
    ISINs, the heading above the row shows the type.
    """
    if isin.startswith("INF"):
        return "fund"
    if isin.startswith(("INE", "IN9")):
        known = {"01": "equity", "23": "reit/invit", "25": "reit/invit"}
        return known.get(isin[7:9], "debt")
    if isin.startswith("IN"):
        return "debt"
    if re.search(r"etf|fund|units", section, re.I):
        return "fund"
    if re.search(r"debt|bond|money market|treasury|government", section, re.I):
        return "debt"
    return "equity"


# -----------------------------------------------------------------------------
# Factsheets and scheme documents
# -----------------------------------------------------------------------------


# Fact: the labels that documents use for it.
LABELS = {
    "Category": r"category( of (the )?scheme)?|scheme category",
    "Fund manager": (
        r"(name of (the )?)?fund managers?(\(s\))?( ?/? ?\(?since\)?)?( name)?"
        r"|(scheme )?managed by"
    ),
    "Investment objective": r"investment objectives?( of the scheme)?",
    "Benchmark": (
        r"(tier.?(1|i) |first tier |scheme |primary )?benchmark( index| name)?"
        r"( \(total returns? index\))?"
    ),
    "Start date": (
        r"(date of )?(inception|allotment)( ?/ ?(inception|allotment))?( date)?"
        r"|date of (inception|allotment)"
    ),
    "Fund size": (
        r"((month[- ]end|monthly average|quarterly average|average|closing) )?"
        r"(aaum|aum|assets under management)"
        r"( \((rs|₹|inr)?\.? ?(in )?(cr|crores?)\.?\))?( (as on|for the month of) .{4,20})?"
    ),
    "Base expense ratio": r"base expense ratios?( \(ber\))?|ber",
    "Expense ratio": (
        r"(total )?expense ratios?( \(ter\))?|ter"
        r"|(maximum )?total expenses? ratio \(ter\)( permissible.*)?"
    ),
    "Exit load": r"exit loads?|load structure",
    "Minimum investment": (
        r"min(imum|\.)? (application|investment|purchase|subscription"
        r"|lump ?sum)( amount)?.{0,30}"
    ),
    "Portfolio turnover": r"(portfolio|total|equity) turnover( ratio)?",
    "Standard deviation": r"(standard deviation|std\.? dev(iation)?\.?)( \(annuali[sz]ed\))?",
    "Beta": r"(portfolio )?beta( ratio)?",
    "Sharpe ratio": r"sharpe( ratio)?",
    "Information ratio": r"information ratio",
    "Tracking error": r"tracking error( \(.{0,20}\))?",
}
FACT_NAMES = (*LABELS, "Risk")

# Marks around a label: "XI. Load Structure", "$$ Exit Load", "Fund Manager*".
LABEL_START = r"^(?:[ivxlc]+[.)]?\s+|[a-z]\.\s*|\d{1,2}[.)]\s*)?[^\w₹(]*"
LABEL_END = r"[\s*^#$@&!~+]*(?::|-\s|–\s|$)"
LABEL_PATTERNS = {}
for _fact, _label in LABELS.items():
    LABEL_PATTERNS[_fact] = re.compile(f"{LABEL_START}(?:{_label}){LABEL_END}", re.I)
# Labels that end the value above them, although the tool does not report them.
OTHER_LABEL = re.compile(
    r"^(?:[ivxlc]+[.)]\s+.{2,60}|(?:plans?|options?|investment|nav|liquidity"
    r"|risk-?o-?meter|name of the scheme|scheme (code|type)|type of scheme"
    r"|applicable timelines|sip|entry load|asset allocation"
    r"|quantitative.{0,20}|top \d+.{0,30})\b.{0,25})$",
    re.I,
)
# SEBI numbers the rows of the summary in a SID.
ROW_NUMBER = re.compile(r"^(?:[ivxlc]+|\d{1,2})[.)]$", re.I)

# Facts whose value can continue on the lines below, also after "Label: value".
LONG_FACTS = {"Fund manager", "Investment objective", "Exit load", "Minimum investment"}
# Facts whose value is always on one line.
SHORT_FACTS = {
    "Category",
    "Start date",
    "Fund size",
    "Portfolio turnover",
    "Standard deviation",
    "Beta",
    "Sharpe ratio",
    "Information ratio",
    "Tracking error",
}
MAX_VALUE_LINES = 12
MAX_VALUE_LENGTH = 600

RISK = re.compile(r"\b(low to moderate|moderately high|very high|moderate|low|high) risk\b", re.I)
EXPLANATION = re.compile(  # "Beta measures ...", in a list of terms.
    r"^(is|are|means|refers|indicates|measures|represents)\b", re.I
)
FUND_NAME = re.compile(r"^[A-Z][\w&'’.,/ \-]{4,80}\b(Fund|ETF|FoF|BeES|Funds)\b(?: of Funds?)?")
NOT_A_FUND = re.compile(
    r"mutual fund\W*$|fund (manager|facts|size|house|name|of the)|name of"
    r"|asset management|trustee|^(the|this|our|why|how|an?) ",
    re.I,
)
TITLE = re.compile(r"(mr|ms|mrs|dr|shri|smt)\b", re.I)
# The columns of a table with returns: "1 Year", "3 Yrs", "5Y", "Since Inception".
PERIOD = re.compile(r"\b(1|3|5|10) ?-?y(?:ea)?r?s?\b|\bsince (?:inception|launch)\b", re.I)
PERCENT = re.compile(r"(?<![\w.,])\(?[-−]?\d{1,3}(?:\.\d+)?\)? ?%?(?![\w,]|\.\d)")
MAX_RETURN_ROWS = 14
REST_OF_NAME = re.compile(r"[A-Z][\w.'-]+(?: [A-Z][\w.'-]+)?")


class Cell:
    """A part of a line, with two or more spaces around it."""

    def __init__(self, start=0, end=0, text=""):
        self.start = start
        self.end = end
        self.text = text


class Page:
    """One page of text whose spaces show the columns.

    Attributes:
        number: Page number, from 1.
        text: The text of the page.
        rows: The cells of each line.
    """

    def __init__(self, number=1, body=""):
        self.number = number
        self.text = body
        self.rows = []
        for line in body.splitlines():
            cells = []
            for part in re.finditer(r"\S+(?: \S+)*", line):
                cells.append(Cell(part.start(), part.end(), part[0]))
            self.rows.append(cells)

    def is_glossary(self):
        """Returns True for a page that explains the terms, without values."""
        title = r"^\W*(glossary|how to read)"
        return bool(re.search(title, self.text, re.I | re.M))

    def fund_name(self):
        """Returns the fund that the page is about: a name near its top."""
        cells = []
        for row in self.rows[:25]:
            cells.extend(row)
        for cell in cells[:25]:
            beginning = re.split(r"\(|\s[-–:]\s", cell.text)[0].strip()
            name = FUND_NAME.match(beginning)
            if not name or len(cell.text) >= 120:
                continue
            if not NOT_A_FUND.search(name[0]):
                return name[0].strip()
        return None

    def facts(self):
        """Returns the facts on this page."""
        if self.is_glossary():
            return {}
        found = {}
        for row_number, row in enumerate(self.rows):
            for column, cell in enumerate(row):
                fact, rest = self._label(row_number, cell)
                if not fact or fact in found:
                    continue
                value = self._value(row_number, column, fact, rest)
                if value:
                    found[fact] = value
        managers = self.manager_table()
        if managers:
            found["Fund manager"] = managers
        risk = RISK.search(text(self.text))
        if risk:
            found["Risk"] = risk[1].capitalize()
        return found

    def _label(self, row_number, cell):
        """Finds the fact that a cell names.

        A long label can continue in the same column on the next line.

        Returns:
            Two values: the fact and the text after the label. Both are "" if
            the cell is not a label.
        """
        fact, rest = _match_label(cell.text)
        if fact or row_number + 1 == len(self.rows):
            return fact, rest
        for below in self.rows[row_number + 1]:
            if below.start == cell.start and not _is_label(below.text):
                return _match_label(f"{cell.text} {below.text}")
        return "", ""

    def _value(self, row_number, column, fact, rest):
        """Finds the value of a label.

        The value can be after the label, to its right, or below it. It can
        continue on the lines below.

        Args:
            row_number: Row of the label.
            column: Position of the label in the row.
            fact: The fact that the label names.
            rest: Text after the label in the same cell.
        """
        label = self.rows[row_number][column]
        beside = self._beside(row_number, column, rest)
        can_continue = fact in LONG_FACTS
        if fact not in SHORT_FACTS and not rest:
            can_continue = True
        parts = []
        if beside.text:
            parts.append(beside.text)
        if can_continue or not beside.text:
            parts.extend(self._lines_below(row_number, label, beside, can_continue))
        value = text(" ".join(parts))
        if not re.search(r"\w", value) or EXPLANATION.match(value):
            return ""
        if fact == "Fund size" and re.search(r"\bcr", label.text, re.I) and re.fullmatch(r"[\d,.]+", value):
            value += " crore"
        if len(value) > MAX_VALUE_LENGTH:
            value = value[:MAX_VALUE_LENGTH] + "…"
        return value

    def _beside(self, row_number, column, rest):
        """Returns the value on the line of the label, as a Cell.

        If there is no value on this line, the text of the Cell is "".
        """
        row = self.rows[row_number]
        label = row[column]
        if rest:
            return Cell(label.start, label.end, rest)
        if column + 1 == len(row) or _is_label(row[column + 1].text):
            return Cell(label.start, label.end, "")
        value = row[column + 1]
        is_currency = re.fullmatch(r"(rs|inr)\.?|₹", value.text, re.I)
        if is_currency and column + 2 < len(row):  # OCR can split "Rs. 100" into two cells.
            amount = row[column + 2]
            return Cell(value.start, amount.end, f"{value.text} {amount.text}")
        return value

    def _lines_below(self, row_number, label, beside, can_continue):
        """Returns the lines below the label that belong to its value.

        Args:
            row_number: Row of the label.
            label: The label.
            beside: The value on the line of the label. Its text can be "".
            can_continue: The value can have more than one line.
        """
        parts = []
        has_value = beside.text != ""
        is_beside = beside.start > label.start
        left = beside.start
        right = beside.end
        empty_lines = 0
        for row in self.rows[row_number + 1 : row_number + 1 + MAX_VALUE_LINES]:
            if not row:
                empty_lines += 1
                if empty_lines > 1 or (has_value and not is_beside):
                    break
                continue
            empty_lines = 0
            if _starts_new_label(row, label.start, left):
                break
            below = []
            for cell in row:
                if cell.start >= left - 6 and cell.start < right and cell.end > left:
                    below.append(cell)
            if not below:
                if has_value:
                    break
                continue
            for cell in below:
                parts.append(cell.text)
            has_value = True
            right = max(right, below[-1].end)
            if not can_continue:
                break
        return parts

    def returns(self):
        """Reads the first table with returns, for example of 1, 3 and 5 years.

        Some fund houses put the value of 10,000 rupees next to each return. Those numbers are 1,000 or more, and the
        tool leaves them out.

        Returns:
            One dict for each line: name, and values such as {"1y": -0.16, "3y": 12.12, "start": 13.94}.
        """
        for row_number, row in enumerate(self.rows):
            periods = []
            for cell in row:
                for period in PERIOD.finditer(cell.text):
                    name = "start"
                    if period[1]:
                        name = f"{period[1]}y"
                    periods.append(name)
            if len(periods) < 2 or len(set(periods)) != len(periods):
                continue
            lines = []
            for below in self.rows[row_number + 1 : row_number + 1 + MAX_RETURN_ROWS]:
                line = _returns_in(below, periods)
                if line:
                    lines.append(line)
            if lines:
                return lines
        return []

    def manager_table(self):
        """Reads the managers in a SID: a table with Name, Age and Tenure."""
        for row_number, row in enumerate(self.rows):
            name = _find_cell(row, r"^name\b")
            age = _find_cell(row, r"^age\b|qualification")
            if name is None or age is None:
                continue
            tenure = _find_cell(row, r"tenure|managing")
            people = []
            for person, years in self._managers(row_number, name, tenure):
                if years:
                    person = f"{person} ({years[:80]})"
                people.append(person)
            if people:
                return "; ".join(people)
        return ""

    def _managers(self, header, name, tenure):
        """Returns [name, tenure] of each manager below a table header."""
        people = []
        for row in self.rows[header + 1 : header + 60]:
            person = self._in_column(header, name, row)
            if TITLE.match(person):
                people.append([person, ""])
            elif people and REST_OF_NAME.fullmatch(person) and len(people[-1][0].split()) < 4:
                people[-1][0] += f" {person}"  # The name is on two lines.
            if people and tenure:
                more = self._in_column(header, tenure, row)
                people[-1][1] = f"{people[-1][1]} {more}".strip()
        return people

    def _in_column(self, header, head, row):
        """Returns the text of a row below one header cell."""
        end = 10_000  # The start of the next column, or a number larger than any line.
        for cell in self.rows[header]:
            if cell.start > head.start:
                end = min(end, cell.start)
        cells = []
        for cell in row:
            if cell.start >= head.start - 2 and cell.start < end - 1:
                cells.append(cell.text)
        return " ".join(cells)


def _returns_in(row, periods):
    """Returns the name and the values of one line in a table with returns, or None if it is another line."""
    line = "  ".join(cell.text for cell in row)
    values = []
    words = list(re.finditer(r"[A-Za-z]{2,}[)\]*^#]*", line))  # "Nifty 50 TRI (Benchmark)" has a number in its name.
    if not words:
        return None
    name_end = words[-1].end()
    for found in PERCENT.finditer(line, name_end):
        sign = 1
        if re.match(r"\(?[-−]|\(", found[0]):  # "-0.16" and "(0.16)" are both less than zero.
            sign = -1
        values.append(sign * float(re.search(r"\d+(?:\.\d+)?", found[0])[0]))
    name = text(line[:name_end])
    if len(values) != len(periods) or not name:
        return None
    return {"name": name, "values": dict(zip(periods, values, strict=True))}


def _match_label(name):
    """Returns the fact that a label names, and the text after the label."""
    for fact, pattern in LABEL_PATTERNS.items():
        label = pattern.match(name)
        if label:
            rest = name[label.end() :]
            return fact, rest.strip(" :-–")
    return "", ""


def _is_label(name):
    fact, _ = _match_label(name)
    if fact:
        return True
    return OTHER_LABEL.match(name) is not None


def _starts_new_label(row, label_start, value_start):
    """Returns True if a row has a cell that starts the next label."""
    for cell in row:
        if ROW_NUMBER.match(cell.text) and cell.start < label_start + 3:
            return True
        in_label_column = cell.start >= label_start - 6 and cell.start < value_start + 3
        if in_label_column and _is_label(cell.text):
            return True
    return False


def _find_cell(row, pattern):
    """Returns the first cell that agrees with the pattern, or None."""
    for cell in row:
        if re.search(pattern, cell.text, re.I):
            return cell
    return None


class FundDocument:
    """A factsheet, a SID, or a spreadsheet with the facts of funds."""

    def __init__(self, path="", password="", data=b""):
        """Reads the file.

        Args:
            path: A PDF, CSV or Excel file.
            password: Password of a protected PDF.
            data: The content, if there is no file on the disk. Then the path is only a name.

        Raises:
            ParseError: The file cannot be read, or has no text.
        """
        self.several_funds = "This document has several funds. Select one."
        self.look_at_page = "Facts can change after the date of the document. Look at the page to make sure."
        self.min_facts = 3  # A fund with fewer facts on a page is only mentioned there.
        self.name, self.data = path, data
        if not data:
            self.name, self.data = read_file(path)
        self.notes = []
        if is_pdf(self.data):
            texts = self._pdf_text(password)
        else:
            texts = self._sheet_text()
        if "".join(texts).strip() == "":
            raise ParseError(f"The tool did not find text in {self.name}")
        self.pages = []
        for page_number, body in enumerate(texts, 1):
            self.pages.append(Page(page_number, body))
        beginning = " ".join(texts[:3])
        self.kind = "Factsheet or other document"
        if re.search(r"scheme information document|key information memorandum", beginning, re.I):
            self.kind = "Scheme document"

    def read(self, fund="", words=""):
        """Returns the key facts of one fund, or the lines that have some words.

        Args:
            fund: Name of the fund, if the document has several.
            words: Search for these words instead of the key facts.

        Returns:
            A dict with document, type, fund, date, pages and notes, and with
            facts and not_found, or with matches for a search. If the document
            has several funds and none is selected: document, funds and notes.
        """
        if not words and not is_pdf(self.data):
            table = self._fund_table()
            if table:
                return self._read_table(table, fund)
        if self.kind == "Scheme document":  # A SID is about one fund.
            return self._answer(self._scheme_name(), self.pages, fund, words)

        pages_of_fund = self._pages_by_fund()
        names = list(pages_of_fund)
        if len(names) == 0:
            return self._answer(None, self.pages, "", words)
        if len(names) == 1:
            return self._answer(names[0], self.pages, fund, words)
        if fund:
            name, message = _pick(fund, names)
            if name is None:
                return self._choices(names, message)
            return self._answer(name, pages_of_fund[name], "", words)
        if words:
            return self._answer(None, self.pages, "", words)
        return self._choices(names, self.several_funds)

    def _answer(self, name, pages, fund, words):
        """Returns the facts, or the lines with the words.

        Args:
            name: The fund that the pages are about, or None.
            pages: The pages to read.
            fund: The fund that the user asked for, to compare with the name.
            words: Search for these words. If "", read the key facts.
        """
        if fund and name and loose_key(fund) not in loose_key(name):
            self.notes.append(f"You asked for “{fund}”, but the document is about {name}.")
        if words:
            return self._search(name, pages, words)
        facts = _facts_on(pages)
        if not facts:
            self.notes.append(
                "The tool did not find key facts. If this is a monthly portfolio file, use: anveshi import FILE"
            )
        return self._report(self.kind, name, pages, facts)

    # Reading the file.

    def _pdf_text(self, password):
        """Returns the text of each page. Uses OCR only if there is no text."""
        texts = read_pdf_pages(self.data, password)
        characters = sum(len(page.strip()) for page in texts)
        if characters >= 40 * len(texts):  # A page of a scan has almost no text.
            return texts
        self.notes.append("The tool read this document from images (OCR). Compare the result with the document.")
        return read_pdf_pages(self.data, password, ocr=True)

    def _sheet_text(self):
        """Returns each sheet as text, with three spaces between the cells."""
        texts = []
        for _, rows in read_sheets(self.name, self.data):
            lines = []
            for row in rows:
                cells = [text(cell) for cell in row if text(cell)]
                lines.append("   ".join(cells))
            texts.append("\n".join(lines))
        return texts

    def _fund_table(self):
        """Reads a spreadsheet that has one fund on each row.

        Returns:
            The facts of each fund. Empty if the file has another layout.
        """
        table = {}
        sheet_number = 0
        for _, rows in read_sheets(self.name, self.data):
            sheet_number += 1
            name_column = None
            fact_columns = {}
            for row in rows:
                cells = [text(cell) for cell in row]
                if name_column is None:
                    name_column, fact_columns = _table_columns(cells)
                    continue
                if name_column >= len(cells) or not cells[name_column]:
                    continue
                facts = {}
                for column, fact in fact_columns.items():
                    if column < len(cells) and cells[column]:
                        facts[fact] = {"value": cells[column], "page": sheet_number}
                name = cells[name_column]
                if facts and name not in table:
                    table[name] = facts
        return table

    # Which fund, and which pages.

    def _pages_by_fund(self):
        """Returns the pages of each fund in a factsheet."""
        names = {}
        pages = {}
        for page in self.pages:
            if page.is_glossary():
                continue
            name = page.fund_name()
            if name is None:
                continue
            fund_key = loose_key(name)
            if fund_key not in pages:
                names[fund_key] = name
                pages[fund_key] = []
            pages[fund_key].append(page)
        result = {}
        for fund_key, fund_pages in pages.items():
            if len(_facts_on(fund_pages)) >= self.min_facts:
                result[names[fund_key]] = fund_pages
        return result

    def _scheme_name(self):
        """Returns the value of "Name of the Scheme" in a SID."""
        label = re.compile(r"^(?:[ivx]+[.)]?\s+)?name of (?:the )?scheme\W*", re.I)
        for page in self.pages[:12]:
            for row in page.rows:
                for i, cell in enumerate(row):
                    match = label.match(cell.text)
                    if not match:
                        continue
                    name = cell.text[match.end() :].strip()
                    if not name and i + 1 < len(row):
                        name = row[i + 1].text
                    if re.search(r"\b(fund|etf|fof)\b", name, re.I):
                        return name.split("(")[0].strip(" -:")
        return None

    # The answer.

    def _read_table(self, table, fund):
        names = list(table)
        if len(names) == 1 and not fund:
            fund = names[0]
        if not fund:
            return self._choices(names, self.several_funds)
        name, message = _pick(fund, names)
        if name is None:
            return self._choices(names, message)
        return self._report("Spreadsheet", name, self.pages, table[name])

    def _choices(self, names, message):
        return {"document": self.name, "funds": names, "notes": [*self.notes, message]}

    def _report(self, kind, fund, pages, facts):
        found = {}
        not_found = []
        for fact in FACT_NAMES:
            if fact in facts:
                found[fact] = facts[fact]
            else:
                not_found.append(fact)
        if facts:
            self.notes.append(self.look_at_page)
        return {
            "document": self.name,
            "type": kind,
            "fund": fund,
            "date": _document_date(pages),
            "pages": len(self.pages),
            "facts": found,
            "not_found": not_found,
            "returns": _returns_on(pages),
            "notes": self.notes,
        }

    def _search(self, fund, pages, words):
        matches = _find_words(pages, words)
        if not matches:
            self.notes.append(f"The document does not contain “{words}”.")
        return {
            "document": self.name,
            "type": self.kind,
            "fund": fund,
            "date": _document_date(pages),
            "pages": len(self.pages),
            "matches": matches[:8],
            "notes": self.notes,
        }


def _facts_on(pages):
    """Returns the first value of each fact, with its page.

    The table of managers in a SID is better than a mention before it, so a
    later page can replace the manager.
    """
    found = {}
    for page in pages:
        for fact, value in page.facts().items():
            if fact not in found:
                found[fact] = {"value": value, "page": page.number}
        if page.is_glossary():
            continue
        managers = page.manager_table()
        if managers:
            found["Fund manager"] = {"value": managers, "page": page.number}
    return found


def _returns_on(pages):
    """Returns the first table with returns, and its page. None if there is no such table."""
    for page in pages:
        lines = page.returns()
        if lines:
            return {"page": page.number, "lines": lines}
    return None


def _find_words(pages, words):
    """Returns the lines around each place that has the words."""
    parts = [re.escape(word) for word in words.split()]
    pattern = re.compile(r"\s+".join(parts), re.I)
    matches = []
    for page in pages:
        lines = [re.sub(r"\s{2,}", "  ", line).strip() for line in page.text.splitlines()]
        next_line = 0  # Do not show the same lines two times.
        for line_number, line in enumerate(lines):
            if line_number < next_line or not pattern.search(line):
                continue
            first = max(0, line_number - 1)
            next_line = line_number + 7
            around = [near for near in lines[first:next_line] if near]
            matches.append({"page": page.number, "text": "\n".join(around)})
    return matches


def _pick(fund, names):
    """Returns the one name that agrees, or None and a message for the user."""
    wanted = loose_key(fund)
    same = [name for name in names if loose_key(name) == wanted]
    if len(same) == 1:
        return same[0], ""
    similar = [name for name in names if wanted in loose_key(name)]
    if len(similar) == 1:
        return similar[0], ""
    if similar:
        return None, f"More than one fund agrees with “{fund}”. Select one."
    return None, f"The document does not have “{fund}”. Select one."


def _table_columns(cells):
    """Finds the columns in the header row of a table of funds.

    Returns:
        Two values: the column of the fund name, or None if this is not the
        header row, and the fact in each other column.
    """
    name_column = None
    fact_columns = {}
    for column, cell in enumerate(cells):
        fact, _ = _match_label(cell)
        if fact:
            fact_columns[column] = fact
        elif re.fullmatch(r"(scheme|fund)( name)?|name of (the )?(scheme|fund)", cell, re.I):
            if name_column is None:
                name_column = column
    if not fact_columns:
        return None, {}
    return name_column, fact_columns


def _document_date(pages):
    """Returns the date of a document: "dated ...", "as on ...", or any date."""
    beginning = "\n".join(page.text for page in pages[:4])
    for words in (r"dated?\s+(?:is\s+)?", r"as (?:on|of|at)\s+"):
        phrases = re.findall(rf"\b{words}([^\n]{{6,30}})", beginning, re.I)
        dates = []
        for phrase in phrases:
            date = find_date([phrase])
            if date is not None:
                dates.append(date)
        if dates:
            return max(dates).isoformat()
    lines = []
    for page in pages[:2]:
        lines.extend(page.text.splitlines())
    date = find_date(lines)
    if date is None:
        return None
    return date.isoformat()


# -----------------------------------------------------------------------------
# Holding statements
# -----------------------------------------------------------------------------


ISIN = re.compile(r"\bIN[EF][A-Z0-9]{8}\d\b")
# OCR reads 0 as O, and 1 as I or L. Accept what stands in place of an ISIN.
ISIN_OCR = re.compile(
    r"\bIN[EF][A-Z0-9]{9}\b|(?<=ISIN: )[A-Z0-9]{10,14}\b"
    r"|(?<=ISIN )[A-Z0-9]{10,14}\b"
)

# Field: patterns of its column name. The first pattern is the best one, because
# a statement can have several columns for a quantity or a price.
COLUMNS = {
    "isin": (r"\bisin\b",),
    "name": (
        r"scheme name|fund name|company name|security name|stock name"
        r"|name of (the )?(scheme|security|company)",
        r"^(scheme|fund|name|instrument|security|company|stock|particulars"
        r"|description)\b",
        r"\bsymbol\b",
    ),
    "value": (
        r"(market|current|present|closing) ?val|\bcur\.? ?val|^value|valuation"
        r"|value \(?(in )?(rs|inr|₹)",
    ),
    "quantity": (
        r"quantity available|available (qty|quantity)|closing (balance|units?)"
        r"|balance units?|free (qty|quantity)",
        r"^(quantity|qty|units?|no\.? of (shares|units))\b",
        r"\bunits\b|\bquantity\b|\bqty\b",
    ),
    "price": (
        r"previous clos|closing price|market price|current (nav|price)"
        r"|last (traded )?price|\bltp\b|\bcmp\b",
        r"^(nav|price|rate)\b|\bnav\b",
    ),
}
WHAT_YOU_PAID = re.compile(r"average|avg|\bbuy\b|cost|purchase|invested", re.I)


class StatementReader:
    """Reads the holdings in a statement.

    Attributes:
        notes: Messages for the user, for example that OCR was necessary.
    """

    def __init__(self, path="", password=""):
        """Prepares to read a statement.

        Args:
            path: A CSV, Excel, JSON or PDF file.
            password: Password of a protected PDF.
        """
        self.name, self.data = read_file(path)
        self.password = password
        self.notes = []

    def read(self):
        """Returns the holdings, one for each ISIN or name.

        Returns:
            Dicts with isin, name, value and type.

        Raises:
            ParseError: The file does not have holdings.
        """
        if self.name.lower().endswith(".json"):
            return load_positions(decode(self.data))
        if is_pdf(self.data):
            sheets = [self._read_pdf()]
        else:
            sheets = []
            for _, rows in read_sheets(self.name, self.data):
                sheets.append(self._read_table(rows))
        holdings = {}
        without_value = set()
        for sheet in sheets:
            sheet_holdings = {}
            for holding in sheet:
                if holding["value"] is None:
                    without_value.add(holding["name"])
                else:
                    _add_holding(sheet_holdings, holding)
            # A "Combined" sheet repeats the other sheets: use the first one.
            new_holdings = {}
            for holding_key, holding in sheet_holdings.items():
                if holding_key not in holdings and not _is_repeated_name(holding, holdings.values()):
                    new_holdings[holding_key] = holding
            holdings.update(new_holdings)
        if without_value:
            self.notes.append(
                f"{len(without_value)} holding(s) have no value in the file. The tool left them out:"
                f" {_some_of(without_value)}."
            )
        if not holdings:
            raise ParseError(
                f"The tool did not find holdings in {self.name}."
                " It needs a name or ISIN column, and a value column"
                " (or units and a price)."
            )
        return normalise_positions(list(holdings.values()))

    def _read_table(self, rows):
        """Returns the holdings of a sheet, and tells the user about rows without an ISIN."""
        holdings, without_isin, possible_subtotals = _holdings_in_table(rows)
        if without_isin:
            self.notes.append(
                f"{len(without_isin)} holding(s) have no correct ISIN in the file. The tool used the name:"
                f" {_some_of(without_isin)}."
            )
        if possible_subtotals:
            self.notes.append(
                f"The tool left out {len(possible_subtotals)} row(s) with no ISIN and no quantity, because they can"
                f" be subtotals: {_some_of(possible_subtotals)}. If one is a holding, write its ISIN in the file."
            )
        return holdings

    def _read_pdf(self):
        """Uses the text in the PDF, and OCR only if that has no holdings."""
        pages = read_pdf_pages(self.data, self.password)
        found = holdings_in_text(_joined_pages(pages))
        if found:
            return found
        pages = read_pdf_pages(self.data, self.password, ocr=True)
        holdings = []
        for holding in holdings_in_text(_joined_pages(pages), ISIN_OCR):
            isin = holding["isin"]
            if not is_isin(isin) or not has_valid_check_digit(isin):
                # Use the name. A corrected ISIN was wrong too often in tests.
                holding["isin"] = None
            if holding["isin"] or holding["name"]:
                holdings.append(holding)
        if holdings:
            self.notes.append(
                "The tool read this statement from an image (OCR). Compare the names and values with your statement."
            )
        return holdings


def _joined_pages(pages):
    """Joins the pages, with single spaces between the words."""
    lines = []
    for line in "\n".join(pages).splitlines():
        lines.append(re.sub(r"[ \t]+", " ", line).strip())
    return "\n".join(lines)


def _some_of(names):
    """Returns the first five names as text, and says how many more there are."""
    names = sorted(set(names))
    shown = "; ".join(names[:5])
    if len(names) > 5:
        shown = f"{shown}; and {len(names) - 5} more"
    return shown


def _is_repeated_name(holding, holdings):
    """Returns True if another sheet has the same name, and one of the two has no ISIN to compare."""
    for other in holdings:
        same_name = other["name"].lower() == holding["name"].lower()
        if same_name and not (other["isin"] and holding["isin"]):
            return True
    return False


def _add_holding(holdings, holding):
    """Adds a holding to a dict. The same fund in two folios is one holding."""
    holding_key = holding["isin"] or holding["name"].lower()
    if holding_key in holdings:
        holdings[holding_key]["value"] += holding["value"]
    else:
        holdings[holding_key] = holding


def _statement_columns(row):
    """Returns the column of each field that a header row names."""
    names = [text(cell).lower() for cell in row]
    columns = {}
    for field, patterns in COLUMNS.items():
        for pattern in patterns:
            column = _find_column(names, field, pattern, columns.values())
            if column is not None:
                columns[field] = column
                break
    return columns


def _find_column(names, field, pattern, used_columns):
    """Returns the first free column whose name agrees with a pattern, or None."""
    for column, name in enumerate(names):
        if not name or len(name) >= 60 or column in used_columns:
            continue
        if field in ("price", "value") and WHAT_YOU_PAID.search(name):
            continue
        if re.search(pattern, name):
            return column
    return None


def _is_statement_header(columns, row):
    """Returns True if a row names enough columns, and is not a holding itself."""
    for cell in row:
        if is_isin(text(cell).upper()):
            return False
    has_name = "isin" in columns or "name" in columns
    has_value = "value" in columns
    has_quantity_and_price = "quantity" in columns and "price" in columns
    return has_name and (has_value or has_quantity_and_price)


def _holdings_in_table(rows):
    """Returns the holdings below each header row of a sheet.

    If there is an ISIN column, a row without an ISIN can also be a heading, a total or a subtotal. If the row has a
    quantity, it is a holding.

    Returns:
        The holdings, the names of the holdings without an ISIN, and the names of the rows that can be subtotals.
    """
    holdings = []
    without_isin = []
    possible_subtotals = []
    columns = {}
    for row in rows:
        new_columns = _statement_columns(row)
        if _is_statement_header(new_columns, row):
            columns = new_columns
            continue
        cells = {}
        for field, column in columns.items():
            if column < len(row):
                cells[field] = row[column]
        isin = text(cells.get("isin")).upper()
        name = text(cells.get("name"))
        value = _value_of(cells.get("value"), cells.get("quantity"), cells.get("price"))
        if value is not None and value <= 0:  # A holding that was sold.
            continue
        if not is_isin(isin):
            name = name or isin  # An ISIN with a mistake is better than no name.
            isin = None
            if not name or _is_total(row):
                continue
            if "isin" in columns and number(cells.get("quantity")) is None:
                if value is not None:  # Without a value, it is a heading or a line of text.
                    possible_subtotals.append(name)
                continue
            if "isin" in columns:
                without_isin.append(name)
        holdings.append({"isin": isin, "name": name or isin, "value": value})
    return holdings, without_isin, possible_subtotals


def _is_total(row):
    """Returns True if a cell of the row starts with the word total, for example "Grand total"."""
    for cell in row:
        if re.match(r"(grand |sub[ -]?)?total\b", text(cell), re.I):
            return True
    return False


def _value_of(value, quantity, price):
    """Returns the value of a holding, or its quantity multiplied by its price."""
    value = number(value)
    quantity = number(quantity)
    price = number(price)
    if value is not None:
        return value
    if quantity is not None and price is not None:
        return quantity * price
    return None


def holdings_in_text(body="", isin_pattern=ISIN):
    """Reads a consolidated account statement.

    Each holding starts at its ISIN, and gives its value soon after that.

    Args:
        body: Text of the statement.
        isin_pattern: What stands in place of an ISIN.

    Returns:
        Dicts with isin, name and value.
    """
    marks = list(isin_pattern.finditer(body))
    starts = [mark.start() for mark in marks]
    ends = [*starts[1:], len(body)]  # Each holding ends where the next one starts.
    found = []
    for mark, end in zip(marks, ends, strict=False):
        part = body[mark.end() : end]
        value = _value_of(
            _number_after(r"(?:market value|valuation)(?:\s+on\s+[\w-]+)?", part),
            _number_after(r"closing (?:unit )?balance", part),
            _number_after(r"\bnav(?:\s+on\s+[\w-]+)?", part),
        )
        if not value:
            continue
        line_start = body.rfind("\n", 0, mark.start()) + 1
        name = body[line_start : mark.start()].strip()
        # Remove the code before the name, and the word ISIN after it.
        name = re.sub(r"(^[A-Z0-9]{1,8}-)|(\W*isin\W*$)", "", name, flags=re.I)
        found.append({"isin": mark[0], "name": name.strip(" -:("), "value": value})
    return found


def _number_after(label, body):
    """Returns the first number soon after a label, as text, or None."""
    found = re.search(label + r"[^\d\n]{0,25}?(\d[\d,]*(?:\.\d+)?)", body, re.I)
    if not found:
        return None
    return found[1]


def load_positions(body=""):
    """Reads holdings from CSV or JSON text, for example standard input.

    Args:
        body: The text. The content shows if it is JSON.

    Returns:
        Dicts with isin, name, value and type.

    Raises:
        ValueError: A holding has no name or no value.
    """
    if not body.lstrip().startswith(("[", "{")):
        rows = [row for row in read_csv(body) if any(row)]
        records = []
        for row in rows[1:]:
            records.append(dict(zip(rows[0], row, strict=False)))
        return normalise_positions(records)
    try:
        data = json.loads(body)
    except ValueError as e:
        raise ParseError(f"The JSON text is not correct ({e}).") from e
    if isinstance(data, dict):
        data = data.get("data") or data.get("positions") or data.get("holdings") or []
    return normalise_positions(data)


def normalise_positions(rows=()):
    """Reads holdings by the usual field names. No broker is assumed.

    Args:
        rows: Records from any source.

    Returns:
        Dicts with isin, name, value and type.

    Raises:
        ValueError: A holding has no name or no value.
    """
    if not isinstance(rows, list):
        raise ParseError("Give a list of holdings.")
    if not rows:
        raise ParseError("There are no holdings.")
    positions = []
    for row in rows:
        if not isinstance(row, dict):
            raise ParseError("Each holding must have a name or an ISIN, and a value.")
        positions.append(_normalise_position(row))
    return positions


def _normalise_position(row):
    fields = {}
    for field, value in row.items():
        if value not in (None, ""):
            fields[str(field).strip().lower()] = value

    code = text(_first_of(fields, ["isin", "tradingsymbol", "symbol"])).upper()
    name = text(_first_of(fields, ["name", "fund", "scheme", "tradingsymbol", "symbol", "isin"]))
    value = _value_of(
        _first_of(fields, ["value", "current_value", "current value", "cur. val"]),
        _first_of(fields, ["quantity", "units", "qty", "qty."]),
        _first_of(fields, ["last_price", "price", "nav", "ltp"]),
    )
    if not name:
        raise ValueError("A holding has no name and no ISIN.")
    if value is None:
        raise ValueError(f"{name}: needs a value, or a quantity and a price")
    if value < 0:
        raise ValueError(f"{name}: negative value; short positions are not supported")
    isin = None
    if is_isin(code):
        isin = code
    return {"isin": isin, "name": name, "value": value, "type": fields.get("type")}


def _first_of(fields, names):
    """Returns the first field that is there, or None."""
    for name in names:
        if name in fields:
            return fields[name]
    return None
