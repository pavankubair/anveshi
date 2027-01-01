# Everyday use and examples

This page is for everyday use. [The Anveshi User Guide](anveshi-user-guide.pdf), a book as a PDF, explains every command,
option, message and formula. To use the links inside it, download it first.

[Naming a fund](#naming-a-fund) | [Examples](#examples) | [The browser page](#the-browser-page) |
[The terminal](#the-terminal) | [Compare funds](#compare-funds) | [A report as a PDF](#a-report-as-a-pdf) |
[The full screen](#the-full-screen) |
[Your own documents](#your-own-documents) | [AI assistants](#ai-assistants) | [All commands](#all-commands) |
[Glossary](#glossary)

## Naming a fund

Type part of the name. You can also use an ISIN or an ETF's symbol. Capital letters do not matter.

**To choose a country,** put it before the name, followed by a colon:

```bash
anveshi get India:liquidcase
anveshi get Sweden:avanza zero
anveshi get USA:voo
anveshi get Spain:bestinver bolsa
anveshi get Brazil:ishares ibovespa
```

This works with every command, on the browser page and in the full screen. When you use `compare`, put names that contain
spaces in quotation marks: `anveshi compare "Sweden:avanza usa" USA:voo`. You can compare two to five funds at a time, from
the same country or from different ones.

**If you leave the country out,** Anveshi looks in India first. If exactly one Indian fund matches, you get it straight away.
Otherwise, Anveshi also looks in Sweden, the USA and Spain. If several funds match, you get a list with the country of each
one. Pick a fund from the list, or type its full name:

```text
ANVESHI-WARNING: More than one fund agrees with “global index”. Select one.
- PLUS Global Index (Sweden)
- Länsförsäkringar Global Index (Sweden)
- Handelsbanken Global Index Core (Sweden)
```

**For Brazil, always write the country the first time.** Its list has more than 25,000 funds, so Anveshi downloads it only when
you ask for it. After that, the list is on your computer, and names without a country work too.

## Examples

Each example starts with a question that investors often ask. The results are real, from August and September 2026, and are
shortened to fit this page.

### India: do my two large cap funds own the same stocks?

You own SBI Large Cap and DSP Large Cap, and wonder if you need both.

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

**How to read it.** Almost half of the money in each fund goes into the same stocks, led by ICICI Bank and HDFC Bank. The
other half is different. To see everything that one fund owns, use `anveshi get dsp large cap`.

### Sweden: how different is Avanza Sweden from Avanza Zero?

Avanza Zero owns 30 of the largest Swedish companies. Avanza Sweden owns 208, both large and small. What does the second
fund add?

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

**How to read it.** Of the 30 holdings in Avanza Zero, 29 are also in Avanza Sweden, and two thirds of the money is in the
same stocks. The remaining third of Avanza Sweden is in companies that Avanza Zero does not own, or owns less of.

The fees differ too: `anveshi about avanza zero` shows 0% a year, and `anveshi about avanza sweden` shows 0.15%.

### USA: how much of VTI is already in VOO?

VOO follows the 500 largest American companies, and VTI follows the whole American market. You can use their symbols.

```bash
anveshi compare USA:voo USA:vti
```

The first time you look up an American fund, Anveshi asks for your email address. The SEC, which publishes the data,
requires a contact address from every program. Anveshi sends it only to the SEC: see [your privacy](data.md#privacy-policy).

**How to read it.** Look at "Same stocks" first, then at "Same industries". If the second number is much higher, the
funds own different companies in the same kinds of business. To see what changed since the last quarter, use
`anveshi changes USA:voo`. Your first question about a fund from a large American fund house can take a few minutes, because
the SEC has a separate document for each fund.

### Two countries: is my Indian ETF the same as my Swedish fund?

You own an S&P 500 ETF in India and Avanza USA in Sweden.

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

**How to read it.** The funds are from two countries, yet 63% is the same. Most of that is in a few companies, such as Apple,
Nvidia and Microsoft. The Indian file was from August and the Swedish one from September, so Anveshi also shows a warning.
To compare the same date, add `--month 2026-09`.

### Spain: what is the difference between two funds that follow the same index?

BBVA Bolsa Índice and ING Direct Fondo Naranja Ibex 35 both follow the Ibex 35, the index of the largest Spanish companies.

```bash
anveshi compare "Spain:bbva bolsa indice" "Spain:ing direct fondo naranja ibex 35"
```

```text
╭─ How much is the same? ──────────────────────────────────────────────────────╮
│ Same stocks      █████████████████████████████░ 96%                          │
│ Same industries  █████████████████████████████░ 95%                          │
╰──────────────────────────────────────────────────────────────────────────────╯
```

**How to read it.** The two funds are almost the same: 96% of the money is in the same stocks. So the difference is in what you
pay. `anveshi about "Spain:bbva bolsa indice"` shows costs of 1.14% in the last year, and the ING fund shows 1.10%.

### Brazil: what is in an Ibovespa ETF?

```bash
anveshi --top 5 get Brazil:ishares ibovespa
```

```text
╭─ Holdings ───────────────────────────────────────────────────────────────────╮
│ HOLDING                                                 INDUSTRY    WEIGHT % │
│ VALE ON (VALE3)                                                         9.69 │
│ ITAUUNIBANCO PN (ITUB4)                                 Financials      8.89 │
│ PETROBRAS PN (PETR4)                                                    8.15 │
│ PETROBRAS ON (PETR3)                                                    4.95 │
│ AXIA ENERGIA ON (AXIA3)                                 Utilities       4.74 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

**How to read it.** R$9.69 of every R$100 is in the mining company Vale. Petrobras is there twice, because it has two kinds of
shares: together they are 13.10%. A company without an industry is one that no Swedish fund reports.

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

**How to read it.** Anveshi searches only the funds saved on your computer, so the answer has three parts:

- **Funds that own it.** The number 32.43 means that ₹32.43 of every ₹100 in this ETF is in Reliance Industries.
- **Where Anveshi searched.** Each fund house, how many of its funds are saved, and how many of them own the company.
- **Not searched.** On your screen, a final box lists the fund houses and countries with no saved funds. Funds from there
  may own the company too.

To fill a gap, get one fund from that fund house, for example `anveshi get parag parikh flexi cap`, and ask again. Many fund
houses publish all their funds in one file, so getting one fund often adds the rest. The files of Sweden and Spain always
include every fund. For Brazil, Anveshi searches the funds that own shares themselves, about 1,200 of the 25,000.

- Add `--searched` to see the name of every fund that was searched, and which funds from the same fund houses are missing.
- **Not opened** counts funds that mostly invest in other funds. They may own the company through those funds.
- If you also have an older portfolio of a fund, the table shows whether its manager has bought or sold.
- You can search by the share's ISIN or by a short name such as `tcs`. If several companies match, you get a list.

These are facts about the funds, not advice to keep or sell one.

## The browser page

Open **Anveshi** from your computer's menu, or type `anveshi web` in the terminal.

| Page | What it shows |
|---|---|
| **1 Overlap** | How much your funds have in common, and which stocks they share |
| **2 Industries** | Whether your funds rely on the same kinds of business, even with different stocks |
| **3 Holdings** | Everything a fund owns |
| **4 Changes** | What the fund manager has bought and sold since the last portfolio |

Click **Add a fund** to add up to five funds. The orange box marks the pair you are looking at, and clicking another box
shows another pair. The keys of [the full screen](#the-full-screen) work here too.

- **Only your computer can open the page.** It runs at `127.0.0.1`, with a new secret key in the address every time. Anveshi
  ignores requests without that key, so other websites cannot use it.
- **Do not put it on the internet.** The page is made for one person on one computer, and the data is for personal use.
- **It stops** when you click Stop, when you press `Ctrl` and `C` in the terminal, or 30 minutes after you close the page.

Options: `--add-to-menu` adds Anveshi to your computer's menu, `--no-browser` only shows the address, and `--port 9000`
uses that port.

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

- **Holdings** are the companies that the fund owns. Here, ₹2.86 of every ₹100 in the fund is in the first one.
- **Industries** are the kinds of business. The longer the bar, the more of your money is there.
- **Date** is the last day of a month. Indian fund houses publish this list once a month.

You can ask the same questions in each country:

| You want to know | India | Sweden | USA |
|---|---|---|---|
| What is in the fund? | `anveshi get icici prudential multicap` | `anveshi get Sweden:avanza zero` | `anveshi get USA:voo` |
| What was in it before? | `anveshi get icici prudential multicap --month 2026-10` | `anveshi get Sweden:avanza zero --month 2026-06` | `anveshi get USA:voo --month 2026-06` |
| What does it cost? | `anveshi about icici prudential multicap` | `anveshi about Sweden:avanza zero` | The SEC does not publish it |
| What did the manager buy and sell? | `anveshi changes icici prudential multicap` | `anveshi changes Sweden:avanza zero` | `anveshi changes USA:voo` |
| Are two funds almost the same? | `anveshi compare "sbi large cap" "dsp large cap"` | `anveshi compare "Sweden:avanza zero" "Sweden:avanza sweden"` | `anveshi compare USA:voo USA:vti` |
| Which funds own a company? | `anveshi who reliance industries` | `anveshi who sweden:apple` | `anveshi who usa:apple` |
| What is the price? | `anveshi price niftybees` | Not available | Not available |

The same commands work for Spain and Brazil, for example `anveshi changes "Brazil:ishares ibovespa"`. For Spain, `about` shows
the size, the price, the costs and the return. For Brazil, it shows the size.

India and Brazil publish a portfolio every month. Sweden, the USA and Spain publish one every quarter, so use the months 03, 06,
09 and 12 there. To compare funds from two countries, write for example `anveshi compare "Sweden:avanza usa" USA:voo`.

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

**Direct or Regular?** Both plans of an Indian fund own the same stocks. Only the NAV, the expense ratio and the returns
differ. Write `direct` or `regular`, or use the plan's ISIN, to see just that plan. Otherwise you see both. Anveshi shows the
Growth option unless you add `idcw`.

## Compare funds

Name 2 to 5 funds or ETFs, each in quotation marks. They can be from different countries:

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

With three or more funds, each pair gets one line, starting with the highest overlap:

```text
╭─ How much is the same? Highest first ────────────────────────────────────────╮
│ THIS FUND     AND THIS FUND          STOCKS %  0% TO 100%       INDUSTRIES % │
│ SBI Flexicap  JM Flexi cap                 31  █████░░░░░░░░░░            63 │
│ SBI Flexicap  ICICI Multi Cap              14  ██░░░░░░░░░░░░░            38 │
│ JM Flexi cap  ICICI Multi Cap              13  ██░░░░░░░░░░░░░            51 │
╰──────────────────────────────────────────────────────────────────────────────╯
```

[Data and method](data.md#overlap) explains how the numbers are calculated.

## A report as a PDF

The **Comparative Fund Analysis** is a complete report about two funds or ETFs, which can be from different countries. Add
`--pdf` after the names:

```bash
anveshi compare "sbi large cap" "dsp large cap" --pdf
anveshi compare "Sweden:avanza usa" USA:voo --pdf
```

![Four pages of a report about Avanza Zero and Avanza Sweden: the cover, the summary, the overlap and the industries](manual/page-document.png)

The file goes to the folder in which you typed the command. On the browser page and in the full screen, press `p`: the file
then goes to your downloads folder.

**What is in it.** A summary, key facts, returns, growth of an investment, each year, monthly investments (SIP), risk, fees,
managers, concentration, overlap, all shared holdings, industries and countries. At the end, you find the sources, the
formulas, a glossary and what is missing. The report uses the terms of the finance industry, and explains them in the glossary.

**What depends on the country.** Each authority publishes something else. A part without data is left out, and a single
missing value is `n.d.` (not disclosed). Anveshi never estimates it.

| | India | Sweden | USA | Spain | Brazil |
|---|---|---|---|---|---|
| Holdings, overlap, concentration, industries | Yes | Yes | Yes | Yes | Yes |
| Returns | 1, 3 and 5 years | With a factsheet | 1 year, or 3 months for very large trusts | 1, 3 and 5 years | 1, 3 and 5 years |
| Growth chart, SIP and monthly risk | Yes | No | No | No | No |
| Fees | Yes | Yes | No | Yes | No |
| Managers, benchmark returns, beta, Sharpe ratio | With a factsheet | With a factsheet | With a factsheet | With a factsheet | With a factsheet |

**Add the factsheets.** Download the factsheet of each fund from its fund house, and give both to Anveshi. This adds the
managers, the returns of the benchmark, beta and the Sharpe ratio. They must be in English. Anveshi reads the files on your computer
and does not save them:

```bash
anveshi compare "sbi large cap" "dsp large cap" --pdf my-report.pdf --factsheet sbi.pdf --factsheet dsp.pdf
```

**The first time takes some minutes for an Indian fund,** because Anveshi reads 20 years of NAVs from AMFI, one date at a time. It
saves them, so the next report is quick. Add `--quick` to leave the history out.

The same data always gives the same reference number (on the second page), and on the same day also the same file. The report is for your personal use, so please do not publish it.

## The full screen

Type `anveshi` on its own, or name some funds to start with:

```bash
anveshi screen "sbi large cap" "dsp large cap" "icici prudential large cap"
```

```text
 Λ• anveshi   1 Overlap   2 Industries   3 Holdings   4 Changes                                  3 funds | 31 Aug 2026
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
 Arrows: select a pair   Enter: all stocks   a: add a fund   d: remove a fund   p: PDF   ?: help   q: quit
```

| Key | What it does |
|---|---|
| `1` to `4` | Overlap, industries, holdings, changes |
| Arrows | Select a pair of funds, or one fund |
| `Enter` | Open the large window. On page 4, get what the manager bought and sold |
| `Page Up`, `Page Down` | Move through a long list |
| `Escape` | Go back |
| `a`, `d` | Add or remove a fund |
| `p` | Save [a report](#a-report-as-a-pdf) about the selected pair of funds |
| `?`, `q` | Help, quit |

To see both windows, make your terminal at least 110 columns wide. In a narrower one, press `Enter` to go to the second
window.

## Your own documents

**Factsheets and scheme documents.** `anveshi read FILE` lists the key facts, with the page where it found each one, and says
what it could not find. It reads PDF, CSV and Excel files. If the document covers several funds, add `--fund "NAME"`. To look
for something else, add your search words: `anveshi read sid.pdf side pocket`.

**Statements of your holdings.** `anveshi lookthrough FILE` looks through your funds and shows everything you own as one
list. It works with statements from any broker, registrar or depository, as long as there is a column with the name or ISIN
and one with the value. If a row has no ISIN, Anveshi uses its name. If it has no quantity either, it can be a subtotal, so
Anveshi leaves it out and tells you. If the PDF has a password, add `--ask-password`.

Your documents stay on your computer, and Anveshi never saves your statements.
[LiteParse](https://github.com/run-llama/liteparse) reads the PDFs. Scanned pages need text recognition (OCR), which
downloads a language file the first time. After OCR, always check the values against your document.

## AI assistants

Anveshi is an MCP server, which means that an AI assistant can look things up in it and answer you in plain words. For
example:

- "What is inside Parag Parikh Flexi Cap?"
- "Is my SBI Large Cap fund almost the same as DSP Large Cap?"
- "What did the manager of ICICI Prudential Multicap buy last month?"
- "Which funds own Reliance?"
- "Make a PDF that compares SBI Large Cap and DSP Large Cap."
- "What can Anveshi do?"

[Install Anveshi](install.md) first, because the assistant runs it on your computer.

**Claude Code and the Claude desktop app, with the plugin.** The plugin contains the tools, and a skill that tells Claude
when to use them:

```bash
claude plugin marketplace add pavankubair/anveshi
claude plugin install anveshi@anveshi
```

On the web and on phones, Claude cannot start programs on your computer. There, it can only tell you about Anveshi.

**Claude Code, without the plugin**

```bash
claude mcp add --scope user anveshi -- uvx anveshi mcp
```

**Claude Desktop, Cursor and others.** Add this to the file that lists their MCP servers:

```json
{"mcpServers": {"anveshi": {"command": "uvx", "args": ["anveshi", "mcp"]}}}
```

`uvx` is part of [uv](https://docs.astral.sh/uv/), which the [installation](install.md) includes. If the assistant cannot
find it, write the full path, for example `/home/NAME/.local/bin/uvx`.

**To make Anveshi your assistant's first choice,** add this to its instructions (in Claude: Settings, then your preferences):
"For questions about mutual funds or ETFs, use Anveshi."

Tools: `get_fund`, `who_owns`, `about_fund`, `fund_changes`, `compare_funds`, `make_comparison_document`, `exchange_price`, `portfolio_lookthrough`,
`read_fund_document`, `read_holding_statement`, `import_file`, `what_anveshi_can_do`. Assistants with a prompt menu also
offer ready-made questions.

**Skill (optional).** If you prefer Claude Code to use the `anveshi` command, copy the folder `skills/anveshi` from this
project into `.claude/skills` in your home folder.

Anveshi also works well next to these:

| If you also use | It adds |
|---|---|
| Kite MCP, or your broker's MCP server | Your holdings, so that you do not have to type them |
| An NSE or BSE MCP server | Live prices. Anveshi itself shows the last closing price |

`anveshi init` checks whether Claude and Cursor already have them. It reads only the names of the servers.

## All commands

```bash
anveshi help                                                          # all commands; anveshi help compare explains one
anveshi get icici prudential multicap                                 # holdings and sectors, newest month
anveshi about icici prudential multicap                               # NAV, expense ratio, size, benchmark, returns, risk
anveshi changes icici prudential multicap                             # bought, added, cut, sold
anveshi compare "icici prudential multicap" "parag parikh flexi cap"  # overlap of 2 to 5 funds or ETFs
anveshi compare "sbi large cap" "dsp large cap" --pdf                 # a complete report about two funds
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

Put `--json` before the command to get output for scripts. If a name matches several funds, Anveshi lists them.

`anveshi doctor` checks the program, your saved data, the terminal and the websites, and tells you how to fix what it finds.
It changes nothing. `anveshi selftest` tries real funds on the live websites and writes a report, `anveshi-report.txt`,
without personal data.

Every message starts with a tag: `ANVESHI-INFO` (green), `ANVESHI-WARNING` (orange: read this first) or `ANVESHI-ERROR` (red:
the command could not finish). Messages go to the error stream, so `anveshi --json get NAME > file.json` saves only the
result. To turn colours off, set `NO_COLOR=1`.

## Glossary

| Term | Meaning |
|---|---|
| Mutual fund | Many people pool their money, and a manager invests it in shares or bonds |
| ETF | A fund that you buy and sell on the stock exchange, like a share |
| Fund house (AMC) | The company that runs the fund, for example ICICI Prudential |
| Holding | Something the fund owns, such as shares in a bank |
| Weight % | How much of every ₹100 in the fund is in that holding |
| NAV | The price of one unit of the fund |
| Expense ratio | What the fund house charges each year, for every ₹100 invested. Lower is cheaper |
| Direct and Regular | Two plans of the same fund. Regular costs more, because it pays a distributor |
| Overlap | How much two funds have in common |

Anveshi shows facts and does not tell you what to buy or sell. For advice, speak to a registered investment adviser.
