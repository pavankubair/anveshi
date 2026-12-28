<img src="https://raw.githubusercontent.com/pavankubair/anveshi/main/src/anveshi/icon.png" alt="The logo of Anveshi" width="96">

# Anveshi

**Find your fund.** See what is inside a mutual fund or ETF, and how much your funds overlap. Type a name, and Anveshi
brings you the official facts.

[Install](https://github.com/pavankubair/anveshi/blob/main/docs/install.md) | [User guide](https://github.com/pavankubair/anveshi/blob/main/docs/guide.md) | [Data and method](https://github.com/pavankubair/anveshi/blob/main/docs/data.md) |
[Releases](https://github.com/pavankubair/anveshi/releases) | [Contribute](https://github.com/pavankubair/anveshi/blob/main/CONTRIBUTING.md)

![Three large cap funds in Anveshi: how much they overlap, and which stocks they share](https://raw.githubusercontent.com/pavankubair/anveshi/main/docs/anveshi.gif)

Funds must publish what they own, but each country and each fund house does it in its own way, and many people never find
it. *Anveshi* means "seeker": it does the searching for you. It is simple enough for a first-time investor, and complete
enough for a script.

<!-- mcp-name: io.github.pavankubair/anveshi -->

## Features

- **Holdings and industries.** Every stock and bond in a fund, with its weight.
- **Overlap.** How much 2 to 5 funds have in common, which stocks they share, and what each fund adds.
- **Changes.** What the fund manager bought, added, cut and sold since the last portfolio.
- **Owners of a company.** Which of your saved funds own Reliance or Apple, and which funds were not searched.
- **Costs and returns.** NAV, expense ratio, size, benchmark, returns and risk, where the source gives them.
- **Three countries.** India, Sweden and the USA. You can compare a fund of one country with a fund of another one.
- **Three ways to use it.** A page in your browser, the terminal, and AI assistants through MCP.
- **Official sources only.** Fund houses, AMFI, NSE, BSE, Finansinspektionen and the SEC. Each answer has its date.
- **Private.** No account, broker or login. It runs on your computer, and it cannot buy, sell or move money.
  Only for American funds, it asks for your email address, because the SEC wants one.

## Installation

Anveshi runs on Windows, macOS and Linux. You do not have to install Python first.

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

If you already use [uv](https://docs.astral.sh/uv/), `uv tool install anveshi` is sufficient.

New to the terminal? The [installation guide](https://github.com/pavankubair/anveshi/blob/main/docs/install.md) explains each step for each system, and how to update or
remove Anveshi.

## Quickstart

**1. Open the page in your browser**

Open **Anveshi** from the menu of your computer, or run:

```bash
anveshi web
```

Click **Add a fund**, type a part of its name, and select it. Add a second one to see the overlap.

**2. Or ask in the terminal**

```bash
anveshi get parag parikh flexi cap                         # what the fund owns
anveshi about parag parikh flexi cap                       # cost, size, returns and risk
anveshi changes parag parikh flexi cap                     # what the manager bought and sold
anveshi compare "sbi large cap" "dsp large cap"            # how much two funds overlap
anveshi who tcs                                            # which saved funds own a company
```

To select a country, write it before the name. Capital letters do not matter: `usa:voo` is the same as `USA:voo`.

```bash
anveshi get India:liquidcase
anveshi get Sweden:avanza zero
anveshi get USA:voo
anveshi compare "Sweden:avanza usa" USA:voo                # funds of two countries
```

Without a country, Anveshi looks in all three. If several funds agree with a name, it shows a list with their countries.

See [worked examples](https://github.com/pavankubair/anveshi/blob/main/docs/guide.md#examples) for each country, with real
results and how to read them. `anveshi` alone opens the full screen, with windows and keys.

Put `--json` before a command to use the
result in a script. `anveshi help` shows all commands.

**3. Or let an AI assistant ask**

```bash
claude plugin marketplace add pavankubair/anveshi
claude plugin install anveshi@anveshi
```

Then ask as you talk: "Is my SBI Large Cap fund almost the same as DSP Large Cap?", "Which funds own Reliance?" or "What can
Anveshi do?"

For Cursor and other assistants, see [AI assistants](https://github.com/pavankubair/anveshi/blob/main/docs/guide.md#ai-assistants).

## Documentation

| Guide | What is in it |
|---|---|
| [Installation](https://github.com/pavankubair/anveshi/blob/main/docs/install.md) | Step by step for Windows, macOS and Linux; update; remove; problems |
| [User guide](https://github.com/pavankubair/anveshi/blob/main/docs/guide.md) | The page, the terminal, comparing funds, your own documents, AI assistants |
| [Data and method](https://github.com/pavankubair/anveshi/blob/main/docs/data.md) | Sources for each country, which fund houses work, how the numbers are made, limits |
| [Contributing](https://github.com/pavankubair/anveshi/blob/main/CONTRIBUTING.md) | Set up the code, the rules for a change, publish a version |

## Status

Anveshi is young. Version 0.22.0 covers India, and adds Sweden and the USA. Some fund houses in India permit
only people to download their files, not programs. For these, Anveshi gives you the official link, and you add the file:
see [which ones work](https://github.com/pavankubair/anveshi/blob/main/docs/data.md#fund-houses-in-india).

Does something not work, or is something not clear? [Open an issue](https://github.com/pavankubair/anveshi/issues/new).

## Licence and use

The code has the [MIT licence](https://github.com/pavankubair/anveshi/blob/main/LICENSE). [Third-party notices](https://github.com/pavankubair/anveshi/blob/main/THIRD_PARTY_NOTICES.md) list the libraries.

The data belongs to its sources, and it is for **personal, non-commercial use**: do not republish or sell it. Anveshi shows
facts. It is not investment advice, and it does not tell you what to buy or sell.
