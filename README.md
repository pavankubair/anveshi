# Anveshi: Find your fund

Type the name of a mutual fund or ETF of **India, Sweden or the USA**. Anveshi shows you what is inside it.

It is free, and it works on **Windows, macOS and Linux**. You do not need an account, a broker or a login. It only
**shows** information: it cannot buy, sell or move your money.

It shows the holdings, the industries, the NAV, the expense ratio, what the fund manager bought and sold, and the overlap
of 2 to 5 funds. The facts come from official sources. For India: the monthly portfolio files of the fund houses
(AMCs), AMFI, NSE and BSE. For Sweden: Finansinspektionen. For the USA: the SEC. AI assistants such as Claude can use it
too, as an MCP server.

<!-- mcp-name: io.github.pavankubair/anveshi -->

| I want to | Go to |
|---|---|
| Install it | [Getting started](#getting-started): [Windows](#windows), [macOS](#macos), [Linux](#linux) |
| Look at a fund, or compare two | [Use Anveshi](#use-anveshi) |
| Look at a fund of Sweden or the USA | [Sweden and the USA](#sweden-and-the-usa) |
| Know if my fund house in India works | [Fund houses](#fund-houses) |
| Repair, update or remove it | [Help](#help) |
| Understand a word or a number | [Good to know](#good-to-know) |
| Use it with Claude | [Use it with an AI assistant](#use-it-with-an-ai-assistant) |
| See all commands, or change the code | [Commands](#commands), [Contributing](#contributing) |

## Why Anveshi?

"Anveshi" means "seeker".

Every fund house in India must publish what its funds own. But each one does it on its own website, in its own kind of
file, and many people never find it. Anveshi does the searching for you: you type the name of a fund, and it brings you
the official facts.

It should be simple enough for a grandparent or a child to use. It is made for people who want to understand their own
money.

## Getting started

You need the **internet** and about **10 minutes**, the first time only. Phones are not supported.

You will copy some lines from this page and paste them into a window called the **terminal**. That is a window where you
type to the computer instead of clicking. You do this only one time. You cannot break anything with these lines.

**How to copy a grey box from this page:** move the mouse over the box. A small button with two squares appears on its
right side. Click it. The whole box is now copied.

**Select your computer:** [Windows](#windows) | [macOS](#macos) | [Linux](#linux)

<details>
<summary>What do these lines do? (click to open)</summary>

- **Windows and macOS:** the first line gets [uv](https://docs.astral.sh/uv/), a free program that installs Python
  programs. The second line uses it to get Python and Anveshi.
- **Linux:** the lines make a folder for Anveshi, `anveshi-app`, and use the Python of your computer.
- **The last line** puts Anveshi in the menu of your computer.

They do not change other programs. [Remove](#remove) shows how to undo this.

</details>

### Windows

For Windows 10 and 11.

**1. Open the terminal.** Press the **Windows key**, type `powershell`, and press **Enter**. A window with text opens.

**2. Install Anveshi.** Copy this box. Click in the terminal window, press **Ctrl** and **V** together, then press
**Enter**:

<!-- install: windows -->
```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
& "$HOME\.local\bin\uv.exe" tool install --force --upgrade --python 3.13 --with pip anveshi
& "$HOME\.local\bin\anveshi.exe" web --add-to-menu
```

If Windows asks about pasting more than one line, click **Paste anyway**. Wait until you see
`Anveshi is in the menu of applications now`. This can take some minutes. Then close the terminal.

**3. Open Anveshi.** Press the **Windows key**, type `anveshi`, and press **Enter**. A dark page opens in your internet
browser. A small window with text also appears in the bar at the bottom. Leave it there: it is Anveshi.

**Done.** Go to [your first fund](#your-first-fund).

### macOS

For a Mac with macOS 12 or newer.

**1. Open the terminal.** Press **Command** and **Space** together, type `terminal`, and press **Return**. A window with
text opens.

**2. Install Anveshi.** Copy this box. Click in the terminal window, press **Command** and **V** together, then press
**Return**:

<!-- install: macos -->
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
~/.local/bin/uv tool install --force --upgrade --python 3.13 --with pip anveshi
~/.local/bin/anveshi web --add-to-menu
```

Wait until you see `Anveshi is in the menu of applications now`. This can take some minutes. Then close the terminal.

**3. Open Anveshi.** Press **Command** and **Space** together, type `anveshi`, and press **Return**. A dark page opens in
your internet browser.

**Done.** Go to [your first fund](#your-first-fund).

### Linux

For Ubuntu, Linux Mint and Debian.

**1. Open the terminal.** Press **Ctrl**, **Alt** and **T** together. A window with text opens.

**2. Get Python.** Copy this box:

```bash
sudo apt install -y python3-venv
```

Click in the terminal window, press **Ctrl**, **Shift** and **V** together, then press **Enter**. It asks for the
password of your computer. Type it and press **Enter**. **You do not see anything while you type the password.** That
is normal.

**3. Install Anveshi.** Copy this box, paste it in the same way, and press **Enter**:

<!-- install: linux -->
```bash
python3 -m venv ~/anveshi-app
~/anveshi-app/bin/pip install --upgrade anveshi
mkdir -p ~/.local/bin
ln -sf ~/anveshi-app/bin/anveshi ~/anveshi-app/bin/anveshi-mcp ~/.local/bin/
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
~/.local/bin/anveshi web --add-to-menu
```

Wait until you see `Anveshi is in the menu of applications now`. This can take some minutes. Then close the terminal.

**4. Open Anveshi.** Press the **Windows key**, type `anveshi`, and click **Anveshi**. A dark page opens in your internet
browser. If you do not see it in the menu, log out of your computer, log in, and try again.

**Done.** Go to [your first fund](#your-first-fund).

### Your first fund

**1.** Click **Add a fund**. Type a part of its name, for example `icici prudential multicap`, and click the right name in
the list. The first time, this can take a minute.

**2.** Add a second fund in the same way. The page then shows what is the same in both funds. An orange box is the pair
that you look at. Click another box to see another pair.

**3.** To stop, click **q: quit**, then **Stop**. If you only close the page, Anveshi stops by itself after 30 minutes.

Some fund houses do not give their file to programs. The page then shows you a link. Click it, download the file, and drop
the file on the page.

## Use Anveshi

There are three ways, with the same answers: [the page in your browser](#in-your-browser),
[the terminal](#in-the-terminal), and [an AI assistant](#use-it-with-an-ai-assistant).

### In your browser

Open **Anveshi** from the menu of your computer, or type `anveshi web` in the terminal. The page has four parts:

| Part | What it shows |
|---|---|
| **1 Overlap** | How much of your funds is the same, and which stocks |
| **2 Industries** | If your funds make the same bet with different stocks |
| **3 Holdings** | All that a fund owns |
| **4 Changes** | What the fund manager bought and sold in the last month |

| Option | What it does |
|---|---|
| `--add-to-menu` | Adds Anveshi to the menu of applications |
| `--no-browser` | Shows the address, but does not open the browser |
| `--port 9000` | Uses this port. Without it, the tool uses 8765, or a free one |

- **Only your computer can open the page.** The tool listens on `127.0.0.1`. The address has a new key each time, and
  the tool refuses a question without this key. Other websites in your browser cannot use it.
- **Do not put it on the internet.** It is made for one person on one computer. The data is for personal use.
- **It stops** when you click Stop, when you press `Ctrl` and `C` in the terminal, or 30 minutes after you close the page.

### In the terminal

Open a **new** terminal window, type a question, and press **Enter**:

| You want to know | Type this |
|---|---|
| What is in my fund? | `anveshi get icici prudential multicap` |
| What does it cost, and how did it do? | `anveshi about icici prudential multicap` |
| What did the fund manager buy and sell? | `anveshi changes icici prudential multicap` |
| Are my two funds almost the same? | `anveshi compare "icici prudential multicap" "parag parikh flexi cap"` |
| What is the price of an ETF? | `anveshi price niftybees` |
| What is in a Swedish or American fund? | `anveshi get avanza zero` or `anveshi get voo` |
| What else can it do? | `anveshi help` |

Capital letters do not matter. If several funds have almost the same name, Anveshi shows a list. Type the question again
with a full name from that list. For `compare`, put each name between `"` marks.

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

### Compare funds

Give 2 to 5 funds or ETFs, each name in quotation marks. You can compare a fund with an ETF:

```bash
anveshi compare "icici prudential multicap" "icici prudential nifty 50 etf"
anveshi compare "sbi flexicap" "jm flexi cap" "icici prudential multicap"
anveshi compare LIQUIDCASE "sbi large cap"  # an ETF by its symbol
```

An ETF that keeps its money in cash, such as LIQUIDCASE, has no shares. Its overlap with a share fund is 0%. NIFTYBEES
is from Nippon India, so you must [get its file yourself](#if-a-fund-house-does-not-give-its-file) first.

<details>
<summary><b>Example: the result of the first command</b> (click to open)</summary>

With data of 31 August 2026 (`--month 2026-08 --top 5`):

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

</details>

<details>
<summary><b>How the numbers are made</b> (click to open)</summary>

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

</details>

### Sweden and the USA

The same questions work for funds of Sweden and the USA. You can also compare funds of different countries:

```bash
anveshi get avanza zero                         # Sweden, by name or ISIN
anveshi about avanza zero                       # its fee, size, benchmark and risk
anveshi get voo                                 # USA, by name or symbol
anveshi changes avanza zero                     # what the manager bought and sold in the last quarter
anveshi compare "usa: voo" "avanza usa" "mirae asset s&p 500 top 50 etf"
```

If a name is in several countries, India comes first. To select the country, write it before the name: `"sweden: NAME"` or
`"usa: NAME"`.

| | India | Sweden | USA |
|---|---|---|---|
| Source | Each fund house | Finansinspektionen (FI) | SEC, Form N-PORT |
| New holdings | Each month | Each quarter, about two months later | Each quarter, about two months later |
| `get`, `changes`, `compare` | Yes | Yes | Yes |
| `about` | NAV, expense ratio, size, returns, risk | Fee, size, benchmark, risk | Only the trust and the symbols |
| `price` | Yes | No | No |

- **The first question takes longer.** For Sweden, the tool gets one file with all the funds (7 MB), and saves it. For the
  USA, it looks for the document of your fund in the list of its trust. For a very large trust, this can take some minutes.
- **If FI does not give its file:** download the newest file from
  [this page](https://www.fi.se/sv/vara-register/fondinnehav/fondinnehav-per-kvartal/). Then drop it on the page in the
  browser, or run `anveshi import FILE`.
- **ETFs from Ireland and Luxembourg are not there.** Most ETFs that people buy in Europe are registered in one of these
  countries, for example those with an ISIN that starts with IE or LU. FI also does not publish special funds
  (specialfonder).
- **One company can have two codes.** Infosys has one ISIN in India and another one in the USA. The tool compares the codes,
  so it does not count such a company as the same.
- **Industries:** each country has its own list. If you compare two countries, the tool puts the industries in 11 large
  groups. The SEC does not give industries, so for American funds they come from the Swedish files. A small American company
  can have none.

### Full screen in the terminal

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

### Read your own documents

**Factsheets and scheme documents.** `anveshi read FILE` needs only the file (PDF, CSV or Excel). It shows each key fact with its page, and says what it
did not find. If the document has several funds, it lists them: add `--fund "NAME"`. To look for something else, add
the words: `anveshi read sid.pdf side pocket`. The document stays on your computer.

**Your statement.** `anveshi lookthrough` reads a statement from any broker, registrar or depository. It looks at the column names,
not at the broker: a name or ISIN, and a value (or units and a price). For a PDF with a password, add
`--ask-password`. The statement stays on your computer, and the tool does not store it.

[LiteParse](https://github.com/run-llama/liteparse) reads the PDFs. If a PDF is a scan, it uses OCR on your computer.
The first scan needs the internet once, to download a language file. Compare the values with your statement after OCR.

### Use it with an AI assistant

Anveshi can give its answers to an AI assistant as an MCP server. The command `anveshi mcp` is the server, and the
assistant starts it itself.

**Claude Code.** [Install Anveshi](#getting-started) first, then run one command.

On macOS and Linux:

```bash
claude mcp add --scope user anveshi -- ~/.local/bin/anveshi mcp
```

On Windows:

```powershell
claude mcp add --scope user anveshi -- "$HOME\.local\bin\anveshi.exe" mcp
```

Start Claude Code and ask, for example: "What does ICICI Prudential Multicap own?"

Tools: `get_fund`, `about_fund`, `fund_changes`, `compare_funds`, `exchange_price`, `portfolio_lookthrough`,
`read_fund_document`, `read_holding_statement`, `import_file`, `check_setup`.

**Claude Desktop, Cursor and other assistants.** Add this to the file with their MCP servers. If the assistant does not
find `anveshi`, use the full path of the command. `anveshi doctor` shows it.

```json
{"mcpServers": {"anveshi": {"command": "anveshi", "args": ["mcp"]}}}
```

If you have [uv](https://docs.astral.sh/uv/), you do not have to install Anveshi: use the command `uvx` with
`["anveshi", "mcp"]`.

**Skill (optional).** It tells Claude Code how to use the `anveshi` command. Copy the folder `skills/anveshi` of this
project into the folder `.claude/skills` in your home folder.

**Other tools that go well with it:**

| If you also have | It adds |
|---|---|
| Kite MCP, or your broker's MCP server | Reads your holdings, so that you do not type them |
| An NSE or BSE MCP server | Live prices. Anveshi itself gives the last close |

`init` looks for these in the settings of Claude and Cursor. It reads the server names only.

## Fund houses

### Which ones work?

This is about funds of India. It is what happened on one computer in Sweden in December 2026. It can be different on your
computer.

| Fund house | Does Anveshi get the file itself? |
|---|---|
| ICICI Prudential, JM Financial, Motilal Oswal, Parag Parikh (PPFAS), quant | Yes |
| Zerodha | Yes, from GitHub's computers |
| SBI | Yes, from GitHub's computers. On the computer in Sweden, its website answered with an error (HTTP 502) |
| HDFC, HSBC, Invesco, Nippon India (also NIFTYBEES) | No. Get the file yourself |
| All others | Anveshi tries. If it does not work, it shows you the steps |

If you get the file yourself, you do this one time for each month. SBI and Nippon India have one file for all their funds.

`anveshi about` gets the expense ratio, the size and the risk of a fund from the website of AMFI, the association of the
fund houses. That website did not answer on this computer. The price (NAV) and the returns come from another address, and
they worked.

### If a fund house does not give its file

Some fund houses permit only people to download the file, not programs. HDFC, HSBC, Invesco and Nippon India can do
this. Anveshi then shows you a web address. You can get the file yourself.

**In the browser page:** click the link, download the **monthly portfolio** file of the newest month, and drop the file on
the page.

**In the terminal:**

1. Open that web address in your internet browser, and download the **monthly portfolio** file of the newest month.
   It goes to your **Downloads** folder.
2. In the terminal, type `anveshi import` and then **one space**. Do not press Enter yet.
3. Open your Downloads folder. Hold the file with the mouse, move it onto the terminal window, and let go. The terminal
   writes the name of the file for you.
4. Press **Enter**. Then ask your question again.

### Why does a website refuse?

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

## Help

### If something goes wrong

| You see | Do this |
|---|---|
| The terminal does not know `anveshi` | Close the terminal, open it again, and try once more. If it still says this, do the installation again. |
| `ensurepip is not available` or `No such file or directory` (Linux) | Do step 2, then step 3 of the installation again. |
| `Permission denied` or `incorrect password` (Linux) | Type the password that you use to start your computer. |
| Anveshi is not in the menu | Type `anveshi web --add-to-menu` in the terminal, and press **Enter**. |
| The page does not open | Type `anveshi web` in the terminal, and press **Enter**. It also shows the address of the page. |
| Nothing happens for a long time | Wait 2 minutes. To stop, press **Ctrl** and **C** together. This is safe. |
| `The tool did not get the file from …` | See [If a fund house does not give its file](#if-a-fund-house-does-not-give-its-file). |
| `has a problem at this moment` | The website of the fund house has a fault. Try again tomorrow, or get the file yourself. |
| Something else | Type `anveshi doctor`, and press **Enter**. It looks for the problem and tells you what to do. |

Still no success? [Tell us here](https://github.com/pavankubair/anveshi/issues/new). Copy the text from the terminal into
your message. Do not write passwords, folio numbers or your PAN: everyone can read that page.

### Update

Type `anveshi update` in the terminal, and press **Enter**. It shows what is new, and asks before it installs. Press
**Y**, then **Enter**. If this does not work, do the installation again. `anveshi update --check` only looks.

### Remove

Copy the box for your computer into the terminal, and press **Enter**.

Windows:

<!-- remove: windows -->
```powershell
& "$HOME\.local\bin\uv.exe" tool uninstall anveshi
Remove-Item "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Anveshi.lnk"
```

macOS:

<!-- remove: macos -->
```bash
~/.local/bin/uv tool uninstall anveshi
rm -r ~/Applications/Anveshi.app
```

Linux:

<!-- remove: linux -->
```bash
rm -r ~/anveshi-app
rm ~/.local/bin/anveshi ~/.local/bin/anveshi-mcp ~/.local/share/applications/anveshi.desktop
```

The saved fund data is in the folder `.anveshi` in your home folder. An update does not change it. If you do not need it
any more, delete it too.

## Good to know

### Words on the screen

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

### Direct or Regular?

Both plans own the same stocks, so holdings are the same. NAV, expense ratio and returns are different:

- If you give an ISIN, you see exactly that plan.
- If the name includes `direct` or `regular`, you see that plan.
- If not, you see both. The tool does not guess.

You see the Growth option unless you add `idcw`.

### How it avoids wrong answers

- It checks each file: total near 100%, weights that agree with market values, no unexplained assets.
- It never replaces a fund with a similar name. It asks you to choose.
- It judges purchases and sales by share quantity, because weights also move with prices.
  It lists probable splits and bonus issues separately, and compares them with NSE's records.
- It always gives the statement date and the source address.

### Limits

- Holdings are month-end snapshots. AMCs usually publish them about ten days later.
- Futures are not netted against shares, so arbitrage funds look more invested than they are.
- Overseas funds without an ISIN are reported but not opened.
- `.xlsb` portfolio files are not supported.
- Prices are closing prices, not live prices.
- **Fund manager:** only from a factsheet or SID that you give. AMFI does not publish it.
- **Other AMCs:** the tool reads the links on the AMC's official disclosure page. This does not work if the
  page builds its links with JavaScript. The tool then tells you what to do.

### Personal use

This is a free utility to look at your own funds. Nobody makes money from it.

- **The code** is open source under the MIT licence.
- **The data** is not. It belongs to the fund houses, AMFI, the exchanges, FI and the SEC, and their website terms apply to you.
  Most of them permit personal use only. Do not republish, sell or host the data for other people
  without their consent.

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

### Messages

| Message | Colour | Meaning |
|---|---|---|
| `ANVESHI-INFO:` | Green | A fact that is good to know |
| `ANVESHI-WARNING:` | Orange | Look at this before you use the result, or do the steps |
| `ANVESHI-ERROR:` | Red | The command did not do its work |

Messages go to the error stream, so `anveshi --json get NAME > file.json` saves only the result.
Set `NO_COLOR=1` if you do not want colours.

### Check your installation

```bash
anveshi doctor     # does everything work on this computer? This takes some seconds.
anveshi selftest   # do the live websites work? This takes a few minutes.
```

`doctor` checks the program, the packages, the saved data, the terminal, the websites and Claude Code. Each line says OK,
NOTE or FAULT, and the end of the text tells you what to do. It changes nothing. `anveshi init` shows the optional tools.
Each other command also checks the packages first. If one is missing or too old, the tool asks `[y/n]` before it installs
it. In a script, it does not ask: it stops and shows the command.

`selftest` writes `anveshi-report.txt` in the current folder. It does not contain personal data.

## Contributing

### Install from the source code

You need Python 3.10 or newer, and git. On macOS and Linux:

```bash
git clone https://github.com/pavankubair/anveshi.git
cd anveshi
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/anveshi doctor
```

On Windows:

```powershell
git clone https://github.com/pavankubair/anveshi.git
cd anveshi
py -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\anveshi doctor
```

With `-e`, the command runs from this folder, so `git pull` updates it.

### Where is what?

| File in `src/anveshi` | Its job | Start with |
|---|---|---|
| `core.py` | Answers each question and saves data | `Anveshi`, `Store` |
| `sources.py` | Gets data from AMCs, AMFI, NSE and BSE | `AmcSource`, `SchemeRegistry` |
| `sweden.py` | Gets and reads the files of Finansinspektionen | `Sweden`, `read_portfolio` |
| `usa.py` | Gets and reads the files of the SEC | `Usa`, `read_portfolio` |
| `readers.py` | Reads portfolios, factsheets and statements | `PortfolioReader`, `FundDocument` |
| `cli.py` | Commands, the full screen, the doctor and the self-test | `Command`, `FullScreen`, `Doctor` |
| `ui.py` | The common look, without fund code | `UI`, `Screen` |
| `web.py` | Gives the answers of `core.py` to the page in the browser | `WebApp`, `WebServer` |
| `page.html` | The page in the browser. It looks like `FullScreen` in `cli.py`: change both | `draw`, `LEFT`, `RIGHT` |
| `mcp_server.py` | Tools for AI assistants | `get_fund` |

The text at the top of each file tells you how to add to it: a fund house, a file layout or a command. To correct the
page of a fund house, change `amcs.json`.

### Before you send a change

```bash
ruff format src tests && ruff check src tests && pytest
```

The tests do not use the internet. To try the real websites, run `anveshi selftest`. GitHub runs the tests on Windows,
macOS and Linux, and it runs the installation boxes of this page on a new computer of each kind.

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

### Publish a version

Change the version in `__init__.py`, `pyproject.toml` and this file, merge that into `main`, then run
`gh release create v0.19.0 --generate-notes` with the same version. `anveshi update` finds only such releases.

GitHub then sends the version to [PyPI](https://pypi.org/project/anveshi/) and to the
[MCP Registry](https://registry.modelcontextprotocol.io): see `.github/workflows/publish.yml`. A version number can be used
only one time there.

### Status: version 0.19.0, prototype

GitHub tests each change on Windows, macOS and Linux. On 28 December 2026, real funds of ICICI Prudential, Parag Parikh,
SBI and Zerodha also worked on Windows and macOS there. Tell us if something looks wrong on your computer.

| Information | Source | Tested on |
|---|---|---|
| Holdings and facts, Sweden | FI, one file for each quarter | All 688 funds of the third quarter of 2026: the totals agree with those of FI |
| Holdings, USA | SEC, Form N-PORT | Made-up files in the layout of the SEC. Not tested on the real website yet |
| Holdings, sectors, monthly changes, India | AMC files | 830 real portfolios from 19 AMCs; about 98% passed every check |
| NAV, category, plans | AMFI daily file | The current file layout |
| Expense ratio | AMFI | The current data layout |
| Fund size, benchmark, returns, risk | AMFI fund performance | Sample answers; AMFI does not document this one |
| ETF and share closing prices, splits, bonus issues | NSE and BSE daily files | Sample files |
| Fund manager, load, objective, ratios | A factsheet or SID that you have | Made-up PDFs in the usual layouts |
| Holding statements (CSV, Excel, PDF, JSON) | Your file | Sample statements |

For the state of each fund house, see [Which fund houses work?](#which-ones-work)

## Licence

MIT. See [THIRD_PARTY_NOTICES.md](https://github.com/pavankubair/anveshi/blob/main/THIRD_PARTY_NOTICES.md) for adapted code and libraries.
This is research software, not investment advice.
