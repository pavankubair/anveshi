# Data and method

[Sources](#sources) | [Fund houses in India](#fund-houses-in-india) | [Overlap](#overlap) | [Industries](#industries) |
[Checks](#checks) | [Limits](#limits) | [Privacy policy](#privacy-policy)

## Sources

| | India | Sweden | USA |
|---|---|---|---|
| Holdings | The monthly portfolio file of each fund house | Finansinspektionen (FI), one file for all funds | SEC, Form N-PORT |
| New holdings | Each month, about ten days later | Each quarter, about two months later | Each quarter, about two months later |
| `about` | NAV, expense ratio, size, returns, risk (AMFI) | Fee, size, benchmark, risk (FI) | Only the trust and the symbols |
| `price` | Last close, splits and bonus issues (NSE and BSE) | No | No |

- **The first question about a country takes longer.** For Sweden, Anveshi gets one file with all the funds (7 MB), and saves
  it. For the USA, it looks for the document of your fund in the list of its trust. For a very large trust, this can take
  some minutes.
- **If FI does not give its file,** download the newest file from
  [its page](https://www.fi.se/sv/vara-register/fondinnehav/fondinnehav-per-kvartal/). Then drop it on the page in the
  browser, or run `anveshi import FILE`.
- **Not in these sources:** most ETFs that people buy in Europe. They are registered in Ireland or Luxembourg, and their ISIN
  starts with IE or LU. FI also does not publish special funds (specialfonder).

How each source was tested:

| Information | Source | Tested on |
|---|---|---|
| Holdings and facts, Sweden | FI, one file for each quarter | The real website, and all 688 funds of the third quarter of 2026: the totals agree with those of FI |
| Holdings, USA | SEC, Form N-PORT | The real website, with VOO and VTI; also made-up files in the layout of the SEC |
| Holdings, sectors, monthly changes, India | AMC files | 830 real portfolios from 19 AMCs; about 98% passed every check |
| NAV, category, plans | AMFI daily file | The current file layout |
| Expense ratio | AMFI | The current data layout |
| Fund size, benchmark, returns, risk | AMFI fund performance | Sample answers; AMFI does not document this one |
| ETF and share closing prices, splits, bonus issues | NSE and BSE daily files | Sample files |
| Fund manager, load, objective, ratios | A factsheet or SID that you have | Made-up PDFs in the usual layouts |
| Holding statements (CSV, Excel, PDF, JSON) | Your file | Sample statements |

## Fund houses in India

Fund houses decide if programs can download their files. Checked in December 2026:

| Fund house | How you get its portfolio |
|---|---|
| ICICI Prudential, JM Financial, Motilal Oswal, Parag Parikh (PPFAS), quant, SBI, Zerodha | Automatic |
| HDFC, HSBC, Invesco, Nippon India (also NIFTYBEES) | You download the file, and give it to Anveshi |
| All others | Automatic if the website permits it. If not, Anveshi shows the steps |

A website can answer in a different way in another country or at another time. From some connections, SBI gives an error, and
AMFI does not give the expense ratio, the size and the risk. The NAV and the returns come from another address of AMFI.

If you download a file yourself, you do it one time for each month. SBI and Nippon India have one file for all their funds.

### When a fund house does not give its file

Some fund houses permit only people to download the file, not programs. HDFC, HSBC, Invesco and Nippon India can do
this. Anveshi then shows you a web address. You can get the file yourself.

1. Ask for the fund. On the browser page, press the button **Open the page of ...**. In the terminal, type **y**.
2. Anveshi opens the official page in its own window. Download the **monthly portfolio** there. It is an Excel
   file. The page can also have a **factsheet** (PDF): this is another document.
3. Anveshi gets the file, closes the window, and shows your answer.

For Nippon India, step 2 is not necessary: the official page shows the address of the file, so the download starts when you
say yes. Anveshi does not do this without your yes, and never in a script.

Most fund houses publish the file about ten days after the end of the month. You do this one time for each file.

**Where the file goes:** directly to Anveshi, in the folder `.anveshi/files` in your home folder. It does not go to your
downloads. The window is your Chrome, Edge, Brave, Chromium or Firefox, with separate settings. Anveshi only sets the
folder: you see the official website, and you click.

**If you have only another browser, such as Safari,** the page opens there, and the file goes to your usual folder for
downloads. While Anveshi waits, it looks there for new Excel, CSV and zip files. It moves a portfolio to its own folder. It
does not use, move or delete other files, and it does not look at files that were there before.

**If this does not work,** or if you have the file already, give the file yourself:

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
2. Download the monthly portfolio file for 2026-11. It is an Excel file. A PDF is another document.
3. Run this command: anveshi import FILE
```

Some AMCs do not permit robots in their website terms. The tool does not contact these sites for files:
HSBC. The `robots.txt` of Nippon India does not permit its portfolio files, so the tool does not get them either.
You can download these files yourself and import them.

## Overlap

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
- **One company can have two codes.** Infosys has one ISIN in India and another one in the USA. Anveshi compares the codes, so
  it does not count such a company as the same.
- **Different dates:** funds of two countries often have different dates. Anveshi shows a warning.

An ETF that keeps its money in cash, such as LIQUIDCASE, has no shares. Its overlap with a share fund is 0%.

## Industries

Each country has its own list of industries. If you compare funds of two countries, Anveshi puts them in 11 large groups. The
SEC does not give industries, so for American funds they come from the Swedish files. A small American company can have none.

## Checks

- It checks each file: total near 100%, weights that agree with market values, no unexplained assets.
- It never replaces a fund with a similar name. It asks you to choose.
- It judges purchases and sales by share quantity, because weights also move with prices.
  It lists probable splits and bonus issues separately, and compares them with NSE's records.
- It always gives the statement date and the source address.

## Limits

- Holdings are from the end of a month or a quarter, not from today.
- Futures are not netted against shares, so arbitrage funds look more invested than they are.
- A holding without an ISIN is reported, but not compared.
- Files of the type `.xlsb` are not supported.
- Prices are closing prices, not live prices.
- The name of the fund manager comes only from a factsheet or SID that you give.
- If a fund house in India builds the links on its page with JavaScript, Anveshi cannot see them. It then tells you what to do.

## Privacy policy

**In short:** Anveshi has no server of its own. Nobody, the authors included, gets your funds, your documents, your questions
or statistics about your use.

- **What it collects:** nothing for the authors. The tool on your computer asks the official websites for their files. As
  with each visit to a website, they see your internet address.

- **Your email address, only for American funds:** the SEC gives data only to programs that send a contact address. Anveshi
  asks you one time, when you ask for an American fund. It saves the address in `settings.json` in the folder `.anveshi`,
  and sends it only to www.sec.gov. To see it: `anveshi email`. To delete it: `anveshi email --remove`.
- **On your computer:** Anveshi saves the public files in the folder `.anveshi` in your home folder. It does not send your
  funds or your documents to anyone. It asks only the official websites for their files.
- **AI assistants:** if you ask through an assistant such as Claude, it gets the answer of Anveshi, and the file or the
  holdings that you ask it to read. The privacy policy of that assistant applies to this.
- **How long:** the files stay in the folder `.anveshi` until you delete it. The [installation guide](install.md) shows how.
- **Contact:** [open an issue](https://github.com/pavankubair/anveshi/issues/new). Issues are public, so do not write
  personal data there.

**Personal use:** the code is open source, but the data is not. It belongs to the fund houses, AMFI, the exchanges, FI and
  the SEC, and their terms apply to you. Most of them permit personal use only. Do not republish, sell or host the data for
other people without their consent.
