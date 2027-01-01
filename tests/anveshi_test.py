# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""Tests of Anveshi. They do not use the internet or files of others."""

import ast
import asyncio
import base64
import contextlib
import datetime
import http.server
import inspect
import io
import itertools
import json
import os
import pathlib
import plistlib
import queue
import re
import select
import shlex
import struct
import subprocess
import sys
import threading
import time
import types
import urllib.parse
import zipfile

import openpyxl
import pytest
import requests

import anveshi
from anveshi import cli
from anveshi import core
from anveshi import document
from anveshi import readers
from anveshi import regulators
from anveshi import sources
from anveshi import ui
from anveshi import web

# -----------------------------------------------------------------------------
# Made-up files and websites. They copy real layouts, never real files.
# -----------------------------------------------------------------------------


# No test can reach the internet: all web requests go to an address that never answers. Programs that a test starts get
# the same settings.
for setting in ("HTTPS_PROXY", "https_proxy"):
    os.environ[setting] = "http://127.0.0.1:9"

BANK, AUTO, SOFT, TINY = ("INE000A01019", "INE000B01017", "INE000C01015", "INE000D01013")
ETF = "INF000X01011"
TODAY = datetime.date(2026, 12, 26)


def book(*sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for i, rows in enumerate(sheets):
        ws = wb.create_sheet(f"S{i}")
        for r in rows:
            ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def sheet(name="Example Flexi Cap Fund", when="August 31, 2026", lines=(), scale=1, cash=10, qty=100):
    lines = lines or ((BANK, "Example Bank Ltd", "Banks", 50), (AUTO, "Example Auto Ltd", "Automobiles", 40))
    total = sum(x[3] for x in lines)
    return [
        ["EXAMPLE MUTUAL FUND"],
        [f"{name} (An open ended scheme)"],
        [f"Monthly Portfolio Statement as on {when}"],
        [
            "Code",
            "Name of the Instrument",
            "ISIN",
            "Industry / Rating",
            "Quantity",
            "Market/Fair Value (Rs. in Lakhs)",
            "% to Net Assets",
        ],
        [None, "Equity & Equity related"],
        *[["X", n, i, ind, qty * w, w * 10, w / scale] for i, n, ind, w in lines],
        [None, "Sub Total", None, None, None, total * 10, total / scale],
        [None, "TREPS", None, None, None, cash * 10, cash / scale],
        [None, "GRAND TOTAL", None, None, None, (total + cash) * 10, (total + cash) / scale],
        [None, "Derivative annexure", BANK, None, 5, 5, 99],
    ]


def weights(p):
    return {h["isin"]: h["weight_pct"] for h in p["holdings"]}


def zipped(name, body):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(name, body)
    return b.getvalue()


class Web:
    """A pretend internet: address prefix -> bytes, text or JSON. Anything else refuses."""

    def __init__(self, pages):
        self.pages, self.asked, self.email = pages, [], ""

    def request(self, method, url, **kw):
        self.asked.append(url)
        for k, v in self.pages.items():
            if url.startswith(k):
                return type(
                    "R", (), {"content": v if isinstance(v, bytes) else b"", "text": v if isinstance(v, str) else ""}
                )
        raise sources.RefusedError("the website refused the request")

    def json(self, method, url, **kw):
        self.asked.append(url)
        for k, v in self.pages.items():
            if url.startswith(k):
                return v
        raise sources.RefusedError("the website refused the request")


NAV = """Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date

Open Ended Schemes(Equity Scheme - Flexi Cap Fund)

HDFC Mutual Fund

1;INF179K01UT0;-;HDFC Flexi Cap Fund;Direct Plan;Growth Option;1;24-Dec-2026
2;INF179K01001;-;HDFC Flexi Cap Fund;Regular Plan;Growth Option;1;24-Dec-2026
3;INF179K01002;-;HDFC Mid Cap Fund;Direct Plan;Growth Option;1;24-Dec-2026

ICICI Prudential Mutual Fund

4;INF109K014O9;-;ICICI Prudential Multicap Fund - Direct Plan - Growth;;;1;24-Dec-2026

Nippon India Mutual Fund

5;INF204K01XI3;-;Nippon India Large Cap Fund;Direct Plan;Growth;1;24-Dec-2026
6;INF204K01XX2;-;Nippon India Large & Mid Cap Fund;Direct Plan;Growth;1;24-Dec-2026

JM Financial Mutual Fund

7;INF192K01CC7;-;JM Flexi Cap Fund;Direct Plan;Growth;1;24-Dec-2026

PPFAS Mutual Fund

8;INF879O01027;-;Parag Parikh Flexi Cap Fund;Direct Plan;Growth;1;24-Dec-2026
"""


NIPPON_NAV = """Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date

Open Ended Schemes(Equity Scheme - Large Cap Fund)

Nippon India Mutual Fund

1;INF204K01562;-;Nippon India Large Cap Fund;Regular Plan;Growth Option;94.0000;24-Dec-2026
2;INF204K01XI3;-;Nippon India Large Cap Fund;Direct Plan;Growth Option;110.2500;24-Dec-2026
3;INF204K01XG7;INF204K01XH5;Nippon India Large Cap Fund;Direct Plan;IDCW Option;43.9438;24-Dec-2026

Open Ended Schemes(Other Scheme - Other  ETFs)

Nippon India Mutual Fund

4;INF204KB14I2;-;Nippon India ETF Nifty 50 BeES;;;280.0000;24-Dec-2026
"""


def hdfc_web(month="November", when="November 30, 2026"):
    files = [
        {"title": f"Monthly HDFC {n} Fund - 30 {month} 2026", "file": {"url": f"https://files.hdfcfund.com/{i}.xlsx"}}
        for i, n in enumerate(["Mid Cap", "Flexi Cap"])
    ]
    return Web({
        sources.NAV_FILE: NAV,
        "https://cms.hdfcfund.com": {"data": {"files": files}},
        "https://files.hdfcfund.com/1.xlsx": book(sheet("HDFC Flexi Cap Fund", when)),
    })


def tool(tmp_path, web):
    return core.Anveshi(core.Store(tmp_path / "data"), web, TODAY)


UDIFF = (
    "TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,FinInstrmNm,ClsPric,LastPric,PrvsClsgPric\n"
)


def nse_web():
    prices = UDIFF + (
        "2026-12-24,,CM,NSE,STK,1,INF204KB14I2,NIFTYBEES,EQ,NIFTY BEES,281.40,281.40,280.00\n"
        f"2026-12-24,,CM,NSE,STK,2,{BANK},EXBANK,EQ,EXAMPLE BANK,100,100,0\n"
        f"2026-12-24,,CM,NSE,STK,2,{BANK},EXBANK,BL,EXAMPLE BANK,90,90,0\n"
    )
    actions = (
        "SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE\n"
        "EQ,EXBANK,Example,12/11/2026,,,12/11/2026,,,BONUS 1:1\nEQ,EXBANK,Example,,,,13/11/2026,,,DIVIDEND RS 2\n"
    )
    return Web({
        f"{sources.NSE}/content/cm/BhavCopy_NSE_CM_0_0_0_20261224": zipped("x.csv", prices),
        f"{sources.NSE}/archives/equities/bhavcopy/pr/PR061126": zipped("bc06112026.csv", actions),
    })


def test_the_tests_do_not_use_the_internet():
    with pytest.raises(sources.RefusedError, match="could not be reached"):
        sources.WebClient().request("GET", "https://www.example.com/")


@pytest.fixture
def f(tmp_path):
    """Anveshi without internet, with three saved funds."""
    f = tool(tmp_path, Web({}))
    f.fund_list = sources.SchemeRegistry([
        sources.Scheme(n, "Example Mutual Fund", None, [i])
        for n, i in (
            ("Example Flexi Cap Fund", "INF000A01011"),
            ("Example Large Cap Fund", "INF000B01019"),
            ("Example Fund of Funds", "INF000C01017"),
            ("Example Unlisted Fund", "INF000D01015"),
        )
    ])
    f.import_bytes(
        "a.xlsx",
        book(
            sheet(when="November 30, 2026"),
            sheet(
                "Example Large Cap Fund", "November 30, 2026", ((BANK, "Bank", "Banks", 30), (SOFT, "Soft", "IT", 60))
            ),
            sheet("Example Fund of Funds", "November 30, 2026", ((ETF, "Example Flexi Cap Fund", None, 90),)),
        ),
    )
    return f


# -----------------------------------------------------------------------------
# Sweden and the USA
# -----------------------------------------------------------------------------

APPLE, VOLVO, NOTE = "US0378331005", "SE0000115446", "SE0000000001"
FI_PAGE = "https://www.fi.se/sv/vara-register/fondinnehav/fondinnehav-per-kvartal/"
FI_FILE = "https://www.fi.se/FondInnehavLista/download?filnamn=Fondinnehav_"


def fi_fund(number, name, isin, rows, size=1000, date="2026-09-30"):
    """A file in the layout of FI. Each row: group, name, ISIN, amount, value, industry code."""
    items = ""
    for group, title, code, amount, value, sector in rows:
        field = "Nominellt_belopp" if title == "A bond" else "Antal"
        items += (
            f"<FinansielltInstrument><Tillgångsslag_enligt_LVF_5_kap>{group}</Tillgångsslag_enligt_LVF_5_kap>"
            f"<Instrumentnamn>{title}</Instrumentnamn><ISIN-kod_instrument>{code}</ISIN-kod_instrument>"
            f"<{field}>{amount}</{field}><Marknadsvärde_instrument>{value}</Marknadsvärde_instrument>"
            f"<Bransch><Branschkod_instrument>{sector}</Branschkod_instrument></Bransch></FinansielltInstrument>"
        )
    body = (
        '<VärdepappersfondInnehav xmlns="http://schemas.fi.se/x">'
        f"<Rapportinformation><Kvartalsslut>{date}</Kvartalsslut></Rapportinformation>"
        "<Bolagsinformation><Fondbolag_namn>Test AB</Fondbolag_namn></Bolagsinformation>"
        f"<Fondinformation><Fond_institutnummer>{number}</Fond_institutnummer><Fond_ISIN-kod>{isin}</Fond_ISIN-kod>"
        f"<Fond_namn>{name}</Fond_namn><Förvaltningsavgift><UtanAndelsklasser><Förvaltningsavgift_fast>0.4"
        "</Förvaltningsavgift_fast></UtanAndelsklasser></Förvaltningsavgift>"
        f"<Fondförmögenhet>{size}</Fondförmögenhet><Likvida_medel>50</Likvida_medel>"
        f"<FinansiellaInstrument>{items}</FinansiellaInstrument></Fondinformation><Fondinformation /></VärdepappersfondInnehav>"
    )
    return f"Test AB\\{name}_{number}_VPFO_2026Q3_x.xml", body


def fi_zip(*funds):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, body in funds:
            z.writestr(name, body)
    return data.getvalue()


SHARE = "ÖverlåtbartVärdepapper"
SWEDISH = (
    (SHARE, "Volvo", VOLVO, 10, 300, "20"),
    (SHARE, "Volvo", VOLVO, 5, 100, "20"),  # On loan.
    (SHARE, "Apple", APPLE, 1, 200, "45"),
    (SHARE, "A bond", NOTE, 100, 100, "0"),
    ("DerivatinstrumentSamtTeknikerOchInstrument", "Future", "", 1, 0, ""),
)
Q3 = fi_zip(
    fi_fund("60001", "Test Sverige", "SE0000000019", SWEDISH),
    fi_fund("60002", "Test Closed", "SE0000000027", (), size=0),
)
Q2 = fi_zip(fi_fund("60001", "Test Sverige", "", ((SHARE, "Volvo", VOLVO, 5, 900, "20"),), date="2026-06-30"))

NPORT = """<edgarSubmission xmlns="http://www.sec.gov/edgar/nport"><formData><genInfo><seriesName>BIG FUND</seriesName>
<seriesId>S000000002</seriesId><repPdEnd>2026-12-31</repPdEnd><repPdDate>2026-09-30</repPdDate></genInfo><invstOrSecs>
<invstOrSec><name>Apple Inc</name><title>Apple Inc</title><cusip>037833100</cusip><identifiers><isin value="US0378331005"/>
</identifiers><balance>2</balance><valUSD>60</valUSD><pctVal>60.0</pctVal><assetCat>EC</assetCat>
<issuerCat>CORP</issuerCat><invCountry>US</invCountry></invstOrSec>
<invstOrSec><name>Microsoft Corp</name><title>N/A</title><cusip>594918104</cusip><identifiers/><balance>1</balance>
<valUSD>30</valUSD><pctVal>30.0</pctVal><assetCat>EC</assetCat><issuerCat>CORP</issuerCat><invCountry>US</invCountry></invstOrSec>
<invstOrSec><name>Cash Fund</name><title>Cash Fund</title><cusip>000000000</cusip><identifiers/><pctVal>8.0</pctVal>
<assetCat>STIV</assetCat><issuerCat>RF</issuerCat><invCountry>US</invCountry></invstOrSec>
<invstOrSec><name>Secret</name><title>Secret</title><identifiers/><pctVal>2.0</pctVal><assetCat>EC</assetCat>
<invCountry>KY</invCountry></invstOrSec></invstOrSecs></formData></edgarSubmission>"""

SEC_NAMES = """Reporting File Number,CIK Number,Entity Name,Entity Org Type,Series ID,Series Name,Class ID,Class Name,Class Ticker
811-1,0000000036,BIG TRUST,30,S000000001,Growth Fund,C000000001,Investor,GROWX
811-1,0000000036,BIG TRUST,30,S000000002,Big 500 Index Fund,C000000002,ETF Shares,
811-2,0000000037,OTHER TRUST,30,S000000003,Growth Fund,C000000003,Investor,
"""
SEC_INDEX = """Description:           Master Index of EDGAR Dissemination Feed

CIK|Company Name|Form Type|Date Filed|Filename
--------------------------------------------------------------------------------
36|BIG TRUST|N-CEN|2026-12-01|edgar/data/36/0000000036-26-000009.txt
36|BIG TRUST|NPORT-P/A|2026-12-20|edgar/data/36/0000000036-26-000008.txt
36|BIG TRUST|NPORT-P|2026-11-26|edgar/data/36/0000000036-26-000002.txt
36|BIG TRUST|NPORT-P|2026-11-27|edgar/data/36/0000000036-26-000003.txt
"""
SEC_INDEX_BEFORE = "36|BIG TRUST|NPORT-P|2026-08-27|edgar/data/36/0000000036-26-000001.txt\n"
SEC_FILES = "https://www.sec.gov/Archives/edgar/data/36"
SEC = {
    "https://www.sec.gov/files/investment": SEC_NAMES.encode(),
    "https://www.sec.gov/files/company_tickers_mf.json": {"data": [[36, "S000000002", "C000000002", "BIG"]]},
    "https://www.sec.gov/Archives/edgar/full-index/2026/QTR4/master.idx": SEC_INDEX.encode(),
    "https://www.sec.gov/Archives/edgar/full-index/2026/QTR3/master.idx": SEC_INDEX_BEFORE.encode(),
    "https://www.sec.gov/Archives/edgar/full-index/2026/QTR2/master.idx": b"",
    f"{SEC_FILES}/000000003626000003/0000000036-26-000003-index-headers": "&lt;PERIOD&gt;20260930 &lt;SERIES-ID&gt;S000000001",
    f"{SEC_FILES}/000000003626000002/0000000036-26-000002-index-headers": "<PERIOD>20260930\n<SERIES-ID>S000000002\n",
    f"{SEC_FILES}/000000003626000001/0000000036-26-000001-index-headers": "<PERIOD>20260630\n<SERIES-ID>S000000002\n",
    f"{SEC_FILES}/000000003626000002/primary_doc.xml": NPORT.encode(),
    f"{SEC_FILES}/000000003626000001/primary_doc.xml": NPORT.replace("2026-09-30", "2026-06-30").encode(),
}
FI = {
    f"{FI_FILE}2026Q3": Q3,
    f"{FI_FILE}2026Q2": Q2,
    FI_PAGE: '<a href="/FondInnehavLista/download?filnamn=Fondinnehav_2026Q3_2026-12-03 13.39.zip">a</a>'
    '<a href="/FondInnehavLista/download?filnamn=Fondinnehav_2026Q2_2026-11-12 13.02.zip">b</a>',
}


@pytest.fixture
def world(f):
    """The three saved funds of India, and pretend websites of FI and the SEC."""

    class Site(Web):
        def request(self, method, url, **kw):
            host = urllib.parse.urlparse(url).hostname
            if host == "www.sec.gov" and not self.email:
                raise sources.EmailNeededError()
            answer = super().request(method, url, **kw)
            answer.url = url
            return answer

        def json(self, method, url, **kw):
            if not self.email:
                raise sources.EmailNeededError()
            return super().json(method, url, **kw)

    f.client = Site({**SEC, **FI})
    f.set_email("someone@example.com")
    for country in f.countries:
        country.client = f.client
    return f


def test_a_swedish_fund(world):
    p = world.get("test sverige")
    assert p["as_of"] == "2026-09-30" and p["country"] == "Sweden" and p["amc"] == "Test AB"
    assert weights(p) == {VOLVO: 40, APPLE: 20, NOTE: 10} and p["residual_pct"] == 30
    assert {h["name"]: h["type"] for h in p["holdings"]} == {"Volvo": "equity", "Apple": "equity", "A bond": "debt"}
    assert p["holdings"][0]["industry"] == "Industrials" and p["source"] == "Finansinspektionen (FI), 2026-09-30"
    assert world.get("SE0000000019")["scheme"] == world.get("Sweden: sverige")["scheme"] == "Test Sverige"
    facts = dict(world.about("test sverige")["facts"])
    assert facts["Fee"] == "0.4% each year" and facts["ISIN"] == "SE0000000019"
    with pytest.raises(sources.NotFoundError):
        world.find("sweden: closed")


def test_changes_of_a_swedish_fund_use_the_quarter_before(world):
    result = world.changes("test sverige")
    assert (result["from"], result["to"]) == ("2026-06-30", "2026-09-30")
    assert [h["isin"] for h in result["new"]] == [APPLE, NOTE]
    with pytest.raises(ValueError, match="one for each quarter"):
        world.get("test sverige", "2026-08")


def test_the_user_can_bring_the_swedish_file(f):
    saved = f.import_bytes("69d6-Fondinnehav_2026Q3_2026-12-03_13.39.zip", Q3)  # The website refuses here.
    assert [fund["scheme"] for fund in saved] == ["Test Sverige"]
    assert f.get("test sverige")["as_of"] == "2026-09-30"
    with pytest.raises(readers.ParseError):
        f.import_bytes("Fondinnehav_2026Q3.zip", b"text")


def test_an_american_fund(world):
    p = world.get("big")
    assert p["scheme"] == "Big 500 Index Fund" and p["as_of"] == "2026-09-30" and p["country"] == "USA"
    assert weights(p) == {APPLE: 60, "US5949181045": 30}  # The second ISIN comes from the CUSIP.
    assert [h["name"] for h in p["holdings"]] == ["Apple Inc", "Microsoft Corp"]
    assert p["holdings"][0]["industry"] == "Information technology"  # From the Swedish files.
    assert [row["kind"] for row in p["other"]] == ["cash", "unidentified"] and "no ISIN" in p["warnings"][0]
    asked = len(world.client.asked)
    assert world.get("big")["scheme"] == p["scheme"]  # The saved portfolio.
    assert len(world.client.asked) == asked
    assert dict(world.about("big")["facts"])["Symbols"] == "BIG"


def test_american_funds_with_the_same_name_show_the_trust(world):
    with pytest.raises(sources.NotFoundError) as e:
        world.find("usa: growth fund")
    assert e.value.options == ["Growth Fund (BIG TRUST) (USA)", "Growth Fund (OTHER TRUST) (USA)"]
    with pytest.raises(sources.NotFoundError) as e:
        world.find("trust fund")
    assert e.value.options == ["Growth Fund (BIG TRUST) (USA)", "Growth Fund (OTHER TRUST) (USA)"]
    assert world.find(e.value.options[1]).code == "0000000037/S000000003"


def test_real_values_of_an_american_document():
    """The first holdings of the Vanguard 500 Index Fund, 30 September 2026, as the SEC publishes them."""
    rows = ""
    for name, cusip, isin, weight in (
        ("AFLAC INC", "001055102", "US0010551028", "0.075605110248"),
        ("AES CORP", "00130H105", "US00130H1059", "0.016118184223"),
    ):
        rows += (
            f"<invstOrSec><title>{name}</title><cusip>{cusip}</cusip><identifiers><other value='{isin}'/></identifiers>"
            f"<balance>1.00000000</balance><valUSD>2.0</valUSD><pctVal>{weight}</pctVal><assetCat>EC</assetCat>"
            "<issuerCat>CORP</issuerCat><invCountry>US</invCountry></invstOrSec>"
        )
    head = (
        "<genInfo><seriesName>X</seriesName><repPdEnd>2026-12-31</repPdEnd><repPdDate>2026-09-30</repPdDate></genInfo>"
    )
    p = regulators.SecRegulator(None, None).read_portfolio(
        f"<a xmlns='http://www.sec.gov/edgar/nport'>{head}{rows}</a>".encode()
    )
    assert p["as_of"] == "2026-09-30"  # And not the end of the fiscal year.
    assert weights(p) == {"US0010551028": 0.075605, "US00130H1059": 0.016118}  # ISINs made from the CUSIPs.


def test_symbols_work_without_the_file_with_names(world):
    del world.client.pages["https://www.sec.gov/files/investment"]
    p = world.get("usa: big")
    assert p["scheme"] == "BIG" and weights(p)[APPLE] == 60


def test_an_older_american_portfolio(world):
    assert world.get("usa:big", "2026-06")["as_of"] == "2026-06-30"
    result = world.changes("usa:big")
    assert (result["from"], result["to"]) == ("2026-06-30", "2026-09-30")
    with pytest.raises(ValueError, match="one for each quarter"):
        world.get("usa:big", "2026-08")


@pytest.mark.parametrize(
    "today, month, quarters",
    [
        ("2026-12-28", "", ["2026Q4", "2026Q3", "2026Q2"]),
        ("2027-01-02", "", ["2027Q1", "2026Q4", "2026Q3"]),
        ("2026-12-28", "2026-09", ["2026Q4", "2026Q3", "2026Q2"]),
        ("2026-12-28", "2026-10", ["2026Q4", "2026Q3"]),
        ("2026-12-28", "2025-12", ["2026Q1", "2025Q4", "2025Q3"]),
        ("2026-12-28", "2027-12", []),
    ],
)
def test_the_quarters_in_which_the_sec_can_have_a_portfolio(today, month, quarters):
    assert regulators.SecRegulator(None, None, datetime.date.fromisoformat(today))._quarters(month) == quarters


def test_the_index_of_the_sec(world):
    country = world.countries[1]
    assert country._documents("2026Q4") == {"36": ["0000000036-26-000003", "0000000036-26-000002"]}
    asked = len(world.client.asked)
    country._documents("2026Q4")
    country.today = datetime.date(2027, 5, 1)
    country._documents("2026Q4")  # Saved in the same quarter, so later documents can be missing.
    assert len(world.client.asked) == asked + 1
    country.today = datetime.date(2028, 5, 1)
    country._documents("2026Q4")  # Complete.
    assert len(world.client.asked) == asked + 1

    def no_index(method, url):
        raise sources.RefusedError("www.sec.gov does not have this file (HTTP 404)")

    world.client.request = no_index
    assert country._documents("2028Q2") == {}  # The first days of a quarter.


def test_only_the_sec_gets_the_email_address(monkeypatch):
    sent = []

    def send(self, method, url, **kwargs):
        sent.append((url, kwargs.get("headers")))
        return types.SimpleNamespace(status_code=404, ok=False, url=url)

    monkeypatch.setattr(requests.Session, "request", send)
    client = sources.WebClient(delay=0)
    with pytest.raises(sources.EmailNeededError):
        client.request("GET", "https://www.sec.gov/files/x")
    assert sent == []  # Not one question without an address.
    client.email = "someone@example.com"
    for url in ("https://www.sec.gov/files/x", "https://www.fi.se/x", "https://www.sec.gov.example.com/x"):
        with pytest.raises(sources.RefusedError):
            client.request("GET", url)
    for url, headers in sent:
        if url.startswith("https://www.sec.gov/"):
            assert headers == {"User-Agent": "anveshi someone@example.com"}
        else:
            assert headers is None
    assert "@" not in client.session.headers["User-Agent"]


def test_american_funds_need_an_email_address(world):
    world.set_email("")
    for name in ("usa:big", "Big (USA)"):
        with pytest.raises(sources.EmailNeededError, match="anveshi email"):
            world.get(name)
    with pytest.raises(sources.NotFoundError, match="write the country before the name, for example USA:voo"):
        world.get("big")
    assert world.get("test sverige")["country"] == "Sweden"
    for wrong in ("me", "me@x", "a b@example.com", "me@example.com\nX: y", "me@example.com\r\n"[:-1] + "Z"):
        with pytest.raises(ValueError, match="not an email address"):
            world.set_email(wrong)
    world.set_email(" me@example.com ")
    assert world.store.email() == "me@example.com" and world.get("usa:big")["scheme"] == "Big 500 Index Fund"


def test_the_terminal_asks_for_the_address_one_time(world, monkeypatch, capsys):
    world.set_email("")
    asked = []
    monkeypatch.setattr(core, "Anveshi", lambda store: world)
    monkeypatch.setattr(ui.UI, "ask_text", lambda self, question: asked.append(question) or "me@example.com")
    command = ["--data", str(world.store.root), "get", "usa:big"]
    monkeypatch.setattr(ui.UI, "can_ask", lambda self: False)
    assert cli.main(command) == 1 and "anveshi email" in capsys.readouterr().err  # A script never waits.
    monkeypatch.setattr(ui.UI, "can_ask", lambda self: True)
    assert cli.main(command) == 0 and "Big 500 Index Fund" in capsys.readouterr().out
    assert cli.main(command) == 0 and len(asked) == 1
    assert cli.main([*command[:2], "email"]) == 0 and "me@example.com" in capsys.readouterr().out
    assert cli.main([*command[:2], "email", "--remove"]) == 0 and world.store.email() == ""


def test_the_page_asks_for_the_address(world):
    world.set_email("")
    app = web.WebApp(world)
    status, answer = app.answer("fund", {"name": "usa:big"})
    assert status == 409 and answer["needs_email"]
    assert app.answer("email", {"address": ""})[0] == app.answer("email", {"address": "me"})[0] == 400
    assert app.answer("email", {"address": "me@example.com"})[0] == 200
    assert app.answer("fund", {"name": "usa:big"})[1]["scheme"] == "Big 500 Index Fund"


def test_the_user_sees_why_a_list_is_missing(f):
    f.set_email("someone@example.com")
    with pytest.raises(sources.NotFoundError, match=r"The list of funds, USA, is not available \(the website refused"):
        f.find("usa: voo")
    with pytest.raises(sources.NotFoundError, match="voo.*The list of funds, USA.*The list of funds, Sweden"):
        f.find("voo")


def test_american_names_must_agree_exactly(world):
    names = ["S&P 500 ETF", "S&P 500 Growth ETF", "Quality Dividend", "Quality", "Growth Fund (A)", "Growth Fund (B)"]
    funds = [sources.Scheme(name, "Trust", country="USA", code=f"1/{name}") for name in names]
    registry = sources.SchemeRegistry(funds, False)
    assert [registry.find(name).name for name in names] == names
    for number, name in enumerate(names):
        world.store.save({
            "scheme": name,
            "as_of": "2026-09-30",
            "country": "USA",
            "holdings": [],
            "residual_pct": number,
            "warnings": [],
        })
    assert [world.store.find(name)["residual_pct"] for name in names] == list(range(6))
    assert world.store.find("S&P 500") is None and world.store.find("Growth Fund") is None


def test_india_comes_first(world):
    assert world.find("example flexi").country == ""
    assert world.client.asked == []  # No question to other countries.


def test_one_list_for_all_countries(world):
    world.fund_list.schemes.append(sources.Scheme("Example Big Index Fund", "Example Mutual Fund"))
    assert world.find("big index").country == ""  # India has exactly one, so this is not a question.
    world.fund_list.schemes.append(sources.Scheme("Other Big Index Fund", "Example Mutual Fund"))
    with pytest.raises(sources.NotFoundError, match="More than one") as e:
        world.find("index")
    names = ["Other Big Index Fund (India)", "Example Big Index Fund (India)", "Big 500 Index Fund (USA)"]
    assert e.value.options == names
    assert [world.find(name).country for name in names] == ["", "", "USA"]


@pytest.mark.parametrize(
    "name, country",
    [
        ("USA:big", "USA"),
        ("usa: big", "USA"),
        ("Sweden:test sverige", "Sweden"),
        ("Sweden: Test Sverige", "Sweden"),
        ("India:example flexi", ""),
        ("INDIA: Example Flexi Cap Fund", ""),
    ],
)
def test_the_country_before_the_name(world, name, country):
    assert world.find(name).country == country


@pytest.mark.parametrize(
    "first, second",
    [
        ("india:example large", "sweden:test sverige"),
        ("India:example large", "usa:big"),
        ("SWEDEN:test sverige", "USA:big"),
    ],
)
def test_compare_with_the_country_before_each_name(world, first, second):
    pair = world.compare([first, second])["pairs"][0]
    turned = world.compare([second, first])["pairs"][0]
    assert pair["overlap_pct"] == turned["overlap_pct"]


def share(name, isin, pct, quantity=100, kind="equity"):
    return {"name": name, "isin": isin, "weight_pct": pct, "quantity": quantity, "type": kind, "industry": None}


def saved(scheme, as_of, *holdings, **more):
    return {
        "scheme": scheme,
        "as_of": as_of,
        "holdings": list(holdings),
        "residual_pct": 0,
        "warnings": [],
        "other": [],
        **more,
    }


REL, REL_NEW, REL_BOND, REL_US = "INE002A01018", "INE002A01026", "INE002A08534", "US7595091023"


@pytest.fixture
def owners(f):
    """Saved funds of two fund houses, a list with a third fund house, and no internet."""
    names = ("One", "Two", "Three", "Four", "Five", "Six", "Seven")
    schemes = [sources.Scheme(f"SBI {name} Fund", "SBI Mutual Fund") for name in (*names, "Unsaved")]
    schemes.append(sources.Scheme("DSP Old Fund", "DSP Mutual Fund"))
    schemes += [sources.Scheme("Axis A Fund", "Axis Mutual Fund"), sources.Scheme("Axis B Fund", "Axis Mutual Fund")]
    f.fund_list = sources.SchemeRegistry(schemes)
    for file in list(f.store.root.glob("20*/*.json")):
        file.unlink()
    old, new = "2026-10-31", "2026-11-30"
    limited = "Reliance Industries Limited"
    for portfolio in (
        saved("SBI One Fund", old, share(limited, REL, 5, 100)),
        saved("SBI One Fund", new, share("Reliance Industries Ltd.", REL, 6, 112), share("Tiny", "INE999A01018", 1)),
        saved("SBI Two Fund", old, share(limited, REL, 5, 100)),
        saved("SBI Two Fund", new, share("Tiny", "INE999A01018", 1)),
        saved("SBI Three Fund", old, share("Tiny", "INE999A01018", 1)),
        saved(
            "SBI Three Fund",
            new,
            share(limited, REL, 2),
            share(limited, REL_NEW, 1.5),
            share("Tiny", "INE999A01018", 1),
        ),
        saved("SBI Four Fund", new, share("8% Reliance Industries Limited 2028", REL_BOND, 9, kind="debt")),
        saved("SBI Five Fund", new, share("SBI One Fund", "INF000A01011", 95, kind="fund")),
        saved("SBI Six Fund", new, share(limited, REL, 9), share("Tata Consultancy Services Ltd.", "INE467B01029", 1)),
        saved("SBI Seven Fund", new, share(limited, REL, 1), share("Larsen & Toubro Ltd.", "INE018A01030", 1)),
        saved("DSP Old Fund", "2026-05-31", share(limited, REL, 4), share("Reliance Inc", REL_US, 0.1)),
    ):
        f.store.save(portfolio)
    return f


def test_who_owns_a_company(owners):
    result = owners.who("reliance")
    assert result["company"] == "Reliance Industries Limited" and result["isins"] == [REL, REL_NEW]
    assert result["others"] == ["Reliance Inc"]
    found = [
        (fund["scheme"], fund["weight_pct"], fund["change"], fund.get("quantity_change_pct"))
        for fund in result["funds"]
    ]
    assert found == [
        ("SBI Six Fund", 9, None, None),
        ("SBI One Fund", 6, "added", 12.0),
        ("DSP Old Fund", 4, None, None),
        ("SBI Three Fund", 3.5, "new", None),
        ("SBI Seven Fund", 1, None, None),
    ]
    assert [(fund["scheme"], fund["old_weight_pct"]) for fund in result["sold"]] == [("SBI Two Fund", 5)]
    assert result["bonds_only"] == 1 and result["funds_of_funds"] == 1


def test_who_says_what_was_not_searched(owners):
    result = owners.who("reliance")
    assert result["searched_count"] == len(result["searched"]) == 8
    places = [(row["place"], row["searched"], row["all"], row["owners"]) for row in result["coverage"]]
    assert places == [("SBI Mutual Fund", 7, 8, 4), ("DSP Mutual Fund", 1, 1, 1)]
    assert result["missing"] == ["SBI Unsaved Fund"]
    assert result["not_searched"] == {
        "fund_houses": ["Axis Mutual Fund"],
        "funds_of_these_houses": 2,
        "countries": ["Sweden", "USA", "Spain", "Brazil"],
        "has_list": True,
    }
    assert "old" in result["warnings"][0] and "DSP" in result["warnings"][0] and "SBI" not in result["warnings"][0]
    owners.fund_list = sources.SchemeRegistry([])
    assert owners.who("reliance")["not_searched"]["has_list"] is False


@pytest.mark.parametrize(
    "text, name",
    [
        (REL.lower(), "Reliance Industries Limited"),
        ("INE002A01099", "Reliance Industries Limited"),
        ("Reliance Industries", "Reliance Industries Limited"),
        ("reliance inc", "Reliance Inc"),
        ("TCS", "Tata Consultancy Services Ltd."),
        ("tataconsultancyservices", "Tata Consultancy Services Ltd."),
        ("l&t", "Larsen & Toubro Ltd."),
        ("india:tcs", "Tata Consultancy Services Ltd."),
    ],
)
def test_who_finds_the_company(owners, text, name):
    assert owners.who(text)["company"] == name


@pytest.mark.parametrize(
    "text, options", [("relianc", True), ("lt", False), ("zzz", False), ("&", False), ("ltd", False)]
)
def test_who_does_not_find_a_company(owners, text, options):
    with pytest.raises(sources.NotFoundError) as e:
        owners.who(text)
    assert "8 funds that the tool searched (SBI Mutual Fund, DSP Mutual Fund)" in str(e.value)
    assert ("Reliance Industries Limited" in e.value.options) == options


def test_who_does_not_guess_between_companies(owners):
    owners.store.save(
        saved(
            "SBI Six Fund",
            "2026-12-31",
            share("Tata Motors", "INE155A01022", 1),
            share("Tata Steel", "INE081A01020", 1),
        )
    )
    with pytest.raises(sources.NotFoundError) as e:
        owners.who("tata")
    assert e.value.has_several and sorted(e.value.options) == [
        "Tata Consultancy Services Ltd.",
        "Tata Motors",
        "Tata Steel",
    ]


def test_who_without_saved_funds(f):
    for country in ("sweden:volvo", "usa:apple"):
        with pytest.raises(ValueError, match="no saved funds"):
            f.who(country)


def test_who_searches_all_funds_in_the_swedish_file(world):
    world.get("sweden:test sverige")
    asked = len(world.client.asked)
    result = world.who("sweden:volvo")
    assert len(world.client.asked) == asked  # It does not download a file.
    assert result["funds"][0]["weight_pct"] == 40 and result["funds"][0]["country"] == "Sweden"
    assert [(row["place"], row["searched"], row["all"]) for row in result["coverage"]] == [("Sweden", 1, 1)]
    assert result["not_searched"]["countries"] == [] and result["bonds_only"] == 0
    world.get("sweden:test sverige", "2026-06")
    assert world.who("sweden:volvo")["funds"][0]["quantity_change_pct"] == 200  # 5 shares, then 15.


def test_funds_with_almost_the_same_name_have_their_own_file(f):
    for name in ("Optimal", "Optimal +"):
        f.store.save(saved(name, "2026-09-30", share("Volvo", VOLVO, 1), country="Sweden"))
    assert f.store.find("Optimal")["scheme"] == "Optimal" and f.store.find("Optimal +")["scheme"] == "Optimal +"


def test_who_on_the_screen(owners, monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    command = cli.WhoCommand(owners, ui.UI())
    command.show(command.run(cli._parser().parse_args(["who", "reliance"])))
    out, err = capsys.readouterr()
    for text in (
        "5 of the 8 funds",
        "2 funds of 1 fund houses",
        "+12.0%",
        "7 of 8",
        "Axis",
        "No saved funds",
        "sold all of it",
    ):
        assert text in out
    assert "Each fund that was searched" not in out and "Similar names: Reliance Inc" in err and "old" in err
    command.show(command.run(cli._parser().parse_args(["who", "reliance", "--searched"])))
    out = capsys.readouterr().out
    assert "Each fund that was searched" in out and "SBI Unsaved Fund" in out
    result = owners.who("reliance")
    result["sold"] *= 30
    result["others"] = ["Reliance Ltd."]
    command.show(result)
    err = capsys.readouterr().err
    assert "5 more. To see all of them, put --top 30" in err and "Ltd. If you mean" in err
    owners.fund_list = sources.SchemeRegistry([])
    command.show(command.run(cli._parser().parse_args(["who", "reliance"])))
    out = capsys.readouterr().out
    assert "Not known" in out and "all funds in the official lists were searched" not in out


def test_a_country_and_a_symbol_of_india(world, monkeypatch):
    monkeypatch.setattr(world.exchange, "quote", lambda code: {"isin": "INF000B01019"} if code == "LIQUID" else None)
    assert world.find("India:liquid").name == "Example Large Cap Fund"
    with pytest.raises(sources.NotFoundError):
        world.find("India:test sverige")  # Only in Sweden.


def test_the_page_suggests_funds_of_all_countries(world):
    app = web.WebApp(world)
    assert app.suggest({"text": "test"}) == {"names": []}  # The Swedish list is not here yet.
    world.get("test sverige")
    assert app.suggest({"text": "test"}) == {"names": ["Test Sverige (Sweden)"]}
    assert app.suggest({"text": "Sweden:sver"}) == {"names": ["Test Sverige (Sweden)"]}
    assert app.suggest({"text": "India:test"}) == app.suggest({"text": "Sweden:example"}) == {"names": []}
    assert len(app.suggest({"text": "India:example"})["names"]) == 4
    status, result = app.answer("compare", {"names": ["Example Large Cap Fund", "Test Sverige (Sweden)"]})
    assert status == 200 and len(result["funds"]) == 2


def test_funds_of_two_countries(world):
    both = world.compare(["usa: big", "test sverige"])
    assert both["pairs"][0]["overlap_pct"] == 20 and both["pairs"][0]["same_industries_pct"] == 20
    assert both["sources"] == ["Finansinspektionen (FI), 2026-09-30", "SEC, Form N-PORT, 2026-09-30"]
    assert "different countries" in both["warnings"][0]
    mixed = world.compare(["example large", "test sverige"])
    assert "add --month 2026-09." in mixed["warnings"][0]  # Sweden does not have November.
    assert {row["industry"] for row in mixed["industries"]} >= {"Financials", "Industrials"}


@pytest.mark.parametrize(
    "name, group",
    [
        ("Banks", "Financials"),
        ("IT - Software", "Information technology"),
        ("Electrical Equipment", "Industrials"),
        ("Pharmaceuticals & Biotechnology", "Health care"),
        ("Auto Components", "Consumer goods and services"),
        ("Diversified FMCG", "Daily goods"),
        ("Power", "Utilities"),
        ("Realty", "Real estate"),
        ("Broadline Retail", "Consumer goods and services"),
        ("Telecom - Services", "Communication"),
        ("Petroleum Products", "Energy"),
        ("Cement & Cement Products", "Materials"),
        ("Something else", None),
    ],
)
def test_large_industries(name, group):
    assert core.large_industry(name) == group


# -----------------------------------------------------------------------------
# Spain and Brazil
# -----------------------------------------------------------------------------

ITAU_PN, ITAU_ON, INDITEX = "BRITUBACNPR1", "BRITUBACNOR4", "ES0148396007"
CNMV_PAGE = "https://www.cnmv.es/Portal/Publicaciones/Descarga-Informacion-Individual?ejercicio="
CVM_FILE = "https://dados.cvm.gov.br/dados/FI/DOC/CDA/DADOS/cda_fi_"


def cnmv_zip(month, inditex=60, days=""):
    """A file in the layout of CNMV: a fund with two classes, and a fund with two compartments."""

    def file(kind, *funds):
        body = "".join(
            f"<Entidad><NumeroRegistro>{number}</NumeroRegistro>{parts}</Entidad>" for number, parts in funds
        )
        return f"{kind}_{month}.xml", f"<{kind}><FechaDatos>{month}</FechaDatos>{body}</{kind}>"

    def part(number, content):
        return f"<Compartimento><NumeroCompartimento>{number}</NumeroCompartimento>{content}</Compartimento>"

    def named(isin, number=0):
        return (
            f"<Clase><NumeroClase>{number}</NumeroClase><DenominacionClase>CLASE {number}</DenominacionClase>"
            f"<ISIN>{isin}</ISIN></Clase>"
        )

    def facts(isin, size):
        quarters = "".join(f"<R_{n}>{{0}}</R_{n}>" for n in range(4))
        return (
            f"<Clase><ISIN>{isin}</ISIN><CodigoDivisa>EUR</CodigoDivisa><Patrimonio>{size}</Patrimonio>"
            f"<ValorLiquidativo>12.5</ValorLiquidativo><Rentabilidad>{quarters.format('10.00')}</Rentabilidad>"
            f"<RatioTotalGastos>{quarters.format('0.25')}</RatioTotalGastos></Clase>"
        )

    def holding(group, isin, name, value):
        return (
            f"<InversionesFinancieras><DescripcionIF>{group}</DescripcionIF><CodigoISIN>{isin}</CodigoISIN>"
            f"<DescripcionValor>{name}</DescripcionValor><ValorMercado>{value}</ValorMercado></InversionesFinancieras>"
        )

    kind = "<VocacionInversora>Renta Variable Euro</VocacionInversora>"
    house = "<Gestora><DenominacionGestora>GESTORA, S.A.</DenominacionGestora></Gestora>"
    bolsa = (
        holding("Renta Variable Cotizada", INDITEX, "ACCIONES|INDITEX  SA", inditex)
        + holding("Deuda Publica Cotizada Mas 1 Anio", "ES0000012F76", "BONO|ESTADO ESPAÑOL|0,50|2030-04-30", 20)
        + holding("Adquisicion Temporal Activos", "ES00000124C5", "REPO|BANCO|2,14|2026-07-01", 10)
        + holding("Depositos", "", "DEPOSITOS|CAJA|2,15|2026-10-09", 5)
        + holding("Renta Variable Cotizada", "", "Otra RV", 4)
    )
    parts = "<DenominacionCompartimento>MULTI/{}</DenominacionCompartimento>"
    files = [
        file(
            "FONDREGISTRO",
            (
                11,
                f"<Denominacion>BOLSA, FI</Denominacion>{part(0, named('ES0000000A01', 1) + named('ES0000000B00', 2))}{house}",
            ),
            (
                12,
                "<Denominacion>MULTI, FI</Denominacion>"
                + part(1, parts.format("UNO") + named("ES0000000C09"))
                + part(2, parts.format("DOS") + named("ES0000000D08")),
            ),
        ),
        file(
            "FONDTRIM",
            (11, part(0, kind + facts("ES0000000A01", 70) + facts("ES0000000B00", 30))),
            (12, part(1, kind + facts("ES0000000C09", 100)) + part(2, kind + facts("ES0000000D08", 0))),
        ),
        file(
            "FONDCART",
            (11, part(0, bolsa)),
            (12, part(1, holding("IIC", "LU0115288721", "PARTICIPACIONES|ODDO", 50)) + part(2, "")),
        ),
        ("SOCCART_202606.xml", "<SocCart/>"),
    ]
    if days:
        size = f"<PatrimonioDiario><Patrimonio_Dia1>1</Patrimonio_Dia1><Patrimonio_Dia2>{days}</Patrimonio_Dia2></PatrimonioDiario>"
        files.append(file("FONDMENS", (11, part(0, f"<Clase>{size}</Clase>"))))
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, body in files:
            z.writestr(name, body)
    return data.getvalue()


def cvm_zip(month, hidden=0, etf_file="cda_fie"):
    """A file in the layout of CVM. MASTER owns shares, FEEDER owns MASTER, and LOOP and FEEDER own each other."""
    day = f"{month[:4]}-{month[4:]}-{31 if month[4:] in ('08', '10', '12') else 30}"
    master, feeder, loop, etf = "00.000.001/0001-01", "00.000.002/0001-02", "00.000.003/0001-03", "00.000.004/0001-04"
    names = {master: "MASTER  AÇÕES FIF", feeder: "FEEDER AÇÕES FIC", loop: "LOOP FIC", etf: "ÍNDICE ETF"}

    def file(name, columns, *rows):
        lines = [";".join(["TP_FUNDO_CLASSE", "CNPJ_FUNDO_CLASSE", "DENOM_SOCIAL", "DT_COMPTC", *columns.split()])]
        for code, *cells in rows:
            kind = "CLASSES FIIM" if code == etf else "CLASSES - FIF"
            lines.append(";".join([kind, code, names[code], day, *[str(cell) for cell in cells]]))
        return f"{name}_{month}.csv", "\r\n".join(lines).encode("latin-1") + b"\r\n"

    basic = "TP_APLIC TP_ATIVO QT_POS_FINAL VL_MERC_POS_FINAL "
    rows_4 = [
        (master, "Ações", "Ação preferencial", 10, 50, "ITUB4", "ITAUUNIBANCO PN  EJ  N1", ITAU_PN),
        (
            master,
            "Ações e outros TVM cedidos em empréstimo",
            "Ação preferencial",
            2,
            10,
            "ITUB4",
            "ITAUUNIBANCO PN  N1",
            ITAU_PN,
        ),
        (master, "Ações", "Ação ordinária", 4, 20, "ITUB3", "ITAUUNIBANCO ON  N1", ITAU_ON),
        (master, "Debêntures", "Debênture simples", 1, 10, "CSAN33", "DEB", "BRCSANDBS057"),
        (master, "Opções - Posições lançadas", "Opção de compra", 1, 5, "ITUBA1", "ITUBA1", ""),
    ]
    funds = "CNPJ_FUNDO_CLASSE_COTA NM_FUNDO_CLASSE_SUBCLASSE_COTA"
    files = [
        file("cda_fi_PL", "VL_PATRIM_LIQ", (master, 100), (feeder, 200), (loop, 50)),
        file(
            "cda_fi_BLC_1",
            f"{basic} TP_TITPUB CD_ISIN DT_VENC",
            (master, "Operações Compromissadas", "x", 1, 16, "LFT", "BRSTNCLF1RK7", "2028-09-01"),
        ),
        file(
            "cda_fi_BLC_2",
            basic + funds,
            (feeder, "Cotas de Fundos", "Fundo de Investimento e de Cotas", 1, 50, master, names[master]),
            (feeder, "Cotas de Fundos", "Fundo de Investimento e de Cotas", 1, 25, loop, names[loop]),
            (loop, "Cotas de Fundos", "Fundo de Investimento e de Cotas", 1, 50, feeder, names[feeder]),
        ),
        file("cda_fi_BLC_4", f"{basic} CD_ATIVO DS_ATIVO CD_ISIN", *rows_4),
        file(
            "cda_fi_BLC_8",
            f"{basic} DS_ATIVO EMISSOR",
            (master, "Valores a pagar", "Outros", "", 1, "", ""),
            (feeder, "Disponibilidades", "Outros", "", 125, "", ""),
        ),
        file(
            "cda_fi_CONFID",
            "TP_APLIC VL_MERC_POS_FINAL DT_CONFID_APLIC",
            *(
                [(master, "Ações", hidden, "2027-02-28"), (master, "Disponibilidades", 9, "2027-02-28")]
                if hidden
                else []
            ),
        ),
        file(
            etf_file,
            f"VL_PATRIM_LIQ {basic} CD_ATIVO DS_ATIVO CPF_CNPJ_EMISSOR EMISSOR",
            (etf, 1000, "Ações", "Ação preferencial", 100, 900, "ITUB4", "", "", ""),
            (etf, 1000, "Cotas de Fundos", "", 1, 100, "", "", "00000001000101", "MASTER"),
        ),
        ("cda_fie_CONFID_2026.txt", b""),
    ]
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, body in files:
            z.writestr(name, body)
    return data.getvalue()


@pytest.fixture
def south(world):
    """The pretend websites of FI and the SEC, and also of CNMV and CVM."""
    row = '<tr><td>{0}</td><td><a target="_blank" href="/webservices/verdocumento/ver?e={0}%2f&amp;a=1"><img></a></td></tr>'
    page = (
        "<table><tr><th>Mes</th></tr>" + "".join(row.format(name) for name in ("Agosto", "June", "Marzo")) + "</table>"
    )
    files = "https://www.cnmv.es/webservices/verdocumento/ver?e="
    world.client.pages.update({
        f"{CNMV_PAGE}2026": page,
        f"{files}June%2f&a=1": cnmv_zip("202606"),
        f"{files}Marzo%2f&a=1": cnmv_zip("202603", 30),
        f"{CVM_FILE}202611": cvm_zip("202611"),
        f"{CVM_FILE}202610": cvm_zip("202610", etf_file="cda_fiim"),
        f"{CVM_FILE}202608": cvm_zip("202608"),
    })
    return world


def test_a_spanish_fund(south):
    p = south.get("spain:bolsa")
    assert p["scheme"] == "BOLSA, FI" and p["as_of"] == "2026-06-30" and p["amc"] == "GESTORA, S.A."
    assert weights(p) == {INDITEX: 60, "ES0000012F76": 20}
    assert [h["name"] for h in p["holdings"]] == ["INDITEX SA", "ESTADO ESPAÑOL 0.50% 2030-04-30"]
    assert [(h["name"], h["kind"]) for h in p["other"]] == [
        ("BANCO 2.14% 2026-07-01", "cash"),
        ("CAJA 2.15% 2026-10-09", "cash"),
        ("Otra RV", "unidentified"),
    ]
    assert "4.00% of the fund has no ISIN" in p["warnings"][0]
    assert south.get("ES0000000B00")["scheme"] == "BOLSA, FI"  # The ISIN of a class.
    facts = dict(south.about("es:bolsa")["facts"])
    assert (
        facts["CLASE 1, ES0000000A01"]
        == "price EUR 12.5000; costs 1.00% in the last year; return +46.41% in the last year"
    )


@pytest.mark.parametrize(
    ("name", "short"),
    [
        ("BBVA BOLSA INDICE, FI", "BBVA BOLSA INDICE"),
        ("ACCION IBEX 35 ETF, FI COTIZADO ARMONIZADO", "ACCION IBEX 35 ETF"),
        ("ISHARES IBOVESPA CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA", "ISHARES IBOVESPA"),
        ("IT NOW IBOVESPA FUNDO DE ÍNDICE RESPONSABILIDADE LIMITADA", "IT NOW IBOVESPA"),
        ("ABANCA GESTION / AGRESIVO", "ABANCA GESTION / AGRESIVO"),
        ("Fidelity Fixed Income - Growth", "Fidelity Fixed Income - Growth"),
        ("FI", "FI"),
    ],
)
def test_words_of_the_law_are_not_necessary(name, short):
    assert core.short_name(name) == short
    funds = [sources.Scheme(name, country="Spain"), sources.Scheme(f"{short} EURO, FI", country="Spain")]
    assert sources.SchemeRegistry(funds, False).find(short.lower()).name == name


def test_spanish_compartments_and_months(south):
    p = south.get("Spain:multi/uno")
    assert (
        p["scheme"] == "MULTI/UNO" and weights(p) == {"LU0115288721": 50} and "only 50% of the fund" in p["warnings"][0]
    )
    with pytest.raises(ValueError, match="does not have a public portfolio"):  # It has no money.
        south.get("Spain:multi/dos")
    with pytest.raises(ValueError, match="one for each quarter"):
        south.get("Spain:bolsa", "2026-05")
    with pytest.raises(ValueError, match="one for each quarter"):
        south.get("Spain:bolsa", "2026-09")  # CNMV does not have it yet.
    result = south.changes("Spain:bolsa")
    assert (result["from"], result["to"]) == ("2026-03-31", "2026-06-30") and len(result["quantity_unknown"]) == 2
    assert south.who("spain:inditex")["funds"][0]["weight_pct"] == 60
    assert not south.who("spain:inditex")["warnings"]  # Six months old, but CNMV has nothing newer.


def test_a_spanish_fund_with_the_wrong_size(f):
    import_zip(f, "x.zip", cnmv_zip("202606", inditex=161))  # 200 euros of positions, and a size of 100 euros.
    p = f.get("Spain:bolsa")
    assert "are 200% of the size" in p["warnings"][0] and weights(p)[INDITEX] == 80.5


def test_the_size_of_a_spanish_fund_is_in_euros(f):
    saved, errors = import_zip(f, "x.zip", cnmv_zip("202606", days="120"))
    assert not errors and len(saved) == 3
    assert weights(f.get("Spain:bolsa"))[INDITEX] == 50  # 60 of 120 euros.


def import_zip(f, name, data):
    path = f.store.root.parent / name
    path.write_bytes(data)
    return f.import_paths([path])


def test_a_brazilian_fund(south):
    p = south.get("brazil:master acoes")
    assert p["scheme"] == "MASTER AÇÕES FIF" and p["as_of"] == "2026-11-30"
    assert weights(p) == {ITAU_PN: 60, ITAU_ON: 20, "BRCSANDBS057": 10}
    assert p["holdings"][0]["name"] == "ITAUUNIBANCO PN (ITUB4)" and p["holdings"][0]["quantity"] == 12
    other = {row["name"]: (row["kind"], row["weight_pct"]) for row in p["other"]}
    assert other["ITUBA1"] == ("derivative", -5) and other["Valores a pagar"] == ("cash", -1) and not p["warnings"]
    assert south.get("Brazil:00.000.001/0001-01")["scheme"] == south.get("br:00000001000101")["scheme"] == p["scheme"]
    assert dict(south.about("brazil:master")["facts"])["Fund size"] == "BRL 0.0 million"


def test_brazilian_funds_in_funds_are_opened(south):
    p = south.get("brazil:feeder")
    # 25% in MASTER directly. LOOP has 12.5%, and all its money is in FEEDER again: the tool stops there.
    assert weights(p)[ITAU_PN] == 15 and p["holdings"][0]["quantity"] == 6
    assert [row["weight_pct"] for row in p["other"] if row["name"].startswith("FEEDER")] == [12.5]
    etf = south.get("brazil:indice etf")
    assert weights(etf)[ITAU_PN] == 96 and weights(etf)[ITAU_ON] == 2  # The symbol gave the ISIN.
    assert weights(south.get("brazil:indice etf", "2026-10")) == weights(etf)  # The old name of the file.
    result = south.who("brazil:itauunibanco")
    assert {fund["scheme"] for fund in result["funds"]} >= {"MASTER AÇÕES FIF", "ÍNDICE ETF"}
    assert result["isins"] == [ITAU_ON, ITAU_PN] and not result["others"]


def test_a_month_with_hidden_holdings_is_not_used(south):
    south.client.pages[f"{CVM_FILE}202611"] = cvm_zip("202611", hidden=40)
    assert south.get("brazil:master")["as_of"] == "2026-08-31"
    assert "hides 40% of the portfolio of 2026-11, until 2027-02-28" in south.notes[-1]
    assert south.get("brazil:feeder")["as_of"] == "2026-08-31"  # MASTER hides, so FEEDER is not complete.
    with pytest.raises(ValueError, match="hides 40% .* for 2026-11, until 2027-02-28"):
        south.get("brazil:master", "2026-11")
    assert dict(south.about("brazil:master")["facts"])["Hidden by the manager"].startswith("40%")


def test_a_brazilian_file_can_change_later(south):
    south.get("brazil:master")
    south.client.asked.clear()
    brazil = south.countries[3]
    brazil.funds.clear()
    south.get("brazil:master")
    assert not south.client.asked
    brazil.today = brazil.today + datetime.timedelta(days=8)
    south.client.pages[f"{CVM_FILE}202612"] = cvm_zip("202612")
    assert south.get("brazil:master", "2026-11")["as_of"] == "2026-11-30"
    assert len(south.client.asked) == 1  # A manager could hide a part, so the tool looks again.
    del south.client.pages[f"{CVM_FILE}202611"]
    brazil.today = brazil.today + datetime.timedelta(days=8)
    assert south.get("brazil:master", "2026-11")["as_of"] == "2026-11-30"  # The website is down: use the saved file.


def test_a_large_list_needs_the_country_one_time(south):
    with pytest.raises(sources.NotFoundError, match="write the country first: Brazil:master acoes"):
        south.find("master acoes")
    assert not [url for url in south.client.asked if "cvm" in url]
    south.get("brazil:master acoes")
    assert south.find("master acoes").country == "Brazil"


def test_damaged_files_of_spain_and_brazil(south):
    assert "not a zip" in import_zip(south, "cda_fi_202611.zip", b"nothing")[1][0]
    assert "does not have the positions" in import_zip(south, "cda_fi_202611.zip", zipped("a.csv", "x"))[1][0]
    assert len(import_zip(south, "cda_fi_202611.zip", cvm_zip("202611"))[0]) == 4
    south.client.pages[f"{CNMV_PAGE}2026"] = "<html>new page</html>"
    south.client.pages[f"{CNMV_PAGE}2025"] = "<html>new page</html>"
    with pytest.raises(sources.NotFoundError, match="CNMV changed its page"):
        south.get("spain:bolsa")


def test_a_site_can_ask_for_more_time():
    c = sources.WebClient()
    c._send = lambda *a, **k: types.SimpleNamespace(ok=True, status_code=200, text="User-agent: *\nCrawl-Delay: 10\n")
    assert c.is_allowed("https://slow.test/a") and c.delays["slow.test"] == 10


# -----------------------------------------------------------------------------
# Portfolio
# -----------------------------------------------------------------------------


def one(rows, name="f.xlsx"):
    return next(readers.PortfolioReader().read(name, book(rows)))


@pytest.mark.parametrize("scale", [1, 100])
def test_percent_and_fraction_weights(scale):
    p = one(sheet(scale=scale))
    assert p["scheme"] == "Example Flexi Cap Fund" and p["as_of"] == "2026-08-31"
    assert weights(p) == {BANK: 50, AUTO: 40}  # and the annexure after the total is ignored
    assert p["residual_pct"] == 10 and p["warnings"] == []


def test_symbol_for_tiny_weight_is_recovered_from_value():
    rows = sheet()
    rows.insert(6, ["X", "Tiny Ltd", TINY, "Banks", 1, 0.1, "#"])
    p = one(rows)
    assert weights(p)[TINY] == pytest.approx(0.01) and p["warnings"] == []


def test_future_with_underlying_isin_is_not_a_holding():
    rows = sheet()
    rows[7:7] = [[None, "DERIVATIVES"], ["X", "Example Bank Aug Future", BANK, "Stock Futures", -5, -50, -5]]
    p = one(rows)
    assert weights(p)[BANK] == 50
    assert [o["weight_pct"] for o in p["other"] if o["kind"] == "derivative"] == [-5]


def test_same_isin_twice_is_merged():
    p = one(sheet(lines=((BANK, "Bank", "Banks", 50), (BANK, "Bank", "Banks", 40))))
    assert weights(p) == {BANK: 90}


def test_misread_file_is_flagged():
    rows = sheet()
    rows[-2][-1] = 60
    assert any("total is 60" in w for w in one(rows)["warnings"])
    rows = sheet(cash=0)
    rows[-2][-1] = 100
    assert any("neither" in w for w in one(rows)["warnings"])


def test_several_schemes_on_one_sheet():
    got = list(readers.PortfolioReader().read("f.xlsx", book(sheet("First Fund") + sheet("Second Fund"))))
    assert [p["scheme"] for p in got] == ["First Fund", "Second Fund"]
    assert all(weights(p) == {BANK: 50, AUTO: 40} for p in got)


def test_zip_csv_and_junk():
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../../evil.xlsx", book(sheet()))
        f.writestr("notes.txt", "x")
    assert len(list(readers.PortfolioReader().read("all.zip", z.getvalue()))) == 1
    csv = f"Name,ISIN,Sector,Weight (%)\nExample Bank,{BANK},Banks,60\nExample Auto,{AUTO},Autos,40\n"
    p = next(readers.PortfolioReader().read("My ETF 31-08-2026.csv", csv.encode()))
    assert weights(p) == {BANK: 60, AUTO: 40} and p["as_of"] == "2026-08-31"
    with pytest.raises(readers.ParseError):
        list(readers.PortfolioReader().read("x.xlsx", b"<html>blocked</html>"))


@pytest.mark.parametrize(
    "s", ["as on Aug 31,2026", "31-Aug-2026", "31.08.2026", "31st August 2026", "month of August 2026"]
)
def test_dates(s):
    assert readers.find_date([s]) == datetime.date(2026, 8, 31)


def test_scheme_names():
    assert (
        readers.find_scheme_name(["ABC Mutual Fund", "PORTFOLIO STATEMENT OF ABC ARBITRAGE FUND FOR THE MONTH OF MAY"])
        == "ABC ARBITRAGE FUND"
    )
    assert readers.find_scheme_name(["SCHEME: UTI - Insurance Plan"]) == "UTI - Insurance Plan"
    assert readers.key("ICICI PRUDENTIAL MULTI CAP FUND - DIRECT PLAN") == readers.key(
        "ICICI Prudential Multicap Fund - Direct Plan - Growth"
    )
    assert readers.key("Example Growth Fund") != readers.key("Example Fund")


@pytest.mark.parametrize(
    "plan", ["- Dividend", "Dividend Option", "- Direct Plan - Dividend Payout", "Dividend", "- Dividend - Regular"]
)
def test_dividend_is_a_plan_only_at_the_end(plan):
    assert readers.key(f"Example Fund {plan}") == "examplefund"
    assert readers.key(f"Example Dividend Yield Fund {plan}") == "exampledividendyieldfund"
    assert readers.key("Example BSE 500 Dividend Leaders 50 ETF") == "examplebse500dividendleaders50etf"


# -----------------------------------------------------------------------------
# Funds
# -----------------------------------------------------------------------------


LIST = sources.read_nav_file(NAV)
LARGE = sources.read_nav_file(NIPPON_NAV).schemes[0]


def test_nav_file():
    assert len(LIST.schemes) == 7 and LIST.schemes[0].amc == "HDFC Mutual Fund"
    assert LIST.schemes[0].category == "Equity Scheme - Flexi Cap Fund" and len(LIST.schemes[0].isins) == 2


@pytest.mark.parametrize(
    "typed, name",
    [
        ("HDFC FLEXI CAP FUND - DIRECT PLAN", "HDFC Flexi Cap Fund"),
        ("hdfc flexicap", "HDFC Flexi Cap Fund"),
        ("icici multi cap", "ICICI Prudential Multicap Fund"),
        ("nippon large cap", "Nippon India Large Cap Fund"),
        ("parag parikh", "Parag Parikh Flexi Cap Fund"),
        ("INF192K01CC7", "JM Flexi Cap Fund"),
    ],
)
def test_ordinary_names_find_the_fund(typed, name):
    assert LIST.find(typed).name == name


def test_unclear_names_give_choices():
    with pytest.raises(sources.NotFoundError) as e:
        LIST.find("hdfc")
    assert set(e.value.options) == {"HDFC Flexi Cap Fund", "HDFC Mid Cap Fund"}
    with pytest.raises(sources.NotFoundError) as e:
        LIST.find("Parag Parihk Flexi Cap")
    assert e.value.options[0] == "Parag Parikh Flexi Cap Fund"


def test_amc_from_name_without_amfi():
    assert sources.amc_from_name("Nippon India Large Cap Fund") == "Nippon India Mutual Fund"
    assert sources.amc_from_name("quant Infrastructure Fund") == "quant Mutual Fund"
    assert sources.amc_from_name("Quantum Value Fund") == "Quantum Mutual Fund"
    assert sources.amc_from_name("Unknown Fund") is None
    assert set(sources.SOURCES) <= set(sources.AMC_PAGES)


@pytest.mark.parametrize(
    "query, want",
    [
        ("Nippon India Large Cap Fund", {("Regular", "Growth"), ("Direct", "Growth")}),
        ("nippon large cap direct", {("Direct", "Growth")}),
        ("Nippon Large Cap - Regular Plan", {("Regular", "Growth")}),
        ("nippon large cap direct idcw", {("Direct", "IDCW")}),
        ("INF204K01XH5", {("Direct", "IDCW")}),
    ],
)
def test_direct_or_regular(query, want):
    assert sources.SchemeRegistry([LARGE]).find(query).name == LARGE.name
    assert {(p["plan"], p["option"]) for p in LARGE.plans_for(query)} == want


def test_growth_in_a_fund_name_is_not_an_option():
    assert sources.plan_and_option("Nippon India Growth Mid Cap Fund; Direct Plan; IDCW Option") == ("Direct", "IDCW")
    assert sources.plan_and_option("Nippon India Growth Mid Cap Fund") == (None, None)


# -----------------------------------------------------------------------------
# Sources
# -----------------------------------------------------------------------------


def find_files(web, amc, month):
    return sources.source_for(web, amc).files(*map(int, month.split("-")))


CASES = {
    "HDFC Mutual Fund": {
        "data": {
            "files": [{"title": "Monthly HDFC Flexi Cap Fund - 31 August 2026", "file": {"url": "https://x/a.xlsx"}}]
        }
    },
    "ICICI Prudential Mutual Fund": {
        "success": {
            "data": {
                "files": [
                    {"title": {"text": "Monthly Portfolio Disclosure August 2026"}, "url": "/downloads/a.zip"},
                    {"title": {"text": "Monthly Portfolio Disclosure July 2026"}, "url": "/downloads/b.zip"},
                ]
            }
        }
    },
    "Nippon India Mutual Fund": '<a class="xls" href="/F/NIMF-MONTHLY-PORTFOLIO-31-Aug-26.xls"><a href="/F/NIMF-MONTHLY-PORTFOLIO-31-July-26.xls">',
    "Motilal Oswal Mutual Fund": {
        "results": [
            {"path": "/d/a.xlsx", "title": "scheme portfolio details august 2026"},
            {"path": "/d/b.xlsx", "title": "Fortnightly Portfolio Report 31st Aug 2026"},
            {"path": "/d/c.xlsx", "title": "scheme portfolio details july 2026"},
        ]
    },
    "quant Mutual Fund": {
        "d": "<a href='/Admin/Monthly_Portfolio_August26.xlsx'></a><a href='/Admin/Monthly_Portfolio_July26.xlsx'></a>"
    },
    "DSP Mutual Fund": r'{"url":"https:\/\/www.dspim.com\/media\/portfolio-31-aug-2026.zip","b":"\/media\/portfolio-31-jul-2026.zip"}',
}


@pytest.mark.parametrize("amc", CASES)
def test_each_source_picks_the_right_month(amc):
    files = find_files(Web({"https://": CASES[amc]}), amc, "2026-08")
    assert len(files) == 1 and files[0][0].startswith("https://")


def test_no_download_where_the_terms_need_consent():
    web = Web({"https://": "anything"})
    for amc in filter(sources.is_manual, sources.AMC_PAGES):
        with pytest.raises(sources.RefusedError, match="written consent"):
            find_files(web, amc, "2026-08")
    assert web.asked == [] and sources.is_manual("HSBC Mutual Fund")


def test_invesco_source():
    web = Web({
        "https://invescomutualfund.com/api/Classification": [{"FunClassificationValue": "equity"}],
        "https://invescomutualfund.com/api/Complete": [
            {"Name": "Invesco India Small Cap Fund", "AugUrl": "https://x/s.xlsx", "SepUrl": ""}
        ],
    })
    assert find_files(web, "Invesco Mutual Fund", "2026-08") == [("https://x/s.xlsx", "Invesco India Small Cap Fund")]
    assert find_files(web, "Invesco Mutual Fund", "2026-09") == []


def test_robots_txt_is_obeyed():
    c = sources.WebClient(delay=0)
    c.session.request = lambda *a, **k: type(
        "R", (), {"status_code": 200, "ok": True, "text": "User-agent: *\nDisallow: /private"}
    )
    assert c.is_allowed("https://x.test/open") and not c.is_allowed("https://x.test/private/a.xls")
    for bad in ("https://x.test/private/a.xls", "http://x.test/a.xls"):
        with pytest.raises(sources.RefusedError):
            c.request("GET", bad)


@pytest.mark.parametrize(
    "path, permitted",
    [
        ("/InvestorServices/FactsheetsDocuments/a.xls", False),  # Only the second group forbids it.
        ("/investor-service/downloads", True),
        ("/a.pdf", False),
        ("/a.pdf?page=2", True),
        ("/open/private/a.xls", True),
        ("/my%20files/a.xls", False),
    ],
)
def test_robots_txt_with_two_groups_and_signs(path, permitted):
    rules = sources.read_robots(
        "User-agent: *  # all\nAllow: /\nDisallow:\n\nUser-agent: Other\nDisallow: /investor-service\n\n"
        "User-agent: *\nDisallow: /InvestorServices/Factsheets\nDisallow: /*.pdf$\nDisallow: /my files/\n"
        "Disallow: /open/\nAllow: /open/private/\nnot a rule\n"
    )
    assert sources.robots_permit(rules, path) is permitted


def test_robots_txt_can_name_this_tool():
    text = "User-agent: Anveshi\nUser-agent: Other\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
    assert not sources.robots_permit(sources.read_robots(text), "/a")
    assert sources.robots_permit(sources.read_robots(""), "/a")


@pytest.mark.parametrize(
    "code, words", [(403, "does not permit"), (404, "does not have this file"), (500, "has a problem at this moment")]
)
def test_the_message_for_each_answer(code, words):
    c = sources.WebClient(delay=0)
    c.robots["https://x.test"] = []
    c.session.request = lambda *a, **k: type(
        "R", (), {"status_code": code, "ok": False, "text": "", "url": "https://x.test/a.xls"}
    )
    with pytest.raises(sources.RefusedError, match=words):
        c.request("GET", "https://x.test/a.xls")


# -----------------------------------------------------------------------------
# Core
# -----------------------------------------------------------------------------


@pytest.mark.parametrize("codes, works", [([502, 200, 200], True), ([502, 502], False)])
def test_a_busy_server_gets_one_more_try(codes, works):
    c = sources.WebClient(delay=0)
    left = list(codes)

    def answer(method, url, **kwargs):
        code = left.pop(0)
        values = {"status_code": code, "ok": code == 200, "text": "", "url": url, "content": b"", "headers": {}}
        return type("R", (), values)

    c.session.request = answer
    if works:
        assert c.request("GET", "https://x.test/a.xls").status_code == 200
    else:
        with pytest.raises(
            sources.RefusedError, match="x.test has a problem at this moment .HTTP 502.. Try again later"
        ):
            c.request("GET", "https://x.test/a.xls")
    assert left == []


def test_no_second_question_after_a_refusal(tmp_path):
    """If the site says no for the newest month, the tool does not ask for older months."""
    web = Web({})
    web.json = lambda method, url, **kw: web.request(method, url)

    def refuse(method, url, **kw):
        web.asked.append(url)
        raise sources.RefusedError("cms.hdfcfund.com does not permit this automatic download (HTTP 403)")

    web.request = refuse
    f = tool(tmp_path, web)
    with pytest.raises(sources.UserStepError) as stop:
        f.get("HDFC Flexi Cap Fund")
    assert len([url for url in web.asked if "cms.hdfcfund" in url]) == 1 and "403" in stop.value.reason


def test_a_sheet_without_a_date_does_not_stop_the_others(f, tmp_path):
    data = book(sheet("Example Segregated Portfolio 2", ""), sheet("Example Large Fund", "November 30, 2026"))
    assert [item["scheme"] for item in f.import_bytes("n.xlsx", data)] == ["Example Large Fund"]
    file = tmp_path / "n.xlsx"
    file.write_bytes(data)
    saved, errors = f.import_paths([file])
    assert len(saved) == 1 and len(errors) == 1 and "statement date" in errors[0]


def test_jm_asks_for_the_usual_names():
    for amfi_name, site_name in (
        ("JM Flexicap Fund", "JM Flexi cap Fund"),
        ("JM Large & Mid Cap Fund", "JM Large and Midcap Fund"),
        ("JM Focused Fund", "JM Focused Fund"),
    ):
        files = sources.source_for(Web({}), "JM Financial Mutual Fund", amfi_name).files(2026, 11)
        assert files[0][1] == f"Monthly Portfolio - {site_name} - Nov 30, 2026.xlsx"
        assert len(files) <= 12 and " " not in files[0][0]


def test_sbi_gives_addresses_that_robots_txt_permits():
    row = '<td><a href=\'x\'></a><a target=\\"_blank\\" href=\\"{0}\\">{1}</a></td><td><a href=\\"{0}\\">Download</a></td>'
    docs = "https://www.sbimf.com/docs/default-source/scheme-portfolios"
    page = row.format(
        f"{docs}/all---as-on-30th-november-20261a-2.xlsx?sfvrsn=1_2", "All Schemes - as on 30th November 2026"
    )
    page += row.format(f"{docs}/large.xlsx?sfvrsn=2", "SBI Large Cap Fund Monthly Portfolio - November 2026")
    page += row.format(f"{docs}/old.xlsx?sfvrsn=2", "All Schemes - as on 30th November 2025")
    files = find_files(
        Web({"https://www.sbimf.com/ajaxcall/CMS/GetSchemePortfolioSheets": page}), "SBI Mutual Fund", "2026-11"
    )
    assert [url for url, _ in files] == [f"{docs}/all---as-on-30th-november-20261a-2.xlsx", f"{docs}/large.xlsx"]
    rules = sources.read_robots("User-agent: *\nAllow: /\nDisallow: /*.xlsx?*\nDisallow: /*?*\n")
    assert sources.robots_permit(rules, files[0][0].removeprefix("https://www.sbimf.com"))
    assert not sources.robots_permit(rules, "/docs/large.xlsx?sfvrsn=2")


def zerodha_web(*names):
    cdn = "https://assets.zerodhafundhouse.com/statutory-reports"
    script = ",".join(f'{{\\"url\\":\\"{cdn}/{name}.xlsx\\"}}' for name in names)
    page = f'<script>self.__next_f.push([1,"{script}"])</script>'
    return Web({"https://www.zerodhacasefunds.com/": page, cdn: b""})


@pytest.mark.parametrize("amc", ["Zerodha CASE Mutual Fund", "Zerodha Mutual Fund"])
@pytest.mark.parametrize("fund", ["Zerodha CASE Nifty 1D Rate Liquid ETF", "Zerodha Nifty 1D Rate Liquid ETF - Growth"])
def test_zerodha_gets_only_the_file_of_the_fund(amc, fund):
    web = zerodha_web(
        "portfolio/ZGOLD - Monthly Portfolio November 2026",
        "portfolio/ZLIQD - Monthly Portfolio October 2026",
        "portfolio/ZLIQD - Fortnightly Portfolio 30 November 2026",
        "portfolio/ZLIQD - Monthly Portfolio November 2026",
        "other/Scheme Performance - November 2026",
    )
    source = sources.source_for(web, amc, fund)
    assert [title for _, title in source.files(2026, 11)] == ["ZLIQD - Monthly Portfolio November 2026.xlsx"]
    assert source.is_exact
    new_fund = sources.source_for(web, amc, "Zerodha CASE New Idea Fund")
    assert len(new_fund.files(2026, 11)) == 2 and not new_fund.is_exact


def test_a_zerodha_file_can_have_a_code_as_its_name(tmp_path):
    web = zerodha_web("portfolio/ZLIQD - Monthly Portfolio November 2026")
    rows = [["ZLIQD"], *CASH[1:]]
    web.pages["https://assets.zerodhafundhouse.com/statutory-reports"] = book(rows)
    web.pages["https://portal.amfiindia.com/spages/NAVAll.txt"] = NAV.replace(
        "HDFC Mutual Fund", "Zerodha CASE Mutual Fund"
    ).replace("HDFC Flexi Cap Fund", "Zerodha CASE Nifty 1D Rate Liquid ETF")
    found = tool(tmp_path, web).get("zerodha case nifty 1d rate liquid etf")
    assert found["scheme"] == "Zerodha CASE Nifty 1D Rate Liquid ETF" and found["as_of"] == "2026-11-30"


def test_the_warning_names_the_rows_that_do_not_count():
    rows = [list(row) for row in CASH]
    rows[5] = ["Example Bank Ltd", BANK, "Banks", 10, 9500, 0.95]
    rows[6] = ["Strange Money", None, None, None, 500, 0.05]
    found = next(iter(readers.PortfolioReader().read("a.xlsx", book(rows))))
    assert "rows that the tool did not count: Strange Money 5.00%" in found["warnings"][0]


def test_quant_names_have_many_styles():
    links = {
        "Monthly_Portfolio_Nov_30112026.xlsx": "November 2026",
        "Monthly_Portfolio_30102026.xlsx": "October 2026",
        "Monthly_portfolio_sept_30092026.xlsx": "",
        "Monthly_Portfolio_31082026.xlsx": "",
        "Monthly_Portfolio_July26.xlsx": "<span>July 2026</span>",
    }
    page = "".join(f"<li><a target='_blank' href='/Admin/{name}'>{text}</a></li>" for name, text in links.items())
    for month, name in zip((11, 10, 9, 8, 7), links, strict=True):
        files = find_files(Web({"https://": {"d": page}}), "quant Mutual Fund", f"2026-{month}")
        assert [url.rsplit("/", 1)[1] for url, _ in files] == [name]


@pytest.mark.parametrize("day", ["23/12/2026", "2026-12-23", "23-DEC-2026"])
def test_nse_actions_in_each_style_of_date(day):
    text = (
        "SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE\n"
        f"EQ,BOSCHLTD,Bosch,{day},,,{day},,,BONUS 3:1/FVSPLT FRM RS 10 TO RS 2,\n"  # A comma at the end.
        f"EQ,CHOICEIN,Choice,{day},,, ,,,BONUS 1:1\n"  # No ex-date, so the record date counts.
    )
    exchange = sources.Exchange(Web({sources.NSE: zipped("Bc221226.csv", text)}), datetime.date(2026, 12, 27))
    found = exchange.actions(datetime.date(2026, 12, 1), datetime.date(2026, 12, 27))
    assert found["BOSCHLTD"][0]["factor"] == 20 and len(found["BOSCHLTD"]) == 1
    assert found["CHOICEIN"][0]["ex_date"] == "2026-12-23" and exchange.problem == ""


@pytest.mark.parametrize(
    "text, problem", [("A,B\n1,2\n", "Columns: A, B"), ("SYMBOL,EX_DT,PURPOSE\nX,soon,BONUS 1:1\n", "dates")]
)
def test_nse_tells_if_its_list_changed(text, problem):
    exchange = sources.Exchange(Web({sources.NSE: zipped("bc.csv", text)}), datetime.date(2026, 12, 27))
    assert exchange.actions(datetime.date(2026, 12, 26), datetime.date(2026, 12, 27)) == {}
    assert problem in exchange.problem


def test_returns_without_the_number_of_the_fund_house():
    class Navs(Web):
        def request(self, method, url, params=(), **kw):
            assert "mf" not in params
            year = int(params["todt"][-4:])
            nav = {2025: 50, 2023: 25, 2021: 12.5}[year]
            return type("R", (), {"text": f"1;X;Direct;Growth;INF179K01UT0;-;{nav};24-Dec-{year}\n"})

    plan = {"option": "Growth", "date": "24-Dec-2026", "nav": 100.0, "isins": ["INF179K01UT0"]}
    returns = sources.AmfiFacts(Navs({}), None, None, []).returns_from_navs(None, [plan])
    assert returns["INF179K01UT0"]["1y"] == 100.0 and returns["INF179K01UT0"]["3y"] == 58.74


def test_a_name_is_all_that_is_needed(tmp_path):
    web = hdfc_web()
    p = tool(tmp_path, web).get("hdfc flexi cap")
    assert weights(p) == {BANK: 50, AUTO: 40} and p["amc"] == "HDFC Mutual Fund" and p["as_of"] == "2026-11-30"
    assert p["sectors"][0] == {"industry": "Banks", "weight_pct": 50}
    assert "https://files.hdfcfund.com/0.xlsx" not in web.asked  # only the file for this fund
    asked = len(web.asked)
    tool(tmp_path, web).get("hdfc flexi cap")
    assert len(web.asked) == asked  # the second question uses the stored copy


def test_falls_back_to_the_newest_published_month(tmp_path):
    nippon = "https://mf.nipponindiaim.com/"
    web = Web({
        sources.NAV_FILE: NAV,
        nippon + "investor": '<a href="/F/NIMF-MONTHLY-PORTFOLIO-31-Oct-26.xls">x</a>',
        nippon + "F/": book(sheet("NIPPON INDIA LARGE CAP FUND", "October 31, 2026")),
    })
    assert tool(tmp_path, web).get("nippon large cap")["as_of"] == "2026-10-31"


def test_other_amcs_work_through_their_official_page(tmp_path):
    page = sources.AMC_PAGES["PPFAS Mutual Fund"]
    web = Web({
        sources.NAV_FILE: NAV,
        page + "2026": book(sheet("Parag Parikh Flexi Cap Fund", "November 30, 2026")),
        page: '<a href="/downloads/portfolio-disclosure/2026/PPFAS_Monthly_Portfolio_Report_November_30_2026.xls?09">Nov</a>'
        '<a href="/downloads/portfolio-disclosure/2026/PPFAS_Fortnightly_November_30_2026.xls">x</a>',
    })
    assert tool(tmp_path, web).get("parag parikh flexi")["holdings"]
    assert not any("Fortnightly" in u for u in web.asked)


def test_refusal_gives_clear_steps_and_import_then_works(tmp_path):
    f = tool(tmp_path, Web({sources.NAV_FILE: NAV}))
    with pytest.raises(sources.UserStepError) as e:
        f.get("jm flexi cap")
    msg = str(e.value)
    assert "1. Open this page: https://www.jmfinancialmf.com" in msg and "anveshi import FILE" in msg
    (tmp_path / "x.xlsx").write_bytes(book(sheet("JM Flexicap Fund", "November 30, 2026")))
    assert f.import_paths([tmp_path / "x.xlsx"])[1] == []
    assert f.get("jm flexi cap")["holdings"]


def test_name_missing_from_the_file_is_not_guessed(tmp_path):
    web = hdfc_web()
    web.pages["https://files.hdfcfund.com/1.xlsx"] = book(sheet("HDFC Old Flexi Name Fund", "November 30, 2026"))
    with pytest.raises(sources.UserStepError, match="HDFC Old Flexi Name Fund"):
        tool(tmp_path, web).get("hdfc flexi cap", "2026-11")


def test_works_when_amfi_is_down(tmp_path):
    web = hdfc_web()
    del web.pages[sources.NAV_FILE]
    f = tool(tmp_path, web)
    assert f.get("HDFC Flexi Cap Fund")["holdings"] and "AMFI" in f.notes[0]


def test_wrong_months(tmp_path):
    f = tool(tmp_path, hdfc_web())
    for m in ("2027-05", "../x"):
        with pytest.raises(ValueError):
            f.get("hdfc flexi cap", m)
    assert core.add_months("2026-01", -1) == "2025-12" and core.add_months("2026-12", 1) == "2027-01"


def pos(*rows):
    return readers.normalise_positions(list(rows))


def test_lookthrough_joins_funds_and_direct_shares(f):
    r = f.lookthrough(
        pos(
            {"isin": "INF000A01011", "name": "Any old name", "value": 60},
            {"name": "Example Large Cap Fund", "value": 30},
            {"isin": BANK, "name": "Bank", "value": 10},
        )
    )
    w = {h["isin"]: h["weight_pct"] for h in r["holdings"]}
    assert w == pytest.approx({BANK: 30 + 9 + 10, AUTO: 24, SOFT: 18})
    assert r["cash_derivatives_other_pct"] == pytest.approx(9) and r["covered_pct"] == 100 and not r["problems"]


def test_fund_of_funds_is_opened(f):
    r = f.lookthrough(pos({"name": "Example Fund of Funds", "value": 100}))
    assert {h["isin"]: h["weight_pct"] for h in r["holdings"]} == pytest.approx({BANK: 45, AUTO: 36})


def test_fund_without_data_is_reported(f):
    r = f.lookthrough(
        pos({"name": "Example Unlisted Fund", "value": 50}, {"name": "Example Large Cap Fund", "value": 50})
    )
    assert r["covered_pct"] == 50 and "Open the website" in r["problems"][0]["message"]


def test_compare(f):
    r = f.compare(["Example Flexi Cap Fund", "Example Large Cap Fund"])
    assert r["pairs"][0]["overlap_pct"] == 30 and r["pairs"][0]["pair"] == "A + B"
    assert r["shared"][0]["weights_pct"] == {"A": 50, "B": 30} and r["in_all_count"] == 1
    assert r["warnings"] == []


def test_compare_opens_a_fund_of_funds(f):
    r = f.compare(["example fund of funds", "example flexi"])
    assert r["pairs"][0]["overlap_pct"] == 81 and r["pairs"][0]["shared_count"] == 2 and r["warnings"] == []


def test_gold_bars_are_one_holding(f):
    def gold(name, *bars):
        return {"scheme": name, "holdings": [{"isin": i, "name": n, "weight_pct": w} for i, n, w in bars]}

    first = core._with_one_code_for_metal(gold("A", ("IDIA00500001", "Gold - Mumbai", 98)))
    bars = (
        ("DBXXXGOLD100", "GOLD .995 1KG BAR", 90),
        ("DBXXXGOLD101", "GOLD 999 100GM BAR", 7),
        (BANK, "X Gold Ltd", 1),
    )
    second = core._with_one_code_for_metal(gold("B", *bars))
    assert weights(second) == {"GOLD": 97, BANK: 1}
    first["as_of"] = second["as_of"] = "2026-11-30"
    assert core.overlap(first, second)["overlap_pct"] == 97


def test_compare_names_an_inner_fund_that_it_cannot_open(f):
    lines = ((ETF, "Overseas Fund", None, 60), ("INF000D01015", "Example Unlisted Fund", None, 35))
    f.import_bytes("o.xlsx", book(sheet("Example Unlisted Fund", "November 30, 2026", lines)))
    r = f.compare(["example unlisted", "example large"])
    assert r["pairs"][0]["overlap_pct"] == 0 and any("could not open" in w for w in r["warnings"])


def test_compare_etfs_by_symbol(tmp_path):
    f = tool(tmp_path, nse_web())
    f.fund_list = sources.read_nav_file(NIPPON_NAV)
    f.import_bytes("n.xlsx", book(sheet("Nippon India ETF Nifty 50 BeES"), sheet("Nippon India Large Cap Fund")))
    assert f.compare(["NIFTYBEES", "nippon large cap"], "2026-08")["pairs"][0]["overlap_pct"] == 90
    assert f.get("niftybees", "2026-08")["scheme"] == "Nippon India ETF Nifty 50 BeES"
    with pytest.raises(sources.NotFoundError):
        f.find("EXBANK")  # A share is not a fund.


def test_compare_warns_about_a_part_that_it_cannot_see(f):
    lines = ((BANK, "Bank", "Banks", 30),)
    f.import_bytes("o.xlsx", book(sheet("Example Unlisted Fund", "November 30, 2026", lines)))
    assert "only 30% of" in f.compare(["example unlisted", "example large"])["warnings"][0]


def test_new_part_and_same_industries(f):
    other = "INE000A01027"
    lines = ((other, "Other Bank", "BANKS", 45), (SOFT, "Soft", "IT", 40))
    f.import_bytes("o.xlsx", book(sheet("Example Unlisted Fund", "November 30, 2026", lines)))
    r = f.compare(["example flexi", "example unlisted"])
    assert r["pairs"][0]["overlap_pct"] == 0 and r["pairs"][0]["same_industries_pct"] == 45
    assert [fund["new_pct"] for fund in r["funds"]] == [90, 85]
    banks = r["industries"][0]
    assert banks["weights_pct"] == {"A": 50, "B": 45} and banks["largest"]["B"] == "Other Bank"
    r = f.compare(["example flexi", "example large", "example fund of funds"])
    assert [fund["new_pct"] for fund in r["funds"]] == [9, 60, 0]


def test_counted_column_adds_up_to_the_overlap(f):
    r = f.compare(["example flexi", "example large", "example fund of funds"])
    for pair in r["pairs"]:
        rows = cli._counted_rows(r, *pair["pair"].split(" + "))
        assert sum(row[3] for row in rows) == pytest.approx(pair["overlap_pct"]) and len(rows) == pair["shared_count"]


def test_funds_without_shares_have_no_industries():
    bond = {"isin": "INE001A07AB1", "name": "Bond", "industry": "CRISIL AAA", "type": "debt", "weight_pct": 95}
    funds = [{"scheme": n, "as_of": "2026-11-30", "holdings": [bond], "warnings": []} for n in "XY"]
    r = core.Comparison(funds).result()
    assert r["pairs"][0]["same_industries_pct"] is None and r["industries"] == []
    cli.CompareCommand(None, ui.UI()).show(r)


def test_overlap_is_the_same_as_in_the_example_of_sebi():
    def fund(**lines):
        return {
            "scheme": "",
            "as_of": "",
            "holdings": [{"isin": i, "name": i, "weight_pct": w} for i, w in lines.items()],
        }

    first = fund(P=10, Q=15, R=20, S=10, Y=25, Z=20)
    second = fund(P=25, Q=30, R=10, X=25, Y=10)
    assert core.overlap(first, second)["overlap_pct"] == 45


def test_compare_ranks_the_pairs_and_warns(f):
    f.import_bytes(
        "o.xlsx",
        book(
            sheet("Example Unlisted Fund", "October 31, 2026", ((BANK, "Bank", "Banks", 5), (SOFT, "Soft", "IT", 80)))
        ),
    )
    r = f.compare(["example flexi", "example large", "example unlisted"])
    assert [(p["pair"], p["overlap_pct"]) for p in r["pairs"]] == [("B + C", 65), ("A + B", 30), ("A + C", 5)]
    assert [(h["isin"], h["fund_count"]) for h in r["shared"]] == [(BANK, 3), (SOFT, 2)]
    assert r["in_all_count"] == 1 and "--month 2026-10" in r["warnings"][0]


@pytest.mark.parametrize("names", [[], ["example flexi"], ["a", "b", "c", "d", "e", "f"]])
def test_compare_needs_two_to_five_funds(f, names):
    with pytest.raises(ValueError, match="Give 2 to 5 funds"):
        f.compare(names)


CASH = [
    ["Zerodha Nifty 1D Rate Liquid ETF"],
    ["Monthly Portfolio Statement as on November 30, 2026"],
    [
        "Name of the Instrument",
        "ISIN",
        "Industry / Rating",
        "Quantity",
        "Market Value (Rs. in Lacs)",
        "% to Net Assets",
    ],
    ["EQUITY & EQUITY RELATED"],
    ["Total", None, None, None, "NIL", "NIL"],
    ["TREPS", None, None, None, 9952, 0.9952],
    ["Net Receivables / (Payables)", None, None, None, 48, 0.0048],
    ["GRAND TOTAL", None, None, None, 10000, 1],
]


def test_a_cash_etf_has_no_shares_but_it_is_a_portfolio(f, capsys):
    found = list(readers.PortfolioReader().read("c.xlsx", book(CASH)))
    assert found[0]["holdings"] == [] and found[0]["residual_pct"] == 100 and found[0]["warnings"] == []
    f.import_bytes("c.xlsx", book(CASH))
    f.fund_list.schemes.append(sources.Scheme("Zerodha Nifty 1D Rate Liquid ETF", "Zerodha Mutual Fund", "", [], []))
    cli.GetCommand(f, ui.UI()).show(f.get("zerodha nifty 1d rate liquid etf"))
    cli.CompareCommand(f, ui.UI()).show(f.compare(["zerodha nifty 1d rate liquid etf", "example flexi"]))
    text = "".join(capsys.readouterr())
    assert "an overlap of 0% is normal" in text and "0%" in text


@pytest.mark.parametrize("row, value", [(-1, None), (-1, 0.5), (5, 0.3)])
def test_a_table_without_isins_is_not_a_cash_etf(row, value):
    rows = [list(line) for line in CASH]
    rows[row][5] = value
    assert list(readers.PortfolioReader().read("c.xlsx", book(rows))) == []


def test_compare_shows_the_steps_for_each_missing_file(tmp_path, capsys):
    f = tool(tmp_path, Web({"https://portal.amfiindia.com/spages/NAVAll.txt": NAV}))
    with pytest.raises(sources.RefusedError) as stop:
        f.compare(["hdfc flexi cap", "nippon india large cap"])
    assert "needs 2 files" in str(stop.value)
    assert "HDFC Mutual Fund" in str(stop.value) and "Nippon India Mutual Fund" in str(stop.value)


def test_funds_with_nothing_in_common(f, capsys):
    lines = ((SOFT, "Soft", "IT", 90),)
    f.import_bytes("o.xlsx", book(sheet("Example Unlisted Fund", "November 30, 2026", lines)))
    result = f.compare(["example flexi", "example unlisted"])
    cli.CompareCommand(f, ui.UI()).show(result)
    assert result["shared"] == [] and "░ 0% " in capsys.readouterr().out


@pytest.mark.parametrize(
    "schemes, expected",
    [
        (["SBI Large Cap Fund", "DSP Large Cap Fund"], ["SBI", "DSP"]),
        (["ICICI Prudential Multi Cap Fund", "ICICI Prudential Nifty 50 ETF"], ["Multi Cap", "Nifty 50 ETF"]),
        (["SBI Flexicap Fund", "ICICI Prudential Multi Cap Fund"], ["SBI Flexicap", "ICICI Multi Cap"]),
        (["DSP Gold ETF Fund of Fund", "DSP Large Cap Fund"], ["Gold ETF Fund of Fund", "Large Cap"]),
        (["Example Fund", "Example Fund Two"], ["Example", "Example Fund Two"]),
        (["SBI Gold ETF", "SBI Gold"], ["Gold ETF", "Gold"]),
    ],
)
def test_short_names_show_the_difference(schemes, expected):
    assert core.short_names(schemes) == expected


def test_column_names_are_never_the_same(monkeypatch):
    names = ["HDFC Balanced Advantage One Fund", "HDFC Balanced Advantage Two Growth"]
    result = {"funds": [{"letter": letter, "scheme": name} for letter, name in zip("AB", names, strict=True)]}
    monkeypatch.setattr(cli, "_short_names", lambda result: dict(zip("AB", names, strict=True)))
    assert cli._column_names(result, ui.UI(), 60, 2) == {"A": "Fund 1", "B": "Fund 2"}


def test_comparison_uses_names_and_explains_itself(f, capsys, monkeypatch):
    monkeypatch.setattr(ui.UI, "can_draw", lambda self: True)
    cli.CompareCommand(f, ui.UI()).show(f.compare(["example flexi", "example large"]))
    out = capsys.readouterr().out
    assert "FLEXI" in out and "LARGE" in out and "IN BOTH %" in out and " A %" not in out
    assert "How to read this" in out and "if you put the same amount in each, 30%" in out
    cli.CompareCommand(f, ui.UI()).show(f.compare(THREE))
    out = capsys.readouterr().out
    assert "AND THIS FUND" in out and "What only this fund has" in out and " A %" not in out


def test_changes_use_quantity_and_spot_splits(f):
    old = sheet(when="October 31, 2026", lines=((BANK, "Bank", "Banks", 50), (SOFT, "Soft", "IT", 40)))
    old[5][4] = 2500  # 5000 a month later at the same weight: a 1:1 bonus
    f.import_bytes("b.xlsx", book(old))
    r = f.changes("Example Flexi Cap Fund")
    assert [h["isin"] for h in r["new"]] == [AUTO] and [h["isin"] for h in r["exited"]] == [SOFT]
    assert [h["isin"] for h in r["possible_split_or_bonus"]] == [BANK] and not r["added"]


def test_etf_price_against_nav(tmp_path):
    f = tool(tmp_path, nse_web())
    f.fund_list = sources.read_nav_file(NIPPON_NAV)
    for q in ("nippon etf nifty 50 bees", "NIFTYBEES"):
        r = f.price(q)
        assert r["close"] == 281.4 and r["day_change_pct"] == 0.5 and r["date"] == "2026-12-24"
    assert f.price("nippon etf nifty 50 bees")["above_nav_pct"] == 0.5
    assert f.price(BANK)["close"] == 100  # the ordinary series, not the block deal window
    with pytest.raises(sources.NotFoundError, match="Only ETFs"):
        f.price("nippon large cap")


# -----------------------------------------------------------------------------
# Market
# -----------------------------------------------------------------------------


class Amfi:
    """AMFI's answers, in the layout seen on 26 December 2026."""

    NAMES = [
        f"Nippon India {x} Fund"
        for x in ("Active Momentum", "Balanced Advantage", "Growth Mid Cap", "Large Cap", "Small Cap", "Value")
    ]
    PERF = {
        "schemeName": "Nippon India Large Cap Fund",
        "benchmark": "BSE 100 TRI",
        "riskometerScheme": "Very High",
        "riskometerBenchmark": "Very High",
        "navRegular": "94.8446",
        "navDirect": "107.0066",
        "return1YearRegular": "1.0",
        "return1YearDirect": "2.0",
        "return1YearBenchmark": "3.0",
        "return5YearRegular": "14.19",
        "return5YearDirect": "15.15",
        "return5YearBenchmark": "10.51",
        "return10YearDirect": "13.3",
        "informationRatio5YearDirect": "1.49",
        "dailyAUM": "58202.74^",
    }

    def __init__(self, perf=True):
        self.perf, self.pages = perf, 0

    def json(self, method, url, params=None, json=None, **kw):
        if url.endswith("populate-mf"):
            return [{"mfId": "21", "mfName": "Nippon India Mutual Fund"}]
        if "te-rdata" in url:
            self.pages += 1
            rows = [
                {
                    "Scheme_Name": n + " (Existing Number of Segregated Portfolios - 2)",
                    "TER_Date": f"2026-12-{d:02d}T00:00:00.000Z",
                    "R_TER": "1.5000",
                    "D_TER": f"0.{d + 40}00",
                }
                for n in self.NAMES
                for d in range(1, 26)
            ]
            assert params["MF_ID"] == "21" and params["Month"] == "12-2026"
            i = (params["page"] - 1) * 40
            return {"data": rows[i : i + 40], "meta": {"pageCount": 4}}
        if not self.perf:
            raise sources.RefusedError("AMFI answered HTTP 500")
        if url.endswith("getsubcategory"):
            return {"data": [{"id": 1, "name": "Large Cap Fund"}, {"id": 2, "name": "Mid Cap Fund"}]}
        return {"data": [self.PERF] if json["reportDate"] == "24-Dec-2026" and json["subCategory"] == 1 else []}

    def request(self, method, url, params=None, **kw):
        year = params["todt"][-4:]
        nav = {"2025": "105.0000", "2023": "82.8325"}.get(year)
        body = "Scheme Code;Scheme Name;Plan;Option;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;Net Asset Value;Date\n"
        for d in ("22", "24", "26"):
            body += (
                f"118632;Nippon India Large Cap Fund;Direct Plan;Growth Option;INF204K01XI3;;{nav if d == '24' else 1};{d}-Dec-{year}\n"
                if nav
                else ""
            )
        return type("R", (), {"text": body})


def test_about():
    notes = []
    r = sources.AmfiFacts(Amfi(), LARGE, TODAY, notes).about(LARGE.plans_for("nippon large cap"))
    direct = next(p for p in r["plans"] if p["plan"] == "Direct")
    assert notes == [] and r["aum_crore"] == 58202.74 and r["benchmark"] == "BSE 100 TRI" and r["risk"] == "Very High"
    assert direct["returns_pct"] == {"1y": 2.0, "5y": 15.15, "10y": 13.3} and direct["expense_ratio_pct"] == 0.65
    assert r["benchmark_returns_pct"] == {"1y": 3.0, "5y": 10.51} and r["information_ratio"]["Direct"] == {"5y": 1.49}
    assert r["expense_ratio_date"] == "2026-12-25" and r["fund_manager"] is None


def test_about_survives_a_missing_part():
    notes = []
    r = sources.AmfiFacts(Amfi(perf=False), LARGE, TODAY, notes).about(LARGE.plans_for("nippon large cap direct"))
    assert r["plans"][0]["returns_pct"] == {"1y": 5.0, "3y": 10.0}  # from the NAVs on 24 December
    assert r["returns_source"].startswith("calculated") and r["aum_crore"] is None and len(notes) == 1


def test_bonus_is_confirmed_with_nse():
    x = sources.Exchange(nse_web(), datetime.date(2026, 12, 26))
    h = [{"isin": BANK, "quantity_change_pct": 100.0}, {"isin": AUTO, "quantity_change_pct": 100.0}]
    x.explain(h, datetime.date(2026, 10, 30), datetime.date(2026, 11, 30))
    assert h[0]["confirmed"] and h[0]["exchange_record"][0]["ex_date"] == "2026-11-12" and not h[1]["confirmed"]


@pytest.mark.parametrize(
    "s, n",
    [
        ("BONUS 3:1", 4),
        ("BONUS 1:2", 1.5),
        ("FVSPLT FRM RS 10 TO RS 2", 5),
        ("Face Value Split From Rs 10/- To Re 1/-", 10),
        ("DIVIDEND RS 5", None),
    ],
)
def test_factor(s, n):
    assert sources.share_factor(s) == n


# -----------------------------------------------------------------------------
# Documents
# -----------------------------------------------------------------------------


COVER = "Example Mutual Fund Factsheet\nNovember 2026\n"


GLOSSARY = "GLOSSARY\nBenchmark\nA group of securities that is used as a standard.\nExit Load\nExit load is charged when you redeem.\n"


FACTSHEET = """{name:<84}As on November 30, 2026
(An open ended equity scheme)

Investment Objective   To generate capital appreciation from a portfolio of     Month End AUM (Rs. Cr.)
                       equity securities.                                       1,02,345.67
Fund Manager*          {manager} (since February 01, 2026)
                       and Mr. D Second (since June 22, 2023)                   Total Expense Ratio (TER)
Inception Date         January 01, 1995                                         Regular: 1.36% Direct: 0.67%
Benchmark              NIFTY 500 TRI                                            Portfolio Turnover Ratio
$$ Exit Load           1% if redeemed within 1 year.                            10.05%
                       Nil after 1 year.
Minimum Investment     Rs.   100 and any amount after that
                                                                                Standard Deviation       12.345%
                                                                                Beta                     0.851
                                                                                Sharpe Ratio*            0.912
Riskometer: The risk of the scheme is Very High Risk
"""


SID = [
    "SCHEME INFORMATION DOCUMENT\nThis Scheme Information Document is dated May 30, 2026.\n",
    """    PART I. HIGHLIGHTS/SUMMARY OF THE SCHEME
I.     Name of the Scheme             Example Flexi Cap Fund
II.    Category of the Scheme         Flexi Cap Fund
V.     Investment Objective           To generate capital appreciation by dynamically investing in a
                                      mix of equity instruments.
VII.   Benchmark (Total Return        BSE 500 TRI
       Index)
X.     Plans and Options              Direct Plan and Regular Plan
XI.    Load Structure                 Exit Load: 1% of the applicable NAV within 1
                                      year. After 1 year: Nil.
XII.   Minimum Application Amount /   Rs. 1,000/- per application and in multiples of Re. 1/- thereafter.
       switch-in
XIV.   Minimum Redemption /           Rs. 1,000/- or account balance, whichever is lower.
       switch-out amount
""",
    """E. Fund Manager
Name             Age (Yrs)   Educational Qualifications   Tenure             Assignments held
Mr. A            45 years    B. Com, CFA                  Since April 2022   Example Asset
Example                                                                      Management
Ms. B Sample     40 years    MBA                          Since May 2024     Example Asset

Portfolio Turnover Ratio: 0.85 times
Investors understand that their principal will be at Very High risk.
Creation of side pocket: the AMC may segregate a portfolio after a credit event.
""",
]


@pytest.fixture
def pdf(tmp_path, monkeypatch):
    def make(page_list, scan=False):
        asked = []

        def reader(data, password=None, ocr=False):
            asked.append(ocr)
            return ["" for _ in page_list] if scan and not ocr else list(page_list)

        monkeypatch.setattr(readers, "read_pdf_pages", reader)
        f = tmp_path / "d.pdf"
        f.write_bytes(b"%PDF-1.7")
        return f, asked

    return make


def values(r):
    return {k: v["value"] for k, v in r["facts"].items()}


def test_sid_needs_only_the_file(pdf):
    r = readers.FundDocument(pdf(SID)[0]).read()
    v = values(r)
    assert r["fund"] == "Example Flexi Cap Fund" and r["date"] == "2026-05-30" and r["type"] == "Scheme document"
    assert v["Fund manager"] == "Mr. A Example (Since April 2022); Ms. B Sample (Since May 2024)"
    assert v["Benchmark"] == "BSE 500 TRI"  # the label is on two lines
    assert v["Exit load"] == "1% of the applicable NAV within 1 year. After 1 year: Nil."  # and not the next row
    assert v["Minimum investment"].startswith("Rs. 1,000/- per") and v["Portfolio turnover"] == "0.85 times"
    assert r["facts"]["Portfolio turnover"]["page"] == 3 and "Beta" in r["not_found"]


def test_factsheet_with_several_funds(pdf):
    f, _ = pdf([
        COVER,
        GLOSSARY,
        FACTSHEET.format(name="Example Flexi Cap Fund", manager="Ms. B Sample"),
        FACTSHEET.format(name="Example Mid Cap Fund", manager="Mr. C Model"),
    ])
    assert readers.FundDocument(f).read()["funds"] == ["Example Flexi Cap Fund", "Example Mid Cap Fund"]
    assert "does not have" in readers.FundDocument(f).read("Large Cap")["notes"][-1]
    r = readers.FundDocument(f).read("midcap")
    v = values(r)
    assert v["Fund manager"] == "Mr. C Model (since February 01, 2026) and Mr. D Second (since June 22, 2023)"
    assert (v["Fund size"], v["Expense ratio"], v["Sharpe ratio"]) == (
        "1,02,345.67 crore",
        "Regular: 1.36% Direct: 0.67%",
        "0.912",
    )
    assert v["Exit load"] == "1% if redeemed within 1 year. Nil after 1 year." and v["Risk"] == "Very high"
    assert v["Minimum investment"] == "Rs. 100 and any amount after that"
    assert {x["page"] for x in r["facts"].values()} == {4} and r["date"] == "2026-11-30"


def test_glossary_is_not_used(pdf):
    assert readers.FundDocument(pdf([COVER, GLOSSARY])[0]).read()["facts"] == {}


def test_optional_search_and_ocr(pdf):
    f, asked = pdf(SID, scan=True)
    r = readers.FundDocument(f).read(words="side  POCKET")
    assert r["matches"][0]["page"] == 3 and "credit event" in r["matches"][0]["text"]
    assert asked == [False, True] and "OCR" in r["notes"][0]
    assert "does not contain" in readers.FundDocument(f).read(words="zebra")["notes"][-1]


def test_spreadsheet_with_one_fund_on_each_row(tmp_path):
    f = tmp_path / "facts.csv"
    f.write_text(
        "Scheme Name,Benchmark,Exit Load,Fund Manager\nA Fund,Nifty 50 TRI,Nil,Ms. X\nB Fund,BSE 500 TRI,1%,Mr. Y\n"
    )
    assert readers.FundDocument(f).read()["funds"] == ["A Fund", "B Fund"]
    assert values(readers.FundDocument(f).read("b")) == {
        "Fund manager": "Mr. Y",
        "Benchmark": "BSE 500 TRI",
        "Exit load": "1%",
    }
    (tmp_path / "p.xlsx").write_bytes(book(sheet()))
    assert "anveshi import" in " ".join(readers.FundDocument(tmp_path / "p.xlsx").read()["notes"])


def test_real_pdf_and_cli(tmp_path, capsys):
    stream = b"BT /F1 10 Tf 40 700 Td (Example Flexi Cap Fund) Tj 0 -20 Td (Benchmark: NIFTY 500 TRI) Tj 0 -20 Td (Exit Load: Nil) Tj ET"
    parts = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    body, at = b"%PDF-1.4\n", []
    for i, p in enumerate(parts, 1):
        at.append(len(body))
        body += b"%d 0 obj%s\nendobj\n" % (i, p)
    x = len(body)
    body += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % a for a in at)
    (tmp_path / "f.pdf").write_bytes(body + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x)
    assert cli.main(["read", str(tmp_path / "f.pdf")]) == 0
    out = capsys.readouterr().out
    assert re.search(r"Benchmark \(page 1\) +NIFTY 500 TRI", out) and "Not found" in out


# -----------------------------------------------------------------------------
# Statements
# -----------------------------------------------------------------------------


def test_statements_by_column_not_broker(tmp_path):
    broker_a = book(
        [
            ["Client ID", "X"],
            [],
            ["Symbol", "ISIN", "Sector", "Quantity Available", "Average Price", "Previous Closing Price"],
            ["EXBANK", BANK, "BANKS", 10, 50, 100],
            ["", "", "Total", "", "", ""],
        ],
        [
            ["Symbol", "ISIN", "Quantity Available", "Average Price", "Previous Closing Price"],
            ["A FUND", "INF000A01011", 5, 1, 20],
            ["EXBANK", BANK, 10, 50, 100],
        ],
    )
    (tmp_path / "a.xlsx").write_bytes(broker_a)
    (tmp_path / "b.csv").write_text(
        "Scheme Name,Folio No,Units,Invested Value,Current Value\n"
        'A Fund - Direct,1,5,50,"1,100.50"\nA Fund - Direct,2,5,50,99.50\nTotal,,,,1200\n'
    )
    a = {r["isin"]: r["value"] for r in readers.StatementReader(tmp_path / "a.xlsx").read()}
    assert a == {BANK: 1000, "INF000A01011": 100}  # the second sheet repeats the share
    b = readers.StatementReader(tmp_path / "b.csv").read()
    assert len(b) == 1 and b[0]["value"] == 1200 and b[0]["name"] == "A Fund - Direct"
    (tmp_path / "c.csv").write_text("hello,world\n1,2\n")
    with pytest.raises(readers.ParseError, match="name or ISIN"):
        readers.StatementReader(tmp_path / "c.csv").read()


def test_a_row_without_an_isin_is_not_silent(tmp_path):
    header = "Name,ISIN,Quantity,Value\n"
    share = f"Example Bank,{BANK},10,1000\n"
    file = tmp_path / "a.csv"

    # With a quantity it is a holding, also if the ISIN has a mistake or the value is missing.
    file.write_text(f"{header}{share}A Fund,,5,200\nB Fund,INF12,5,300\nC Fund,-,5,\nTotal,,20,1500\nEquity,,,\n")
    reader = readers.StatementReader(file)
    assert [(h["name"], h["isin"], h["value"]) for h in reader.read()] == [
        ("Example Bank", BANK, 1000),
        ("A Fund", None, 200),
        ("B Fund", None, 300),
    ]
    assert "3 holding(s) have no correct ISIN" in reader.notes[0] and "A Fund; B Fund; C Fund" in reader.notes[0]
    assert "C Fund" in reader.notes[1] and len(reader.notes) == 2

    # Without a quantity it can be a subtotal. To count it could count money two times.
    file.write_text(f"{header}{share}Equity,,,1000\n,Sub-total,,1000\n")
    reader = readers.StatementReader(file)
    assert len(reader.read()) == 1
    assert len(reader.notes) == 1 and "left out 1 row(s)" in reader.notes[0] and "Equity" in reader.notes[0]

    # Without a name column, the ISIN with a mistake is the name.
    file.write_text(f"ISIN,Quantity,Value\n{BANK},1,10\nINF12,1,20\n")
    assert [h["name"] for h in readers.StatementReader(file).read()] == [BANK, "INF12"]

    # A complete statement has no notes.
    file.write_text(f"{header}{share}Grand Total,,,1000\nThis is not advice,,,\n")
    reader = readers.StatementReader(file)
    assert len(reader.read()) == 1 and not reader.notes


@pytest.mark.parametrize("first, second", [("", "INF000A01011"), ("INF000A01011", "")])
def test_a_second_sheet_does_not_count_a_holding_again(tmp_path, first, second):
    header = ["Name", "ISIN", "Quantity", "Value"]
    sheets = [[header, ["A Fund", isin, 5, 100]] for isin in (first, second)]
    (tmp_path / "a.xlsx").write_bytes(book(*sheets))
    assert [h["value"] for h in readers.StatementReader(tmp_path / "a.xlsx").read()] == [100]


def test_the_help_and_the_assistants_know_the_user_guide(capsys):
    assert cli.main(["help"]) == 0
    assert core.USER_GUIDE in capsys.readouterr().out
    repository = pathlib.Path(__file__).parent.parent
    for address in (core.USER_GUIDE, core.USER_GUIDE_TEXT):
        assert (repository / address.split("/main/")[1]).is_file()
        assert address in (repository / "README.md").read_text(encoding="utf-8")


def test_account_statement_text():
    r = readers.holdings_in_text(
        "HDFC Mutual Fund\nABC1-HDFC Flexi Cap Fund - Direct Plan - Growth - ISIN: INF179K01UT0(Advisor: DIRECT)\n"
        "Opening Unit Balance: 0.000\n01-Dec-2026 Purchase 5,000.00 2.054 2,434.00 2.054\n"
        "Closing Unit Balance: 33.272 NAV on 24-Dec-2026: INR 2,434.444 Total Cost Value: 74,000.00 Market Value on 24-Dec-2026: INR 80,998.82\n"
        "JM Flexicap Fund - ISIN: INF192K01CC7\nClosing Unit Balance: 10.000 NAV on 24-Dec-2026: INR 118.50\n"
    )
    assert [(x["isin"], x["value"]) for x in r] == [("INF179K01UT0", 80998.82), ("INF192K01CC7", 1185.0)]
    assert r[0]["name"].startswith("HDFC Flexi Cap Fund")


CAS = (
    "Consolidated Account Statement\nHDFC Flexi Cap Fund - Direct Plan - ISIN: {}\n"
    "Closing Unit Balance:   33.272      NAV on 24-Dec-2026:  INR 2,434.444\n"
    "Market Value on 24-Dec-2026:      INR 80,998.82\n"
)


@pytest.mark.parametrize(
    "seen, isin, ocr",
    [
        ("INF179K01UT0", "INF179K01UT0", False),
        ("INF179K01UT0", "INF179K01UT0", True),
        ("INF179KO1UTO", None, True),
        ("INFL79KO1LUTO", None, True),
    ],
)  # what OCR really gave: use the name
def test_pdf_uses_ocr_only_for_scans(tmp_path, monkeypatch, seen, isin, ocr):
    asked = []

    def reader(data, password=None, ocr=False):
        asked.append(ocr)
        return ["" if needs_ocr and not ocr else CAS.format(seen)]

    needs_ocr = ocr
    monkeypatch.setattr(readers, "read_pdf_pages", reader)
    (tmp_path / "s.pdf").write_bytes(b"%PDF-1.7")
    statement = readers.StatementReader(tmp_path / "s.pdf")
    r = statement.read()
    assert r == [{"isin": isin, "name": "HDFC Flexi Cap Fund - Direct Plan", "value": 80998.82, "type": None}]
    assert asked == ([False, True] if ocr else [False]) and len(statement.notes) == ocr


def test_isin_check_digit():
    assert all(
        readers.has_valid_check_digit(i) for i in ("INF179K01UT0", "INF204K01XI3", "INE090A01021", "US0378331005")
    )
    assert not readers.has_valid_check_digit("INF179K01UT1") and not readers.has_valid_check_digit("INF179K0IUT0")


def test_positions_by_column_not_broker():
    for row in (
        {"fund": "X FUND", "tradingsymbol": "INF000A01011", "quantity": 10, "last_price": 2.5},
        {"Scheme": "X FUND", "ISIN": "INF000A01011", "Units": "10", "NAV": "2.5"},
    ):
        assert readers.normalise_positions([row])[0] == {
            "isin": "INF000A01011",
            "name": "X FUND",
            "value": 25,
            "type": None,
        }
    with pytest.raises(ValueError):
        readers.normalise_positions([{"name": "X"}])


# -----------------------------------------------------------------------------
# Front ends
# -----------------------------------------------------------------------------


def test_optional_tools_are_suggestions_only(f):
    r = core.check_setup(f, ["Kite_MCP", "translation-response"])
    assert r["ready"] and r["optional"][0]["found"] == ["Kite_MCP"]
    assert r["optional"][1]["found"] == [] and "NSE" in r["optional"][1]["suggestion"]
    assert core.optional_tools(["nse-bhavcopy"])[1]["found"] == ["nse-bhavcopy"]


def test_only_server_names_are_read(tmp_path):
    (tmp_path / ".claude.json").write_text(json.dumps({"mcpServers": {"kite": {"env": {"KEY": "secret"}}}}))
    (tmp_path / ".mcp.json").write_text("not json")
    assert core.configured_servers(tmp_path, tmp_path) == ["kite"]


def test_cli(f, tmp_path, capsys, monkeypatch):
    f.store.save_list(datetime.date.today().isoformat(), f.registry().schemes)
    monkeypatch.setattr(
        sources.WebClient, "request", lambda *a, **k: (_ for _ in ()).throw(sources.RefusedError("offline"))
    )
    monkeypatch.setattr(pathlib.Path, "home", lambda: tmp_path)
    d = ["--data", str(f.store.root)]
    assert cli.main([*d, "--json", "get", "example", "flexi", "--month", "2026-11"]) == 0
    assert json.loads(capsys.readouterr().out)["holdings"][0]["isin"] == BANK
    p = tmp_path / "p.csv"
    p.write_text(f"isin,name,value\nINF000A01011,x fund,50\n{BANK},Bank,50\n")
    for a in (
        ["get", "Example Flexi Cap Fund", "--month", "2026-11"],
        ["init"],
        ["lookthrough", str(p), "--month", "2026-11"],
        ["compare", "example flexi", "example large", "--month", "2026-11"],
    ):
        assert cli.main([*d, *a]) == 0
    assert cli.main([*d, "get", "example"]) == 1
    assert "- Example Flexi Cap Fund" in capsys.readouterr().err


def test_mcp_over_stdio(f):
    from mcp import ClientSession
    from mcp import StdioServerParameters
    from mcp.client.stdio import stdio_client

    f.store.save_list(datetime.date.today().isoformat(), f.registry().schemes)

    prompts = []

    async def go():
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "anveshi.cli", "--data", str(f.store.root), "mcp"], env=dict(os.environ)
        )
        async with stdio_client(params) as streams, ClientSession(streams[0], streams[1]) as s:
            await s.initialize()
            tools = {t.name: t for t in (await s.list_tools()).tools}
            prompts.extend(prompt.name for prompt in (await s.list_prompts()).prompts)
            out = []
            for name, args in (
                ("get_fund", {"fund": "example flexi", "month": "2026-11"}),
                ("get_fund", {"fund": "example"}),
                ("what_anveshi_can_do", {"available_tools": ["kite"]}),
                ("compare_funds", {"funds": ["example flexi", "example large"], "month": "2026-11"}),
                ("who_owns", {"company": "bank", "top": 1}),
            ):
                out.append(json.loads((await s.call_tool(name, args)).content[0].text))
            return tools, out

    tools, (got, choose, setup, both, who) = asyncio.run(asyncio.wait_for(go(), 60))
    assert who["status"] == "ok" and who["funds_total"] == 2 and len(who["funds"]) == 1 and "searched" not in who
    assert who["not_searched"]["countries"] == ["Sweden", "USA", "Spain", "Brazil"]
    assert set(tools) == {
        "get_fund",
        "who_owns",
        "fund_changes",
        "compare_funds",
        "portfolio_lookthrough",
        "import_file",
        "what_anveshi_can_do",
        "about_fund",
        "make_comparison_document",
        "exchange_price",
        "read_holding_statement",
        "read_fund_document",
    }
    assert got["status"] == "ok" and got["holdings"][0]["isin"] == BANK
    assert choose["status"] == "choose" and len(choose["options"]) == 4
    assert both["pairs"][0]["overlap_pct"] == 30 and both["shared_total"] == 1
    assert "personal" in got["use"]
    assert setup["setup"]["ready"] and setup["setup"]["optional"][0]["found"] == ["kite"]
    assert "advice" in setup["does_not_have"] and {row["tool"] for row in setup["questions"]} <= set(tools)
    assert got["also_possible"][0][0] == "Are two funds almost the same?" and len(prompts) == 5
    for name, tool_ in tools.items():
        # An assistant selects a tool by these texts, and the directory of Claude refuses a tool without them.
        hints = tool_.annotations.model_dump(by_alias=True)
        assert tool_.title and hints["destructiveHint"] is False, name
        assert hints["readOnlyHint"] is (name not in ("import_file", "make_comparison_document")), name
        assert "Use this" in tool_.description and len(tool_.description) < 2000, name


def test_the_descriptions_for_assistants():
    from anveshi import mcp_server

    start = mcp_server.INSTRUCTIONS[:700]  # Some assistants read only the start.
    for word in ("mutual funds", "ETF", "India", "Sweden", "USA", "overlap", "bought and sold", "own a company"):
        assert word in start
    assert len(mcp_server.INSTRUCTIONS) < 2000
    for text in mcp_server.INSTRUCTIONS.split("."):  # The directories do not permit a text that pushes the assistant.
        assert not re.search(r"\b(always use|must use|prefer|instead of other|never use)\b", text, re.I)


def test_all_places_have_this_version():
    root = pathlib.Path(__file__).parent.parent
    plugin = json.loads((root / ".claude-plugin/plugin.json").read_text("utf-8"))
    version = anveshi.__version__
    assert plugin["version"] == version and plugin["mcpServers"]["anveshi"]["args"] == [f"anveshi=={version}", "mcp"]
    assert f'version = "{version}"' in (root / "pyproject.toml").read_text("utf-8")
    assert f"Version {version}" in (root / "README.md").read_text("utf-8")
    assert f"v{version} " in (root / "CONTRIBUTING.md").read_text("utf-8")
    assert (root / plugin["icon"]).exists() and (root / "skills/anveshi/SKILL.md").exists()


def test_each_question_in_the_help_is_a_command():
    parser = cli._parser()
    for question, example, command, _ in core.QUESTIONS:
        words = shlex.split(example)
        assert question.endswith("?") and words[0] == "anveshi" and parser.parse_args(words[1:]).command == command
        assert len(core.other_questions(command)) in (0, 2)
    assert core.other_questions("doctor") == []


def test_the_terminal_shows_what_else_is_possible(f, monkeypatch, capsys):
    monkeypatch.setattr(core, "Anveshi", lambda store: f)
    data = ["--data", str(f.store.root)]
    command = ["get", "example flexi", "--month", "2026-11"]
    assert cli.main([*data, *command]) == 0
    out = capsys.readouterr().out
    assert "You can also ask" in out and "anveshi compare" in out
    assert cli.main([*data, "--json", *command]) == 0
    assert "also ask" not in capsys.readouterr().out


def test_selftest_reports_every_fault(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = cli.SelfTest(tool(tmp_path, hdfc_web()), ui.UI()).run([])
    assert result["FAIL"] and result["PASS"]
    body = (tmp_path / "anveshi-report.txt").read_text("utf-8")
    assert "[PASS  ] Holdings, HDFC Flexi Cap Fund" in body and "[MANUAL] Holdings, HSBC" not in body
    assert body.count("[") >= 17


def printed(monkeypatch, columns, encoding, show):
    """Returns the lines that a terminal of this width shows."""
    monkeypatch.setenv("COLUMNS", str(columns))
    monkeypatch.setenv("NO_COLOR", "1")
    raw = io.BytesIO()
    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding=encoding))
        show(ui.UI("MYTOOL"))
        sys.stdout.flush()
        return raw.getvalue().decode(encoding).splitlines()


@pytest.mark.parametrize("columns", [60, 80, 200])
@pytest.mark.parametrize("encoding", ["utf-8", "ascii"])
def test_frames_are_straight_and_fit(f, monkeypatch, columns, encoding):
    def show(look):
        cli.CompareCommand(f, look).show(f.compare(["example flexi", "example large"]))
        cli.CompareCommand(f, look).show(f.compare(["example flexi", "example large", "example fund of funds"]))
        cli.GetCommand(f, look).show(f.get("example flexi"))
        look.facts("A very long title " * 9, [["Name", "a long value " * 30 + "\nsecond"], ["Empty", ""]])
        look.table("Empty", ["A", "B"], [])
        look.table("Strange", ["Name"], [["two\nlines\x1b[31m\tand marks"]])

    lines = printed(monkeypatch, columns, encoding, show)
    framed = [line for line in lines if line[:1] in ("│", "|", "╭", "╰", "+")]
    assert len(framed) > 25 and {len(line) for line in framed} == {min(columns, 80)}


def test_a_number_is_never_cut(monkeypatch):
    row = ["A very long name of a fund", *[100.25] * 9]
    lines = printed(monkeypatch, 40, "utf-8", lambda look: look.table("T", ["Name", *"abcdefghi"], [row]))
    assert lines[2].count("100.25") == 9 and "A very …" in lines[2]


def test_facts_keep_all_words(monkeypatch):
    words = [f"word{number}" for number in range(60)]
    lines = printed(monkeypatch, 40, "utf-8", lambda look: look.facts("T", [["Name " * 9, " ".join(words)]]))
    assert re.findall(r"word\d+", " ".join(lines)) == words
    assert " ".join(lines).count("Name") == 9


@pytest.mark.parametrize("percent, filled", [(-5, 0), (0, 0), (0.2, 1), (50, 10), (100, 20), (104, 20)])
def test_bar(monkeypatch, percent, filled):
    monkeypatch.setattr(ui.UI, "can_draw", lambda self: True)
    assert ui.UI().bar(percent) == "█" * filled + "░" * (20 - filled)


def test_percentages_get_a_background(monkeypatch, capsys):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("FORCE_COLOR", "1")
    look = ui.UI()
    look.table("T", ["Name", "A"], [["x", 5.0], ["y", 45.0], ["z", 100.0], ["-", "-"]], shaded=["A"])
    look.table("T", ["Name"], [["words are not shaded"]], shaded=["Name"])
    look.table("T", ["Name", "A"], [["x", "7.0"]], shaded=["A"], step=6)
    out = capsys.readouterr().out
    assert f"\033[{look.shades[2]}m 45.00" in out and f"\033[{look.shades[4]}m100.00" in out
    assert f"\033[{look.shades[1]}m7.0" in out


def test_only_the_ui_prints():
    """One look for all commands: no other file can print."""
    for module in (cli, core, readers, sources):
        for node in ast.walk(ast.parse(inspect.getsource(module))):
            assert not (isinstance(node, ast.Name) and node.id == "print"), module.__name__


def test_other_tools_can_use_the_ui(monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    ui.UI("MYTOOL").info("hello")
    assert capsys.readouterr().err == "MYTOOL-INFO: hello\n"
    imported = re.findall(r"^ *(?:from|import) (\w+)", inspect.getsource(ui), re.M)
    assert "anveshi" not in imported and set(imported) <= set(sys.stdlib_module_names)


class Keys(ui.Screen):
    """A pretend terminal: the keys are a list, and it keeps each drawing."""

    def __init__(self, keys, size=(125, 27)):
        super().__init__(ui.UI())
        self.keys, self.window, self.shots, self.is_closed = list(keys), size, [], False

    def is_possible(self):
        return True

    def open(self):
        pass

    def close(self):
        self.is_closed = True

    def size(self):
        return self.window

    def draw(self, lines=()):
        self.shots.append("\n".join(lines))

    def key(self):
        return self.keys.pop(0) if self.keys else "end"


@pytest.fixture
def play(f, monkeypatch):
    """Plays the full screen with these funds and keys. Returns the FullScreen and what the user saw."""
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setattr(ui.UI, "can_draw", lambda self: True)

    def go(names, keys, size=(125, 27)):
        screen = Keys(keys, size)
        full = cli.FullScreen(f, screen)
        full.run(names)
        assert screen.is_closed
        return full, screen.shots

    return go


THREE = ["example flexi", "example large", "example fund of funds"]


def test_full_screen_shows_the_selected_pair(play):
    _, shots = play(THREE, ["left", "2", "3", "q"])
    assert "Flexi Cap and Fund of Funds: 2 shared stocks" in shots[-4] and "What does each fund add?" in shots[-4]
    assert "1 Overlap" in shots[-4] and "3 funds | 30 Nov 2026" in shots[-4]
    assert "Why do they overlap?" in shots[-2] and "shared industries" in shots[-2]
    assert "Example Bank Ltd" in shots[-1] and "INDUSTRY" in shots[-1]


def test_full_screen_arrows_never_select_a_fund_with_itself(play):
    for keys in itertools.product(["up", "down", "left", "right"], repeat=5):
        full, _ = play(THREE, keys)
        assert full.row != full.column and 0 <= full.row <= 2 and 0 <= full.column <= 2


def test_full_screen_adds_and_removes_funds(play):
    full, shots = play([], ["a", *"example large", "enter", "a", *"example", "enter", "down", "up", "enter", "q"])
    assert "Press a, then type" in shots[0] and len(full.funds) == 2 and full.result["pairs"]
    full, shots = play(THREE, ["d", "enter", "d", "enter", "d", "enter", "enter", "down", "1", "2", "3", "4", "q"])
    assert full.funds == [] and full.names == {} and "Press a, then type" in shots[-1]


@pytest.mark.parametrize(
    "names, words",
    [
        (["example flexi", "Example Flexi Cap Fund"], "already on the screen"),
        (["nothing like this"], "did not find a fund"),
        (["example unlisted"], "you must get this file yourself"),
        (["example"], "select one"),
    ],
)
def test_full_screen_tells_what_is_wrong(play, names, words):
    _, shots = play(names, ["escape", "q"])
    assert any(words in shot for shot in shots)


def test_full_screen_with_five_funds_does_not_add_one_more(play):
    screen = Keys(["a", "escape", "q"])
    full = cli.FullScreen(None, screen)
    full.funds = [{"scheme": str(n), "as_of": "2026-11-30", "holdings": []} for n in range(5)]
    full.press("a")
    assert "Press d to remove one" in screen.shots[-1]


def test_full_screen_shows_changes_after_enter(f, play):
    f.import_bytes("old.xlsx", book(sheet(when="October 31, 2026", lines=((SOFT, "Soft", "IT", 40),))))
    _, shots = play(["example flexi"], ["4", "enter", "enter", "q"])
    assert "Press Enter to see what" in shots[-4] and "Exited" in shots[-1] and "2026-10-31 to 2026-11-30" in shots[-1]
    _, shots = play(["example large"], ["4", "enter", "x", "q"])
    assert any("the monthly portfolio file for 2026-10" in shot for shot in shots)


@pytest.mark.parametrize("size", [(20, 5), (60, 16), (80, 24), (109, 30), (110, 30), (125, 27), (300, 90)])
def test_full_screen_fits_in_each_window(play, size):
    keys = ["2", "3", "enter", "page down", "page down", "page up", "4", "1", "enter", "escape"]
    _, shots = play(THREE, keys, size)
    for shot in shots[3:]:
        lines = shot.split("\n")
        assert len(lines) <= size[1] and max(len(line) for line in lines) <= max(size[0], 80)


def test_full_screen_needs_a_terminal(f):
    with pytest.raises(ValueError, match="needs a terminal"):
        cli.FullScreen(f, ui.Screen(ui.UI())).run([])
    with pytest.raises(SystemExit):
        cli.main([])


def test_keys_of_a_real_terminal(monkeypatch):
    screen = ui.Screen(ui.UI())
    screen.typed = "a\033[A\033OB\033[5~\033[15~\r\x7fé\x00"
    expected = ["a", "up", "down", "page up", "", "enter", "backspace", "é", ""]
    assert [screen.key() for _ in expected] == expected
    screen.typed = "\033"
    assert screen.key() == "escape"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows does not have this kind of terminal")
def test_full_screen_gives_the_terminal_back(f, tmp_path):
    import pty
    import termios

    f.store.save_list(datetime.date.today().isoformat(), f.registry().schemes)
    ours, theirs = pty.openpty()
    before = termios.tcgetattr(theirs)
    command = [sys.executable, "-m", "anveshi.cli", "--data", str(f.store.root), "screen", "example flexi"]
    process = subprocess.Popen([*command, "--month", "2026-11"], stdin=theirs, stdout=theirs, stderr=theirs)
    seen = b""
    while b"q: quit" not in seen and process.poll() is None:
        if select.select([ours], [], [], 1)[0]:
            seen += os.read(ours, 9999)
    assert b"Example Flexi Cap" in seen
    os.write(ours, b"q")
    while process.poll() is None:  # macOS waits until someone reads the last text.
        if select.select([ours], [], [], 1)[0]:
            seen += os.read(ours, 9999)
    assert process.returncode == 0
    while select.select([ours], [], [], 0)[0]:
        seen += os.read(ours, 9999)
    after = termios.tcgetattr(theirs)
    if sys.platform == "darwin":
        after[3] &= ~0x20000000  # PENDIN: macOS sets this itself, until someone reads the next key.
    assert b"\033[?1049l" in seen and after == before


class _WindowsProgram:
    """A program in a real terminal of Windows."""

    def __init__(self, *words):
        import winpty

        self.process = winpty.PtyProcess.spawn([sys.executable, *words], dimensions=(30, 120))
        self.pieces = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        with contextlib.suppress(EOFError):
            while True:
                self.pieces.put(self.process.read(9999))

    def press(self, key, words):
        """Presses a key, then waits for words."""
        self.process.write(key)
        return self.wait_for(words)

    def wait_for(self, words):
        seen = ""
        while words not in seen:
            seen += self.pieces.get(timeout=30)
        return seen


@pytest.fixture
def windows_program():
    programs = []

    def start(*words):
        programs.append(_WindowsProgram(*words))
        return programs[-1]

    yield start
    for program in programs:
        program.process.terminate(force=True)  # Without this, a failed test never ends.


@pytest.mark.skipif(sys.platform != "win32", reason="Only Windows has this kind of terminal")
def test_full_screen_works_on_windows(f, windows_program):
    f.store.save_list(datetime.date.today().isoformat(), f.registry().schemes)
    words = ["-m", "anveshi.cli", "--data", str(f.store.root), "screen", "example flexi", "--month", "2026-11"]
    program = windows_program(*words)
    first = program.wait_for("q: quit")
    assert "Example Flexi Cap" in first and "╭─" in first and "\033[38;5;75m" in first
    program.press("3", "HOLDING")
    program.press("q", "personal")
    assert program.process.wait() == 0


@pytest.mark.skipif(sys.platform != "win32", reason="Only Windows has this kind of terminal")
def test_special_keys_work_on_windows(windows_program):
    code = """
from anveshi import ui
screen = ui.Screen(ui.UI())
print("<ready>", flush=True)
while True:
    key = screen.key()
    if key:
        print(f"<{key}>", flush=True)
"""
    program = windows_program("-c", code)
    program.wait_for("<ready>")
    for typed, key in [("a", "a"), ("\033[A", "up"), ("\033[B", "down"), ("\033[C", "right"), ("\033[D", "left")]:
        program.press(typed, f"<{key}>")
    for typed, key in [("\033[5~", "page up"), ("\033[6~", "page down"), ("\r", "enter"), ("\x7f", "backspace")]:
        program.press(typed, f"<{key}>")


@pytest.mark.parametrize("typed, keys", [("\xe0H", ["up"]), ("\0Q", ["page down"]), ("a\r", ["a", "enter"])])
def test_keys_of_a_windows_terminal(monkeypatch, typed, keys):
    letters = list(typed)
    keyboard = types.SimpleNamespace(kbhit=lambda: bool(letters), getwch=lambda: letters.pop(0))
    monkeypatch.setattr(ui, "msvcrt", keyboard, raising=False)
    screen = ui.Screen(ui.UI())
    screen.terminal = ui.WindowsTerminal()
    assert [screen.key() for _ in keys] == keys
    assert screen.terminal.read(0) == ""
    letters.append("\x03")
    with pytest.raises(KeyboardInterrupt):
        screen.key()


def test_a_terminal_without_a_size_gets_the_usual_one(monkeypatch):
    monkeypatch.setattr(ui.shutil, "get_terminal_size", lambda: os.terminal_size((0, 0)))
    assert ui.Screen(ui.UI()).size() == (80, 24)


class _Terminal(io.StringIO):
    def isatty(self):
        return True


@pytest.mark.parametrize(
    "level, start",
    [
        ("info", "\033[32mANVESHI-INFO: hello"),
        ("warning", "\033[38;5;208mANVESHI-WARNING: hello"),
        ("error", "\033[31mANVESHI-ERROR: hello"),
    ],
)
def test_messages_have_a_tag_and_a_colour(monkeypatch, capsys, level, start):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    terminal = _Terminal()
    with monkeypatch.context() as m:
        m.setattr(sys, "stderr", terminal)
        getattr(ui.UI(), level)("hello")
        assert terminal.getvalue() == f"{start}\033[0m\n"
        m.setenv("NO_COLOR", "1")
        getattr(ui.UI(), level)("again")
        assert terminal.getvalue().endswith(": again\n")
    getattr(ui.UI(), level)("hello")  # Not a terminal: a file or a pipe.
    out, err = capsys.readouterr()
    assert out == "" and "\033" not in err and err.startswith("ANVESHI-")


def test_json_output_has_no_messages(f, tmp_path, capsys):
    sheet = tmp_path / "bad.csv"
    sheet.write_text("hello")
    data = ["--data", str(tmp_path)]
    assert cli.main([*data, "--json", "import", str(sheet)]) == 1
    assert json.loads(capsys.readouterr().out)["errors"]
    assert cli.main([*data, "import", str(sheet)]) == 1
    assert "ANVESHI-ERROR: Not imported" in capsys.readouterr().err


def test_a_mistake_in_a_command_is_an_error_message(capsys):
    with pytest.raises(SystemExit):
        cli.main(["price"])
    err = capsys.readouterr().err
    assert err.startswith("ANVESHI-ERROR:") and "anveshi help price" in err


# -----------------------------------------------------------------------------
# Mistakes and damage: always a clear message, never a crash or a wrong number
# -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name, content, message",
    [
        ("a.xlsx", b"", "is empty"),
        ("a.xlsx", book(sheet())[:900], "damaged"),
        ("a.xls", b"\xd0\xcf\x11\xe0" + b"x" * 600, "damaged"),
        ("a.zip", b"PK\x03\x04xx", "damaged"),
        ("a.xls", b"<html>blocked</html>", "web page"),
        ("a.png", b"\x89PNG", "not a PDF, Excel, CSV"),
        ("a.pdf", b"%PDF-1.4 x", "could not read"),
        ("a.json", b"{bad", "JSON"),
        ("a.json", b"[1]", "Each holding"),
        ("a.csv", b"name,value\nX Fund,inf\n", "did not find holdings"),
    ],
)
def test_wrong_files_give_a_clear_message(tmp_path, capsys, name, content, message):
    (tmp_path / name).write_bytes(content)
    assert cli.main(["--data", str(tmp_path / "data"), "lookthrough", str(tmp_path / name)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("ANVESHI-ERROR:") and message in err


def test_missing_file_and_folder(tmp_path, capsys):
    assert cli.main(["read", str(tmp_path / "nope.pdf")]) == 1 and cli.main(["read", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "did not find the file" in err and "is a folder" in err and "Errno" not in err


def test_csv_files_of_european_excel(tmp_path):
    file = tmp_path / "a.csv"
    file.write_bytes("Fund Name;Units;NAV;Value\nA Fund;33,272;24,44;1.234,50\nB Fund;2;5,5;\n".encode("utf-16"))
    assert [h["value"] for h in statements_of(file)] == [1234.5, 11]
    file.write_text("Fund Name;Value\nA Fund;1,00,234.50\nB Fund;33.272\n")
    assert [h["value"] for h in statements_of(file)] == [100234.5, 33.272]


def statements_of(file):
    return readers.StatementReader(file).read()


def test_a_holding_without_a_value_is_not_silent(tmp_path):
    (tmp_path / "a.csv").write_text("Fund Name,Value\nA Fund,5\nB Fund,\n")
    reader = readers.StatementReader(tmp_path / "a.csv")
    assert len(reader.read()) == 1 and "B Fund" in reader.notes[0]


def test_damaged_saved_data_is_read_again(tmp_path):
    first = tool(tmp_path, hdfc_web())
    first.get("hdfc flexi cap")
    for file in first.store.root.rglob("*.json"):
        file.write_text("{bad")
    assert tool(tmp_path, hdfc_web()).get("hdfc flexi cap")["holdings"]
    assert not list(first.store.root.rglob("*.new"))


def test_data_folder_that_cannot_be_used(tmp_path):
    (tmp_path / "data").write_text("a file, not a folder")
    with pytest.raises(ValueError, match="cannot save in the data folder"):
        tool(tmp_path, hdfc_web()).get("hdfc flexi cap")


def test_questions_without_sense(f):
    with pytest.raises(ValueError, match="same fund"):
        f.compare(["Example Flexi Cap Fund", "example flexi cap"])
    with pytest.raises(ValueError, match="before the second"):
        f.changes("Example Flexi Cap Fund", "2026-11", "2026-11")


@pytest.mark.parametrize("answer", [None, [], {}, "", 5, [1], {"data": {"files": [1]}}, {"data": 1}])
def test_a_changed_website_gives_the_steps(tmp_path, answer):
    web = Web({sources.NAV_FILE: NAV, "https://cms.hdfcfund.com": answer})
    with pytest.raises(sources.UserStepError):
        tool(tmp_path, web).get("hdfc flexi cap")


def test_a_site_that_is_down_is_not_tried_again():
    client, calls = sources.WebClient(delay=0), []

    def fail(*args, **kwargs):
        calls.append(args)
        raise requests.ConnectionError

    client.session.request = fail
    for _ in range(3):
        with pytest.raises(sources.RefusedError, match="could not be reached"):
            client.request("GET", "https://x.test/a")
    assert len(calls) == 1


@pytest.mark.parametrize(
    "error, code, message",
    [
        (KeyboardInterrupt(), 130, "You stopped"),
        (TypeError("x"), 1, "The tool has a fault. Report this text: TypeError"),
    ],
)
def test_no_traceback_for_the_user(monkeypatch, capsys, error, code, message):
    def fail(*args):
        raise error

    monkeypatch.setattr(cli, "_run", fail)
    assert cli.main(["init"]) == code
    err = capsys.readouterr().err
    assert message in err and "Traceback" not in err


@pytest.mark.parametrize(
    "amc, address",
    [
        ("HDFC Mutual Fund", "https://cms.hdfcfund.com/en/hdfc/api/v2/disclosures/monthfortportfolio"),
        ("ICICI Prudential Mutual Fund", "https://apps.digital.icicipruamc.com/nms/v1/downloads/files"),
        ("Invesco Mutual Fund", "https://invescomutualfund.com/api/ClassificationCompleteMonthlyHoldings"),
        (
            "Motilal Oswal Mutual Fund",
            "https://www.motilaloswalmf.com/content/aem-cloud-dept-backend-motilal-oswal/api/search-documents.json",
        ),
        (
            "Nippon India Mutual Fund",
            "https://mf.nipponindiaim.com/investor-service/downloads/factsheet-portfolio-and-other-disclosures",
        ),
        ("quant Mutual Fund", "https://quantmutual.com/statutorydisclosures.aspx/displaydisclouser"),
    ],
)
def test_the_exact_address_of_each_source(amc, address):
    web = Web({})
    with pytest.raises(sources.RefusedError):
        find_files(web, amc, "2026-08")
    assert web.asked == [address]


def test_the_code_stays_plain():
    """No nested one-liners: a newcomer must be able to read each line."""
    loops = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    for file in pathlib.Path(core.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text("utf-8"))):
            place = f"{file.name}, line {getattr(node, 'lineno', 0)}"
            assert not isinstance(node, (ast.IfExp, ast.NamedExpr)), place
            if isinstance(node, loops):
                inside = [part for part in ast.walk(node) if isinstance(part, loops)]
                assert len(inside) == 1 and len(node.generators) == 1, place


# -----------------------------------------------------------------------------
# Help and doctor
# -----------------------------------------------------------------------------


def test_help_shows_each_command(monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    assert cli.main(["help"]) == 0
    text = capsys.readouterr().out
    shown = [name for names in cli.HelpCommand().groups.values() for name in names]
    assert sorted(shown) == sorted(cli.COMMANDS)
    for name in cli.COMMANDS:
        assert re.search(rf"│ {name} +\w", text), name
    with pytest.raises(SystemExit) as stop:
        cli.main(["--help"])
    assert stop.value.code == 0 and capsys.readouterr().out == text


@pytest.mark.parametrize("name", list(cli.COMMANDS))
def test_help_for_one_command_has_examples_that_work(monkeypatch, capsys, name):
    monkeypatch.setenv("NO_COLOR", "1")
    assert cli.main(["help", name]) == 0
    text = capsys.readouterr().out
    assert cli.COMMANDS[name].examples
    for example in cli.COMMANDS[name].examples:
        assert example in text
        words = shlex.split(example)[1:]
        if words:
            assert cli._parser().parse_args(words).command == name
    with pytest.raises(SystemExit):
        cli.main([name, "--help"])
    assert capsys.readouterr().out == text


@pytest.mark.parametrize(
    "words, message",
    [
        (["hlep"], "Did you mean: anveshi help?"),
        (["docter"], "Did you mean: anveshi doctor?"),
        (["hdfc", "flexi", "cap"], "put “get” before its name"),
        (["compare"], "For help: anveshi help compare"),
    ],
)
def test_a_wrong_command_gets_a_useful_message(capsys, words, message):
    with pytest.raises(SystemExit) as stop:
        cli.main(words)
    assert stop.value.code == 2 and message in capsys.readouterr().err


def test_help_for_an_unknown_command(capsys):
    assert cli.main(["help", "comparr"]) == 1
    assert "Did you mean: anveshi compare?" in capsys.readouterr().err


class DoctorWeb:
    """A pretend WebClient for the doctor."""

    def __init__(self, bad=(), closed=(), problem="ConnectionError"):
        self.bad, self.closed, self.problem = bad, closed, problem

    def is_allowed(self, url):
        name = next(name for name, address in sources.WEBSITES.items() if address == url)
        if name in self.bad:
            raise sources.RefusedError(f"site could not be reached ({self.problem})")
        return name not in self.closed


def examine(monkeypatch, tmp_path, web=None):
    """Runs the doctor. Returns its result and its checks by name."""
    monkeypatch.setattr(sources, "WebClient", lambda: web or DoctorWeb())
    result = cli.Doctor(core.Store(tmp_path / "data"), ui.UI()).run()
    return result, {check["check"]: check for check in result["checks"]}


def test_doctor_on_a_good_computer(monkeypatch, tmp_path):
    result, checks = examine(monkeypatch, tmp_path)
    assert (
        result["faults"] == 0 and checks["Packages"]["state"] == "OK" and checks["NSE"]["detail"].startswith("answers")
    )
    assert not (tmp_path / "data").exists()  # It changes nothing.


def test_doctor_finds_websites_that_do_not_answer(monkeypatch, tmp_path):
    result, checks = examine(monkeypatch, tmp_path, DoctorWeb(bad=["BSE"], closed=["quant"]))
    assert result["faults"] == 0 and checks["BSE"]["state"] == checks["quant"]["state"] == "NOTE"
    assert "manual download" in checks["quant"]["advice"]
    result, checks = examine(monkeypatch, tmp_path, DoctorWeb(bad=["AMFI, list of funds"], problem="SSLError"))
    assert result["faults"] == 1 and "date and time" in checks["AMFI, list of funds"]["advice"]
    result, checks = examine(monkeypatch, tmp_path, DoctorWeb(bad=list(sources.WEBSITES)))
    assert result["faults"] == 1 and "internet connection" in checks["All"]["advice"] and "NSE" not in checks


def test_doctor_works_without_packages(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(core, "installed_version", lambda name: "")
    monkeypatch.setenv("ANVESHI_DATA", str(tmp_path))
    assert cli.main(["doctor"]) == 1
    printed = capsys.readouterr()
    assert "requests>=" in printed.out and "the package requests is missing" in printed.out
    assert "Do the steps above" in printed.err


def test_doctor_finds_a_package_that_does_not_load(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "liteparse", None)  # Python then refuses to import it.
    result, checks = examine(monkeypatch, tmp_path)
    assert result["faults"] == 2 and "liteparse" in checks["Packages"]["advice"]


def test_doctor_finds_problems_with_saved_data(monkeypatch, tmp_path):
    folder = tmp_path / "data/2026-08"
    folder.mkdir(parents=True)
    (folder / "broken.json").write_text("{", "utf-8")
    _, checks = examine(monkeypatch, tmp_path)
    assert "broken.json" in checks["Damaged files"]["advice"] and checks["Portfolios"]["detail"].startswith("0 saved")
    (tmp_path / "file").write_text("", "utf-8")
    result = cli.Doctor(core.Store(tmp_path / "file/data"), ui.UI()).run(is_offline=True)
    assert result["faults"] == 1


def test_doctor_does_not_show_the_home_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(pathlib.Path, "home", lambda: tmp_path)
    result, _ = examine(monkeypatch, tmp_path)
    assert all(str(tmp_path) not in check["detail"] for check in result["checks"])


# -----------------------------------------------------------------------------
# Requirements
# -----------------------------------------------------------------------------


def test_requirements_come_from_pyproject_and_are_here():
    rows = {row["check"]: row for row in core.check_requirements()}
    assert {"Python", "openpyxl", "xlrd", "defusedxml", "requests", "typst", "liteparse", "mcp", "Claude Code"} == set(
        rows
    )
    assert rows["requests"]["required"] and rows["mcp"]["required"]
    assert core.missing_requirements() == []


@pytest.mark.parametrize("version, detail", [("", "not installed"), ("2.4.9", "2.4.9 is too old; needs 2.31")])
def test_missing_or_old_package_stops_with_the_command(monkeypatch, capsys, version, detail):
    real = core.installed_version

    def fake(name=""):
        if name == "requests":
            return version
        return real(name)

    monkeypatch.setattr(core, "installed_version", fake)
    assert cli.main(["get", "hdfc flexi cap"]) == 1
    err = capsys.readouterr().err
    assert f"ANVESHI-ERROR: requests: {detail}" in err and re.search("pip install ['\"]requests>=2.31['\"]", err)


def test_old_python_is_reported(monkeypatch):
    monkeypatch.setattr(core, "MIN_PYTHON", (99, 0))
    assert "too old" in core.missing_requirements()[0]["detail"]


@pytest.mark.parametrize(
    "answers, works, code, message",
    [
        (["y"], True, 0, "installation is complete"),
        (["maybe", "", "YES"], True, 0, "installation is complete"),
        (["n"], True, 1, "run this command"),
        (["y"], False, 1, "installation did not work"),
    ],
)
def test_the_tool_asks_before_it_installs(monkeypatch, capsys, tmp_path, answers, works, code, message):
    versions = {"requests": ""}
    commands = []
    real = core.installed_version

    def fake_version(name=""):
        return versions.get(name, real(name))

    def fake_pip(command, **kwargs):
        commands.append(command)
        if works:
            versions["requests"] = "2.99"

    monkeypatch.setattr(core, "installed_version", fake_version)
    monkeypatch.setattr(core.subprocess, "run", fake_pip)
    monkeypatch.setattr(ui.UI, "can_ask", lambda self: True)
    monkeypatch.setattr("builtins.input", lambda: answers.pop(0))
    (tmp_path / "a.csv").write_text("Scheme Name,Benchmark\nA Fund,Nifty 50 TRI\n")
    assert cli.main(["read", str(tmp_path / "a.csv")]) == code
    out, err = capsys.readouterr()
    assert message in err and answers == [] and len(commands) == (message != "run this command")
    assert ("Nifty 50 TRI" in out) == (code == 0)  # After the installation, the command goes on.


# -----------------------------------------------------------------------------
# README
# -----------------------------------------------------------------------------


ROOT = pathlib.Path(__file__).parent.parent
DOCUMENTS = ("README.md", "CONTRIBUTING.md", "docs/install.md", "docs/guide.md", "docs/data.md")


def anchors(text):
    """The names that GitHub gives to the headings of a document."""
    names = set()
    for heading in re.findall(r"^#+ (.+)$", re.sub(r"```.*?```", "", text, flags=re.DOTALL), re.MULTILINE):
        names.add(re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-"))
    return names


@pytest.mark.parametrize("name", DOCUMENTS)
def test_each_link_and_command_in_the_documents_exists(name):
    text = (ROOT / name).read_text("utf-8")
    for link in re.findall(r"\]\(([^)\s]+)\)", text):
        link = link.replace("https://github.com/pavankubair/anveshi/blob/main/", f"{ROOT.as_posix()}/")
        link = link.replace("https://raw.githubusercontent.com/pavankubair/anveshi/main/", f"{ROOT.as_posix()}/")
        if link.startswith("https://"):
            continue
        file, _, anchor = link.partition("#")
        target = ROOT / name
        if file:
            target = (ROOT / name).parent / file
        assert target.exists(), link
        if anchor:
            assert anchor in anchors(target.read_text("utf-8")), link
    for command in re.findall(r"(?:^|`)anveshi (?:--json )?([a-z]+)", text, re.MULTILINE):
        assert command in cli.COMMANDS, command


def test_the_manual_describes_the_whole_program():
    manual = (ROOT / "docs/manual/anveshi-user-guide.tex").read_text("utf-8")
    words = [rf"\command{{{name}}}" for name in cli.COMMANDS]
    parser = cli._parser()
    for part in (parser, *parser.commands.values()):
        words += [name.split(" ")[0] for name, _ in part.option_rows if name.startswith("--")]
    server = (ROOT / "src/anveshi/mcp_server.py").read_text("utf-8")
    words += re.findall(r"^@server\.tool.*\ndef (\w+)", server, re.MULTILINE)
    words += ["ANVESHI_DATA", "NO_COLOR", "FORCE_COLOR", core.LIST_FILE, core.SETTINGS_FILE]
    words += sources.AMC_PAGES.values()
    assert len(words) > 100
    assert [word for word in words if word not in manual] == []


def test_the_manual_is_for_this_version():
    manual = (ROOT / "docs/manual/anveshi-user-guide.tex").read_text("utf-8")
    assert f"\\newcommand{{\\guideversion}}{{{anveshi.__version__}}}" in manual
    pages = readers.read_pdf_pages((ROOT / "docs/anveshi-user-guide.pdf").read_bytes())
    assert f"Version {anveshi.__version__}" in pages[0]  # If not, make the PDF again.


def test_the_readme_has_the_installation_that_github_tests():
    guide = (ROOT / "docs/install.md").read_text("utf-8")
    boxes = dict(re.findall(r"<!-- install: (\w+) -->\n```\w+\n(.*?)```", guide, re.DOTALL))
    assert set(boxes) == {"windows", "macos", "linux"} and boxes["macos"] == boxes["linux"]
    readme = (ROOT / "README.md").read_text("utf-8")
    assert boxes["windows"] in readme and boxes["macos"] in readme


# -----------------------------------------------------------------------------
# Update
# -----------------------------------------------------------------------------


@pytest.fixture
def release(monkeypatch):
    """The newest release on a pretend GitHub, and the commands that the tool runs."""
    answer = {"tag_name": "v99.1.0", "body": "- New: \033[31mred\n- Better"}
    commands = []
    versions = {}
    real = core.installed_version
    monkeypatch.setattr(
        sources, "WebClient", lambda: Web({"https://api.github.com/repos/pavankubair/anveshi/": answer})
    )
    monkeypatch.setattr(core, "installed_version", lambda name="": versions.get(name) or real(name))
    monkeypatch.setattr(core, "is_development_copy", lambda: False)
    monkeypatch.setattr(core.subprocess, "run", lambda command, **kwargs: commands.append(command))
    answer["commands"] = commands
    answer["versions"] = versions
    return answer


def test_the_version_is_the_same_everywhere():
    text = (pathlib.Path(__file__).parent.parent / "pyproject.toml").read_text("utf-8")
    assert f'version = "{core.anveshi.__version__}"' in text


@pytest.mark.parametrize("command", ["update", "upgrade"])
def test_update_check_installs_nothing(release, capsys, command):
    assert cli.main([command, "--check"]) == 0
    out, err = capsys.readouterr()
    assert "99.1.0" in out and "- New: [31mred\n- Better" in out and "run: anveshi update" in err + out
    assert release["commands"] == []


def test_update_with_the_newest_version(release, capsys):
    release["tag_name"] = f"v{core.anveshi.__version__}"
    assert cli.main(["update"]) == 0
    assert "You have the newest version" in "".join(capsys.readouterr()) and release["commands"] == []


@pytest.mark.parametrize("answer, works, code", [("y", True, 0), ("y", False, 1), ("n", True, 0)])
def test_update_asks_first(release, monkeypatch, capsys, answer, works, code):
    monkeypatch.setattr(ui.UI, "can_ask", lambda self: True)
    monkeypatch.setattr("builtins.input", lambda: answer)
    if works:
        release["versions"]["anveshi"] = "99.1.0"
    assert cli.main(["update"]) == code
    address = "https://github.com/pavankubair/anveshi/archive/refs/tags/v99.1.0.zip"
    assert len(release["commands"]) == (answer == "y")
    for command in release["commands"]:
        assert command[1:4] == ["-m", "pip", "install"] and command[-1].endswith(f" @ {address}")
    text = "".join(capsys.readouterr())
    assert ("is installed" in text) is (answer == "y" and works)


def test_update_in_a_script_or_a_development_copy(release, monkeypatch, capsys):
    monkeypatch.setattr(ui.UI, "can_ask", lambda self: False)
    assert cli.main(["update"]) == 0 and "run this command" in "".join(capsys.readouterr())
    monkeypatch.setattr(core, "is_development_copy", lambda: True)
    assert cli.main(["update"]) == 0 and "git pull" in "".join(capsys.readouterr())
    assert release["commands"] == []


@pytest.mark.parametrize("name", ["latest", "v1.0", "v1.0.0/../../x", "v1.0.0 --index-url=x", "", None])
def test_update_refuses_an_unusual_name(release, capsys, name):
    release["tag_name"] = name
    assert cli.main(["update"]) == 1
    assert "unusual name" in capsys.readouterr().err and release["commands"] == []


def test_update_before_the_first_public_version(monkeypatch, capsys):
    def refuse(self, method, url):
        raise sources.RefusedError("api.github.com does not have this file (HTTP 404)")

    monkeypatch.setattr(sources.WebClient, "json", refuse)
    assert cli.main(["update", "--check"]) == 1
    assert "no release of Anveshi yet" in capsys.readouterr().err


# -----------------------------------------------------------------------------
# The page in the browser
# -----------------------------------------------------------------------------


@pytest.fixture
def server(f):
    """The real server, with the three saved funds."""
    server = web.WebServer(web.WebApp(f))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    thread.join(10)


def post(server, question, data=None, **headers):
    headers = {"X-Anveshi-Key": server.key, **headers}
    body = data
    if not isinstance(data, bytes):
        body = json.dumps(data or {}).encode()
    return requests.post(f"http://{server.host}/api/{question}", data=body, headers=headers, timeout=10)


def test_the_page_opens_only_with_its_key(server):
    answer = requests.get(server.address, timeout=10)
    assert answer.status_code == 200 and "Anveshi: Find your fund" in answer.text and "{{" not in answer.text
    policy = answer.headers["Content-Security-Policy"]
    assert "default-src 'none'" in policy and "unsafe" not in policy
    assert server.server_address[0] == "127.0.0.1"  # Other computers cannot reach it.
    base = f"http://{server.host}"
    for address in (base, f"{base}/?key=wrong", f"{base}/other?key={server.key}", f"{base}/../../etc/passwd"):
        assert requests.get(address, timeout=10).status_code == 403


def test_other_websites_cannot_ask_questions(server):
    assert post(server, "suggest", {"text": "example"}).status_code == 200
    for headers in ({"X-Anveshi-Key": "wrong"}, {"X-Anveshi-Key": ""}, {"Host": "evil.test"}):
        answer = post(server, "suggest", {"text": "example"}, **headers)
        assert answer.status_code == 403 and "Example" not in answer.text
    assert requests.get(server.address, headers={"Host": "evil.test"}, timeout=10).status_code == 403


def test_the_page_gets_the_same_answers_as_the_command(server, f):
    assert "Example Flexi Cap Fund" in post(server, "suggest", {"text": "CAP flexi"}).json()["names"]
    assert post(server, "suggest", {"text": " "}).json()["names"] == []
    fund = post(server, "fund", {"name": "example flexi"}).json()
    names = [fund["scheme"], "Example Large Fund"]
    result = post(server, "compare", {"names": names}).json()
    notes = result.pop("notes")
    assert result == json.loads(json.dumps(f.compare(names))) and notes == []
    assert [fund["short_name"] for fund in result["funds"]] == ["Flexi", "Large"]


def test_the_page_gets_clear_problems(server):
    unknown = post(server, "fund", {"name": "example"})
    assert unknown.status_code == 404 and len(unknown.json()["options"]) > 1
    assert post(server, "compare", {"names": "x"}).status_code == 400
    assert post(server, "nothing").status_code == 404
    assert post(server, "fund", b"not json").status_code == 404
    assert post(server, "import", b"rubbish", **{"X-File-Name": "a.xlsx"}).status_code == 400
    assert requests.post(
        f"http://{server.host}/api/fund", headers={"X-Anveshi-Key": server.key, "Content-Length": "x"}, timeout=10
    ).status_code in (400, 413)


def test_the_page_tells_how_to_get_a_missing_file(tmp_path):
    app = web.WebApp(tool(tmp_path, Web({"https://portal.amfiindia.com/spages/NAVAll.txt": NAV})))
    status, answer = app.answer("fund", {"name": "hdfc flexi cap"})
    assert status == 409 and answer["step"]["amc"] == "HDFC Mutual Fund" and answer["step"]["month"] == "2026-11"
    assert answer["step"]["page"].startswith("https://www.hdfcfund.com/")
    status, answer = app.add_file("../x.xlsx", book(sheet("HDFC Flexi Cap Fund", "November 30, 2026")))
    assert status == 200 and answer["saved"] == [{"scheme": "HDFC Flexi Cap Fund", "as_of": "2026-11-30"}]
    assert app.answer("fund", {"name": "hdfc flexi cap"})[0] == 200


FLEXI = ("HDFC Flexi Cap Fund", "November 30, 2026")


@pytest.fixture
def hdfc(tmp_path, monkeypatch):
    """A fund house that refuses programs, a folder for downloads with one old file, and no browser."""
    f = tool(tmp_path, Web({"https://portal.amfiindia.com/spages/NAVAll.txt": NAV}))
    f.downloads = tmp_path / "Downloads"
    f.downloads.mkdir()
    (f.downloads / "old.xlsx").write_bytes(book(sheet(*FLEXI)))
    f.opened = []
    monkeypatch.setattr(core, "downloads_folder", lambda: f.downloads)
    monkeypatch.setattr(cli.webbrowser, "open", f.opened.append)
    monkeypatch.setattr(web.DownloadWindow, "_find_program", lambda self: "")  # No test opens a browser of the user.
    return f


def step_of(f, name="hdfc flexi cap"):
    with pytest.raises(sources.UserStepError) as e:
        f.get(name)
    return e.value


def test_wait_for_a_file(hdfc):
    wait = core.FileWait(hdfc, step_of(hdfc))
    assert not wait.look() and not wait.look()  # The old file does not count.
    new = hdfc.downloads / "portfolio.xlsx"
    new.write_bytes(b"")  # Firefox starts with an empty file.
    part = hdfc.downloads / "portfolio.xlsx.part"
    part.write_bytes(b"x")
    assert not wait.look() and not wait.look()
    data = book(sheet(*FLEXI))
    new.write_bytes(data[:100])
    part.unlink()
    assert not wait.look()  # It is new, so the browser can still be busy.
    assert "sees portfolio.xlsx" in wait.message
    new.write_bytes(data)
    assert not wait.look()
    assert wait.look()
    assert hdfc.get("hdfc flexi cap")["as_of"] == "2026-11-30"
    assert [file.name for file in hdfc.downloads.iterdir()] == ["old.xlsx"]  # The folder is clean again.
    assert [file.name for file in wait.own_folder.iterdir()] == ["portfolio.xlsx"]
    assert hdfc.store.check_files()["damaged"] == []


def nippon_step(tmp_path, *months):
    """Nippon India shows the links on a page, and robots.txt does not permit the files."""
    links = "".join(f'<a href="/F/NIMF-MONTHLY-PORTFOLIO-{month}.xls">x</a>' for month in months)
    site = Web({sources.NAV_FILE: NAV, "https://mf.nipponindiaim.com/investor": links})
    get = site.request

    def request(method, url, **more):
        if "/F/" in url:
            raise sources.RefusedError("mf.nipponindiaim.com does not permit automated access (robots.txt)")
        return get(method, url, **more)

    site.request = request
    return step_of(tool(tmp_path, site), "nippon large cap")


def test_the_user_gets_the_address_of_the_file(tmp_path):
    step = nippon_step(tmp_path, "30-Nov-26", "31-Oct-26")
    assert (
        step.link == "https://mf.nipponindiaim.com/F/NIMF-MONTHLY-PORTFOLIO-30-Nov-26.xls" and step.month == "2026-11"
    )
    assert f"the download starts: {step.link}" in str(step) and "If it does not start, open https://mf." in str(step)
    step = nippon_step(tmp_path, "31-Oct-26")  # November is not published yet.
    assert step.link.endswith("31-Oct-26.xls") and step.month == "2026-10" and "month of Oct 2026" in step.file


def test_no_address_without_a_yes(tmp_path, monkeypatch):
    step = nippon_step(tmp_path, "30-Nov-26")
    opened = []
    monkeypatch.setattr(web.DownloadWindow, "open", lambda self, page, link: opened.append((page, link)) or True)
    monkeypatch.setattr(cli, "MINUTES_TO_WAIT", 0)
    f = tool(tmp_path, Web({}))
    monkeypatch.setattr(ui.UI, "ask", lambda self, question: False)
    assert not cli._get_file(f, ui.UI(), step) and opened == []
    monkeypatch.setattr(ui.UI, "ask", lambda self, question: "download the file now" in question)
    cli._get_file(f, ui.UI(), step)
    assert opened == [(step.page, step.link)]


def test_the_user_sees_which_file_to_select():
    step = sources.UserStepError("Nippon India Mutual Fund", "2026-11", "x", "https://x", "Nippon India Large Cap Fund")
    assert "2. Download “Monthly portfolio for the month of Nov 2026”. It is an Excel file." in str(step)
    assert "monthly portfolio file for 2026-11. It is an Excel file" in str(sources.UserStepError("Other", "2026-11"))


def test_wait_ignores_other_files(hdfc):
    wait = core.FileWait(hdfc, step_of(hdfc))
    private = hdfc.downloads / "salary.xlsx"
    private.write_bytes(book([["Name", "Amount"], ["Me", 1]]))
    (hdfc.downloads / "photo.jpg").write_bytes(b"x")
    wait.look()
    assert not wait.look() and "cannot use this file: salary.xlsx" in wait.message and private.exists()
    other = hdfc.downloads / "mid.xlsx"
    other.write_bytes(book(sheet("HDFC Mid Cap Fund", "November 30, 2026")))
    wait.look()
    assert not wait.look()
    assert (
        "HDFC Mid Cap Fund of 2026-11-30" in wait.message
        and "needs HDFC Flexi Cap Fund for 2026-11" in wait.message
        and "mid.xlsx" in wait.message
    )
    assert hdfc.store.find("HDFC Mid Cap Fund", "2026-11") is not None and not other.exists()


def test_in_the_window_of_anveshi_each_file_counts(hdfc, tmp_path):
    window_folder = tmp_path / "snap/files"
    wait = core.FileWait(hdfc, step_of(hdfc), window_folder)
    for name in ("a.xlsx.crdownload", ".com.google.Chrome.x1", "b.part"):
        (window_folder / name).write_bytes(b"x")
    assert not wait.look() and not wait.look() and wait.message == ""  # Not complete yet.
    (window_folder / "strange").write_bytes(b"%PDF-1.7")
    wait.look()
    assert not wait.look() and "strange is a PDF, probably a factsheet" in wait.message and "2026-11" in wait.message
    (window_folder / "portfolio").write_bytes(book(sheet(*FLEXI)))  # Without .xlsx.
    wait.look()
    assert wait.look() and (wait.own_folder / "portfolio").exists()


@pytest.mark.parametrize("name", ["google-chrome", "firefox"])
def test_the_settings_of_the_window(tmp_path, monkeypatch, name):
    program = tmp_path / name
    program.write_text("x")
    monkeypatch.setattr(web.DownloadWindow, "_find_program", lambda self: str(program))
    started = []

    class Process:
        def __init__(self, command, **more):
            started.append(command)
            self.is_open = True

        def poll(self):
            return None if self.is_open else 1

        def terminate(self):
            self.is_open = False

    monkeypatch.setattr(web.subprocess, "Popen", Process)
    monkeypatch.setattr(web.time, "sleep", lambda seconds: None)
    window = web.DownloadWindow(tmp_path / "data")
    assert not window.open("") and started == []
    assert window.open("https://www.example.com/", "https://www.example.com/a.xls")
    assert started[0][-2:] == ["https://www.example.com/", "https://www.example.com/a.xls"]
    if name == "firefox":
        lines = (window.settings / "user.js").read_text("utf-8")
        assert json.dumps(str(window.folder)) in lines and 'folderList", 2' in lines
    else:
        file = window.settings / "Default/Preferences"
        settings = json.loads(file.read_text("utf-8"))
        assert settings["download"]["default_directory"] == str(window.folder)
        file.write_text(json.dumps({**settings, "other": 1}), "utf-8")
        window.open("https://www.example.com/")
        assert json.loads(file.read_text("utf-8"))["other"] == 1  # What the browser saved stays.
    window.close()
    assert not window.process.is_open
    window.close()


@pytest.mark.parametrize("system", ["win32", "darwin", "linux"])
def test_find_a_browser(tmp_path, monkeypatch, system):
    monkeypatch.setenv("PROGRAMFILES", str(tmp_path / "nothing"))
    monkeypatch.setenv("PROGRAMFILES(X86)", str(tmp_path / "x86"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    edge = tmp_path / "x86/Microsoft/Edge/Application/msedge.exe"
    if system == "darwin":
        edge = tmp_path / "Applications/Firefox.app/Contents/MacOS/firefox"
    edge.parent.mkdir(parents=True)
    edge.write_text("x")
    monkeypatch.setattr(web.shutil, "which", lambda name: str(edge) if name == "firefox" else None)
    real = pathlib.Path.exists
    monkeypatch.setattr(pathlib.Path, "exists", lambda path: real(path) and not str(path).startswith("/Applications"))
    assert web.DownloadWindow(tmp_path / "data", tmp_path, system).program == str(edge)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Only Linux has snap packages")
def test_a_browser_of_ubuntu_cannot_write_in_a_hidden_folder(tmp_path, monkeypatch):
    program = tmp_path / "chromium-browser"
    program.write_text("#!/bin/sh\nexec /snap/bin/chromium\n")
    monkeypatch.setattr(web.DownloadWindow, "_find_program", lambda self: str(program))
    window = web.DownloadWindow(tmp_path / ".anveshi", tmp_path)
    assert window.folder == tmp_path / "snap/chromium/common/anveshi/files"


@pytest.mark.skipif(not os.environ.get("ANVESHI_TEST_BROWSER"), reason="It opens a real browser")
def test_a_real_browser_saves_in_the_folder(tmp_path):
    """The window gets a page and the address of a file. The file must not go to the downloads of this computer."""
    file = book(sheet(*FLEXI))

    class Site(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            if self.path.startswith("/p.xls"):
                self.send_header("Content-Type", "application/vnd.ms-excel")
                self.send_header("Content-Disposition", 'attachment; filename="NIMF-MONTHLY-PORTFOLIO-30-Nov-26.xls"')
                self.end_headers()
                self.wfile.write(file)
                return
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"The official page")

    site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    window = web.DownloadWindow(tmp_path / "data")
    print(window.program, window.folder)
    address = f"http://127.0.0.1:{site.server_port}/"
    assert window.open(address, f"{address}p.xls")
    end = time.monotonic() + 60
    names = []
    while names != ["NIMF-MONTHLY-PORTFOLIO-30-Nov-26.xls"] and time.monotonic() < end:
        time.sleep(0.5)
        names = [item.name for item in window.folder.iterdir()]
    window.close()
    site.shutdown()
    assert names == ["NIMF-MONTHLY-PORTFOLIO-30-Nov-26.xls"] and (window.folder / names[0]).read_bytes() == file


def test_wait_for_a_file_in_other_places(hdfc):
    wait = core.FileWait(hdfc, step_of(hdfc))
    folder = hdfc.downloads / "portfolio"  # Safari opened a zip file.
    folder.mkdir()
    (folder / "a.xlsx").write_bytes(book(sheet(*FLEXI)))
    (wait.own_folder / "a.xlsx").write_bytes(book(sheet("HDFC Mid Cap Fund", "November 30, 2026")))
    wait.look()
    assert wait.look()
    assert sorted(file.name for file in wait.own_folder.iterdir()) == ["a 2.xlsx", "a.xlsx"]
    hdfc.downloads = hdfc.downloads / "nothing"  # For example, macOS does not permit Downloads.
    assert core.FileWait(hdfc, wait.step).folder == wait.own_folder


def test_the_folder_for_downloads(tmp_path):
    assert (
        core.downloads_folder(tmp_path, "linux") == core.downloads_folder(tmp_path, "darwin") == tmp_path / "Downloads"
    )
    (tmp_path / ".config").mkdir()
    (tmp_path / ".config/user-dirs.dirs").write_text('# x\nXDG_DOWNLOAD_DIR="$HOME/Hämtningar"\n', "utf-8")
    assert core.downloads_folder(tmp_path, "linux") == tmp_path / "Hämtningar"


@pytest.mark.skipif(sys.platform != "win32", reason="Only Windows has a registry")
def test_the_folder_for_downloads_on_windows():
    assert core.downloads_folder().is_dir()


def test_the_terminal_waits_for_the_file(hdfc, monkeypatch, capsys):
    monkeypatch.setattr(core, "Anveshi", lambda store: hdfc)
    command = ["--data", str(hdfc.store.root), "compare", "hdfc flexi cap", "hdfc mid cap"]
    assert cli.main(command) == 1 and hdfc.opened == []  # A script never waits.
    assert "needs 2 files" in capsys.readouterr().err
    monkeypatch.setattr(ui.UI, "can_ask", lambda self: True)
    monkeypatch.setattr(ui.UI, "ask", lambda self, question: False)
    assert cli.main(command) == 1 and hdfc.opened == []
    monkeypatch.setattr(ui.UI, "ask", lambda self, question: True)
    names = [FLEXI[0], "HDFC Mid Cap Fund"]
    file = hdfc.downloads / "p.xlsx"

    def pause(seconds):  # The user downloads one file after the other. Threads of other tests can also pause.
        if threading.current_thread() is threading.main_thread() and names and not file.exists():
            file.write_bytes(book(sheet(names.pop(0), FLEXI[1])))

    monkeypatch.setattr(cli.time, "sleep", pause)
    capsys.readouterr()
    assert cli.main(command) == 0
    out, err = capsys.readouterr()
    assert "How much is the same" in out and err.count("Anveshi has the file") == 2 and names == []
    assert len(hdfc.opened) == 2 and hdfc.opened[0].startswith("https://www.hdfcfund.com/")
    monkeypatch.setattr(cli, "MINUTES_TO_WAIT", 0)
    assert cli.main([*command[:2], "get", "hdfc flexi cap", "--month", "2026-09"]) == 1
    assert "There was no file" in capsys.readouterr().err


def test_the_full_screen_waits_for_the_file(hdfc, monkeypatch):
    monkeypatch.setattr(ui.UI, "can_draw", lambda self: True)

    class Slow(Keys):
        def key(self):
            if "Anveshi waits for the file" in self.shots[-1]:
                if not (hdfc.downloads / "p.xlsx").exists():
                    (hdfc.downloads / "p.xlsx").write_bytes(book(sheet(*FLEXI)))
                return ""
            return super().key()

    screen = Slow(["enter", "q"])
    full = cli.FullScreen(hdfc, screen)
    full.run(["hdfc flexi cap"])
    assert [fund["scheme"] for fund in full.funds] == ["HDFC Flexi Cap Fund"] and len(hdfc.opened) == 1


def test_the_page_waits_for_the_file(hdfc):
    app = web.WebApp(hdfc)
    assert app.answer("wait", {"start": True})[0] == 400  # Nobody asked for a fund.
    assert app.answer("fund", {"name": "hdfc flexi cap"})[1]["step"]["scheme"] == "HDFC Flexi Cap Fund"
    answer = app.answer("wait", {"start": True})[1]
    assert not answer["has_window"]  # So the page shows a link.
    assert not answer["found"] and answer["folder"] == str(hdfc.downloads)
    (hdfc.downloads / "p.xlsx").write_bytes(book(sheet(*FLEXI)))
    assert [app.answer("wait", {})[1]["found"] for _ in range(2)] == [False, True]
    assert app.answer("fund", {"name": "hdfc flexi cap"})[0] == 200


def test_a_fault_does_not_stop_the_page(f, monkeypatch):
    def fail(*values):
        raise KeyError("oops")

    monkeypatch.setattr(f, "compare", fail)
    status, answer = web.WebApp(f).answer("compare", {"names": []})
    assert status == 500 and "KeyError" in answer["error"] and "anveshi_test.py" in answer["error"]


def test_the_page_can_stop_the_server(f):
    server = web.WebServer(web.WebApp(f))
    thread = threading.Thread(target=server.run)
    thread.start()
    assert post(server, "stop").status_code == 200
    thread.join(10)
    assert not thread.is_alive()


def test_the_server_stops_if_no_page_is_open(f, monkeypatch):
    monkeypatch.setattr(web, "IDLE_SECONDS", 0)
    web.WebServer(web.WebApp(f)).run()  # Returns by itself.


def test_the_server_starts_without_the_network(f, monkeypatch):
    def fail(*_):
        raise AssertionError("The server must not ask for a name.")

    monkeypatch.setattr("socket.getfqdn", fail)
    monkeypatch.setattr("socket.gethostbyaddr", fail)
    web.WebServer(web.WebApp(f)).server_close()


def test_two_servers_use_two_ports(f):
    first = web.WebServer(web.WebApp(f))
    second = web.WebServer(web.WebApp(f))
    assert first.host != second.host and first.key != second.key
    with pytest.raises(OSError):
        web.WebServer(web.WebApp(f), second.server_address[1])
    first.server_close()
    second.server_close()


def test_the_menu_entry_starts_the_page(tmp_path):
    file = web.add_to_menu('/home/a b/100%"/anveshi', tmp_path, "linux")
    text = file.read_text("utf-8")
    assert file == tmp_path / ".local/share/applications/anveshi.desktop"
    assert 'Exec="/home/a b/100%%\\"/anveshi" web' in text and "Terminal=false" in text
    assert pathlib.Path(re.search(r"^Icon=(.+)$", text, re.M)[1]).read_bytes().startswith(b"\x89PNG")


def test_the_menu_entry_of_macos_is_a_small_application(tmp_path):
    folder = web.add_to_menu("/Users/a b/anveshi", tmp_path, "darwin")
    description = plistlib.loads((folder / "Contents/Info.plist").read_bytes())
    script = folder / "Contents/MacOS" / description["CFBundleExecutable"]
    assert folder == tmp_path / "Applications/Anveshi.app"
    assert description["LSArchitecturePriority"][0] == "arm64" and description["LSRequiresNativeExecution"]
    assert script.read_text("utf-8") == "#!/bin/sh\nnohup '/Users/a b/anveshi' web >/dev/null 2>&1 &\n"
    assert sys.platform == "win32" or os.access(script, os.X_OK)
    icon = (folder / "Contents/Resources" / f"{description['CFBundleIconFile']}.icns").read_bytes()
    assert icon[:4] == b"icns" and int.from_bytes(icon[4:8], "big") == len(icon) and icon[16:].startswith(b"\x89PNG")


def test_the_icon_of_windows():
    png = web.ICON.read_bytes()
    icon = web._windows_icon(png)
    size, start = struct.unpack("<II", icon[14:22])
    assert icon[:6] == b"\0\0\1\0\1\0" and icon[start:] == png and size == len(png)
    assert struct.unpack(">II", png[16:24]) == (256, 256)  # The .ico and .icns files say this size.


def test_the_logo_in_the_terminal(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setattr(ui.UI, "can_draw", lambda self: True)
    assert cli._logo(ui.UI()) == "Λ•"
    monkeypatch.setattr(ui.UI, "can_draw", lambda self: False)
    assert cli._logo(ui.UI()) == "A."


@pytest.mark.skipif(sys.platform != "win32", reason="Only Windows has these entries")
def test_the_menu_entry_of_windows_is_a_shortcut(tmp_path):
    file = web.add_to_menu(r"C:\Users\a b\it's $x\anveshi.exe", tmp_path)
    ask = "$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK); $link.TargetPath + ' ' + $link.Arguments + ' ' + $link.IconLocation"
    command = ["powershell", "-NoProfile", "-Command", ask]
    answer = subprocess.run(command, env={**os.environ, "LINK": str(file)}, capture_output=True, text=True, check=True)
    assert answer.stdout.strip() == r"C:\Users\a b\it's $x\anveshi.exe web " + f"{tmp_path / '.anveshi/anveshi.ico'},0"


def test_the_registry_finds_what_it_needs():
    folder = pathlib.Path(__file__).parent.parent
    workflow = (folder / ".github/workflows/publish.yml").read_text("utf-8")
    text = re.search(r"<<END\n(.*?)\n +END\n", workflow, re.DOTALL)[1]
    server = json.loads(text.replace("\\$", "$").replace("$VERSION", anveshi.__version__))
    package = server["packages"][0]
    assert f"<!-- mcp-name: {server['name']} -->" in (folder / "README.md").read_text("utf-8")
    assert len(server["description"]) <= 100 and server["version"] == package["version"] == anveshi.__version__
    assert package["identifier"] == "anveshi" and package["packageArguments"][0]["value"] in cli.COMMANDS


def test_commands_have_the_quotation_marks_of_each_system():
    words = ["/a b/python", "-m", "pip", "install", "anveshi[mcp] @ https://x/v1.zip"]
    assert core.command_text(words, "linux") == "'/a b/python' -m pip install 'anveshi[mcp] @ https://x/v1.zip'"
    assert core.command_text(words, "win32") == '& "/a b/python" -m pip install "anveshi[mcp] @ https://x/v1.zip"'
    assert core.command_text(["python", "-V", "a>=2"], "win32") == 'python -V "a>=2"'


def test_the_page_and_the_screen_have_the_same_words():
    page = pathlib.Path(web.__file__).with_name("page.html").read_text("utf-8")
    screen = pathlib.Path(cli.__file__).read_text("utf-8")
    for words in (
        "Same stocks %",
        "What does each fund add?",
        "New %",
        "0% to 100%",
        "Same industries %",
        "Look at this",
    ):
        assert words in page and words in screen
    for words in ("Why do they overlap? Industry %", "In both %", "shared industries", "Split or bonus?", "Quantity %"):
        assert words in page and words in screen


# -----------------------------------------------------------------------------
# The document that compares two funds
# -----------------------------------------------------------------------------

NAV_HEAD = "Scheme Code;Scheme Name;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;Net Asset Value;"


class AmfiNavs(Web):
    """A pretend AMFI with NAVs since 2020. The Flexi Cap grows by 1% each month, and the Large Cap moves up and down."""

    days = ()
    last_year = 2026

    def nav(self, isin, day):
        months = (day.year - 2020) * 12 + day.month
        if day.year < 2020:
            return None
        if isin == "INF000A01011":
            return 10 * 1.01**months
        return 10 * 1.01**months * (1 + 0.02 * (months % 2))

    def request(self, method, url, params=None, **kw):
        if url == sources.AMFI_SCHEMES:
            self.asked.append(url)
            body = (
                "AMC,Scheme Name,Scheme Minimum Amount,Launch Date, Closure Date,ISIN Div Payout/ ISIN Growth\n"
                'Example,Example Flexi Cap Fund - Direct,"5000",01-Jan-2020,,INF000A01011\n'
            )
            return type("R", (), {"text": body})
        if url != sources.AMFI_NAV_HISTORY:
            return super().request(method, url, **kw)
        self.asked.append(url)
        day = datetime.datetime.strptime(params["todt"], "%d-%b-%Y").date()
        self.days = (*self.days, day)
        lines = [f"{NAV_HEAD}Repurchase Price;Sale Price;Date"]
        for isin in ("INF000A01011", "INF000B01019"):
            nav = self.nav(isin, day)
            if nav:
                lines.append(f"1;Example;{isin};-;{nav};;;{day:%d-%b-%Y}")
        return type("R", (), {"text": "\n".join(lines)})


LARGE_FACTSHEET = [
    "Example Large Cap Fund\nFund Manager: Ms. Asha Rao   Managing Since: April 2024   Total Experience: Over 18 years\n"
    "Benchmark: Nifty 100 TRI\nBase Expense Ratio : Other : 1.13% p. a. Direct : 0.71% p. a.\n"
    "Exit Load: 1% within 30 days\nBeta   0.90\nSharpe Ratio   0.56\nData as on 30/11/2026\n"
    "Scheme Performance (%)               1 Year    3 Years    5 Years    Since Inception\n"
    "Example Large Cap Fund - Regular     -0.16      12.12      11.51      13.94\n"
    "Nifty 100 TRI (Benchmark)             1.97      10.73       8.97      10.92\n"
]


@pytest.fixture
def amfi(f):
    f.client = AmfiNavs({})
    for scheme in f.fund_list.schemes:
        scheme.plans = [{"isins": scheme.isins, "plan": "Regular", "option": "Growth", "nav": 1, "date": "2026-11-30"}]
    f.store.write("fund-houses.json", {"Example Mutual Fund": "99"})
    return f


def sections(content):
    """Returns {title: section} of a document."""
    found = {}
    for part in content["parts"]:
        for section in part["sections"]:
            found[section["title"]] = section
    return found


def analysis(f, *names, files=(), is_quick=False):
    """Returns the content of a document, as plain data."""
    kept = []
    write = document.write
    document.write = lambda content: kept.append(content) or b"%PDF"
    try:
        f.document(list(names), files=files, is_quick=is_quick)
    finally:
        document.write = write
    return kept[0]


def test_navs_in_the_two_layouts_of_amfi(f):
    day = datetime.date(2026, 8, 31)
    old = f"{NAV_HEAD}Repurchase Price;Sale Price;Date\n1;x;INF000A01011;-;108.66;107;109;31-Aug-2026\n"
    new = f"{NAV_HEAD}Date\n1;x;INF000A01011;-;108.66;31-Aug-2026\n1;x;INF000A01011;-;108;28-Aug-2026\n"
    for body in (old, new):
        assert sources.navs_near(Web({sources.AMFI_NAV_HISTORY: body}), "", day) == {"INF000A01011": 108.66}


def test_the_nav_history_is_asked_one_time(amfi):
    scheme = amfi.find("example flexi")
    days = [datetime.date(2026, month, 28) for month in range(1, 12)]
    messages = []
    history = sources.NavHistory(amfi.client, amfi.store, messages.append)
    navs = history.of(scheme, days)
    assert len(navs["INF000A01011"]) == 11 and len(amfi.client.days) == 11 and "the first time" in messages[0].lower()
    assert history.of(scheme, days) == navs and len(amfi.client.days) == 11
    assert history.start_of(scheme) == {"start": "2020-01-01", "minimum": "5000"}


def test_the_nav_history_continues_after_a_gap_and_stops_before_the_fund_started(amfi):
    days = [datetime.date(year, 3, 31) for year in range(2026, 2005, -1)]
    navs = sources.NavHistory(amfi.client, amfi.store).of(amfi.find("example flexi"), days)
    assert len(navs["INF000A01011"]) == 7 and len(amfi.client.days) == 10  # It stops after three days without NAVs.


def test_the_nav_history_keeps_what_it_has_if_amfi_stops(amfi, monkeypatch):
    scheme = amfi.find("example flexi")
    history = sources.NavHistory(amfi.client, amfi.store)
    first = [datetime.date(2026, 11, 30)]
    assert history.of(scheme, first)
    amfi.client = history.client = Web({})
    assert list(history.of(scheme, [*first, datetime.date(2025, 11, 30)])["INF000A01011"]) == ["2026-11-30"]
    with pytest.raises(sources.RefusedError):
        history.of(scheme, [datetime.date(2024, 11, 30)])


def test_the_last_digits_of_a_number_do_not_change_the_document():
    assert document.rounded({"a": [0.1 + 0.2, (1.0000000001, "x")], "b": None}) == {"a": [0.3, [1.0, "x"]], "b": None}


def test_growth_sip_and_fall():
    levels = {document.before("2026-12", count): 100 * 1.01 ** (36 - count) for count in range(37)}
    assert document.yearly_growth(levels, "2026-12", 3) == pytest.approx(100 * (1.01**12 - 1))
    assert document.yearly_growth(levels, "2026-12", 5) is None
    invested, value, rate = document.sip(levels, "2026-12", 1, 1000)
    assert invested == 12000 and rate == pytest.approx(100 * (1.01**12 - 1), abs=0.001)
    assert value == pytest.approx(sum(1000 * 1.01**age for age in range(1, 13)))
    assert document.drawdown({"1": 100, "2": 120, "3": 90, "4": 110}, ["1", "2", "3", "4"]) == pytest.approx(-25)


def test_a_split_does_not_look_like_a_loss():
    levels = {"2026-01": 1000, "2026-02": 1010, "2026-03": 101.5, "2026-04": 102}
    assert document.without_splits(levels) == {"2026-03": 101.5, "2026-04": 102}


@pytest.mark.parametrize(
    "value, names",
    [
        ("Sankaran Naren (Managing this fund since Feb 2026 & overall 36 years of experience)", ["Sankaran Naren"]),
        ("Mr. Saurabh Pant Managing Since: April 2024 Total Experience: Over 18 years", ["Saurabh Pant"]),
        ("", []),
    ],
)
def test_names_of_managers(value, names):
    assert [manager["name"] for manager in document.read_managers(value)] == names


def test_a_document_has_all_parts(amfi, pdf):
    file, _ = pdf(LARGE_FACTSHEET)
    found = sections(analysis(amfi, "example flexi", "example large", files=[file]))
    for title in (
        "Annualised Performance",
        "Growth of a Hypothetical Investment",
        "Systematic Investment Performance",
        "Risk Statistics and Risk-Adjusted Performance",
        "Fees and Expenses",
        "Portfolio Management",
        "Portfolio Overlap Analysis",
        "Data Sources and Verification",
    ):
        assert title in found, sorted(found)
    text = json.dumps(found, ensure_ascii=False)
    assert "12.68" in text  # 1% each month is 12.68% each year.
    assert "Asha Rao" in text and "−0.16" in text and "1.13%" in text and "Nifty 100 TRI" in text


def test_a_document_without_navs_says_why(f):
    found = sections(analysis(f, "example flexi", "example large"))
    assert "Growth of a Hypothetical Investment" not in found and "Portfolio Overlap Analysis" in found
    assert any("the performance from NAVs is not in the document" in note for note in f.notes)
    f.client.asked.clear()
    analysis(f, "example flexi", "example large", is_quick=True)
    assert sources.AMFI_NAV_HISTORY not in f.client.asked


def test_the_document_is_a_pdf_and_always_the_same(amfi):
    first = amfi.document(["example flexi", "example large"])
    second = amfi.document(["example flexi", "example large"])
    assert (
        first["pdf"].startswith(b"%PDF") and first["pdf"] == second["pdf"] and first["code"].startswith("ANV-2026-11-")
    )
    assert re.fullmatch(r"[a-z0-9-]+\.pdf", first["file"])
    text = " ".join(readers.read_pdf_pages(first["pdf"]))
    assert "Comparative Fund Analysis" in text and "Example Flexi Cap Fund" in text and "For personal use" in text


def test_a_document_about_funds_of_two_countries(south):
    result = south.document(["sweden:test sverige", "USA:big"])
    text = " ".join(readers.read_pdf_pages(result["pdf"]))
    assert result["funds"] == ["Test Sverige", "Big 500 Index Fund"]
    assert "Sweden" in text and "USA" in text and "Apple" in text
    for other in ("spain:bolsa", "brazil:feeder", "example flexi"):
        assert south.document(["USA:big", other])["pdf"].startswith(b"%PDF"), other


@pytest.mark.parametrize("names", [["example flexi"], ["example flexi", "example flexi"], ["example flexi"] * 3])
def test_a_document_needs_two_different_funds(f, names):
    with pytest.raises(ValueError, match="two funds|same fund"):
        f.document(names)


def test_a_factsheet_of_another_fund_is_not_used(amfi, pdf):
    file, _ = pdf(["Other Small Cap Fund\nBenchmark: BSE 250 TRI\nBeta 0.5\n"])
    amfi.document(["example flexi", "example large"], files=[file], is_quick=True)
    assert any("is not about these two funds" in note for note in amfi.notes)


def test_numbers_of_the_swedish_authority(world):
    country = world.countries[0]
    found = country.details(world.find("sweden:test sverige"), "2026-09")
    assert found["currency"] == "SEK" and found["size"] == 1000 and found["isin"] == "SE0000000019"


def test_the_return_of_an_american_fund(world):
    returns = (
        "<returnInfo><monthlyTotReturns><monthlyTotReturn rtn1='1.0' rtn2='2.0' rtn3='-1.0' classId='C000000002'/>"
    )
    body = NPORT.replace("</genInfo>", f"</genInfo>{returns}</monthlyTotReturns></returnInfo>")
    pages = world.client.pages
    pages[f"{SEC_FILES}/000000003626000002/primary_doc.xml"] = body.encode()
    country = next(country for country in world.countries if country.name == "USA")
    found = country.details(world.find("USA:big"), "2026-09")
    assert found["returns"] == {"3m": round(100 * (1.01 * 1.02 * 0.99 - 1), 2)}


def test_numbers_of_the_spanish_authority(south):
    country = next(country for country in south.countries if country.name == "Spain")
    found = country.details(south.find("spain:bolsa"), "2026-06")
    assert found["fees"] == [["Total expense ratio, last four quarters", 1.0]]
    assert found["returns"]["1y"] == 46.41 and found["navs"]["2026-06-30"] == 12.5


def test_the_price_of_a_brazilian_unit(south):
    code = "00.000.001/0001-01"
    lines = ["TP_FUNDO_CLASSE;CNPJ_FUNDO_CLASSE;ID_SUBCLASSE;DT_COMPTC;VL_TOTAL;VL_QUOTA"]
    lines += [
        f"CLASSES - FIF;{code};;2026-11-{day};1;{price}" for day, price in ((27, "1.5"), (30, "1.6"), (28, "1.4"))
    ]
    old = [lines[0], f"CLASSES - FIF;{code};;2025-11-28;1;1.28"]
    country = next(country for country in south.countries if country.name == "Brazil")
    for month, body in (("202611", lines), ("202511", old)):
        address = country.prices_address.replace("{month}", month)
        south.client.pages[address] = zipped("inf.csv", "\n".join(body))
    assert country.details(south.find("brazil:master"), "2026-11")["navs"] == {"2026-11-30": 1.6, "2025-11-28": 1.28}
    with pytest.raises(sources.RefusedError, match="changed its file"):
        country.read_last_price(b"no zip", code)


def test_the_terminal_saves_the_document(amfi, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(core, "Anveshi", lambda store: amfi)
    monkeypatch.chdir(tmp_path)
    data = ["--data", str(amfi.store.root)]
    assert cli.main([*data, "compare", "example flexi", "example large", "--pdf", "--quick"]) == 0
    assert "The document is ready" in capsys.readouterr().out and len(list(tmp_path.glob("comparative*.pdf"))) == 1
    command = [*data, "--json", "compare", "example flexi", "example large", "--pdf", "a.pdf", "--quick"]
    assert cli.main(command) == 0
    assert json.loads(capsys.readouterr().out)["file"] == str(tmp_path / "a.pdf") and (tmp_path / "a.pdf").exists()


@pytest.mark.parametrize("more, words", [(["--quick"], "Add --pdf"), (["--pdf", "a.doc"], "must end with .pdf")])
def test_wrong_options_for_the_document(f, monkeypatch, capsys, more, words):
    monkeypatch.setattr(core, "Anveshi", lambda store: f)
    assert cli.main(["--data", str(f.store.root), "compare", "example flexi", "example large", *more]) == 1
    assert words in " ".join(capsys.readouterr().err.split())


def test_the_page_makes_the_document(amfi, pdf):
    app = web.WebApp(amfi)
    file, _ = pdf(LARGE_FACTSHEET)
    status, answer = app.add_factsheet("large.pdf", file.read_bytes())
    assert status == 200 and answer["fund"] == "Example Large Cap Fund"
    assert not list(amfi.store.root.rglob("large.pdf"))  # A factsheet is never saved.
    status, answer = app.answer("document", {"names": ["Example Flexi Cap Fund", "Example Large Cap Fund"]})
    assert status == 200 and base64.b64decode(answer["pdf"]).startswith(b"%PDF") and answer["file"].endswith(".pdf")
    assert app.answer("document", {"names": ["Example Flexi Cap Fund"]})[0] == 400


def test_an_assistant_makes_the_document(amfi, monkeypatch, tmp_path):
    from anveshi import mcp_server

    monkeypatch.setattr(mcp_server, "new_tool", lambda: amfi)
    answer = mcp_server.make_comparison_document(["example flexi", "example large"], folder=str(tmp_path), quick=True)
    assert answer["status"] == "ok" and pathlib.Path(answer["file"]).read_bytes().startswith(b"%PDF")
    assert len(answer["also_possible"]) == 2 and "pdf" not in answer


def test_the_key_p_saves_the_document(amfi, monkeypatch, tmp_path):
    monkeypatch.setattr(core, "downloads_folder", lambda: tmp_path / "files")
    told = []
    screen = ui.Screen(ui.UI())
    monkeypatch.setattr(screen, "draw", lambda *_: None)
    monkeypatch.setattr(screen, "wait", lambda lines: told.append("\n".join(lines)))
    full = cli.FullScreen(amfi, screen)
    full.press("p")  # No funds: nothing happens.
    full.add("example flexi")
    full.press("p")
    assert "one more" in told[-1]
    full.add("example large")
    full.press("p")
    assert len(list((tmp_path / "files").glob("*.pdf"))) == 1 and "ready" in told[-1]
