# Data and method

[Sources](#sources) | [Spain and Brazil](#spain-and-brazil) | [Fund houses in India](#fund-houses-in-india) |
[Overlap](#overlap) | [The PDF report](#the-pdf-report) | [Industries](#industries) | [Checks](#checks) | [Limits](#limits) | [Privacy policy](#privacy-policy)

## Sources

| Country | Holdings come from | New data | `about` shows |
|---|---|---|---|
| India | Each fund house's monthly portfolio file | Every month, about ten days after it ends | NAV, expense ratio, size, returns and risk (AMFI) |
| Sweden | Finansinspektionen (FI), one file for all funds | Every quarter, about two months after it ends | Fee, size, benchmark and risk |
| USA | SEC, Form N-PORT | Every quarter, about two months after it ends | Only the trust and the symbols |
| Spain | Comisión Nacional del Mercado de Valores (CNMV), one file for all funds | Every quarter, some months after it ends | Kind of fund, size, and the price, costs and return of each class |
| Brazil | Comissão de Valores Mobiliários (CVM), one file for all funds | Every month, but managers can hide a part for some months | Fund number (CNPJ), kind and size |

Closing prices, splits and bonus issues (`price`) come from NSE and BSE, so they are only for India.

- **Your first question about a country takes longer.** For Sweden, Anveshi downloads one file with all the funds (7 MB) and
  saves it. The file of Spain has some MB, and that of Brazil about 16 MB. For the USA, it searches the fund's trust for the right document. If the trust is very large, this can take a
  few minutes.
- **If FI's file does not arrive,** download the newest one from
  [FI's own page](https://www.fi.se/sv/vara-register/fondinnehav/fondinnehav-per-kvartal/). Then drop it on the browser page,
  or run `anveshi import FILE`.
- **Not covered:** most ETFs sold in Europe. They are registered in Ireland or Luxembourg, and their ISINs start with IE or
  LU. FI does not publish special funds (specialfonder) either.

How each source has been tested:

| Information | Source | Tested with |
|---|---|---|
| Holdings and facts, Sweden | FI, one file per quarter | The live website, and all 688 funds for the third quarter of 2026: the totals match FI's own |
| Holdings and facts, Spain | CNMV, one file per quarter | The official file for June 2026, with 1,667 funds |
| Holdings and facts, Brazil | CVM, one file per month | The official file for September 2026: 24,758 of about 25,500 funds are within 0.1% of their official size |
| Holdings, USA | SEC, Form N-PORT | The live website, with VOO and VTI, and made-up files in the SEC's layout |
| Holdings, sectors and monthly changes, India | Fund house files | 830 real portfolios from 19 fund houses; about 98% passed every check |
| NAV, category and plans | AMFI daily file | The current file layout |
| Expense ratio | AMFI | The current data layout |
| Fund size, benchmark, returns and risk | AMFI fund performance | Sample answers, because AMFI does not document this source |
| Closing prices of ETFs and shares, splits, bonus issues | NSE and BSE daily files | Sample files |
| NAV history, start date and smallest investment, India (PDF report) | AMFI NAV history and scheme data | Made-up files in AMFI's layouts |
| Returns, costs and prices of a unit (PDF report) | SEC Form N-PORT, CNMV and CVM | The official Spanish file for June 2026. For the USA and Brazil, made-up files in the official layouts |
| Fund manager, load, objective and ratios | A factsheet or SID that you provide | Made-up PDFs in the usual layouts |
| Holding statements (CSV, Excel, PDF, JSON) | Your file | Sample statements |

## Spain and Brazil

**Spain**

- **Compartments.** Some Spanish funds have several parts, each with its own portfolio. Anveshi treats each part as a fund,
  for example `GESCONSULT/CORTO PLAZO`.
- **No number of shares.** CNMV publishes the value of each holding, not how many shares there are. So `changes` compares
  weights, and cannot tell a purchase from a price rise.
- **Not covered:** investment companies (SICAV), and foreign funds that are sold in Spain.
- **When CNMV's own files do not agree.** For about 15 of the 1,667 funds, the holdings add up to much more than the size of the fund.
  Anveshi warns you, and shows each holding as a part of all holdings.

**Brazil**

- **Hidden holdings.** A Brazilian manager may hide a part of the portfolio for some months. Anveshi gives you the newest month
  in which nothing important is hidden, and says which month that is and why.
- **Funds that own other funds.** Most Brazilian funds invest through another fund. Anveshi opens those funds, up to six levels
  deep, and shows what is really inside.
- **Money that a fund owes,** such as sold options, has a negative weight.
- **Finding a fund.** Use its name or its number (CNPJ), such as `Brazil:10.406.511/0001-61`. The symbols of ETFs, such as BOVA11,
  are not in CVM's file.
- **The licence.** CVM publishes the data under the [Open Database Licence](https://opendatacommons.org/licenses/odbl/).

**If a file does not arrive,** download it from [CNMV's page](https://www.cnmv.es/Portal/Publicaciones/Descarga-Informacion-Individual)
(the file of March, June, September or December) or [CVM's page](https://dados.cvm.gov.br/dataset/fi-doc-cda) (`cda_fi_` and the
month). Then drop it on the browser page, or run `anveshi import FILE`.

## Fund houses in India

Each fund house decides whether programs may download its files. This is what we found in December 2026:

| Fund house | How you get its portfolio |
|---|---|
| ICICI Prudential, JM Financial, Motilal Oswal, Parag Parikh (PPFAS), quant, SBI, Zerodha | Automatically |
| HDFC, HSBC, Invesco, Nippon India (including NIFTYBEES) | You download the file, and Anveshi reads it |
| All others | Automatically if the website allows it. If not, Anveshi shows you the steps |

A website can respond differently from another country or at another time. On some connections, SBI returns an error, and AMFI
does not deliver the expense ratio, size and risk. The NAV and the returns still work, because they come from a different
AMFI address.

When you download a file yourself, you do it once a month. SBI and Nippon India put all their funds in one file.

### When a fund house does not give its file

HDFC, HSBC, Invesco and Nippon India let people download their files, but not programs. Anveshi makes this as easy as it can:

1. **Ask for the fund.** On the browser page, click **Open the page of ...**. In the terminal, type **y**.
2. **Download the monthly portfolio.** Anveshi opens the official page in its own window. Choose the **monthly portfolio**,
   which is an Excel file. The page may also offer a **factsheet** (PDF), but that is a different document.
3. **That is all.** Anveshi picks up the file, closes the window and shows your answer.

For Nippon India, you can skip step 2. Its official page shows the address of the file, so the download starts as soon as you
agree. Anveshi never does this without asking you, and never in a script.

Most fund houses publish the file about ten days after the end of the month. You need each file only once.

**Where the file goes.** Straight to Anveshi, in the folder `.anveshi/files` in your home folder, so your downloads folder
stays tidy. The window is your own Chrome, Edge, Brave, Chromium or Firefox with separate settings. Anveshi only chooses the
folder: you see the official website, and you do the clicking.

**If you only have another browser, such as Safari,** the page opens there and the file goes to your usual downloads folder.
While Anveshi waits, it watches that folder for new Excel, CSV and zip files, and moves the portfolio to its own folder. It
does not use, move or delete any other file, and it ignores files that were already there.

**If this does not work,** or if you already have the file, add it yourself:

1. Open the web address in your browser, and download the newest **monthly portfolio** file. It goes to your **Downloads**
   folder.
2. In the terminal, type `anveshi import` followed by **one space**. Do not press Enter yet.
3. Open your Downloads folder, drag the file onto the terminal window, and let go. The terminal fills in the file name for
   you.
4. Press **Enter**, then ask your question again.

### Why does a website refuse?

Anveshi uses official addresses, says openly that it is a program, waits between requests and obeys `robots.txt`. It does not
pretend to be a browser, work around bot checks or use keys taken from a website's code. If a fund house refuses, you see the
reason and what to do:

```text
The tool did not get the file from HDFC Mutual Fund.
Reason: cms.hdfcfund.com does not permit this automatic download (HTTP 403).
1. Open this page: https://www.hdfcfund.com/statutory-disclosure/portfolio/monthly-portfolio
2. Download the monthly portfolio file for 2026-11. It is an Excel file. A PDF is another document.
3. Run this command: anveshi import FILE
```

Some fund houses do not allow robots in their website terms. HSBC is one of them, so Anveshi does not contact its website for
files. The `robots.txt` file of Nippon India excludes its portfolio files, so Anveshi does not collect those by itself either.
You can still download these files and use them with Anveshi.

## Overlap

- **Short names.** Anveshi leaves out the words that all the fund names share. The first table shows the full names.
- **Same stocks.** For each shared stock, take the smaller of the two weights, then add them all up. This is the method in
  [SEBI's circular of 26 February 2026](https://www.sebi.gov.in/legal/circulars/feb-2026/categorization-and-rationalization-of-mutual-fund-schemes_99983.html).
- **Same industries.** Two funds can own different stocks and still depend on the same kinds of business. This number shows
  it.
- **What only this fund has.** The part of a fund that none of the others own. A small number means that your other funds
  already cover most of it.
- **Holdings in 2 funds or more.** Holdings that every fund owns come first. An empty cell means that the fund does not own
  that stock.
- **No "good" or "bad".** What is normal depends on the category. Two large cap funds usually share more than two small cap
  funds.
- **Funds of funds.** Anveshi looks inside the funds they own, so a gold fund and its gold ETF show a high overlap.
- **Gold and silver.** All bars of the same metal count as one holding, because each fund house uses its own code for them.
- **Bonds.** Two bonds from the same company count as different holdings, because each has its own ISIN.
- **One company can have two codes.** Infosys has one ISIN in India and another in the USA. Anveshi compares codes, so it
  does not treat them as the same company.
- **Different dates.** Funds from two countries often have different dates. Anveshi warns you when they do.

An ETF that keeps its money in cash, such as LIQUIDCASE, owns no shares, so its overlap with a share fund is 0%.

## The PDF report

The last pages of each report have the formulas, the glossary and the sources. In short:

- **Returns** are after costs, in the currency of each fund. Periods longer than one year are per year. For India, Anveshi
  calculates them from AMFI's NAVs of the Growth option. For the USA, it multiplies the monthly returns in Form N-PORT. For
  Spain and Brazil, it uses the price of a unit, or the quarterly returns that CNMV publishes.
- **Two currencies.** Returns are not converted, so a fund in rupees and a fund in dollars are not directly comparable. The
  report says so next to the numbers.
- **Risk** uses 36 month-end NAVs. The report marks each number as *reported* (by the fund house or the authority) or *derived*
  (calculated by Anveshi).
- **Benchmarks.** The history of an index belongs to its provider. So the report shows only the benchmark returns that a fund
  house prints in its factsheet.
- **Costs.** A base expense ratio, a total expense ratio and a management fee include different things. The report never puts two
  different kinds against each other.
- **If the units of a fund were split,** the NAV falls in one day without a loss. Anveshi uses only the NAVs after the split.
- **Source files.** For each file, the report gives its SHA-256 value. With it, anyone can check that they have the same file.

## Industries

Each country has its own list of industries. When you compare funds from two countries, Anveshi sorts them into 11 broad
groups. The authorities of the USA, Spain and Brazil do not publish industries, so for those funds they come from the Swedish
files. A company that no Swedish fund owns has no industry.

## Checks

- **Every file is checked.** The total must be close to 100%, the weights must agree with the market values, and nothing may
  be left unexplained.
- **No silent replacements.** Anveshi never swaps your fund for one with a similar name. It asks you to choose.
- **Purchases and sales are based on the number of shares,** because weights also move with prices. Likely splits and bonus
  issues are listed separately and compared with NSE's records.
- **Every answer includes the date of the data and the address of its source.**

## Limits

- Holdings are from the end of a month or quarter, not from today.
- Futures are not offset against shares, so arbitrage funds look more invested than they are.
- Holdings without an ISIN are reported but not compared.
- Files in the `.xlsb` format are not supported.
- Prices are closing prices, not live prices.
- The fund manager's name comes only from a factsheet or SID that you provide.
- If an Indian fund house builds the links on its page with JavaScript, Anveshi cannot see them. It then tells you what to do.

## Privacy policy

**In short:** Anveshi has no server of its own. Nobody, including the authors, receives your funds, your documents, your
questions or statistics about how you use it.

- **What the authors collect:** nothing. Anveshi runs on your computer and asks the official websites for their files. Like
  any website you visit, they can see your internet address.
- **Your email address, only for American funds:** the SEC gives data only to programs that send a contact address. Anveshi
  asks for yours once, the first time you look up an American fund. It saves the address in `settings.json` in the folder
  `.anveshi`, and sends it only to www.sec.gov. To see it, run `anveshi email`. To delete it, run `anveshi email --remove`.
- **On your computer:** Anveshi saves the public files in the folder `.anveshi` in your home folder. It does not send your
  funds or your documents to anyone.
- **AI assistants:** when you ask through an assistant such as Claude, the assistant receives Anveshi's answer, and any file
  or holdings that you ask it to read. That assistant's own privacy policy applies to them.
- **How long:** the files stay in the folder `.anveshi` until you delete it. The [installation guide](install.md) shows how.
- **Contact:** [open an issue](https://github.com/pavankubair/anveshi/issues/new). Issues are public, so do not include
  personal data.

**Personal use:** the code is open source, but the data is not. It belongs to the fund houses, AMFI, the exchanges and the
authorities (FI, SEC, CNMV and CVM), and their terms apply to you. Most of them allow personal use only. Do not republish, sell or host the data for other
people without their consent.
