# Anveshi: Find your fund

Give a fund name. Get its official facts.

```bash
anveshi get parag parikh flexi cap
```

The tool finds the fund in AMFI's scheme list, goes to the fund house (AMC), gets the newest monthly
portfolio file and shows every stock and sector. You do not need a file, a broker, a login or a portfolio.

**For personal, non-commercial use.** See [Personal use](#personal-use).

Use it as a **command line tool**, an **MCP server** or an **agent skill**. All three run the same code.

## Quick start

You need Linux or macOS, and Python 3.10 or newer. Copy these lines into a terminal, in the folder that has `anveshi.zip`:

```bash
unzip anveshi.zip && cd anveshi
python3 -m venv .venv && .venv/bin/pip install .
mkdir -p ~/.local/bin && ln -sf "$PWD/.venv/bin/anveshi" "$PWD/.venv/bin/anveshi-mcp" ~/.local/bin/
anveshi init
```

`init` checks what is on your computer, and asks before it installs something. Then ask for a fund:

```bash
anveshi get hdfc flexi cap
```

For all commands, run `anveshi help`. If there is a problem, run `anveshi doctor`.

## Status: version 0.14.0, prototype

| Information | Source | Tested on |
|---|---|---|
| Holdings, sectors, monthly changes | AMC files | 830 real portfolios from 19 AMCs; about 98% passed every check |
| NAV, category, plans | AMFI daily file | The current file layout |
| Expense ratio | AMFI | The current data layout |
| Fund size, benchmark, returns, risk | AMFI fund performance | Sample answers; AMFI does not document this one |
| ETF and share closing prices, splits, bonus issues | NSE and BSE daily files | Sample files |
| Fund manager, load, objective, ratios | A factsheet or SID that you have | Made-up PDFs in the usual layouts |
| Holding statements (CSV, Excel, PDF, JSON) | Your file | Sample statements |

**First live test, 27 December 2026, on one computer in Sweden with version 0.11.0:** the list of funds, ICICI
Prudential, Motilal Oswal, Parag Parikh and the prices of NSE and BSE worked. HDFC and Invesco refused (HTTP 403).
Version 0.12.0 repairs quant, JM Financial and the list of splits, but it is not tested live yet. A website can
answer differently in your country. Run `anveshi selftest` to test everything on your computer.

- **Fund manager:** only from a factsheet or SID that you give. AMFI does not publish it.
- **Seven AMCs have their own source:** HDFC, ICICI Prudential, Invesco, JM Financial, Motilal Oswal,
  Nippon India, quant. HDFC, Invesco and Nippon India can refuse. The tool then shows how to do it by hand.
- **Other AMCs:** the tool reads the links on the AMC's official disclosure page. This does not work if the
  page builds its links with JavaScript. The tool then tells you what to do.
- **India only** for now.

## Install

You need Linux or macOS, Python 3.10 or newer, and an internet connection.

**1. Get the code and go into the folder.** Select one of these two ways. Steps 2 to 4 are the same for both.

With `git clone` (best if you want to change the code or get updates with `git pull`):

```bash
git clone https://github.com/pavankubair/anveshi.git
cd anveshi
```

With the zip file (you do not need git):

```bash
unzip anveshi.zip
cd anveshi
```

**2. Install it in its own environment.** This does not change your other Python programs.

```bash
python3 -m venv .venv
.venv/bin/pip install ".[mcp]"
```

If the first line fails on Ubuntu or Debian, run `sudo apt install python3-venv`, then try again.

**3. Make the command available in each terminal.**

```bash
mkdir -p ~/.local/bin
ln -sf "$PWD/.venv/bin/anveshi" "$PWD/.venv/bin/anveshi-mcp" ~/.local/bin/
```

If the terminal does not find `anveshi`, close it and open a new one. Do not move or delete this folder after this step.

**4. Check it.**

```bash
anveshi doctor     # does everything work on this computer? This takes some seconds.
anveshi selftest   # do the live websites work? This takes a few minutes.
```

`doctor` checks the program, the packages, the saved data, the terminal, the websites and Claude Code. Each line says OK,
NOTE or FAULT, and the end of the text tells you what to do. It changes nothing. `anveshi init` shows the optional tools.
Each other command also checks the packages first. If one is missing or too old, the tool asks `[y/n]` before it installs it. In a script, it does
not ask: it stops and shows the command.

`selftest` writes `anveshi-report.txt` in the current folder. It does not contain personal data.

**Update:** the tool looks for a newer version only when you ask. Your saved data stays in `~/.anveshi`.

```bash
anveshi update --check   # is there a newer version, and what is new?
anveshi update           # the same, then it asks [y/n] and installs it
```

This works from the first public release on GitHub. You can also update by hand:

```bash
# If you used git clone: run this in the anveshi folder.
git pull && .venv/bin/pip install .

# If you used the zip file: put the new one next to the anveshi folder, and run this there.
unzip -o anveshi.zip && cd anveshi && .venv/bin/pip install .
```

**Remove:** delete the `anveshi` folder, `~/.anveshi`, `~/.local/bin/anveshi` and `~/.local/bin/anveshi-mcp`.

## Commands

```bash
anveshi help                                     # all commands; anveshi help compare explains one
anveshi get hdfc flexi cap                       # holdings and sectors, newest month
anveshi about hdfc flexi cap                     # NAV, expense ratio, size, benchmark, returns, risk
anveshi changes hdfc flexi cap                   # bought, added, cut, sold
anveshi compare "hdfc flexi cap" "jm flexi cap"  # overlap of 2 to 5 funds or ETFs
anveshi                                          # full screen with windows and keys
anveshi price niftybees                          # last closing price of an ETF or a share
anveshi read factsheet.pdf                       # key facts from a factsheet or SID that you have
anveshi lookthrough statement.xlsx               # your combined exposure
anveshi doctor                                   # find out why something does not work
anveshi selftest                                 # test everything on the live websites
anveshi update --check                           # is there a newer version of this tool?
```

Put `--json` before the command for machine-readable output. If a name fits several funds, the tool lists them.

### Overlap

Give 2 to 5 funds or ETFs, each name in quotation marks. You can compare a fund with an ETF:

```bash
anveshi compare "icici prudential multicap" "icici prudential nifty 50 etf"
anveshi compare "sbi flexicap" "jm flexi cap" "icici prudential multicap"
anveshi compare NIFTYBEES "sbi large cap"  # an ETF by its symbol
```

The result of the first command, with data of 31 August 2026 (`--month 2026-08 --top 5`):

```text
╭─ What is compared ───────────────────────────────────────────────────────────╮
│ SHORT NAME    FULL NAME                                          HOLDINGS OF │
│ Multi Cap     ICICI Prudential Multi Cap Fund                    31 Aug 2026 │
│ Nifty 50 ETF  ICICI Prudential Nifty 50 ETF                      31 Aug 2026 │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ How much is the same? ──────────────────────────────────────────────────────╮
│ Same stocks      ███░░░░░░░░░░░░░░░░░░░░░░░░░░░ 11%                          │
│ Same industries  █████████░░░░░░░░░░░░░░░░░░░░░ 31%                          │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ How to read this ───────────────────────────────────────────────────────────╮
│ 0%          The funds do not share stocks.                                   │
│ 11%         Multi Cap and Nifty 50 ETF: if you put 100 rupees in each, 11    │
│             rupees of each buy the same stocks.                              │
│ 100%        The funds own the same stocks in the same amounts.               │
│ Industries  The same scale, for the kind of business. Funds can own          │
│             different banks, but both own banks.                             │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Multi Cap and Nifty 50 ETF: 15 shared stocks ───────────────────────────────╮
│ STOCK                                 MULTI CAP %  NIFTY 50 ETF %  IN BOTH % │
│ Ultratech Cement Ltd.                        2.45            1.23       1.23 │
│ JSW Steel Ltd.                               1.51            1.11       1.11 │
│ Grasim Industries Ltd.                       1.11            1.15       1.11 │
│ Interglobe Aviation Ltd.                     2.21            1.07       1.07 │
│ Mahindra & Mahindra Ltd.                     1.00            2.66       1.00 │
╰──────────────────────────────────────────────────────────────────────────────╯
In both: the smaller of the two numbers, because only that part is the same.
All the lines together make 11.4%.

╭─ Industries that both own ───────────────────────────────────────────────────╮
│ INDUSTRY                                         MULTI CAP %  NIFTY 50 ETF % │
│ Finance                                                  6.8             5.8 │
│ Automobiles                                              3.4             7.1 │
│ Consumer Durables                                        4.8             3.0 │
│ Ferrous Metals                                           5.3             2.5 │
│ Petroleum Products                                       2.4             7.8 │
│ Cement & Cement Products                                 4.5             2.4 │
│ Pharmaceuticals & Biotechnology                          2.2             3.3 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

For three funds or more, the tool shows each pair in one line, the highest overlap first:

```text
╭─ How much is the same? Highest first ────────────────────────────────────────╮
│ THIS FUND     AND THIS FUND          STOCKS %  0% TO 100%       INDUSTRIES % │
│ SBI Flexicap  JM Flexi cap                 31  █████░░░░░░░░░░            63 │
│ SBI Flexicap  ICICI Multi Cap              14  ██░░░░░░░░░░░░░            38 │
│ JM Flexi cap  ICICI Multi Cap              13  ██░░░░░░░░░░░░░            51 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

- **Short names:** the tool leaves out the words that all the names have. The first table shows the full names.
- **Same stocks:** for each shared stock, take the smaller of the two weights, then add them. This is the method in
  [SEBI's circular of 26 February 2026](https://www.sebi.gov.in/legal/circulars/feb-2026/categorization-and-rationalization-of-mutual-fund-schemes_99983.html).
- **Same industries:** two funds can have different stocks and still make the same bet. This shows it.
- **What only this fund has:** the part of a fund that no other fund here has. A small number means that the other funds
  already have most of it.
- **Holdings in 2 funds or more:** those that all the funds have come first. An empty cell means that the fund does not
  have it.
- **No "good" or "bad":** what is usual depends on the category. Two large cap funds normally share more than two small
  cap funds.
- **Funds of funds:** the tool opens the funds inside, so that a gold fund and its gold ETF have a high overlap.
- **Gold and silver:** all the bars of one metal are one holding, because each fund house has its own code for them.
- **Bonds:** two bonds of the same company are different holdings, because each one has its own ISIN.

### Full screen

Type `anveshi`, or start with some funds:

```bash
anveshi screen "sbi large cap" "dsp large cap" "icici prudential large cap"
```

```text
 anveshi   1 Overlap   2 Industries   3 Holdings   4 Changes                                     3 funds | 31 Aug 2026
╭─ Same stocks % ─────────────────────────────────────────╮ ╭─ DSP and ICICI: 36 shared stocks (1 to 12 of 36) ───────╮
│ FUND                                   SBI   DSP  ICICI │ │ STOCK                         DSP %  ICICI %  IN BOTH % │
│ SBI Large Cap                            -  47.4   52.5 │ │ ICICI Bank Ltd.               10.15     9.34       9.34 │
│ DSP Large Cap                         47.4     -   66.9 │ │ HDFC Bank Ltd.                 9.44     7.86       7.86 │
│ ICICI Prudential Large Cap            52.5  66.9      - │ │ Larsen & Toubro Ltd.           4.77     4.11       4.11 │
╰─────────────────────────────────────────────────────────╯ │ Reliance Industries Ltd.       4.08     5.59       4.08 │
╭─ What does each fund add? ──────────────────────────────╮ │ Axis Bank Ltd.                 5.86     4.08       4.08 │
│ FUND                              NEW %  0% TO 100%     │ │ Bharti Airtel Ltd.             5.83     3.98       3.98 │
│ SBI Large Cap                      41.8  ██████░░░░░░░░ │ │ Infosys Ltd.                   4.52     2.74       2.74 │
│ DSP Large Cap                      27.4  ████░░░░░░░░░░ │ │ Ultratech Cement Ltd.          2.67     2.91       2.67 │
│ ICICI Prudential Large Cap         20.1  ███░░░░░░░░░░░ │ │ Mahindra & Mahindra Limited    5.04     2.47       2.47 │
╰─────────────────────────────────────────────────────────╯ │ Kotak Mahindra Bank Ltd.       2.42     2.47       2.42 │
                                                            │ Maruti Suzuki India Limited    2.39     2.93       2.39 │
                                                            │ NTPC Limited                   2.92     2.00       2.00 │
                                                            ╰─────────────────────────────────────────────────────────╯
 Arrows: select a pair   Enter: all stocks   a: add a fund   d: remove a fund   ?: help   q: quit
```

| Key | What it does |
|---|---|
| `1` to `4` | Overlap, industries, holdings, changes |
| Arrows | Select a pair of funds, or one fund |
| `Enter` | Large window; on page 4, get what the manager bought and sold |
| `Page Up`, `Page Down` | Move in a long list |
| `Escape` | Go back |
| `a`, `d` | Add or remove a fund |
| `?`, `q` | Help, close |

The two windows need a terminal with 110 columns. In a smaller one, `Enter` goes to the second window.

### Messages

| Message | Colour | Meaning |
|---|---|---|
| `ANVESHI-INFO:` | Green | A fact that is good to know |
| `ANVESHI-WARNING:` | Orange | Look at this before you use the result, or do the steps |
| `ANVESHI-ERROR:` | Red | The command did not do its work |

Messages go to the error stream, so `anveshi --json get NAME > file.json` saves only the result.
Set `NO_COLOR=1` if you do not want colours.

### Direct or Regular?

Both plans own the same stocks, so holdings are the same. NAV, expense ratio and returns are different:

- If you give an ISIN, you see exactly that plan.
- If the name includes `direct` or `regular`, you see that plan.
- If not, you see both. The tool does not guess.

You see the Growth option unless you add `idcw`.

## MCP server

For Claude Code, do the install steps first. Then run this command one time:

```bash
claude mcp add --scope user anveshi -- ~/.local/bin/anveshi-mcp
```

Start Claude Code and ask, for example: "What does HDFC Flexi Cap own?"

Tools: `get_fund`, `about_fund`, `fund_changes`, `compare_funds`, `exchange_price`, `portfolio_lookthrough`,
`read_fund_document`, `read_holding_statement`, `import_file`, `check_setup`.

## Skill

The skill is optional. It tells Claude Code how to use the `anveshi` command. In the `anveshi` folder, run:

```bash
mkdir -p ~/.claude/skills
cp -r skills/anveshi ~/.claude/skills/
```

## Optional tools

| If you also have | It adds |
|---|---|
| Kite MCP, or your broker's MCP server | Reads your holdings, so that you do not type them |
| An NSE or BSE MCP server | Live prices. Anveshi itself gives the last close |

`init` looks for these in the settings of Claude and Cursor. It reads the server names only.

### Factsheets and scheme documents

`anveshi read FILE` needs only the file (PDF, CSV or Excel). It shows each key fact with its page, and says what it
did not find. If the document has several funds, it lists them: add `--fund "NAME"`. To look for something else, add
the words: `anveshi read sid.pdf side pocket`. The document stays on your computer.

### Your combined exposure

`anveshi lookthrough` reads a statement from any broker, registrar or depository. It looks at the column names,
not at the broker: a name or ISIN, and a value (or units and a price). For a PDF with a password, add
`--ask-password`. The statement stays on your computer, and the tool does not store it.

[LiteParse](https://github.com/run-llama/liteparse) reads the PDFs. If a PDF is a scan, it uses OCR on your computer.
The first scan needs the internet once, to download a language file. Compare the values with your statement after OCR.

## When a website refuses

The tool uses official addresses, says honestly what it is, waits between requests and obeys `robots.txt`.
It does not imitate a browser, go around bot checks or use keys from a site's code. If an AMC refuses, you see
the reason and the steps:

```text
The tool did not get the file from HDFC Mutual Fund.
Reason: cms.hdfcfund.com does not permit this automatic download (HTTP 403).
1. Open this page: https://www.hdfcfund.com/statutory-disclosure/portfolio/monthly-portfolio
2. Download the monthly portfolio file for 2026-11.
3. Run this command: anveshi import FILE
```

Some AMCs do not permit robots in their website terms. The tool does not contact these sites for files:
HSBC. The `robots.txt` of Nippon India does not permit its portfolio files, so the tool does not get them either.
You can download these files yourself and import them.

## Personal use

This is a free utility to look at your own funds. Nobody makes money from it.

- **The code** is open source under the MIT licence.
- **The data** is not. It belongs to the fund houses, AMFI and the exchanges, and their website terms apply to you.
  Most of them permit personal use only. Do not republish, sell or host the data for other people
  without their consent.

## How it avoids wrong answers

- It checks each file: total near 100%, weights that agree with market values, no unexplained assets.
- It never replaces a fund with a similar name. It asks you to choose.
- It judges purchases and sales by share quantity, because weights also move with prices.
  It lists probable splits and bonus issues separately, and compares them with NSE's records.
- It always gives the statement date and the source address.

## Limits

- Holdings are month-end snapshots. AMCs usually publish them about ten days later.
- Futures are not netted against shares, so arbitrage funds look more invested than they are.
- Overseas funds without an ISIN are reported but not opened.
- `.xlsb` portfolio files are not supported.
- Prices are closing prices, not live prices.

## Contributing

```bash
pip install -e ".[dev]"
ruff format src tests && ruff check src tests && pytest
```

The tests do not use the internet. To try the real websites, run `anveshi selftest`.

| File in `src/anveshi` | Its job | Start with |
|---|---|---|
| `core.py` | Answers each question and saves data | `Anveshi`, `Store` |
| `sources.py` | Gets data from AMCs, AMFI, NSE and BSE | `AmcSource`, `SchemeRegistry` |
| `readers.py` | Reads portfolios, factsheets and statements | `PortfolioReader`, `FundDocument` |
| `cli.py` | Commands, the full screen, the doctor and the self-test | `Command`, `FullScreen`, `Doctor` |
| `ui.py` | The common look, without fund code | `UI`, `Screen` |
| `mcp_server.py` | Tools for AI assistants | `get_fund` |

To publish a version: change it in `__init__.py`, `pyproject.toml` and this file, merge that into `main`, then run
`gh release create v0.13.0 --generate-notes` with the same version. `anveshi update` finds only such releases.

The text at the top of each file tells you how to add to it: a fund house, a file layout or a command. To correct the
page of a fund house, change `amcs.json`.

- **Keep it plain:** a newcomer must be able to read each line. One step on each line, simple function lines such as
  `def get(self, name="", month="")`, and settings in `__init__`. No one-line `if`, no loops inside a one-line loop.
  Use `try` only where a website, a file or a library can fail and there is no simple check.
- **Style:** the [Google Python Style Guide](https://google.github.io/styleguide/pyguide.html) and
  [code review guide](https://google.github.io/eng-practices/review/), with two exceptions: lines can have 120
  characters, and there are no type hints, except in `mcp_server.py`, where the assistants need them. A name that starts
  with `_` is a helper: only its own file uses it. Keep a change small, and include its tests.
- **One look:** print results only with `UI` in `ui.py`: `table`, `facts`, `checks`, `bar`, `text`, and `info`, `warning` and `error`.
  It knows nothing about funds, so other tools can use it: `from anveshi.ui import UI`, then `UI("MYTOOL")`.
- **Messages:** short, active sentences with one instruction each, in the style of ASD-STE100.
- **Never guess:** if a fact is missing, say so. If a name fits several funds, let the user select.
- **Websites:** obey `robots.txt` and the terms. No browser imitation, and no keys from the code of a site.
- **Privacy:** never save, log or send a statement. Do not commit files that belong to an AMC or a person.

## Licence

MIT. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for adapted code and libraries.
This is research software, not investment advice.
