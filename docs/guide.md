# User guide

[Examples](#examples) | [The page in your browser](#the-page-in-your-browser) |
[The terminal](#the-terminal) | [Compare funds](#compare-funds) | [The full screen](#the-full-screen) | [Your own documents](#your-own-documents) | [AI assistants](#ai-assistants) |
[All commands](#all-commands) | [Words](#words)

## How to name a fund

Type a part of the name. Capital letters do not matter. You can also use an ISIN, or the symbol of an ETF.

**To select a country,** write it before the name, with a colon:

```bash
anveshi get India:liquidcase
anveshi get Sweden:avanza zero
anveshi get USA:voo
```

Capital letters do not matter: `usa:voo` is the same as `USA:voo`. This works with each command, on the page in your browser
and in the full screen. For `compare`, put a name with spaces in quotation marks: `anveshi compare "Sweden:avanza usa" USA:voo`.
You can compare funds of the same country or of different countries, two to five at a time.

**Without a country,** Anveshi looks in all three. If one fund agrees, you get it. If several agree, you get a list with the
country of each fund. Select one, or type its full name:

```text
ANVESHI-WARNING: More than one fund agrees with “global index”. Select one.
- PLUS Global Index (Sweden)
- Länsförsäkringar Global Index (Sweden)
- Handelsbanken Global Index Core (Sweden)
```

## Examples

Each example starts with a question that investors ask. The results are real, from August and September 2026. They are
shorter here than on your screen.

### India: do my two large cap funds own the same stocks?

You own SBI Large Cap and DSP Large Cap, and you want to know if you need both.

```bash
anveshi compare "India:sbi large cap" "India:dsp large cap"
```

```text
╭─ How much is the same? ──────────────────────────────────────────────────────╮
│ Same stocks      ██████████████░░░░░░░░░░░░░░░░ 47%                          │
│ Same industries  ███████████████████░░░░░░░░░░░ 63%                          │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ SBI and DSP: 20 shared stocks ──────────────────────────────────────────────╮
│ STOCK                                                SBI %  DSP %  IN BOTH % │
│ ICICI Bank Ltd.                                       8.66  10.15       8.66 │
│ HDFC Bank Ltd.                                        7.78   9.44       7.78 │
│ Larsen & Toubro Ltd.                                  5.43   4.77       4.77 │
│ Infosys Ltd.                                          3.66   4.52       3.66 │
│ Reliance Industries Ltd.                              3.59   4.08       3.59 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

**How to read it:** almost half of the money in each fund buys the same stocks, first of all ICICI Bank and HDFC Bank. The
other half is different. To see all of the stocks in one fund, use `anveshi get dsp large cap`.

### Sweden: is Avanza Sweden different from Avanza Zero?

Avanza Zero owns 30 of the largest Swedish companies. Avanza Sweden owns 208, large and small. You want to know what the
second one adds.

```bash
anveshi compare "Sweden:avanza zero" "Sweden:avanza sweden"
```

```text
╭─ How much is the same? ──────────────────────────────────────────────────────╮
│ Same stocks      ████████████████████░░░░░░░░░░ 67%                          │
│ Same industries  ███████████████████████████░░░ 91%                          │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Zero and Sweden: 29 shared stocks ──────────────────────────────────────────╮
│ STOCK                                            ZERO %  SWEDEN %  IN BOTH % │
│ INVESTOR AB-B SHS                                  9.07      7.84       7.84 │
│ ATLAS COPCO AB-A SHS                               8.50      5.39       5.39 │
│ VOLVO AB-B SHS                                     6.30      5.31       5.31 │
│ SANDVIK AB                                         5.78      3.98       3.98 │
│ SWEDBANK AB - A SHARES                             5.66      3.92       3.92 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

**How to read it:** 29 of the 30 holdings of Avanza Zero are in Avanza Sweden too, and two thirds of the money is in the same
stocks. The last third of Avanza Sweden is in companies that Avanza Zero does not have, or has less of.

The fee is different too: `anveshi about avanza zero` shows 0% each year, and `anveshi about avanza sweden` shows 0.15%.

### USA: how much of VTI is already in VOO?

The first time, Anveshi asks for your email address. The SEC, the source of American funds, wants a contact address from each
program. Anveshi sends it only to the SEC: see [your privacy](data.md#privacy-policy).

VOO follows the 500 largest companies, and VTI the whole American market. You can use their symbols.

```bash
anveshi compare USA:voo USA:vti
```

**How to read it:** look at "Same stocks" first. Then look at "Industries that both own": if that number is much higher, the
two funds own different companies in the same kind of business. To see what changed since the last quarter, use
`anveshi changes USA:voo`. The first question about a fund of a large American company can take some minutes, because the SEC
has one document for each fund.

### Two countries: is my Indian ETF the same as my Swedish fund?

You have an S&P 500 ETF in India and Avanza USA in Sweden.

```bash
anveshi compare "India:mirae asset s&p 500 top 50 etf" "Sweden:avanza usa"
```

```text
╭─ How much is the same? ──────────────────────────────────────────────────────╮
│ Same stocks      ███████████████████░░░░░░░░░░░ 63%                          │
│ Same industries  ██████████████████████████░░░░ 87%                          │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Mirae S&P 500 TOP… and Avanza USA: 45 shared stocks ────────────────────────╮
│ STOCK                          MIRAE S&P 500 TOP… %  AVANZA USA %  IN BOTH % │
│ Apple Inc.                                    11.22          7.90       7.90 │
│ Nvidia Corporation                            12.89          7.87       7.87 │
│ Microsoft Corporation                          9.09          6.39       6.39 │
│ Amazon.Com Inc                                 6.13          4.44       4.44 │
│ Alphabet Inc. Class A                          4.80          3.35       3.35 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

**How to read it:** 63% is the same, although the funds are from two countries. The largest part is in a few companies: Apple,
Nvidia and Microsoft. The Indian file was from August and the Swedish one from September, so Anveshi also shows a warning. To
compare the same date, add `--month 2026-09`.

### Which funds own a company?

You want to know which funds own Reliance Industries.

```bash
anveshi who reliance industries
```

```text
╭─ Reliance Industries Ltd. ───────────────────────────────────────────────────╮
│ Owned by      146 of the 1172 funds that were searched                       │
│ Bonds only    2 more funds: they own its bonds, not its shares               │
│ Not opened    186 funds that mostly own other funds                          │
│ ISIN          INE002A01018                                                   │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Funds that own it ──────────────────────────────────────────────────────────╮
│ FUND                                              OF THE FUND %  HOLDINGS OF │
│ ICICI Prudential Nifty Oil & Gas ETF                      32.43  31 Aug 2026 │
│ ICICI Prudential Nifty Infrastructure ETF                 20.05  31 Aug 2026 │
│ ICICI Prudential Nifty50 Value 20 Index Fund              12.36  31 Aug 2026 │
│ ICICI Prudential Nifty50 Value 20 ETF                     12.35  31 Aug 2026 │
│ SBI Infrastructure Fund                                   11.55  31 Aug 2026 │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Where Anveshi searched ─────────────────────────────────────────────────────╮
│ FUND HOUSE OR COUNTRY                             FUNDS  OWN IT  OLDEST FILE │
│ ICICI Prudential Mutual Fund                        140      44  31 Aug 2026 │
│ SBI Mutual Fund                                     106      24  31 Aug 2026 │
│ Mirae Asset Mutual Fund                              93      26  31 Aug 2026 │
│ DSP Mutual Fund                                      84      18  31 Aug 2026 │
│ Baroda BNP Paribas Mutual Fund                       45      19  31 Aug 2026 │
│ JM Financial Mutual Fund                             16       6  31 Aug 2026 │
│ Sweden                                              688       9  30 Sep 2026 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

**How to read it:** Anveshi searches only the funds that are saved on your computer, so the answer has three parts:

- **Funds that own it:** 32.43 means that ₹32.43 of each ₹100 in this ETF is in Reliance Industries.
- **Where Anveshi searched:** each fund house, how many of its funds are saved, and how many of them own the company.
- **Not searched:** on your screen, a last box names the fund houses and countries without a saved fund. Funds from there
  can own the company too.

To fill a gap, get one fund of that fund house, for example `anveshi get parag parikh flexi cap`, and ask again. Many fund
houses have all their funds in one file, so one fund often adds all the others. The file of Sweden always has all funds.

- `--searched` shows the name of each fund that was searched, and the funds of the same fund houses that are not saved.
- **Not opened** counts funds that mostly own other funds. They can own the company through those funds.
- If an older month of a fund is saved too, the table also shows if its manager bought or sold.
- You can use the ISIN of the share, or a short form such as `tcs`. If several companies agree, you get a list.

These are facts about the funds, not advice to keep or sell one.

## The page in your browser

Open **Anveshi** from the menu of your computer, or type `anveshi web` in the terminal.

| Part | What it shows |
|---|---|
| **1 Overlap** | How much of your funds is the same, and which stocks |
| **2 Industries** | If your funds make the same bet with different stocks |
| **3 Holdings** | All that a fund owns |
| **4 Changes** | What the fund manager bought and sold since the last portfolio |

Click **Add a fund** for up to five funds. An orange box is the pair that you look at: click another box to see another pair.
The keys of [the full screen](#the-full-screen) work here too.

- **Only your computer can open the page.** The tool listens on `127.0.0.1`. The address has a new key each time, and
  the tool refuses a question without this key. Other websites in your browser cannot use it.
- **Do not put it on the internet.** It is made for one person on one computer. The data is for personal use.
- **It stops** when you click Stop, when you press `Ctrl` and `C` in the terminal, or 30 minutes after you close the page.

Options: `--add-to-menu` adds Anveshi to the menu, `--no-browser` only shows the address, and `--port 9000` uses this port.

## The terminal

```bash
anveshi get icici prudential multicap
```

```text
╭─ ICICI Prudential Multi Cap Fund ────────────────────────────────────────────╮
│ Fund house                   ICICI Prudential Mutual Fund                    │
│ Date                         2026-08-31                                      │
│ Holdings                     164                                             │
│ Cash, derivatives and other  2.02%                                           │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Holdings ───────────────────────────────────────────────────────────────────╮
│ HOLDING                                   INDUSTRY                  WEIGHT % │
│ Vedanta Aluminium Metal Ltd.              Non - Ferrous Metals          2.86 │
│ Apar Industries Ltd.                      Electrical Equipment          2.72 │
│ BSE Ltd.                                  Capital Markets               2.59 │
│ Ultratech Cement Ltd.                     Cement & Cement Products      2.45 │
│ Jindal Steel Ltd.                         Ferrous Metals                2.41 │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Industries ─────────────────────────────────────────────────────────────────╮
│ INDUSTRY                                      WEIGHT %  0% TO 100%           │
│ Electrical Equipment                              9.31  ██░░░░░░░░░░░░░░░░░░ │
│ Industrial Products                               7.97  ██░░░░░░░░░░░░░░░░░░ │
│ Auto Components                                   7.79  ██░░░░░░░░░░░░░░░░░░ │
│ Chemicals & Petrochemicals                        6.97  █░░░░░░░░░░░░░░░░░░░ │
│ Finance                                           6.83  █░░░░░░░░░░░░░░░░░░░ │
╰──────────────────────────────────────────────────────────────────────────────╯
```

- **Holdings:** the companies that the fund owns. In this example, ₹2.86 of each ₹100 in the fund is in the first one.
- **Industries:** the kinds of business. A longer bar means more of your money is there.
- **Date:** the last day of a month. Fund houses publish this list once a month.

The same questions work for each country:

| You want to know | India | Sweden | USA |
|---|---|---|---|
| What is in the fund? | `anveshi get icici prudential multicap` | `anveshi get Sweden:avanza zero` | `anveshi get USA:voo` |
| What was in it before? | `anveshi get icici prudential multicap --month 2026-10` | `anveshi get Sweden:avanza zero --month 2026-06` | `anveshi get USA:voo --month 2026-06` |
| What does it cost? | `anveshi about icici prudential multicap` | `anveshi about Sweden:avanza zero` | Not in the data of the SEC |
| What did the manager buy and sell? | `anveshi changes icici prudential multicap` | `anveshi changes Sweden:avanza zero` | `anveshi changes USA:voo` |
| Are two funds almost the same? | `anveshi compare "sbi large cap" "dsp large cap"` | `anveshi compare "Sweden:avanza zero" "Sweden:avanza sweden"` | `anveshi compare USA:voo USA:vti` |
| Which funds own a company? | `anveshi who reliance industries` | `anveshi who sweden:apple` | `anveshi who usa:apple` |
| What is the price? | `anveshi price niftybees` | No | No |

India has a portfolio for each month. Sweden and the USA have one for each quarter, so use the months 03, 06, 09 and 12 there.
For two countries, write for example `anveshi compare "Sweden:avanza usa" USA:voo`.

For a Swedish fund, `anveshi about avanza zero` shows:

```text
╭─ Avanza Zero ────────────────────────────────────────────────────────────────╮
│ Country          Sweden                                                      │
│ Date             2026-09-30                                                  │
│ Fund house       Avanza Fonder AB                                            │
│ ISIN             SE0001718388                                                │
│ Fund size        SEK 67,818 million                                          │
│ Fee              0% each year                                                │
│ Benchmark        Six30 Return Index                                          │
│ Active risk      0.05%                                                       │
│ Risk, 24 months  12.72%                                                      │
╰──────────────────────────────────────────────────────────────────────────────╯
```

**Direct or Regular?** Both plans of an Indian fund own the same stocks. Only the NAV, the expense ratio and the returns are
different. If you write `direct` or `regular`, or give an ISIN, you see that plan. If not, you see both. You see the Growth
option, unless you add `idcw`.

## Compare funds

Give 2 to 5 funds or ETFs, each name in quotation marks. They can be from different countries:

```bash
anveshi compare "icici prudential multicap" "icici prudential nifty 50 etf"
anveshi compare "sbi flexicap" "jm flexi cap" "icici prudential multicap"
anveshi compare "Sweden:avanza usa" USA:voo
```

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
│ 11%         Multi Cap and Nifty 50 ETF: if you put the same amount in each,  │
│             11% of it buys the same stocks.                                  │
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

[Data and method](data.md#overlap) explains the numbers.

## The full screen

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

## Your own documents

**A factsheet or scheme document.** `anveshi read FILE` shows each key fact with its page, and says what it did not find. It
reads PDF, CSV and Excel. If the document has several funds, add `--fund "NAME"`. To look for something else, add the words:
`anveshi read sid.pdf side pocket`.

**A statement of your holdings.** `anveshi lookthrough FILE` shows all that you own through your funds, as one list. It reads
a statement from any broker, registrar or depository: it needs a column with the name or ISIN, and one with the value. For a
PDF with a password, add `--ask-password`.

Your documents stay on your computer, and Anveshi does not save statements. [LiteParse](https://github.com/run-llama/liteparse)
reads the PDFs. For a scan it uses OCR, and it needs the internet one time for a language file. Compare the values with your
document after OCR.

## AI assistants

Anveshi is an MCP server: an assistant can ask it, and give you the answer in its own words. You ask as you talk:

- "What is inside Parag Parikh Flexi Cap?"
- "Is my SBI Large Cap fund almost the same as DSP Large Cap?"
- "What did the manager of ICICI Prudential Multicap buy last month?"
- "Which funds own Reliance?"
- "What can Anveshi do?"

First [install Anveshi](install.md): the assistant starts it on your computer.

**Claude Code and the Claude desktop app, as a plugin.** The plugin has the tools, and a skill that tells Claude when to use
them:

```bash
claude plugin marketplace add pavankubair/anveshi
claude plugin install anveshi@anveshi
```

In Claude on the web and on a phone, a plugin cannot start a program on your computer. Claude can then only tell you about
Anveshi.

**Claude Code, without the plugin**

```bash
claude mcp add --scope user anveshi -- uvx anveshi mcp
```

**Claude Desktop, Cursor and others.** Add this to the file with their MCP servers:

```json
{"mcpServers": {"anveshi": {"command": "uvx", "args": ["anveshi", "mcp"]}}}
```

`uvx` is a part of [uv](https://docs.astral.sh/uv/), and the [installation](install.md) gets it. If the assistant does not
find it, write the full path, for example `/home/NAME/.local/bin/uvx`.

**So that your assistant always thinks of Anveshi,** write this in its instructions (in Claude: Settings, then your
preferences): "For questions about mutual funds or ETFs, use Anveshi."

Tools: `get_fund`, `who_owns`, `about_fund`, `fund_changes`, `compare_funds`, `exchange_price`, `portfolio_lookthrough`,
`read_fund_document`, `read_holding_statement`, `import_file`, `what_anveshi_can_do`. Assistants with a menu for prompts
also show ready questions.

**Skill (optional).** To let Claude Code use the command instead, copy the folder `skills/anveshi` of this project into
`.claude/skills` in your home folder.

| If you also have | It adds |
|---|---|
| Kite MCP, or your broker's MCP server | Reads your holdings, so that you do not type them |
| An NSE or BSE MCP server | Live prices. Anveshi itself gives the last close |

`anveshi init` looks for these in the settings of Claude and Cursor. It reads the server names only.

## All commands

```bash
anveshi help                                                          # all commands; anveshi help compare explains one
anveshi get icici prudential multicap                                 # holdings and sectors, newest month
anveshi about icici prudential multicap                               # NAV, expense ratio, size, benchmark, returns, risk
anveshi changes icici prudential multicap                             # bought, added, cut, sold
anveshi compare "icici prudential multicap" "parag parikh flexi cap"  # overlap of 2 to 5 funds or ETFs
anveshi who reliance industries                                       # saved funds that own a company, and what was not searched
anveshi                                                               # full screen with windows and keys
anveshi web                                                           # the same windows as a page in your browser
anveshi email you@example.com                                         # save the address that the SEC asks for (American funds)
anveshi price niftybees                                               # last closing price of an ETF or a share
anveshi read factsheet.pdf                                            # key facts from a factsheet or SID that you have
anveshi lookthrough statement.xlsx                                    # your combined exposure
anveshi doctor                                                        # find out why something does not work
anveshi selftest                                                      # test everything on the live websites
anveshi update --check                                                # is there a newer version of this tool?
```

Put `--json` before the command for machine-readable output. If a name fits several funds, the tool lists them.

`anveshi doctor` checks the program, the saved data, the terminal and the websites, and tells you what to do. It changes
nothing. `anveshi selftest` tries real funds, and writes `anveshi-report.txt` without personal data.

Messages have a tag: `ANVESHI-INFO` (green), `ANVESHI-WARNING` (orange: look at this first) and `ANVESHI-ERROR` (red: the
command did not do its work). They go to the error stream, so `anveshi --json get NAME > file.json` saves only the result.
Set `NO_COLOR=1` if you do not want colours.

## Words

| Word | Meaning |
|---|---|
| Mutual fund | Many people put their money together, and a manager buys shares or bonds with it |
| ETF | A fund that you buy and sell on the stock exchange, like a share |
| Fund house (AMC) | The company that runs the fund, for example ICICI Prudential |
| Holding | One thing that the fund owns, for example shares of a bank |
| Weight % | How many of each ₹100 in the fund are in that holding |
| NAV | The price of one unit of the fund |
| Expense ratio | What the fund house takes each year, for each ₹100. Lower is cheaper |
| Direct and Regular | The same fund. Regular costs more, because it pays a distributor |
| Overlap | How much of two funds is the same |

Anveshi shows facts. It does not tell you what to buy or sell. For that, speak to a registered investment adviser.
