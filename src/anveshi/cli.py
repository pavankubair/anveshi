# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""The `anveshi` command.

  Command      base class: the options, the work and the result of one command
  FullScreen   the same answers in windows, with keys. `anveshi web` has the same look: see page.html
  Doctor       finds out why the tool does not work on a computer
  SelfTest     tries every part of the tool on the live websites

Print only with `self.ui`, so that all commands have the same look: see `ui.py`.
Messages go to the error stream, and results go to the output stream. Thus
`anveshi --json get NAME > file.json` writes only the result to the file.

To add a command, write a subclass of `Command` and add it to `COMMANDS`. Put
the real work in `core.Anveshi`, so that the MCP server can use it too.
"""

import argparse
import datetime
import difflib
import getpass
import io
import json
import os
import pathlib
import platform
import re
import shutil
import sys
import time
import traceback
import webbrowser

import anveshi
from anveshi import core
from anveshi import readers
from anveshi import sources
from anveshi import ui
from anveshi import web

MINUTES_TO_WAIT = 15  # For a file that the user downloads.

# -----------------------------------------------------------------------------
# Commands
# -----------------------------------------------------------------------------


class Command:
    """One command. The docstring of a subclass is its line in `anveshi help`.

    Attributes:
        examples: What a user can type.
        works_alone: True if the command works without the packages. It then
            has no `tool`.
    """

    examples = ()
    works_alone = False

    def __init__(self, tool=None, look=None, max_rows=25):
        self.tool = tool
        self.ui = look
        self.max_rows = max_rows

    def add_options(self, parser):
        """Adds the options of the command, if it has any, to its parser."""

    def run(self, options):
        """Does the work and returns the result as plain data."""
        raise NotImplementedError

    def show(self, result):
        """Prints the result for a person. Not used with --json."""
        raise NotImplementedError

    def succeeded(self, result):
        """Returns False if the result is not complete."""
        del result  # Most commands raise an error instead.
        return True


class GetCommand(Command):
    """Holdings and sector weights of a fund."""

    examples = (
        "anveshi get icici prudential multicap",
        "anveshi get INF109K014O9",
        "anveshi get India:liquidcase",
        "anveshi get Sweden:avanza zero",
        "anveshi get USA:voo",
        "anveshi get icici prudential multicap --month 2026-10",
    )

    def add_options(self, parser):
        """See base class."""
        _add_fund(parser, "name or ISIN; quotation marks are not necessary")
        parser.add_argument("--month", help="YYYY-MM (default: the newest)")

    def run(self, options):
        """See base class."""
        return self.tool.get(" ".join(options.fund), options.month)

    def show(self, result):
        """See base class."""
        self.ui.facts(
            result["scheme"],
            [
                ["Fund house", result["amc"] or "not in the file"],
                ["Country", result.get("country", "India")],
                ["Date", result["as_of"]],
                ["Holdings", len(result["holdings"])],
                ["Cash, derivatives and other", f"{result['residual_pct']:.2f}%"],
            ],
        )
        self.ui.table(
            "Holdings",
            ["Holding", "Industry", "Weight %"],
            [[h["name"], h["industry"], h["weight_pct"]] for h in result["holdings"][: self.max_rows]],
        )
        _show_not_shown(self.ui, len(result["holdings"]), self.max_rows)
        _show_sectors(self.ui, result["sectors"])
        if result.get("source"):
            self.ui.text(f"Source: {result['source']}")
        if result.get("source_url"):
            self.ui.text(f"Source: {result['source_url']}")
        for warning in result["warnings"]:
            self.ui.warning(f"Check this file: {warning}")


class AboutCommand(Command):
    """NAV, expense ratio, size, benchmark, returns and risk."""

    examples = (
        "anveshi about icici prudential multicap",
        "anveshi about icici prudential multicap direct",
        "anveshi about Sweden:avanza zero",
    )

    def add_options(self, parser):
        """See base class."""
        _add_fund(parser, "add the word direct or regular to see one plan")

    def run(self, options):
        """See base class."""
        return self.tool.about(" ".join(options.fund))

    def show(self, result):
        """See base class."""
        if result.get("country"):
            self.ui.facts(
                result["scheme"], [["Country", result["country"]], ["Date", result["as_of"]], *result["facts"]]
            )
            return
        size = "not available"
        if result["aum_crore"]:
            size = f"₹{result['aum_crore']:,.0f} crore"
        self.ui.facts(
            result["scheme"],
            [
                ["Fund house", result["amc"] or "not in the file"],
                ["Category", result["category"]],
                ["Fund size", size],
                ["Benchmark", result["benchmark"] or "not available"],
                ["Risk", result["risk"] or "not available"],
                ["Fund manager", result["fund_manager_note"]],
            ],
        )
        self._show_plans(result)

    def _show_plans(self, result):
        periods = []
        for period in ("1y", "3y", "5y", "10y"):
            for plan in result["plans"]:
                returns = plan["returns_pct"] or {}
                if period in returns and period not in periods:
                    periods.append(period)

        headings = ["Plan", "NAV", "NAV date", "Expense %"]
        for period in periods:
            headings.append(f"{period} %")

        rows = []
        for plan in result["plans"]:
            names = [name for name in (plan["plan"], plan["option"]) if name]
            name = " ".join(names).replace(" Plan", "").replace(" Option", "")
            row = [name or "All", plan["nav"], plan["date"], plan["expense_ratio_pct"]]
            returns = plan["returns_pct"] or {}
            for period in periods:
                row.append(returns.get(period))
            rows.append(row)
        benchmark = result["benchmark_returns_pct"]
        if periods and benchmark:
            row = ["Benchmark", None, None, None]
            for period in periods:
                row.append(benchmark.get(period))
            rows.append(row)
        self.ui.table("NAV, expense ratio and returns", headings, rows)
        if periods:
            self.ui.text(f"{result['returns_note']} Source: {result['returns_source']}.")


class PriceCommand(Command):
    """Last closing price of an ETF or a share."""

    examples = ("anveshi price niftybees", "anveshi price INE090A01021")

    def add_options(self, parser):
        """See base class."""
        _add_fund(parser, "ETF name, ISIN or symbol")

    def run(self, options):
        """See base class."""
        return self.tool.price(" ".join(options.fund))

    def show(self, result):
        """See base class."""
        name = result.get("scheme") or result["name"] or result["symbol"]
        rows = [["Close", f"₹{result['close']:,.2f}"], ["Exchange and date", f"{result['exchange']}, {result['date']}"]]
        if result["day_change_pct"] is not None:
            rows.append(["Change in the day", f"{result['day_change_pct']:+.2f}%"])
        if "above_nav_pct" in result:
            above = result["above_nav_pct"]
            side = "above"
            if above < 0:
                side = "below"
            rows.append(["NAV", f"₹{result['nav']:,.2f} ({result['nav_date']})"])
            rows.append(["Price and NAV", f"The price is {abs(above):.2f}% {side} the NAV."])
        self.ui.facts(name, rows)
        if "above_nav_pct" in result:
            self.ui.info("The dates of the price and the NAV can be different.")


class ChangesCommand(Command):
    """What the fund manager bought and sold."""

    examples = ("anveshi changes icici prudential multicap", "anveshi changes USA:voo")

    def add_options(self, parser):
        """See base class."""
        _add_fund(parser, "name or ISIN")
        parser.add_argument("--from", dest="old", metavar="YYYY-MM")
        parser.add_argument("--to", dest="new", metavar="YYYY-MM")

    def run(self, options):
        """See base class."""
        name = " ".join(options.fund)
        return self.tool.changes(name, options.old, options.new)

    def show(self, result):
        """See base class."""
        self.ui.text(f"{result['scheme']}: {result['from']} to {result['to']}")
        titles = (
            ("new", "New"),
            ("exited", "Exited"),
            ("added", "Added"),
            ("cut", "Cut"),
            ("possible_split_or_bonus", "Probably a split or a bonus issue, not a purchase"),
        )
        for field, title in titles:
            if not result[field]:
                continue
            self.ui.table(
                title,
                ["Holding", "Weight %", "Quantity change %"],
                [[h["name"], h["weight_pct"], h.get("quantity_change_pct")] for h in result[field][: self.max_rows]],
            )
        for holding in result["possible_split_or_bonus"]:
            for action in holding.get("exchange_record") or []:
                self.ui.text(f"NSE record: {holding['symbol']}, {action['purpose']}, {action['ex_date']}")
        for warning in result["warnings"]:
            self.ui.warning(f"Check this file: {warning}")


class CompareCommand(Command):
    """Overlap of 2 to 5 funds or ETFs, and their shared holdings."""

    examples = (
        'anveshi compare "icici multicap" "parag parikh flexi cap"',
        'anveshi compare "icici nifty 50 etf" "sbi large cap"',
        'anveshi compare "Sweden:avanza usa" USA:voo',
        'anveshi compare "sbi large cap" "dsp large cap" --pdf',
        "anveshi compare niftybees USA:voo --pdf --factsheet nifty.pdf",
    )

    def add_options(self, parser):
        """See base class."""
        parser.add_argument("funds", nargs="+", help="2 to 5 names, ISINs or ETF symbols, each name in quotation marks")
        parser.add_argument("--month", help="YYYY-MM (default: the newest)")
        parser.add_argument(
            "--pdf",
            nargs="?",
            const="",
            metavar="FILE",
            help="make a document about two funds: performance, risk, cost and holdings. Write this after the names",
        )
        parser.add_argument(
            "--factsheet",
            action="append",
            default=[],
            metavar="FILE",
            help="with --pdf: a factsheet that you have, for managers and benchmark. You can give several",
        )
        parser.add_argument(
            "--quick", action="store_true", help="with --pdf: leave out the history of NAVs, to be faster"
        )

    def run(self, options):
        """See base class."""
        if options.pdf is None:
            if options.factsheet or options.quick:
                raise ValueError("--factsheet and --quick are only for a document. Add --pdf.")
            return self.tool.compare(options.funds, options.month)
        if options.pdf and not options.pdf.lower().endswith(".pdf"):
            raise ValueError(f"The name of the document must end with .pdf: {options.pdf}")
        result = self.tool.document(options.funds, options.month, options.factsheet, options.quick, self.ui.info)
        path = pathlib.Path(options.pdf or result["file"]).expanduser()
        path.write_bytes(result.pop("pdf"))
        result["file"] = str(path.resolve())
        return result

    def show(self, result):
        """See base class."""
        if "code" in result:
            rows = [["Funds", " and ".join(result["funds"])], ["File", result["file"]], ["Reference", result["code"]]]
            self.ui.facts("The document is ready", rows)
            return
        names = _short_names(result)
        rows = []
        for fund in result["funds"]:
            rows.append([names[fund["letter"]], fund["scheme"], _day(fund["as_of"])])
        self.ui.table("What is compared", ["Short name", "Full name", "Holdings of"], rows)
        if len(names) == 2:
            self._show_two(result)
        else:
            self._show_several(result, names)
        if result["sources"]:
            self.ui.text(f"Source: {'; '.join(result['sources'])}")
        for warning in result["warnings"]:
            self.ui.warning(warning)

    def _show_two(self, result):
        """Prints the overlap, the shared holdings and the industries of two funds."""
        names = _column_names(result, self.ui, self.ui.width(), 2)
        pair = result["pairs"][0]
        self.ui.facts("How much is the same?", _pair_facts(self.ui, pair))
        self._explain(result, pair, names)
        rows = _counted_rows(result, "A", "B")
        if rows:
            title, heading = _counted_title(result, pair, len(rows), names)
            headings = [heading, f"{names['A']} %", f"{names['B']} %", "In both %"]
            self.ui.table(title, headings, rows[: self.max_rows])
            _show_not_shown(self.ui, len(rows), self.max_rows)
            self.ui.text(
                "In both: the smaller of the two numbers, because only that part is the same."
                f"\nAll the lines together make {pair['overlap_pct']:.1f}%.\n"
            )
        rows = [row[:3] for row in _industry_rows(result, "A", "B")]
        if rows:
            headings = ["Industry", f"{names['A']} %", f"{names['B']} %"]
            self.ui.table("Industries that both own", headings, rows[:7])

    def _show_several(self, result, names):
        """Prints each pair, the part that only one fund has, and the shared holdings."""
        rows = []
        for pair in result["pairs"]:
            first, second = pair["pair"].split(" + ")
            same = pair["same_industries_pct"]
            if same is None:
                same = "-"
            else:
                same = f"{same:.0f}"
            overlap = pair["overlap_pct"]
            rows.append([names[first], names[second], f"{overlap:.0f}", self.ui.bar(overlap, 15), same])
        headings = ["This fund", "and this fund", "Stocks %", "0% to 100%", "Industries %"]
        self.ui.table("How much is the same? Highest first", headings, rows)
        self._explain(result, result["pairs"][0], names)
        rows = []
        for fund in sorted(result["funds"], key=lambda fund: -fund["new_pct"]):
            rows.append([names[fund["letter"]], f"{fund['new_pct']:.0f}", self.ui.bar(fund["new_pct"], 30)])
        self.ui.table("What only this fund has", ["Fund", "Only here %", "0% to 100%"], rows)
        if not result["shared"]:
            return
        names = _column_names(result, self.ui, self.ui.width(), len(names))
        rows = []
        for holding in result["shared"][: self.max_rows]:
            row = [holding["name"], f"{holding['fund_count']} of {len(names)}"]
            for letter in names:
                row.append(holding["weights_pct"].get(letter))
            rows.append(row)
        title = f"Holdings in 2 funds or more: {len(result['shared'])}. In all: {result['in_all_count']}"
        self.ui.table(title, ["Holding", "Funds", *[f"{name} %" for name in names.values()]], rows)
        _show_not_shown(self.ui, len(result["shared"]), self.max_rows)

    def _explain(self, result, pair, names):
        """Prints how to read the percentages, with one pair as the example."""
        first, second = pair["pair"].split(" + ")
        both = f"{names[first]} and {names[second]}"
        _, word = _counted_title(result, pair, 2, names)
        word = f"{word.lower()}s"
        overlap = f"{pair['overlap_pct']:.0f}"
        rows = [["0%", f"The funds do not share {word}."]]
        if overlap not in ("0", "100"):
            rows.append([
                f"{overlap}%",
                f"{both}: if you put the same amount in each, {overlap}% of it buys the same {word}.",
            ])
        rows.append(["100%", f"The funds own the same {word} in the same amounts."])
        if pair["same_industries_pct"] is not None:
            rows.append([
                "Industries",
                "The same scale, for the kind of business. Funds can own different banks, but both own banks.",
            ])
        self.ui.facts("How to read this", rows)


class WhoCommand(Command):
    """Which of your saved funds own a company, and what was not searched."""

    examples = (
        "anveshi who reliance industries",
        "anveshi who INE002A01018",
        "anveshi who sweden:apple",
        "anveshi who tcs --searched",
    )

    def __init__(self, tool=None, look=None, max_rows=25):
        super().__init__(tool, look, max_rows)
        self.is_long = False

    def add_options(self, parser):
        """See base class."""
        parser.add_argument("company", nargs="+", help="name of a company, or the ISIN of its share")
        parser.add_argument("--searched", action="store_true", help="show the name of each fund that was searched")

    def run(self, options):
        """See base class."""
        self.is_long = options.searched
        return self.tool.who(" ".join(options.company))

    def show(self, result):
        """See base class."""
        rows = [["Owned by", f"{len(result['funds'])} of the {result['searched_count']} funds that were searched"]]
        if result["bonds_only"]:
            rows.append(["Bonds only", f"{result['bonds_only']} more funds: they own its bonds, not its shares"])
        if result["funds_of_funds"]:
            rows.append(["Not opened", f"{result['funds_of_funds']} that mostly own other funds"])
        rows.append(["Not searched", _not_searched(result)])
        rows.append(["ISIN", ", ".join(result["isins"]) or "not in these funds now"])
        self.ui.facts(result["company"], rows)
        self._show_owners(result)
        self._show_places(result)
        if self.is_long:
            self._show_names(result)
        for warning in result["warnings"]:
            self.ui.warning(warning)
        if result["others"]:
            names = ", ".join(result["others"][:4]).rstrip(".")
            self.ui.info(f"Similar names: {names}. If you mean one of these, type its name or ISIN.")

    def _show_owners(self, result):
        has_older_files = any(fund["change"] for fund in result["funds"])
        headings = ["Fund", "Of the fund %", "Holdings of"]
        if has_older_files:
            headings.append("Manager")
        rows = []
        for fund in result["funds"][: self.max_rows]:
            row = [_with_country(fund), fund["weight_pct"], _day(fund["as_of"])]
            if has_older_files:
                row.append(_what_changed(fund))
            rows.append(row)
        if rows:
            self.ui.table("Funds that own it", headings, rows)
            _show_not_shown(self.ui, len(result["funds"]), self.max_rows)
        if result["sold"]:
            rows = [[_with_country(fund), fund["old_weight_pct"], _day(fund["as_of"])] for fund in result["sold"]]
            self.ui.table("Funds that sold all of it", ["Fund", "Before %", "Holdings of"], rows[: self.max_rows])
            _show_not_shown(self.ui, len(rows), self.max_rows)
        if has_older_files:
            self.ui.text(
                "Manager: the change in the number of shares since the file before this one."
                "\n“-” means that the tool does not have an older file of this fund.\n"
            )
        elif rows:
            self.ui.text("To see if a manager bought or sold, also get an older month: anveshi changes FUND\n")

    def _show_places(self, result):
        """Prints where the tool searched, and where it did not."""
        rows = []
        for place in result["coverage"]:
            searched = str(place["searched"])
            if place["all"]:
                searched = f"{place['searched']} of {max(place['all'], place['searched'])}"
            rows.append([place["place"], searched, place["owners"], _day(place["oldest"])])
        self.ui.table("Where Anveshi searched", ["Fund house or country", "Funds", "Own it", "Oldest file"], rows)
        missing = result["not_searched"]
        rows = []
        if missing["fund_houses"]:
            names = [name.replace(" Mutual Fund", "") for name in missing["fund_houses"]]
            rows.append(["India", ", ".join(names)])
        if not missing["has_list"]:
            rows.append(["India", "Not known: AMFI's list of funds is not available"])
        for country in missing["countries"]:
            rows.append([country, "No saved funds"])
        if rows:
            self.ui.facts("Not searched, so funds from here can own it too", rows)
            self.ui.text(
                "Anveshi searches only the funds that are saved on this computer."
                "\nTo add a fund house, get one of its funds: anveshi get FUND"
                "\nMany fund houses have all their funds in one file.\n"
            )

    def _show_names(self, result):
        """Prints each fund that was searched, and the other funds of the same fund houses."""
        weights = {(fund["country"], fund["scheme"]): fund["weight_pct"] for fund in result["funds"]}
        rows = []
        for fund in result["searched"]:
            weight = weights.get((fund["country"], fund["scheme"]), "no")
            rows.append([_with_country(fund), weight, _day(fund["as_of"])])
        self.ui.table("Each fund that was searched", ["Fund", "Owns it %", "Holdings of"], rows)
        if result["missing"]:
            rows = [[name] for name in result["missing"]]
            self.ui.table("Not saved, although other funds of the same fund house are", ["Fund"], rows)


class ScreenCommand(Command):
    """Full screen with windows and keys. The word anveshi alone also starts it."""

    examples = ("anveshi", 'anveshi screen "icici multicap" "parag parikh flexi cap"')

    def add_options(self, parser):
        """See base class."""
        parser.add_argument("funds", nargs="*", help="up to 5 names, ISINs or ETF symbols, each in quotation marks")
        parser.add_argument("--month", help="YYYY-MM (default: the newest)")

    def run(self, options):
        """See base class."""
        full_screen = FullScreen(self.tool, ui.Screen(self.ui), options.month)
        full_screen.run(options.funds)
        return {"funds": [fund["scheme"] for fund in full_screen.funds]}

    def show(self, result):
        """See base class."""
        del result  # The user saw it already.


class WebCommand(Command):
    """The same screen as a page in your browser, for the mouse. Only this computer can open it."""

    examples = ("anveshi web", "anveshi web --add-to-menu")

    def add_options(self, parser):
        """See base class."""
        parser.add_argument("--add-to-menu", action="store_true", help="add Anveshi to the menu of applications")
        parser.add_argument("--no-browser", action="store_true", help="show the address, but do not open the browser")
        parser.add_argument("--port", type=_positive, default=0, help="use this port (default: any free one)")

    def run(self, options):
        """See base class."""
        if options.add_to_menu:
            program = shutil.which("anveshi") or sys.argv[0]
            return {"menu": str(web.add_to_menu(pathlib.Path(program).absolute())), "address": ""}
        server = web.WebServer(web.WebApp(self.tool), options.port)
        self.ui.info(f"Anveshi is open at this address, for this computer only:\n{server.address}")
        self.ui.info("To stop it, press Ctrl and C here, or press q on the page.")
        if not options.no_browser:
            webbrowser.open(server.address)
        server.run()
        return {"menu": "", "address": server.address}

    def show(self, result):
        """See base class."""
        if result["menu"]:
            self.ui.info("Anveshi is in the menu of applications now. Look for the name Anveshi, and click it.")
        else:
            self.ui.info("Anveshi has stopped.")


class McpCommand(Command):
    """Give the answers to an AI assistant, as an MCP server. The assistant starts this command itself."""

    examples = ("anveshi mcp",)
    works_alone = True

    def run(self, options):
        """See base class."""
        if self.ui.can_ask():
            self.ui.info("An AI assistant uses this command. It waits for the assistant. To stop it, press Ctrl and C.")
        from anveshi import mcp_server  # Here, because loading it takes a second that other commands do not need.

        mcp_server.start(options.data or "")
        return {}

    def show(self, result):
        """Prints nothing: the assistant reads the output."""


class ReadCommand(Command):
    """Key facts from a factsheet or SID (PDF, CSV or Excel)."""

    examples = ("anveshi read factsheet.pdf", 'anveshi read factsheet.pdf "exit load"')

    def add_options(self, parser):
        """See base class."""
        parser.add_argument("path", help="the document")
        parser.add_argument("words", nargs="*", help="optional: search for these words instead")
        parser.add_argument("--fund", help="the fund, if the document has several")
        _add_password(parser)

    def run(self, options):
        """See base class."""
        document = readers.FundDocument(options.path, _password(options))
        return document.read(options.fund, " ".join(options.words) or None)

    def show(self, result):
        """See base class."""
        if "funds" in result:
            self.ui.text("\n".join(f"- {name}" for name in result["funds"]))
            for note in result["notes"]:
                self.ui.warning(note)
            self.ui.info('Add --fund "NAME" to the command.')
            return
        rows = [["Document", result["type"]], ["Date", result["date"] or "not found"], ["Pages", result["pages"]]]
        for name, fact in result.get("facts", {}).items():
            rows.append([f"{name} (page {fact['page']})", fact["value"]])
        if result.get("not_found"):
            rows.append(["Not found", ", ".join(result["not_found"])])
        self.ui.facts(result["fund"] or result["document"], rows)
        returns = result.get("returns")
        if returns:
            names = {"1y": "1 year", "3y": "3 years", "5y": "5 years", "10y": "10 years", "start": "Since the start"}
            periods = [period for period in names if period in returns["lines"][0]["values"]]
            lines = []
            for line in returns["lines"]:
                lines.append([line["name"], *[f"{line['values'][period]:.2f}" for period in periods]])
            heading = [f"Returns (page {returns['page']})", *[f"{names[period]} %" for period in periods]]
            self.ui.table("Returns in the document", heading, lines)
        matches = [[f"Page {match['page']}", match["text"]] for match in result.get("matches", [])]
        if matches:
            self.ui.facts("Found in the document", matches)
        found_something = result.get("facts") or result.get("matches")
        for note in result["notes"]:
            if found_something:
                self.ui.info(note)
            else:
                self.ui.warning(note)


class LookThroughCommand(Command):
    """Optional: combined exposure of your holdings."""

    examples = ("anveshi lookthrough statement.xlsx",)

    def add_options(self, parser):
        """See base class."""
        parser.add_argument(
            "positions", help="statement (CSV, Excel, PDF or JSON), or - for CSV or JSON on standard input"
        )
        parser.add_argument("--month", help="YYYY-MM (default: the newest)")
        _add_password(parser)

    def run(self, options):
        """See base class."""
        if options.positions == "-":
            positions = readers.load_positions(sys.stdin.read())
        else:
            reader = readers.StatementReader(options.positions, _password(options))
            positions = reader.read()
            self.tool.notes += reader.notes
        return self.tool.lookthrough(positions, options.month)

    def show(self, result):
        """See base class."""
        self.ui.table(
            "Your combined holdings",
            ["Holding", "Industry", "Weight %", "Held via"],
            [[h["name"], h["industry"], h["weight_pct"], len(h["via"])] for h in result["holdings"][: self.max_rows]],
        )
        _show_not_shown(self.ui, len(result["holdings"]), self.max_rows)
        _show_sectors(self.ui, result["sectors"])
        rows = [
            ["Covered", f"{result['covered_pct']:.2f}% of the value"],
            ["Cash, derivatives and other", f"{result['cash_derivatives_other_pct']:.2f}%"],
        ]
        for fund in result["funds"]:
            rows.append([fund["fund"], f"data of {fund['as_of']}"])
        self.ui.facts("What is in this result", rows)
        for fund in result["funds"]:
            for warning in fund["warnings"]:
                self.ui.warning(f"Check this file: {warning}")
        for fund in result["not_covered"]:
            self.ui.warning(f"Not covered: {fund['fund']}, {fund['weight_pct']:.2f}%")
        for problem in result["problems"]:
            self.ui.warning(f"{problem['fund']}\n{problem['message']}")
        for note in result["notes"]:
            self.ui.info(note)

    def succeeded(self, result):
        """See base class."""
        return not result["problems"]


class ImportCommand(Command):
    """Read a portfolio file that you downloaded."""

    examples = ("anveshi import portfolio.xlsx", "anveshi import ~/Downloads")

    def add_options(self, parser):
        """See base class."""
        parser.add_argument("paths", nargs="+", help="files or folders")

    def run(self, options):
        """See base class."""
        saved, errors = self.tool.import_paths(options.paths)
        return {"saved": saved, "errors": errors}

    def show(self, result):
        """See base class."""
        rows = []
        for fund in result["saved"]:
            status = "ok"
            if fund["warnings"]:
                status = "check"
            rows.append([fund["scheme"], fund["as_of"], fund["holdings"], status])
        if rows:
            self.ui.table("Saved", ["Fund", "Date", "Holdings", "Status"], rows[: self.max_rows])
            _show_not_shown(self.ui, len(rows), self.max_rows)
        for error in result["errors"]:
            self.ui.error(f"Not imported: {error}")

    def succeeded(self, result):
        """See base class."""
        return not result["errors"]


class InitCommand(Command):
    """Check the setup and see optional tools."""

    examples = ("anveshi init",)

    def run(self, options):
        """See base class."""
        del options
        result = core.check_setup(self.tool, core.configured_servers())
        self.tool.notes.clear()  # The result already has these messages.
        return result

    def show(self, result):
        """See base class."""
        self.ui.text("Requirements")
        for check in [*result["requirements"], *result["core"]]:
            message = f"{check['check']}: {check['detail']}"
            if check["ok"]:
                self.ui.info(message)
            else:
                self.ui.warning(message)
        rows = []
        for tool in result["optional"]:
            state = f"not found. Suggestion: {tool['suggestion']}"
            if tool["found"]:
                state = f"found: {', '.join(tool['found'])}"
            rows.append([tool["adds"], state])
        self.ui.facts("Optional tools", rows)
        self.ui.info(result["next_step"])

    def succeeded(self, result):
        """See base class."""
        return result["ready"]


class DoctorCommand(Command):
    """Find out why the tool does not work. This takes some seconds."""

    examples = ("anveshi doctor", "anveshi doctor --offline")
    works_alone = True

    def add_options(self, parser):
        """See base class."""
        parser.add_argument("--offline", action="store_true", help="do not try the websites")

    def run(self, options):
        """See base class."""
        return Doctor(core.Store(options.data), self.ui).run(options.offline)

    def show(self, result):
        """See base class."""
        parts = {}
        advice = []
        for check in result["checks"]:
            rows = parts.setdefault(check["part"], [])
            rows.append([check["check"], check["state"], check["detail"]])
            if check["advice"]:
                advice.append([check["check"], check["advice"]])
        for part, rows in parts.items():
            self.ui.checks(part, rows)
        if advice:
            self._show_advice(advice)
        if result["faults"]:
            self.ui.error(f"Faults: {result['faults']}. Do the steps above, then run anveshi doctor again.")
        else:
            self.ui.info("The tool can work on this computer. To try real funds, run anveshi selftest.")

    def _show_advice(self, advice):
        """Prints the steps without a frame, so that the user can copy a command."""
        self.ui.text("\nWhat to do")
        for number, (check, step) in enumerate(advice, start=1):
            step = step.replace("command: ", "command:\n     ")
            self.ui.text(f"  {number}. {check}: {step}")
        self.ui.text()

    def succeeded(self, result):
        """See base class."""
        return result["faults"] == 0


class UpdateCommand(Command):
    """Get the newest version of this tool. It asks before it installs."""

    examples = ("anveshi update --check", "anveshi update")
    works_alone = True

    def add_options(self, parser):
        """See base class."""
        parser.add_argument("--check", action="store_true", help="only show if there is a newer version")

    def run(self, options):
        """See base class."""
        if core.missing_requirements():
            raise ValueError("A package is missing. Run this command first: anveshi doctor")
        result = core.newest_version(sources.WebClient())
        result["check_only"] = options.check
        result["failed"] = False
        return result

    def show(self, result):
        """See base class."""
        self.ui.facts(
            "Version", [["You have", result["installed"]], ["Newest", result["newest"]], ["Page", result["page"]]]
        )
        if not result["is_newer"]:
            self.ui.info("You have the newest version.")
            return
        if result["changes"]:
            self.ui.text(f"\nWhat is new\n{result['changes']}\n")
        if result["check_only"]:
            self.ui.info("There is a newer version. To install it, run: anveshi update")
        elif core.is_development_copy():
            self.ui.warning("This copy runs from its source code. To update it, run this in its folder: git pull")
        else:
            self._install(result)

    def _install(self, result):
        """Installs the newest version, if the user agrees."""
        version = result["newest"]
        command = core.command_text(core.update_command(version))
        if not self.ui.can_ask() or not self.ui.ask(f"Do you want to install version {version} now?"):
            self.ui.info(f"To install it yourself, run this command:\n{command}")
            return
        if core.update(version):
            self.ui.info(f"Version {version} is installed. If Claude Code is open, start it again.")
            return
        result["failed"] = True
        self.ui.error(f"The update did not work. Read the text above, then run this command:\n{command}")

    def succeeded(self, result):
        """See base class."""
        return not result["failed"]


class UpgradeCommand(UpdateCommand):
    """The same as anveshi update."""

    examples = ("anveshi upgrade --check", "anveshi upgrade")


class EmailCommand(Command):
    """Save your email address for American funds. The SEC asks for it."""

    examples = ("anveshi email you@example.com", "anveshi email", "anveshi email --remove")

    def add_options(self, parser):
        """See base class."""
        parser.add_argument("address", nargs="?", default="", help="your email address")
        parser.add_argument("--remove", action="store_true", help="delete the saved address")

    def run(self, options):
        """See base class."""
        if options.remove:
            self.tool.set_email("")
        elif options.address:
            self.tool.set_email(options.address)
        return {"email": self.tool.store.email()}

    def show(self, result):
        """See base class."""
        rows = [
            ["Saved address", result["email"] or "none"],
            ["Why", "The SEC of the USA asks each program for a contact address"],
            ["Privacy", "Anveshi saves it only on this computer, and sends it only to the SEC"],
        ]
        self.ui.facts("Email address for American funds", rows)


class HelpCommand(Command):
    """Show the commands, or explain one command."""

    examples = ("anveshi help", "anveshi help compare")
    works_alone = True

    def __init__(self, tool=None, look=None, max_rows=25):
        super().__init__(tool, look, max_rows)
        self.groups = {
            "One fund": ("get", "about", "changes", "price"),
            "Several funds": ("compare", "who", "lookthrough", "screen", "web"),
            "Files that you have": ("read", "import"),
            "This tool": ("init", "email", "doctor", "selftest", "update", "upgrade", "help"),
            "For AI assistants": ("mcp",),
        }

    def add_options(self, parser):
        """See base class."""
        parser.add_argument("topic", nargs="?", default="", help="name of a command")

    def run(self, options):
        """See base class."""
        if options.topic and options.topic not in COMMANDS:
            raise ValueError(_unknown_command(options.topic))
        return {"topic": options.topic}

    def show(self, result):
        """See base class."""
        parser = _parser()
        if result["topic"]:
            self._show_one(result["topic"], parser.commands[result["topic"]])
            return
        self.ui.text(f"{_logo(self.ui)} anveshi {anveshi.__version__}")
        self.ui.facts("What you can ask", [[row[0], row[1]] for row in core.QUESTIONS])
        self.ui.facts(
            "Anveshi: Find your fund",
            [
                ["India", "anveshi get India:liquidcase"],
                ["Sweden", "anveshi get Sweden:avanza zero"],
                ["USA", "anveshi get USA:voo"],
                ["Spain", "anveshi get Spain:bestinver bolsa"],
                ["Brazil", "anveshi get Brazil:ishares ibovespa"],
                ["Compare", 'anveshi compare "icici multicap" "parag parikh flexi cap"'],
                ["Full screen", "anveshi"],
                ["In the browser", "anveshi web"],
                ["One command", "anveshi help compare"],
            ],
        )
        for title, names in self.groups.items():
            self.ui.facts(title, [[name, _summary(name)] for name in names])
        self.ui.facts("Options. Put them before the command: anveshi --top 50 get ...", parser.option_rows)
        self.ui.text("The User Guide, a free book with tutorials and all details:")
        self.ui.text(core.USER_GUIDE)

    def _show_one(self, name, parser):
        rows = [["What it does", _summary(name)]]
        label = "Type"
        for example in COMMANDS[name].examples:
            rows.append([label, example])
            label = ""
        self.ui.facts(f"anveshi {name}", rows)
        if parser.option_rows:
            self.ui.facts("What you can add", parser.option_rows)


class SelfTestCommand(Command):
    """Try every part on the live websites and write a report."""

    examples = ("anveshi selftest", 'anveshi selftest "sbi flexicap"')

    def add_options(self, parser):
        """See base class."""
        parser.add_argument("fund", nargs="*", help="other funds to try, in quotation marks")

    def run(self, options):
        """See base class."""
        return SelfTest(self.tool, self.ui).run(options.fund)

    def show(self, result):
        """See base class."""
        self.ui.info(f"The report is in {result['report']}. It does not contain personal data.")

    def succeeded(self, result):
        """See base class."""
        return not result["FAIL"]


# -----------------------------------------------------------------------------
# Full screen
# -----------------------------------------------------------------------------


class FullScreen:
    """The comparison in windows. The user selects a pair or a fund with the keys.

    Each page has a left and a right window. The left one selects, and the right
    one shows the details. A small terminal shows one window at a time.
    """

    def __init__(self, tool, screen, month=""):
        """Prepares an empty screen.

        Args:
            tool: The Anveshi object that answers the questions.
            screen: A `ui.Screen`.
            month: Month as YYYY-MM. If not given, the newest for each fund.
        """
        self.tool = tool
        self.screen = screen
        self.ui = screen.ui
        self.month = month
        self.funds = []  # Portfolios as the fund house published them.
        self.names = {}  # The name that found each fund.
        self.ready = []  # The same portfolios, ready for the comparison.
        self.result = None  # The comparison, if there are two funds or more.
        self.changes = {}  # What each fund manager did. This needs a second file.
        self.page = 0
        self.row = 0  # The selected pair.
        self.column = 1
        self.fund = 0  # The selected fund.
        self.first_line = 0  # The first line that the right window shows.
        self.is_large = False  # True if the right window uses the full width.
        self.is_open = True
        self.pages = ["Overlap", "Industries", "Holdings", "Changes"]
        self.left_windows = [self._overlap_window, self._same_window, self._fund_window, self._fund_window]
        self.right_windows = [self._shared_window, self._industry_window, self._holding_window, self._change_window]

    def run(self, names=()):
        """Shows the screen until the user closes it.

        Args:
            names: Funds to start with.
        """
        if not self.screen.is_possible():
            raise ValueError("The full screen needs a terminal. Use anveshi compare.")
        if len(names) > core.MAX_COMPARED:
            raise ValueError(f"Give at most {core.MAX_COMPARED} funds. Put the name of each fund in quotation marks.")
        if self.month:
            core.check_month(self.month)
        self.screen.open()
        try:
            for name in names:
                self.add(name)
            while self.is_open:
                self.screen.draw(self.lines())  # Again after each key, or if the window has another size.
                self.press(self.screen.key())
        finally:
            self.screen.close()

    # Work.

    def add(self, name=""):
        """Gets a fund and adds it to the comparison. A problem goes to the screen."""
        self.screen.draw(self.ui.facts_lines("Please wait", [["Fund", name], ["Work", "The tool gets the data."]]))
        try:
            fund = self.tool.get(name, self.month)
            ready = self.tool.prepare(fund, self.month)
        except sources.NotFoundError as e:
            self._offer(name, e)
            return
        except sources.UserStepError as e:
            if self._wait_for_file(name, e):
                self.add(name)
            return
        except (sources.RefusedError, ValueError, OSError) as e:
            self._tell(name, str(e))
            return
        if fund["scheme"] in self.names:
            self._tell(name, f"{fund['scheme']} is already on the screen.")
            return
        self.names[fund["scheme"]] = name
        self.funds.append(fund)
        self.ready.append(ready)
        self._compare()
        if self.tool.notes:
            self._tell(fund["scheme"], "\n".join(self.tool.notes))
            self.tool.notes.clear()

    def _offer(self, name, error):
        """Lets the user select one of the funds that agree with a name."""
        if not error.options:
            self._tell(name, str(error))
            return
        choice = self.screen.choose(f"{name}: select one, or go back and give more words", error.options)
        if choice and choice != name:
            self.add(choice)

    def remove(self, name=""):
        """Removes the fund with this official name."""
        for number, fund in enumerate(self.funds):
            if fund["scheme"] == name:
                del self.funds[number]
                del self.ready[number]
                del self.names[name]
                break
        self._compare()

    def _compare(self):
        """Compares the funds again, and selects the pair with the highest overlap."""
        self.first_line = 0
        self.is_large = False
        self.fund = max(0, min(self.fund, len(self.funds) - 1))
        self.result = None
        if len(self.funds) > 1:
            self.result = _with_short_names(core.Comparison(self.ready).result())
            letters = [fund["letter"] for fund in self.result["funds"]]
            first, second = self.result["pairs"][0]["pair"].split(" + ")
            self.row = letters.index(first)
            self.column = letters.index(second)

    def _get_changes(self):
        """Gets the changes of the selected fund."""
        scheme = self.funds[self.fund]["scheme"]
        self.screen.draw(self.ui.facts_lines("Please wait", [["Fund", scheme], ["Work", "The tool gets two months."]]))
        try:
            self.changes[scheme] = self.tool.changes(self.names[scheme], "", self.month)
        except sources.UserStepError as e:
            if self._wait_for_file(scheme, e):
                self._get_changes()
        except (sources.NotFoundError, sources.RefusedError, ValueError, OSError) as e:
            self._tell(scheme, str(e))
        self.tool.notes.clear()

    def _make_document(self):
        """Saves a PDF about the selected pair of funds in the folder for downloads."""
        if len(self.funds) < 2:
            self._tell("PDF", "A document compares two funds. Press a to add one more.")
            return
        schemes = [self.funds[number]["scheme"] for number in sorted([self.row, self.column])]
        rows = [
            ["Funds", " and ".join(schemes)],
            ["Work", "The tool makes the document. The first time can take minutes."],
        ]
        self.screen.draw(self.ui.facts_lines("Please wait", rows))
        try:
            result = self.tool.document([self.names[scheme] for scheme in schemes], self.month)
            path = core.downloads_folder() / result["file"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(result["pdf"])
        except (sources.NotFoundError, sources.UserStepError, sources.RefusedError, ValueError, OSError) as e:
            self._tell("PDF", str(e))
            return
        self._tell("The document is ready", "\n".join([str(path), *self.tool.notes]))
        self.tool.notes.clear()

    def _wait_for_file(self, name, step):
        """Opens the official page and waits for the file. Returns False if the user goes back."""
        rows = [
            ["Reason", step.reason],
            ["Page", step.page or f"The website of {step.amc}"],
            ["Fund", step.scheme],
            ["Download", step.file],
        ]
        title = f"{name}: you must get this file yourself"
        keys = [["Keys", "Enter: open the page and wait for the file   Escape: back"]]
        key = ""
        while key != "enter":
            key = self.screen.wait(self.ui.facts_lines(title, [*rows, *keys]))
            if key in ("escape", "end"):
                return False
        window = web.DownloadWindow(self.tool.store.root)
        wait = core.FileWait(self.tool, step, window.folder)
        place = "Download the file in the window that opened"
        if step.link:
            place = "The download starts by itself. If not, click it in the window that opened"
        if not window.open(step.page, step.link):
            place = f"Anveshi waits for the file in {wait.folder}"
            if step.link or step.page:
                webbrowser.open(step.link or step.page)
        while not wait.look():
            state = [["Now", wait.message or place], ["Keys", "Escape: back"]]
            self.screen.draw(self.ui.facts_lines(title, [*rows, *state]))
            if self.screen.key() in ("escape", "end"):
                return False
        window.close()
        return True

    def _tell(self, title, message):
        """Shows a message until the user presses a key."""
        rows = [["Message", message], ["Keys", "Press a key to continue."]]
        self.screen.wait(self.ui.facts_lines(title, rows))

    # Keys.

    def press(self, key=""):
        """Does what a key means."""
        if key in ("q", "end"):
            self.is_open = False
        elif key == "?":
            self.screen.wait(self._help())
        elif key == "a":
            self._press_add()
        elif not self.funds:
            return  # The other keys need a fund.
        elif key == "d":
            self.remove(self.screen.choose("Remove a fund", list(self.names)))
        elif key == "p":
            self._make_document()
        elif key in ("1", "2", "3", "4"):
            self.page = int(key) - 1
            self.first_line = 0
            self.is_large = False
        else:
            self._press_move(key)

    def _press_move(self, key):
        """Does the keys that move in the windows."""
        if key == "enter":
            self._press_enter()
        elif key == "escape":
            self.is_large = False
        elif key == "page down":
            self.first_line += self._visible_lines()
        elif key == "page up":
            self.first_line = max(0, self.first_line - self._visible_lines())
        elif key in ("up", "down", "left", "right"):
            self._press_arrow(key)

    def _press_add(self):
        if len(self.funds) == core.MAX_COMPARED:
            self._tell("Add a fund", f"The screen has space for {core.MAX_COMPARED} funds. Press d to remove one.")
            return
        name = self.screen.ask("Add a fund", "Name, ISIN or ETF symbol")
        if name:
            self.add(name)

    def _press_enter(self):
        needs_changes = self.page == 3 and self.funds[self.fund]["scheme"] not in self.changes
        if needs_changes:
            self._get_changes()
        else:
            self.is_large = not self.is_large

    def _press_arrow(self, key):
        self.first_line = 0
        last = len(self.funds) - 1
        step = 1
        if key in ("up", "left"):
            step = -1
        if self.page > 1:  # These pages have a list of funds.
            if key in ("up", "down"):
                self.fund = max(0, min(self.fund + step, last))
            return
        row = self.row
        column = self.column
        for _ in range(2):  # Two steps jump over the cell where a fund meets itself.
            if key in ("up", "down"):
                row += step
            else:
                column += step
            if row != column:
                break
        if 0 <= row <= last and 0 <= column <= last:
            self.row = row
            self.column = column

    # Drawing.

    def lines(self):
        """Returns the lines of the whole screen."""
        columns, lines = self.screen.size()
        if columns < 60 or lines < 16:
            return ["Make the window larger.", "It needs 60 columns", "and 16 lines.", "q: quit"]
        body = self._body(columns)[: lines - 2]
        while len(body) < lines - 2:
            body.append("")
        return [self._top_line(columns), *body, self._key_line(columns)]

    def _body(self, columns):
        if not self.funds:
            return self.ui.facts_lines(
                "Anveshi: Find your fund",
                [["Start", "Press a, then type the name of a fund."], ["Help", "Press ?"], ["Stop", "Press q"]],
            )
        left = self.left_windows[self.page]
        right = self.right_windows[self.page]
        if self.is_large:
            return right(columns)
        if columns < 110:  # There is space for one window only.
            return left(columns)
        left_width = min(columns // 2, 70)
        return self.ui.beside(left(left_width), right(columns - left_width - 1))

    def _top_line(self, columns):
        parts = [f" {_logo(self.ui)} {self.ui.paint('anveshi', self.ui.blue)} "]
        for number, page in enumerate(self.pages):
            text = f" {number + 1} {page} "
            if number == self.page:
                text = self.ui.paint(text, "30;48;5;75")  # Black on blue.
            parts.append(text)
        line = " ".join(parts)
        status = f"{len(self.funds)} funds"
        if len(self.funds) == 1:
            status = "1 fund"
        dates = sorted({fund["as_of"] for fund in self.funds})
        if dates:
            status = f"{status} | {_day(dates[-1])}"
        if len(dates) > 1:
            status = f"{status} and older"
        space = columns - self.ui.length(line) - len(status) - 1
        if space < 1:  # The pages are more important than the status.
            return line
        return line + " " * space + self.ui.paint(status, self.ui.green)

    def _key_line(self, columns):
        select = "Arrows: select a pair   Enter: all stocks"
        if self.page == 1:
            select = "Arrows: select a pair   Enter: large window"
        if self.page > 1:
            select = "Arrows: select a fund   Enter: large window"
        if self.is_large:
            select = "Page Up, Page Down: move   Escape: back"
        keys = f" {select}   a: add a fund   d: remove a fund   p: PDF   ?: help   q: quit"
        if len(keys) > columns:
            keys = " Arrows   Enter   Escape   a: add   d: remove   p: PDF   ?: help   q: quit"
        return self.ui.paint(keys, self.ui.grey)

    def _help(self):
        return self.ui.facts_lines(
            "Help",
            [
                ["1, 2, 3, 4", "Go to a page: overlap, industries, holdings, changes."],
                ["Arrows", "Select a pair of funds or one fund on the left."],
                ["Page Up, Page Down", "Move in the list on the right."],
                ["Enter", "Make the right window large, or get the changes."],
                ["Escape", "Go back."],
                ["a, d", "Add or remove a fund."],
                ["p", "Save a PDF that compares the selected pair: performance, risk, cost and holdings."],
                ["q", "Close the screen."],
                ["Same stocks %", "If you put the same amount in each fund, this part of it buys the same stocks."],
                ["In both %", "The smaller of the two weights. All of them together are the overlap."],
                ["New %", "The part of a fund that no other fund here has."],
                ["Same industries", "Different shares can still be the same bet. This shows it."],
                ["Data", anveshi.PERSONAL_USE],
                ["Keys", "Press a key to continue."],
            ],
        )

    def _visible_lines(self):
        """Returns the number of lines that a list can show: without the frame, the headings and the edges."""
        return max(1, self.screen.size()[1] - 5)

    def _list(self, title, headings, rows, width):
        """Returns a window with a part of a long list."""
        visible = self._visible_lines()
        self.first_line = max(0, min(self.first_line, len(rows) - visible))
        part = rows[self.first_line : self.first_line + visible]
        if len(part) < len(rows):
            title = f"{title} ({self.first_line + 1} to {self.first_line + len(part)} of {len(rows)})"
        return self.ui.table_lines(title, headings, part, width=width)

    # Windows on the left.

    def _one_more_fund(self, width):
        return self.ui.facts_lines(
            "Compare", [["Fund", self.funds[0]["scheme"]], ["Next", "Press a to add one more fund."]], width
        )

    def _names(self, width):
        """Returns the short names for a window with one column for each fund."""
        return list(_column_names(self.result, self.ui, width, len(self.funds)).values())

    def _percentages(self, title, field, width):
        names = self._names(width)
        rows = _percentage_rows(self.result, field)
        cell = (self.row, self.column + 1)  # One column comes first: the name of the fund.
        return self.ui.table_lines(title, ["Fund", *names], rows, names, selected=cell, width=width)

    def _overlap_window(self, width):
        if self.result is None:
            return self._one_more_fund(width)
        lines = self._percentages("Same stocks %", "overlap_pct", width)
        headings = ["Fund", "New %", "0% to 100%"]
        lines += self.ui.table_lines(
            "What does each fund add?", headings, _new_rows(self.result, self.ui, 14), width=width
        )
        if self.result["warnings"]:
            rows = [["Warning", warning] for warning in self.result["warnings"]]
            lines += self.ui.facts_lines("Look at this", rows, width)
        return lines

    def _same_window(self, width):
        if self.result is None:
            return self._one_more_fund(width)
        lines = self._percentages("Same industries %", "same_industries_pct", width)
        pair = self._pair()
        lines += self.ui.facts_lines(f"{pair['first']} and {pair['second']}", _pair_facts(self.ui, pair), width)
        names = self._names(width)
        rows = _all_industry_rows(self.result)[:9]
        title = "Why do they overlap? Industry %"
        return lines + self.ui.table_lines(title, ["Industry", *names], rows, names, step=6, width=width)

    def _fund_window(self, width):
        rows = []
        for fund in self.funds:
            rows.append([fund["scheme"], fund["as_of"], len(fund["holdings"])])
        return self.ui.table_lines("Funds", ["Fund", "Date", "Holdings"], rows, selected=(self.fund, 0), width=width)

    # Windows on the right.

    def _pair(self):
        """Returns the selected pair."""
        letters = [fund["letter"] for fund in self.result["funds"]]
        first, second = sorted([self.row, self.column])
        name = f"{letters[first]} + {letters[second]}"
        for pair in self.result["pairs"]:
            if pair["pair"] == name:
                return pair
        raise KeyError(name)

    def _shared_window(self, width):
        if self.result is None:
            return self._holding_window(width)
        pair = self._pair()
        first, second = pair["pair"].split(" + ")
        names = _column_names(self.result, self.ui, width, 2)
        rows = _counted_rows(self.result, first, second)
        title, heading = _counted_title(self.result, pair, len(rows), names)
        return self._list(title, [heading, f"{names[first]} %", f"{names[second]} %", "In both %"], rows, width)

    def _industry_window(self, width):
        if self.result is None:
            return self._holding_window(width)
        first, second = self._pair()["pair"].split(" + ")
        names = _column_names(self.result, self.ui, width, 4)
        rows = _industry_rows(self.result, first, second)
        headings = ["Industry", f"{names[first]} %", f"{names[second]} %"]
        headings += [f"Largest in {names[first]}", f"Largest in {names[second]}"]
        return self._list(f"{names[first]} and {names[second]}: {len(rows)} shared industries", headings, rows, width)

    def _holding_window(self, width):
        fund = self.funds[self.fund]
        rows = [[holding["name"], holding["industry"], holding["weight_pct"]] for holding in fund["holdings"]]
        return self._list(fund["scheme"], ["Holding", "Industry", "Weight %"], rows, width)

    def _change_window(self, width):
        scheme = self.funds[self.fund]["scheme"]
        if scheme not in self.changes:
            rows = [["Next", "Press Enter to see what the fund manager bought and sold. This gets one more month."]]
            return self.ui.facts_lines(scheme, rows, width)
        result = self.changes[scheme]
        title = f"{result['from']} to {result['to']}"
        return self._list(title, ["What", "Holding", "Weight %", "Quantity %"], _change_rows(result), width)


# -----------------------------------------------------------------------------
# Doctor
# -----------------------------------------------------------------------------


class Doctor:
    """Finds out why the tool does not work on this computer.

    It changes nothing, and it works if a package is missing. Each check has a
    state: OK, NOTE (the tool works, but look at this) or FAULT.
    """

    def __init__(self, store, look):
        self.store = store
        self.ui = look
        self.part = ""
        self.checks = []

    def run(self, is_offline=False):
        """Does all checks.

        Args:
            is_offline: True to leave out the websites.

        Returns:
            A dict with version, faults (how many) and checks.
        """
        self._check_program()
        self._check_data()
        self._check_terminal()
        if not is_offline:
            self._check_websites()
        self._check_claude()
        faults = [check for check in self.checks if check["state"] == "FAULT"]
        return {"version": anveshi.__version__, "faults": len(faults), "checks": self.checks}

    def _add(self, check, state, detail, advice=""):
        self.checks.append({
            "part": self.part,
            "check": check,
            "state": state,
            "detail": _without_user_name(detail),
            "advice": advice,
        })

    def _check_program(self):
        self.part = "Program"
        self._add("Anveshi", "OK", f"{anveshi.__version__} in {pathlib.Path(anveshi.__file__).parent}")
        self._check_command()
        self._add("Python", "OK", f"{platform.python_version()} on {platform.system()} {platform.release()}")
        working = []
        broken = []
        for row in core.check_requirements():
            name = row["check"]
            if name in ("Python", "Claude Code"):
                continue
            problem = ""
            if row["ok"]:
                problem = core.problem_with_package(name)
            if row["ok"] and not problem:
                working.append(f"{name} {core.installed_version(name)}")
            elif row["required"]:
                broken.append(row["package"])
                self._add(name, "FAULT", problem or row["detail"])
            else:
                self._add(name, "NOTE", problem or row["detail"], self._install_advice([row["package"]]))
        if broken:
            self._add("Packages", "FAULT", f"{len(broken)} do not work", self._install_advice(broken))
        else:
            self._add("Packages", "OK", ", ".join(working))

    def _install_advice(self, packages):
        """Returns the command that installs packages again, also if they are broken."""
        command = [sys.executable, "-m", "pip", "install", "--force-reinstall", *packages]
        return f"Run this command: {core.command_text(command)}"

    def _check_command(self):
        """Finds out which copy starts if the user types `anveshi`."""
        found = shutil.which("anveshi")
        steps = (
            "Do the installation again, then open a new terminal: https://github.com/pavankubair/anveshi#installation"
        )
        if found is None:
            self._add("Command", "NOTE", "The terminal does not find anveshi.", steps)
            return
        real = pathlib.Path(found).resolve()
        this = pathlib.Path(sys.argv[0]).resolve().with_suffix("")  # Windows adds .exe to only one of the two.
        if real.parent == pathlib.Path(sys.executable).parent.resolve() or real.with_suffix("") == this:
            self._add("Command", "OK", found)
        else:
            self._add("Command", "NOTE", f"The terminal starts another copy: {real}", steps)

    def _check_data(self):
        self.part = "Saved data"
        problem = self.store.problem()
        if problem:
            advice = "Give yourself permission for this folder, or select another one: anveshi --data FOLDER ..."
            self._add("Folder", "FAULT", problem, advice)
            return
        self._add("Folder", "OK", str(self.store.root))
        folder = self.store.root
        while not folder.exists():
            folder = folder.parent
        free = shutil.disk_usage(folder).free // 1_000_000
        if free < 200:
            self._add("Disk", "FAULT", f"{free} MB free", "Delete files that you do not need. 200 MB is sufficient.")
        else:
            self._add("Disk", "OK", f"{free:,} MB free")
        files = self.store.check_files()
        months = ", ".join(files["months"][:4]) or "nothing yet"
        self._add("Portfolios", "OK", f"{files['portfolios']} saved ({months})")
        damaged = files["damaged"]
        if damaged:
            advice = f"Delete this file. The tool gets it again when you ask: {damaged[0]}"
            self._add("Damaged files", "NOTE", f"{len(damaged)}, for example {damaged[0]}", advice)
        saved = self.store.read_list()
        if saved["date"]:
            self._add("List of funds", "OK", f"{len(saved['schemes'])} funds, from {saved['date']}")
        else:
            self._add("List of funds", "OK", "not saved yet. The tool gets it with your first question.")

    def _check_terminal(self):
        self.part = "Terminal"
        if not ui.Screen(self.ui).is_possible():
            self._add("Full screen", "NOTE", "not possible here: this is a file or a pipe")
            return
        columns, lines = ui.Screen(self.ui).size()
        detail = f"{columns} columns and {lines} lines"
        if columns < 60 or lines < 16:
            self._add("Full screen", "NOTE", f"{detail}: too small", "Make the window larger: 110 columns.")
        elif columns < 110:
            advice = "For two windows next to each other, make the terminal 110 columns wide."
            self._add("Full screen", "NOTE", f"{detail}: one window at a time", advice)
        else:
            self._add("Full screen", "OK", f"{detail}: two windows")
        if self.ui.can_draw():
            self._add("Frames", "OK", "╭─╮ ███ ░░░")
        else:
            advice = "Run this command before anveshi: export LANG=C.UTF-8"
            if os.name == "nt":
                advice = 'Run this command before anveshi: $env:PYTHONUTF8 = "1"'
            self._add("Frames", "NOTE", "The terminal does not use UTF-8, so frames have + and -.", advice)
        if self.ui.paint("x", self.ui.green) == "x":
            advice = "Run this command: unset NO_COLOR"
            if os.name == "nt":
                advice = "Run this command: Remove-Item Env:NO_COLOR"
            self._add("Colours", "NOTE", "off, because NO_COLOR is set", advice)
        else:
            self._add("Colours", "OK", "on")

    def _check_websites(self):
        """Reads robots.txt of each website: a small file that shows if the site answers and what it permits."""
        self.part = "Websites"
        if not core.installed_version("requests"):
            self._add("All", "NOTE", "not checked, because the package requests is missing")
            return
        self.ui.info(f"The tool tries {len(sources.WEBSITES)} websites. This takes some seconds.")
        client = sources.WebClient()
        client.email = self.store.email()
        failed = []
        for name, address in sources.WEBSITES.items():
            try:
                is_allowed = client.is_allowed(address)
            except sources.EmailNeededError:
                advice = "Only for American funds. Run this command: anveshi email you@example.com"
                self._add(name, "NOTE", "not checked, because the SEC needs your email address", advice)
                continue
            except sources.RefusedError as e:
                failed.append([name, str(e)])
                continue
            if is_allowed:
                self._add(name, "OK", "answers, and its robots.txt permits the tool")
            else:
                advice = "Use the manual download. If you ask for a fund, the tool shows the steps."
                self._add(name, "NOTE", "answers, but does not permit automatic downloads", advice)
        if len(failed) == len(sources.WEBSITES):
            self._add("All", "FAULT", f"No website answers. {failed[0][1]}", self._web_advice(failed[0][1]))
            return
        for name, problem in failed:
            state = "NOTE"
            if name == "AMFI, list of funds":  # Without this list, the tool does not know the names.
                state = "FAULT"
            self._add(name, state, problem, self._web_advice(problem))

    def _web_advice(self, problem):
        """Returns what the user can do about a website that does not answer."""
        if "ProxyError" in problem:
            return "Your computer uses a proxy that refuses this. Look at the setting HTTPS_PROXY."
        if "SSLError" in problem:
            return "The secure connection failed. Check the date and time of your computer."
        if "Timeout" in problem:
            return "The website is slow or blocks this connection. Try again later, or without a VPN."
        return "Check your internet connection. If other websites open, try again later."

    def _check_claude(self):
        self.part = "Claude Code (optional)"
        if shutil.which("claude") is None:
            self._add("Claude Code", "OK", "not found. You need it only to use Anveshi in a chat with Claude.")
            return
        if any("anveshi" in name.lower() for name in core.configured_servers()):
            self._add("Claude Code", "OK", "found, and it knows Anveshi")
        else:
            program = shutil.which("anveshi") or "anveshi"
            command = core.command_text(["claude", "mcp", "add", "--scope", "user", "anveshi", "--", program, "mcp"])
            advice = f"Run this command: {command}"
            self._add("Claude Code", "NOTE", "found, but it does not know Anveshi", advice)


# -----------------------------------------------------------------------------
# Self-test
# -----------------------------------------------------------------------------


class SelfTest:
    """Tries every part of the tool and writes a report.

    The report has fund names, results and technical details. It does not have
    personal data, so a user can attach it to a bug report.
    """

    def __init__(self, tool, look):
        self.tool = tool
        self.ui = look
        self.lines = []
        self.report = pathlib.Path("anveshi-report.txt")
        self.nav_fund = "Nippon India Large Cap Fund"
        self.changes_fund = "Parag Parikh Flexi Cap Fund"
        # One fund for each way to get a file.
        self.funds = (
            "HDFC Flexi Cap Fund",
            "ICICI Prudential Multicap Fund",
            "Invesco India Smallcap Fund",
            "Motilal Oswal Midcap Fund",
            "quant Infrastructure Fund",
            "Nippon India Large Cap Fund",
            "Parag Parikh Flexi Cap Fund",
            "JM Flexicap Fund",
            "SBI Large Cap Fund",
            "LIQUIDCASE",
            "HSBC Large Cap Fund",
        )
        self.counts = {"PASS": 0, "FAIL": 0, "MANUAL": 0}

    def run(self, more_funds=()):
        """Runs all tests. One fault does not stop the others.

        Args:
            more_funds: Funds to try in addition to the usual ones.

        Returns:
            The number of tests by result, and the path of the report.
        """
        self._start()
        self._test("AMFI scheme list", self._scheme_list)
        for name in (*self.funds, *more_funds):
            self._test(f"Holdings, {name}", self._holdings, name)
        self._test(f"Changes, {self.changes_fund}", self._changes, self.changes_fund)
        for name in (self.nav_fund, f"{self.changes_fund} direct", *more_funds):
            self._test(f"About, {name}", self._about, name)
        self._test("Overlap and industries", self._compare)
        self._test("ETF by its symbol, NIFTYBEES", self._symbol)
        self._test("Returns from NAV history", self._nav_returns)
        self._test("ETF price, NIFTYBEES", self._price, "NIFTYBEES")
        self._test("Share price, INE090A01021", self._price, "INE090A01021")
        self._test("BSE price file", self._bse_prices)
        self._test("NSE splits and bonus issues", self._corporate_actions)
        self._test("Sweden, Avanza Zero", self._holdings, "Avanza Zero")
        self._test("USA by its symbol, VOO", self._holdings, "usa: voo")
        self._test("USA and Sweden, overlap", self._two_countries)
        self._test("Spain, Bestinver Bolsa", self._holdings, "Spain:bestinver bolsa")
        self._test("Brazil, iShares Ibovespa", self._holdings, "Brazil:ishares ibovespa")
        self._test("PDF, two Indian funds", self._document, "ICICI Prudential Large Cap Fund", self.changes_fund)
        self._test("PDF, Sweden and USA", self._document, "Sweden:avanza usa", "USA:voo")
        self._test("PDF, Spain and Brazil", self._document, "Spain:bestinver bolsa", "Brazil:ishares ibovespa")
        counts = ", ".join(f"{k} {v}" for k, v in self.counts.items())
        self._write(f"{counts} (MANUAL: the website does not permit automatic downloads)")
        self.report.write_text("\n".join(self.lines) + "\n", "utf-8")
        return {**self.counts, "report": str(self.report.resolve())}

    def _start(self):
        self._write(
            f"Anveshi {anveshi.__version__} self-test, {self.tool.today},"
            f" Python {platform.python_version()}, {sys.platform}"
        )
        self._write("This takes a few minutes, because the tool waits between requests.")
        for check in Doctor(self.tool.store, self.ui).run(is_offline=True)["checks"]:
            self.lines.append(f"[{check['state']:6}] {check['part']}, {check['check']}: {check['detail']}")

    def _write(self, line, show=None):
        (show or self.ui.info)(line)
        self.lines.append(line)

    def _test(self, label, test, *values):
        """Runs one test and writes its result.

        Args:
            label: Name of the test in the report.
            test: Returns a short result, or raises an error.
            *values: Passed to the test.
        """
        self.tool.notes.clear()
        start = time.monotonic()
        state = "FAIL"
        try:
            detail = test(*values)
            state = "PASS"
        except sources.UserStepError as e:
            detail = e.reason
            # A refusal by the website is a correct answer, not a fault.
            if sources.is_manual(e.amc) or "permit" in e.reason:
                state = "MANUAL"
        except sources.EmailNeededError:
            detail = "American funds need your email address: anveshi email you@example.com"
            state = "MANUAL"
        except sources.NotFoundError as e:
            detail = f"{e} Options: {'; '.join(e.options[:5]) or 'none'}"
        except Exception as e:  # The report must show every fault.
            detail = f"{type(e).__name__}: {e}"
        self.counts[state] += 1
        show = {"PASS": self.ui.info, "MANUAL": self.ui.warning, "FAIL": self.ui.error}[state]
        seconds = time.monotonic() - start
        self._write(f"[{state:6}] {label}: {detail} ({seconds:.0f} s)", show)
        for note in self.tool.notes:
            self._write(f"         note: {note}")

    def _scheme_list(self):
        count = len(self.tool.registry().schemes)
        if count < 1000:
            raise ValueError(f"only {count} schemes")
        return f"{count} schemes"

    def _holdings(self, name):
        found = self.tool.get(name)
        detail = f"{len(found['holdings'])} holdings, {found['as_of']}"
        if found["warnings"]:
            detail += f", CHECK: {'; '.join(found['warnings'])}"
            # These lines show what the tool did not understand.
            rest = [f"{item['name'][:40]} {item['weight_pct']} ({item['kind']})" for item in found["other"][:12]]
            detail += f". Not in the holdings: {found['residual_pct']}% = {'; '.join(rest) or 'no lines'}"
        return detail

    def _changes(self, name):
        result = self.tool.changes(name)
        lists = ("new", "exited", "added", "cut", "possible_split_or_bonus")
        counts = ", ".join(f"{len(result[x])} {x}" for x in lists)
        return f"{result['from']} to {result['to']}: {counts}"

    def _about(self, name):
        found = self.tool.about(name)
        missing = []
        for field in ("aum_crore", "benchmark", "risk"):
            if not found[field]:
                missing.append(field)
        details = []
        for plan in found["plans"]:
            for field in ("expense_ratio_pct", "returns_pct"):
                if not plan[field]:
                    missing.append(f"{field} of {plan['plan']}")
            details.append(
                f"{plan['plan']} NAV {plan['nav']}, expense {plan['expense_ratio_pct']}%, {plan['returns_pct']}"
            )
        plans = "; ".join(details)
        if missing:
            raise ValueError(f"missing: {', '.join(missing)}; found: {plans}")
        return f"size ₹{found['aum_crore']:,.0f} crore, {found['benchmark']}, {found['risk']}; {plans}"

    def _compare(self):
        result = self.tool.compare(["ICICI Prudential Multicap Fund", "Motilal Oswal Midcap Fund"])
        pair = result["pairs"][0]
        return (
            f"{pair['overlap_pct']}% in {pair['shared_count']} shared holdings,"
            f" same industries {pair['same_industries_pct']}%"
        )

    def _two_countries(self):
        pair = self.tool.compare(["usa: voo", "Avanza USA"])["pairs"][0]
        if pair["overlap_pct"] < 30:
            raise ValueError(f"only {pair['overlap_pct']}% overlap of two funds with American shares")
        return f"{pair['overlap_pct']}%, same industries {pair['same_industries_pct']}%"

    def _document(self, first, second):
        result = self.tool.document([first, second], tell=self.ui.info)
        if "Annualised Performance" not in result["sections"]:
            raise ValueError(f"no performance; found: {', '.join(result['sections'])}")
        return f"{len(result['pdf']) // 1000} kB, {', '.join(result['sections'])}"

    def _symbol(self):
        return self.tool.find("NIFTYBEES").name

    def _nav_returns(self):
        scheme = self.tool.find(self.nav_fund)
        facts = sources.AmfiFacts(self.tool.client, scheme, self.tool.today, self.tool.notes)
        plans = [p for p in scheme.plans if p["option"] == "Growth"]
        returns = facts.returns_from_navs(None, plans)
        if len(returns) < 2:
            raise ValueError(f"returns for {len(returns)} plans, not 2")
        return str(returns)

    def _price(self, name):
        quote = self.tool.price(name)
        return f"{quote['exchange']} {quote['symbol']} ₹{quote['close']} on {quote['date']}"

    def _bse_prices(self):
        count = len(self.tool.exchange.prices("BSE"))
        if count == 0:
            raise ValueError(self.tool.exchange.problem)
        return f"{count} prices"

    def _corporate_actions(self):
        exchange = self.tool.exchange
        exchange.problem = ""  # Forget the problems of the tests before this one.
        exchange.actions_read = 0
        # NSE has some splits and bonus issues each month. None at all means that the tool misread the files.
        actions = exchange.actions(self.tool.today - datetime.timedelta(days=30), self.tool.today)
        if exchange.problem and not actions:
            raise ValueError(exchange.problem)
        if not actions:
            raise ValueError(f"no split or bonus issue in {exchange.actions_read} lines of NSE's files")
        count = sum(len(items) for items in actions.values())
        return f"{count} splits and bonus issues in the last 30 days"


# -----------------------------------------------------------------------------
# Start
# -----------------------------------------------------------------------------


# What the user types, and the class that does it.
COMMANDS = {
    "get": GetCommand,
    "about": AboutCommand,
    "price": PriceCommand,
    "changes": ChangesCommand,
    "compare": CompareCommand,
    "who": WhoCommand,
    "screen": ScreenCommand,
    "web": WebCommand,
    "read": ReadCommand,
    "lookthrough": LookThroughCommand,
    "import": ImportCommand,
    "init": InitCommand,
    "doctor": DoctorCommand,
    "selftest": SelfTestCommand,
    "update": UpdateCommand,
    "upgrade": UpgradeCommand,
    "email": EmailCommand,
    "help": HelpCommand,
    "mcp": McpCommand,
}


def _summary(name):
    """Returns the first line of the docstring of a command."""
    return COMMANDS[name].__doc__.splitlines()[0]


def _unknown_command(word):
    """Returns a message for a word that is not a command."""
    similar = difflib.get_close_matches(word.lower(), COMMANDS, 1, 0.6)
    if similar:
        return f"There is no command “{word}”. Did you mean: anveshi {similar[0]}?"
    return f"There is no command “{word}”. To ask about a fund, put “get” before its name."


def _without_user_name(text):
    """Returns a text that the user can share: ~ in place of the home folder."""
    return text.replace(str(pathlib.Path.home()), "~")


def _add_fund(parser, help_text):
    parser.add_argument("fund", nargs="+", help=help_text)


def _add_password(parser):
    parser.add_argument("--ask-password", action="store_true", help="ask for the password of a PDF")


def _password(options):
    """Asks for a password. It is not an option, because shells save those."""
    if options.ask_password:
        return getpass.getpass("PDF password: ")
    return ""


def _show_sectors(look, sectors):
    if not sectors:
        look.text("Industries: the source does not give them for this fund.")
        return
    rows = [[s["industry"], s["weight_pct"], look.bar(s["weight_pct"])] for s in sectors[:10]]
    look.table("Industries", ["Industry", "Weight %", "0% to 100%"], rows)


def _percentage_rows(result, field):
    """Returns one line and one column for each fund, with the percentage of the pair where they cross.

    Args:
        result: See `core.Comparison.result`.
        field: The percentage of a pair, for example overlap_pct.
    """
    percent_of = {}
    for pair in result["pairs"]:
        first, second = pair["pair"].split(" + ")
        percent_of[first, second] = pair[field]
        percent_of[second, first] = pair[field]
    rows = []
    for fund in result["funds"]:
        row = [fund["scheme"]]
        for other in result["funds"]:
            percent = percent_of.get((fund["letter"], other["letter"]))
            if percent is None:  # The fund itself, or a fund without shares.
                row.append("-")
            else:
                row.append(f"{percent:.1f}")
        rows.append(row)
    return rows


def _with_short_names(result):
    """Returns a comparison with short names of funds, for the windows of the full screen."""
    funds = [{**fund, "scheme": core.short_name(fund["scheme"])} for fund in result["funds"]]
    pairs = []
    for pair in result["pairs"]:
        pairs.append({**pair, "first": core.short_name(pair["first"]), "second": core.short_name(pair["second"])})
    return {**result, "funds": funds, "pairs": pairs}


def _short_names(result):
    """Returns the short name of each fund, by its letter."""
    return {fund["letter"]: fund["short_name"] for fund in result["funds"]}


def _column_names(result, look, width, columns):
    """Returns the short names, cut so that they fit in the headings of a table.

    Args:
        result: See `core.Comparison.result`.
        look: The `ui.UI` that shows the table.
        width: Number of characters in the frame.
        columns: How many columns have a name in the heading.
    """
    names = _short_names(result)
    longest = max(6, min(18, (width - 24) // columns - 4))
    for letter, name in names.items():
        names[letter] = look.cut(name, longest)
    if len(set(names.values())) < len(names):  # For example, two long names with the same start.
        for number, letter in enumerate(names, start=1):
            names[letter] = f"Fund {number}"
    return names


def _pair_facts(look, pair):
    """Returns two bars: the same stocks, and the same industries."""
    rows = [["Same stocks", f"{look.bar(pair['overlap_pct'], 30)} {pair['overlap_pct']:.0f}%"]]
    same = pair["same_industries_pct"]
    if same is None:
        rows.append(["Same industries", "not known: no shares, or no industries given"])
    else:
        rows.append(["Same industries", f"{look.bar(same, 30)} {same:.0f}%"])
    return rows


def _counted_title(result, pair, count, names):
    """Returns the title and the first heading of the shared holdings of a pair.

    They say "stock" if all are shares. A bond or a fund is not a stock.
    """
    first, second = pair["pair"].split(" + ")
    word = "stock"
    for holding in result["shared"]:
        weights = holding["weights_pct"]
        if first in weights and second in weights and holding["type"] != "equity":
            word = "holding"
    many = f"{word}s"
    if count == 1:
        many = word
    return f"{names[first]} and {names[second]}: {count} shared {many}", word.capitalize()


def _all_industry_rows(result):
    """Returns the weight of each industry in each fund, largest first."""
    rows = []
    for industry in result["industries"]:
        row = [industry["industry"]]
        for fund in result["funds"]:
            weight = industry["weights_pct"].get(fund["letter"])
            if weight is not None:
                weight = f"{weight:.1f}"
            row.append(weight)
        rows.append(row)
    return rows


def _new_rows(result, look, length=20):
    """Returns the new part of each fund, largest first."""
    rows = []
    for fund in sorted(result["funds"], key=lambda fund: -fund["new_pct"]):
        rows.append([fund["scheme"], f"{fund['new_pct']:.1f}", look.bar(fund["new_pct"], length)])
    return rows


def _counted_rows(result, first, second):
    """Returns the shared holdings of one pair. The last column adds up to the overlap."""
    rows = []
    for holding in result["shared"]:
        weights = holding["weights_pct"]
        if first in weights and second in weights:
            counted = max(0.0, min(weights[first], weights[second]))
            rows.append([holding["name"], float(weights[first]), float(weights[second]), counted])
    rows.sort(key=lambda row: -row[3])
    return rows


def _industry_rows(result, first, second):
    """Returns the industries that both funds of a pair have, most important first."""
    rows = []
    for industry in result["industries"]:
        weights = industry["weights_pct"]
        if first in weights and second in weights:
            rows.append([
                industry["industry"],
                f"{weights[first]:.1f}",
                f"{weights[second]:.1f}",
                core.short_name(industry["largest"][first]),
                core.short_name(industry["largest"][second]),
            ])
    rows.sort(key=lambda row: -min(float(row[1]), float(row[2])))
    return rows


def _with_country(fund):
    """Returns the name of a fund, and its country if that is not India."""
    if fund["country"] == core.INDIA:
        return fund["scheme"]
    return f"{fund['scheme']} ({fund['country']})"


def _what_changed(fund):
    """Returns what the manager did with the shares of one company, for example "+12.0%"."""
    if fund["change"] in ("added", "cut"):
        return f"{fund['quantity_change_pct']:+.1f}%"
    words = {
        "new": "New",
        "same": "Same",
        "possible_split_or_bonus": "Split or bonus?",
        "quantity_unknown": "Not known",
    }
    return words.get(fund["change"], "-")


def _not_searched(result):
    """Returns one line about the funds that the tool did not search."""
    missing = result["not_searched"]
    parts = []
    if missing["fund_houses"]:
        parts.append(f"{missing['funds_of_these_houses']} funds of {len(missing['fund_houses'])} fund houses in India")
    if result["missing"]:
        parts.append(f"other funds of the fund houses below: {len(result['missing'])}")
    if not missing["has_list"]:
        parts.append("not known for India, because AMFI's list of funds is not available")
    for place in result["coverage"]:
        if place["country"] != core.INDIA and place["all"] and place["all"] > place["searched"]:
            parts.append(f"{place['all'] - place['searched']} funds of {place['place']}")
    for country in missing["countries"]:
        parts.append(f"all funds of {country}")
    return "; ".join(parts) or "nothing: all funds in the official lists were searched"


def _logo(look):
    """Returns the logo for a terminal: an A without its bar, and a yellow point. The picture is icon.png."""
    if not look.can_draw():
        return "A."
    return look.paint("Λ", "1;97") + look.paint("•", "38;5;220")


def _day(date):
    """Returns 2026-08-31 as 31 Aug 2026."""
    day = datetime.date.fromisoformat(date)
    return f"{day.day} {day.strftime('%b %Y')}"


def _change_rows(result):
    """Returns what the fund manager did, one line for each holding."""
    names = {
        "new": "New",
        "exited": "Exited",
        "added": "Added",
        "cut": "Cut",
        "possible_split_or_bonus": "Split or bonus?",
    }
    rows = []
    for field, name in names.items():
        for holding in result[field]:
            rows.append([name, holding["name"], holding["weight_pct"], holding.get("quantity_change_pct")])
    return rows


def _show_not_shown(look, total, max_rows):
    """Tells the user that the list is longer than the table."""
    if total > max_rows:
        look.info(f"{total - max_rows} more. To see all of them, put --top {total} before the command.")


class _Parser(argparse.ArgumentParser):
    """Gives errors and help the same look as all other results.

    Attributes:
        option_rows: Name and explanation of each option, for `anveshi help`.
        commands: The parser of each command. Only the main parser has them.
    """

    def __init__(self, *args, **kwargs):
        self.option_rows = []
        self.commands = {}
        super().__init__(*args, **kwargs)

    def add_argument(self, *names, **settings):
        """See base class."""
        name = names[-1]  # The long name, for example --help.
        takes_value = settings.get("action") in (None, "append")
        if name.startswith("-") and takes_value:
            name = f"{name} {settings.get('metavar') or name.strip('-').upper()}"
        if name != "--help":
            self.option_rows.append([name, settings.get("help", "")])
        return super().add_argument(*names, **settings)

    def print_help(self, file=None):
        """Shows the same as `anveshi help`."""
        del file
        words = self.prog.split()
        topic = ""
        if len(words) > 1:
            topic = words[1]
        HelpCommand(None, ui.UI()).show({"topic": topic})

    def error(self, message=""):
        """See base class."""
        unknown = re.search(r"argument COMMAND: invalid choice: '(.*?)'", message)
        if unknown:
            message = _unknown_command(unknown[1])
        else:
            message = f"{message[0].upper()}{message[1:]}."
        words = self.prog.split()
        help_command = " ".join([words[0], "help", *words[1:]])
        ui.UI().error(f"{message} For help: {help_command}")
        self.exit(2)


def _positive(value):
    if not value.isdecimal() or int(value) < 1:
        raise argparse.ArgumentTypeError("give a number from 1")
    return int(value)


def _parser():
    parser = _Parser(prog="anveshi", description=(anveshi.__doc__ or "").splitlines()[0])
    parser.add_argument("--version", action="version", version=anveshi.__version__, help="show the version")
    parser.add_argument("--data", help="data folder (default: $ANVESHI_DATA or ~/.anveshi)")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--top", type=_positive, default=25, help="rows to print (default: 25)")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    for name, command in COMMANDS.items():
        subparser = commands.add_parser(name, help=_summary(name))
        command().add_options(subparser)
        parser.commands[name] = subparser
    return parser


def _options(arguments, look):
    """Reads the words after `anveshi`. Without a command, the full screen starts."""
    if arguments is None:
        arguments = sys.argv[1:]
    parser = _parser()
    options = parser.parse_args(arguments)
    if options.command:
        return options
    if not ui.Screen(look).is_possible():
        parser.error("give a command, for example: anveshi get icici prudential multicap")
    return parser.parse_args([*arguments, "screen"])


def _install(missing, look):
    """Shows what is missing, and installs it if the user agrees.

    Returns:
        True if nothing is missing after that.
    """
    for row in missing:
        look.error(f"{row['check']}: {row['detail']}")
    command = core.install_command(missing)
    if not command:  # For example, Python is too old. pip cannot change that.
        return False
    command_text = core.command_text(command)
    if not look.can_ask() or not look.ask("Do you want to install what is missing now?"):
        look.info(f"To install it yourself, run this command:\n{command_text}")
        return False
    if core.install(missing):
        look.info("The installation is complete.")
        return True
    look.error(f"The installation did not work. Read the text above, then run this command:\n{command_text}")
    return False


def _json(result, look):
    """Returns the result as JSON. If the stream does not have all characters, JSON can write them as numbers."""
    return json.dumps(result, indent=1, ensure_ascii=not look.can_draw())


def _run_alone(command, options, look):
    """Runs a command that must work if packages are missing."""
    result = command.run(options)
    if options.json:
        look.text(_json(result, look))
    else:
        command.show(result)
    if command.succeeded(result):
        return 0
    return 1


def _result_of(command, options, look):
    """Runs a command. If it needs something that only the user can give, asks for it, and runs the command again.

    Returns:
        The result, or None if the user does not want to continue.
    """
    while True:
        try:
            return command.run(options)
        except sources.EmailNeededError as e:
            if not look.can_ask():
                raise
            look.warning(str(e))
            if not _ask_email(command.tool, look):
                return None
        except (sources.UserStepError, sources.SeveralStepsError) as e:
            if not look.can_ask():
                raise
            look.warning(str(e))
            step = e
            if isinstance(e, sources.SeveralStepsError):
                step = e.steps[0]  # The others come after this one.
            if not _get_file(command.tool, look, step):
                return None


def _ask_email(tool, look):
    tool.set_email(look.ask_text("Your email address, or only Enter to stop:"))
    return tool.client.email != ""


def _get_file(tool, look, step):
    """Opens the official page, and waits until the user has the file. Returns False if the user does not want this."""
    question = "Or do you want Anveshi to open this page, wait for the file and read it?"
    if step.link:
        question = "Or do you want to download the file now? Anveshi opens this address for you, and reads the file."
    if not look.ask(question):
        return False
    window = web.DownloadWindow(tool.store.root)
    wait = core.FileWait(tool, step, window.folder)
    if window.open(step.page, step.link):
        look.info("Anveshi opened the official page in its own window. A file from there comes directly to Anveshi.")
    else:
        if step.link or step.page:
            webbrowser.open(step.link or step.page)
        look.info(f"Anveshi waits for the file in {wait.folder}.")
    if step.link:
        look.info(f"The download starts by itself. If not, download {step.file}.")
    else:
        look.info(f"Download {step.file}. The fund is {step.scheme}.")
    look.info("To stop, press Ctrl and C.")
    message = ""
    end = time.monotonic() + MINUTES_TO_WAIT * 60
    while time.monotonic() < end:
        if wait.look():
            look.info("Anveshi has the file.")
            window.close()
            return True
        if wait.message != message:
            message = wait.message
            look.warning(message)
        time.sleep(1)
    look.warning("There was no file, so Anveshi stopped. Give the command again when you are ready.")
    return False


def _run(options, look):
    if COMMANDS[options.command].works_alone:
        return _run_alone(COMMANDS[options.command](None, look, options.top), options, look)
    missing = core.missing_requirements()
    if missing and not _install(missing, look):
        return 1
    tool = core.Anveshi(core.Store(options.data))
    command = COMMANDS[options.command](tool, look, options.top)
    result = _result_of(command, options, look)
    if result is None:  # The user stopped it.
        return 1
    if options.json:
        answer = {**result, "tool_notes": tool.notes, "use": anveshi.PERSONAL_USE}
        look.text(_json(answer, look))
    else:
        command.show(result)
        for note in tool.notes:
            look.warning(note)
        question = options.command
        if "code" in result:  # The command compare made a document.
            question = "document"
        questions = core.other_questions(question)
        if questions:
            look.facts("You can also ask", questions)
        look.text(f"\n{anveshi.PERSONAL_USE}")
    if command.succeeded(result):
        return 0
    return 1


def main(arguments=None):
    """Runs the command.

    Args:
        arguments: The words after `anveshi`. If not given, those of the shell.

    Returns:
        0 if the command did its work, 1 if not, and 130 if the user stopped it.
    """
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")  # Some terminals do not have "₹".
    look = ui.UI()
    options = _options(arguments, look)
    try:
        return _run(options, look)
    except BrokenPipeError:  # For example, `anveshi get NAME | head`.
        sys.stderr.close()
        return 0
    except sources.NotFoundError as e:
        if e.options:
            choices = "".join(f"\n- {name}" for name in e.options)
            look.warning(f"{e}{choices}")
        else:
            look.error(str(e))
    except (sources.UserStepError, sources.EmailNeededError) as e:
        look.warning(str(e))
    except (ValueError, OSError, sources.RefusedError) as e:
        look.error(str(e))
    except (KeyboardInterrupt, EOFError):
        look.warning("You stopped the command.")
        return 130
    except Exception as e:  # A fault in the tool. The user cannot use a traceback, but we need the place.
        place = traceback.extract_tb(e.__traceback__)[-1]
        look.error(
            f"The tool has a fault. Report this text: {type(e).__name__}: {e}"
            f" ({pathlib.Path(place.filename).name}, line {place.lineno})"
        )
    return 1


if __name__ == "__main__":
    sys.exit(main())
