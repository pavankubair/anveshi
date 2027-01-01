<img src="https://raw.githubusercontent.com/pavankubair/anveshi/main/src/anveshi/icon.png" alt="Anveshi logo" width="96">

# Anveshi

**Find your fund.** See what is really inside your mutual funds and ETFs, and how much they overlap. All you need is a
name.

[Install](https://github.com/pavankubair/anveshi/blob/main/docs/install.md) | [Examples](https://github.com/pavankubair/anveshi/blob/main/docs/guide.md) | [**User Guide (PDF book)**](https://github.com/pavankubair/anveshi/blob/main/docs/anveshi-user-guide.pdf) |
[Data and method](https://github.com/pavankubair/anveshi/blob/main/docs/data.md) |
[Releases](https://github.com/pavankubair/anveshi/releases) | [Contribute](https://github.com/pavankubair/anveshi/blob/main/CONTRIBUTING.md)

![Three large cap funds in Anveshi: how much they overlap, and which stocks they share](https://raw.githubusercontent.com/pavankubair/anveshi/main/docs/anveshi.gif)

Every fund has to publish what it owns. In practice, that information is scattered across many websites and
files, and many investors never see it. *Anveshi* means "seeker": it finds the official file, reads it, and shows
you the answer.

<!-- mcp-name: io.github.pavankubair/anveshi -->

## Features

- **Holdings and industries.** Every stock and bond in a fund, with its weight.
- **Overlap.** How much 2 to 5 funds have in common, which stocks they share, and what each one adds.
- **Changes.** What the fund manager bought, added to, cut and sold since the last portfolio.
- **Who owns a company.** Which of your saved funds own Reliance or Apple, and which funds were not searched.
- **Costs and returns.** NAV, expense ratio, size, benchmark, returns and risk, where the source publishes them.
- **A report as a PDF.** The Comparative Fund Analysis puts two funds next to each other: performance, growth, risk, fees,
  managers, concentration, overlap and industries, with the source of every number.
- **Five countries.** India, Sweden, the USA, Spain and Brazil. You can even compare a fund from one country with a fund
  from another.
- **Three ways to use it.** A page in your browser, the terminal, or your AI assistant.
- **Official sources only.** Indian fund houses, AMFI, NSE and BSE, and the financial authorities of the other countries.
  Every answer shows its date.
- **Private by design.** No account, broker or login. Anveshi runs on your computer, and it cannot buy, sell or move
  money. It asks for your email address only if you look up American funds, because the SEC requires one.

## Installation

Anveshi runs on Windows, macOS and Linux. You do not need to install Python first.

**macOS and Linux**

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
~/.local/bin/uv tool install --force --upgrade --python 3.13 --with pip anveshi
~/.local/bin/anveshi web --add-to-menu
```

**Windows** (PowerShell)

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
& "$HOME\.local\bin\uv.exe" tool install --force --upgrade --python 3.13 --with pip anveshi
& "$HOME\.local\bin\anveshi.exe" web --add-to-menu
```

Already using [uv](https://docs.astral.sh/uv/)? Then `uv tool install anveshi` is all you need.

New to the terminal? The [installation guide](https://github.com/pavankubair/anveshi/blob/main/docs/install.md) takes you through every step, and shows how to update or
remove Anveshi.

## Quickstart

**1. Use the page in your browser**

Open **Anveshi** from your computer's menu, or run:

```bash
anveshi web
```

Click **Add a fund**, type part of its name, and select it. Add a second fund to see how much they overlap. Press **p**, or
click **PDF**, to save a report about the two.

**2. Use the terminal**

```bash
anveshi get parag parikh flexi cap                         # what the fund owns
anveshi about parag parikh flexi cap                       # cost, size, returns and risk
anveshi changes parag parikh flexi cap                     # what the manager bought and sold
anveshi compare "sbi large cap" "dsp large cap"            # how much two funds overlap
anveshi compare "sbi large cap" "dsp large cap" --pdf      # the same two funds, as a complete report (PDF)
anveshi who tcs                                            # which saved funds own a company
```

To choose a country, put it before the name. Capital letters do not matter, so `usa:voo` works as well as `USA:voo`.

```bash
anveshi get India:liquidcase
anveshi get Sweden:avanza zero
anveshi get USA:voo
anveshi get Spain:bestinver bolsa
anveshi get Brazil:ishares ibovespa
anveshi compare "Sweden:avanza usa" USA:voo                # funds of two countries
anveshi compare "Sweden:avanza usa" USA:voo --pdf          # and a report about them
```

If you leave the country out, Anveshi looks in India first, and then in Sweden, the USA and Spain. When several funds
match, it lists them with their countries, so you can choose. For Brazil, always write the country: its list has 25,000
funds, and Anveshi downloads it only when you ask for a Brazilian fund.

The [worked examples](https://github.com/pavankubair/anveshi/blob/main/docs/guide.md#examples) show real results for each country and explain how to read them. Run `anveshi` on its own to open
the full screen, or `anveshi help` to see every command. For scripts, put `--json` before the command.

**3. Ask your AI assistant**

```bash
claude plugin marketplace add pavankubair/anveshi
claude plugin install anveshi@anveshi
```

Then ask in your own words: "Is my SBI Large Cap fund almost the same as DSP Large Cap?", "Which funds own Reliance?" or
"What can Anveshi do?"

Using Cursor or another assistant? See [AI assistants](https://github.com/pavankubair/anveshi/blob/main/docs/guide.md#ai-assistants).

## Documentation

**[The Anveshi User Guide](https://github.com/pavankubair/anveshi/blob/main/docs/anveshi-user-guide.pdf)** is a free book of more than 100 pages, with everything about Anveshi: eleven
tutorials, every command and option, how each number is calculated, what each message means, and a one-page quick
reference. You need no knowledge of finance or programming to start.
[Download the PDF](https://github.com/pavankubair/anveshi/raw/main/docs/anveshi-user-guide.pdf) to use the links inside it.

There are also shorter pages to read online:

| Guide | What you will find |
|---|---|
| [Installation](https://github.com/pavankubair/anveshi/blob/main/docs/install.md) | Step-by-step instructions for Windows, macOS and Linux, updates, removal and troubleshooting |
| [Everyday use and examples](https://github.com/pavankubair/anveshi/blob/main/docs/guide.md) | Worked examples, the browser page, the terminal, your own documents and AI assistants |
| [Data and method](https://github.com/pavankubair/anveshi/blob/main/docs/data.md) | Where the data comes from, how the numbers are calculated, known limits and the privacy policy |
| [Contributing](https://github.com/pavankubair/anveshi/blob/main/CONTRIBUTING.md) | Setting up the code, guidelines for changes and publishing a version |

**For AI assistants and agents:** `anveshi mcp` starts the MCP server, and `--json` before a command gives the result as
data. The [skill](https://github.com/pavankubair/anveshi/blob/main/skills/anveshi/SKILL.md) says when to use which command. The complete User Guide is also available
[as plain text](https://raw.githubusercontent.com/pavankubair/anveshi/main/docs/manual/anveshi-user-guide.tex) (LaTeX):
its Appendix A describes every JSON field.

## Status

Anveshi is a young project. Version 0.23.0 covers India, Sweden, the USA, Spain and Brazil. A few Indian fund houses allow
only people, not programs, to download their files. For those, Anveshi opens the official page and you click the download:
see [which fund houses work automatically](https://github.com/pavankubair/anveshi/blob/main/docs/data.md#fund-houses-in-india).

Found a problem, or something that is not clear? [Open an issue](https://github.com/pavankubair/anveshi/issues/new).

## Licence and use

The code is released under the [MIT licence](https://github.com/pavankubair/anveshi/blob/main/LICENSE). See also the [third-party notices](https://github.com/pavankubair/anveshi/blob/main/THIRD_PARTY_NOTICES.md).

The data belongs to its sources and is for **personal, non-commercial use** only. Please do not republish or sell it.
Anveshi shows facts. It does not give investment advice or tell you what to buy or sell.
