# Anveshi: Find your fund

Type the name of an Indian mutual fund or ETF. Anveshi shows you what is inside it.

It is free. You do not need an account, a broker or a login. It only **shows** information: it cannot buy, sell or
move your money.

## Why Anveshi?

"Anveshi" means "seeker".

Every fund house in India must publish what its funds own. But each one does it on its own website, in its own kind of
file, and many people never find it. Anveshi does the searching for you: you type the name of a fund, and it brings you
the official facts.

It should be simple enough for a grandparent or a child to use. It is made for people who want to understand their own
money.

## This page

This page has two parts:

- **[Part 1: Start here](#part-1-start-here).** For everyone. You do not need to know anything about computers.
- **[Part 2: More details](#part-2-more-details).** For people who want all the options, or want to change the code.

---

# Part 1: Start here

You need:

- a **computer with Linux**: Ubuntu, Linux Mint or Debian. Windows, Mac and phones are not supported for now.
- the **internet**.
- about **15 minutes**, the first time only.

You will copy some lines from this page and paste them into a window called the **terminal**. The terminal is a
window where you type to the computer instead of clicking. You cannot break anything with the lines on this page.

**How to copy a line from this page:** move the mouse over a grey box. A small button with two squares appears on its
right side. Click it. The whole box is now copied.

## Install Anveshi

**Step 1. Open the terminal.** Press **Ctrl**, **Alt** and **T** together. A window with text opens. That is correct.

**Step 2. Get Python.** Copy this box:

```bash
sudo apt install -y python3-venv
```

Click in the terminal window, press **Ctrl**, **Shift** and **V** together, then press **Enter**. It asks for the
password of your computer. Type it and press **Enter**. **You do not see anything while you type the password.** That
is normal.

**Step 3. Install Anveshi.** Copy this box, paste it in the same way, and press **Enter**:

<!-- steps: linux -->
```bash
python3 -m venv ~/anveshi-app
~/anveshi-app/bin/pip install "anveshi[mcp] @ https://github.com/pavankubair/anveshi/archive/refs/heads/main.zip"
mkdir -p ~/.local/bin
ln -sf ~/anveshi-app/bin/anveshi ~/anveshi-app/bin/anveshi-mcp ~/.local/bin/
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
```

A lot of text appears. Wait until it stops. This can take some minutes.

**Step 4. Close the terminal window and open it again**, as in step 1. Without this, the computer does not find Anveshi.

**Step 5. Ask your first question.** Copy this box, paste it into the terminal, and press **Enter**:

```bash
anveshi get icici prudential multicap
```

## What do you see?

After some seconds you see tables like these. The numbers here are from 31 August 2026, and the list is shorter.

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

**It works!** Now put the name of your own fund after the word `get`. Capital letters do not matter. If several funds
have almost the same name, Anveshi shows a list. Type the question again with a full name from that list.

## Questions that you can ask

| You want to know | Type this, and press Enter |
|---|---|
| What is in my fund? | `anveshi get icici prudential multicap` |
| What does it cost, and how did it do? | `anveshi about icici prudential multicap` |
| What did the fund manager buy and sell? | `anveshi changes icici prudential multicap` |
| Are my two funds almost the same? | `anveshi compare "icici prudential multicap" "parag parikh flexi cap"` |
| What is the price of an ETF? | `anveshi price niftybees` |
| Can I use the mouse? | `anveshi web` |
| What else can it do? | `anveshi help` |

For `compare`, put each name between `"` marks, as in the example.

## If something goes wrong

| You see | Do this |
|---|---|
| `anveshi: command not found` | Close the terminal, open it again, and try once more. If it still says this, do step 3 again. |
| `ensurepip is not available` or `No such file or directory` | Step 2 did not work. Do steps 2 and 3 again. |
| `Permission denied` or `incorrect password` in step 2 | Type the password that you use to start your computer. |
| Nothing happens for a long time | Wait 2 minutes. To stop, press **Ctrl** and **C** together. This is safe. |
| `The tool did not get the file from …` | That fund house does not give its file to programs. See the next section. |
| `has a problem at this moment` | The website of the fund house has a fault. Try again tomorrow, or get the file yourself: see the next section. |
| Something else | Type `anveshi doctor`, and press **Enter**. It looks for the problem and tells you what to do. |

Still no success? [Tell us here](https://github.com/pavankubair/anveshi/issues/new). Copy the text from the terminal into
your message. Do not write passwords, folio numbers or your PAN: everyone can read that page.

## Use Anveshi without the terminal

Anveshi can also open as a page in your internet browser. There you use the mouse, and you do not type commands.

**Step 1. Put Anveshi in your menu.** You do this only one time. Copy this box, paste it into the terminal, and press
**Enter**:

```bash
anveshi web --add-to-menu
```

You can close the terminal now.

**Step 2. Open it.** Press the **Windows key** on your keyboard, type `anveshi`, and click **Anveshi**. A dark page
opens in your browser. If you do not see it in the menu, log out of your computer, log in, and try again.

**Step 3. Add a fund.** Click **Add a fund**. Type a part of its name, and click the right name in the list. The first
time, this can take a minute.

**Step 4. Add a second fund** in the same way. The page then shows what is the same in both funds. An orange box is the
pair that you look at. Click another box to see another pair.

**Step 5. Stop.** Click **q: quit**, then **Stop**. If you only close the page, Anveshi stops by itself after 30 minutes.

If a fund house does not give its file, the page shows you a link. Click it, download the file, and drop the file on the
page.

The page is on your computer only. Other people cannot open it, and it does not send your funds to anyone.

### If a fund house does not give its file

Some fund houses permit only people to download the file, not programs. HDFC, HSBC, Invesco and Nippon India can do
this. Anveshi then shows you a web address. You can get the file yourself:

1. Open that web address in your internet browser, and download the **monthly portfolio** file of the newest month.
   It goes to your **Downloads** folder.
2. In the terminal, type `anveshi import` and then **one space**. Do not press Enter yet.
3. Open your Downloads folder. Hold the file with the mouse, move it onto the terminal window, and let go. The terminal
   writes the name of the file for you.
4. Press **Enter**. Then ask your question again.

It is easier in the [browser page](#use-anveshi-without-the-terminal): you drop the file on it.

## Which fund houses work?

This is what happened on one computer in Sweden in December 2026. It can be different on your computer.

| Fund house | Does Anveshi get the file itself? |
|---|---|
| ICICI Prudential, JM Financial, Motilal Oswal, Parag Parikh (PPFAS), quant | Yes |
| Zerodha | It should. The last repair is not tested on the real website yet |
| SBI | Its website answered with an error (HTTP 502). Try it. If it does not work, get the file yourself |
| HDFC, HSBC, Invesco, Nippon India (also NIFTYBEES) | No. Get the file yourself |
| All others | Anveshi tries. If it does not work, it shows you the steps |

If you get the file yourself, you do this one time for each month. SBI and Nippon India have one file for all their funds.

`anveshi about` gets the expense ratio, the size and the risk of a fund from the website of AMFI, the association of the
fund houses. That website did not answer on this computer. The price (NAV) and the returns come from another address, and
they worked.

## Words on the screen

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

## Get the newest version, or remove Anveshi

**Newest version:** type `anveshi update`, and press **Enter**. It shows what is new, and asks before it installs.
Press **Y**, then **Enter**. If this does not work, do step 3 again.

**Remove it:** open your home folder, and delete the folder **anveshi-app**. If you put Anveshi in your
menu, copy this box into the terminal too, and press **Enter**:

```bash
rm ~/.local/share/applications/anveshi.desktop
```

---

# Part 2: More details

Anveshi finds the fund in AMFI's scheme list, goes to the fund house (AMC), gets the newest monthly portfolio file and
shows every stock and sector. Use it as a **command line tool**, a **page in your browser**, an **MCP server** or an **agent skill**. All of them run
the same code.

**For personal, non-commercial use.** See [Personal use](#personal-use).

## Status: version 0.16.0, prototype

| Information | Source | Tested on |
|---|---|---|
| Holdings, sectors, monthly changes | AMC files | 830 real portfolios from 19 AMCs; about 98% passed every check |
| NAV, category, plans | AMFI daily file | The current file layout |
| Expense ratio | AMFI | The current data layout |
| Fund size, benchmark, returns, risk | AMFI fund performance | Sample answers; AMFI does not document this one |
| ETF and share closing prices, splits, bonus issues | NSE and BSE daily files | Sample files |
| Fund manager, load, objective, ratios | A factsheet or SID that you have | Made-up PDFs in the usual layouts |
| Holding statements (CSV, Excel, PDF, JSON) | Your file | Sample statements |

For the state of each fund house, see [Which fund houses work?](#which-fund-houses-work)

- **Fund manager:** only from a factsheet or SID that you give. AMFI does not publish it.
- **Other AMCs:** the tool reads the links on the AMC's official disclosure page. This does not work if the
  page builds its links with JavaScript. The tool then tells you what to do.
- **India only** for now.

## Install from the source code

Most people do not need this. The steps in [Part 1](#part-1-start-here) are simpler. Use this way if you want to change
the code. You need Linux, Python 3.10 or newer, and git.

```bash
git clone https://github.com/pavankubair/anveshi.git
cd anveshi
python3 -m venv .venv
.venv/bin/pip install ".[mcp]"
mkdir -p ~/.local/bin
ln -sf "$PWD/.venv/bin/anveshi" "$PWD/.venv/bin/anveshi-mcp" ~/.local/bin/
```

Do not move or delete this folder after that. Without git, click the green **Code** button at the top of the
[project page](https://github.com/pavankubair/anveshi), then **Download ZIP**. Open the zip file, go into the folder
`anveshi-main`, and start with the third line.

**Check it:**

```bash
anveshi doctor     # does everything work on this computer? This takes some seconds.
anveshi selftest   # do the live websites work? This takes a few minutes.
```

`doctor` checks the program, the packages, the saved data, the terminal, the websites and Claude Code. Each line says OK,
NOTE or FAULT, and the end of the text tells you what to do. It changes nothing. `anveshi init` shows the optional tools.
Each other command also checks the packages first. If one is missing or too old, the tool asks `[y/n]` before it installs
it. In a script, it does not ask: it stops and shows the command.

`selftest` writes `anveshi-report.txt` in the current folder. It does not contain personal data.

**Update:** `anveshi update --check` shows if there is a newer release. `anveshi update` asks `[y/n]` and installs it.
In a git folder, you can also run `git pull && .venv/bin/pip install .`

**Your data** is in `~/.anveshi`. An update does not change it. To remove everything, delete that folder, the folder
with the program, `~/.local/bin/anveshi` and `~/.local/bin/anveshi-mcp`.

## Commands

```bash
anveshi help                                                          # all commands; anveshi help compare explains one
anveshi get icici prudential multicap                                 # holdings and sectors, newest month
anveshi about icici prudential multicap                               # NAV, expense ratio, size, benchmark, returns, risk
anveshi changes icici prudential multicap                             # bought, added, cut, sold
anveshi compare "icici prudential multicap" "parag parikh flexi cap"  # overlap of 2 to 5 funds or ETFs
anveshi                                                               # full screen with windows and keys
anveshi web                                                           # the same windows as a page in your browser
anveshi price niftybees                                               # last closing price of an ETF or a share
anveshi read factsheet.pdf                                            # key facts from a factsheet or SID that you have
anveshi lookthrough statement.xlsx                                    # your combined exposure
anveshi doctor                                                        # find out why something does not work
anveshi selftest                                                      # test everything on the live websites
anveshi update --check                                                # is there a newer version of this tool?
```

Put `--json` before the command for machine-readable output. If a name fits several funds, the tool lists them.

### Overlap

Give 2 to 5 funds or ETFs, each name in quotation marks. You can compare a fund with an ETF:

```bash
anveshi compare "icici prudential multicap" "icici prudential nifty 50 etf"
anveshi compare "sbi flexicap" "jm flexi cap" "icici prudential multicap"
anveshi compare LIQUIDCASE "sbi large cap"  # an ETF by its symbol
```

An ETF that keeps its money in cash, such as LIQUIDCASE, has no shares. Its overlap with a share fund is 0%. NIFTYBEES
is from Nippon India, so you must [get its file yourself](#if-a-fund-house-does-not-give-its-file) first.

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

### Page in the browser

`anveshi web` shows the same four pages as the full screen, with the same colours and keys, and with the mouse. It uses
the same code and the same saved data as the commands, so the numbers are the same.

| Option | What it does |
|---|---|
| `--add-to-menu` | Adds Anveshi to the menu of applications |
| `--no-browser` | Shows the address, but does not open the browser |
| `--port 9000` | Uses this port. Without it, the tool uses 8765, or a free one |

- **Only your computer can open the page.** The tool listens on `127.0.0.1`. The address has a new key each time, and
  the tool refuses a question without this key. Other websites in your browser cannot use it.
- **Do not put it on the internet.** It is made for one person on one computer. The data is for personal use.
- **It stops** when you click Stop, when you press `Ctrl` and `C` in the terminal, or 30 minutes after you close the page.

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

Start Claude Code and ask, for example: "What does ICICI Prudential Multicap own?"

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
| `web.py` | Gives the answers of `core.py` to the page in the browser | `WebApp`, `WebServer` |
| `page.html` | The page in the browser. It looks like `FullScreen` in `cli.py`: change both | `draw`, `LEFT`, `RIGHT` |
| `mcp_server.py` | Tools for AI assistants | `get_fund` |

To publish a version: change it in `__init__.py`, `pyproject.toml` and this file, merge that into `main`, then run
`gh release create v0.16.0 --generate-notes` with the same version. `anveshi update` finds only such releases.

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
