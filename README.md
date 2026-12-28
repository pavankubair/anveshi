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
- **Costs and returns.** NAV, expense ratio, size, benchmark, returns and risk, where the source gives them.
- **Three countries.** India, Sweden and the USA. You can compare a fund of one country with a fund of another one.
- **Three ways to use it.** A page in your browser, the terminal, and AI assistants through MCP.
- **Official sources only.** Fund houses, AMFI, NSE, BSE, Finansinspektionen and the SEC. Each answer has its date.
- **Private.** No account, broker or login. It runs on your computer, and it cannot buy, sell or move money.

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

The same commands work for each country:

```bash
# India
anveshi get parag parikh flexi cap                         # what the fund owns
anveshi about parag parikh flexi cap                       # cost, size, returns and risk
anveshi changes parag parikh flexi cap                     # what the manager bought and sold
anveshi compare "sbi large cap" "dsp large cap"            # how much two funds overlap
anveshi price niftybees                                    # the last closing price of an ETF

# Sweden
anveshi get avanza zero
anveshi about avanza zero                                  # fee, size, benchmark and risk
anveshi compare "avanza zero" "avanza sweden"

# USA
anveshi get voo                                            # by symbol, or by name
anveshi changes voo
anveshi compare voo vti

# Two countries
anveshi compare "avanza usa" voo
```

See [worked examples](https://github.com/pavankubair/anveshi/blob/main/docs/guide.md#examples) for each country, with real
results and how to read them. `anveshi` alone opens the full screen, with windows and keys.

If several funds agree with a name, Anveshi shows a list with their countries. Put `--json` before a command to use the
result in a script. `anveshi help` shows all commands.

**3. Or let an AI assistant ask**

```bash
claude mcp add --scope user anveshi -- uvx anveshi mcp
```

For Claude Desktop, Cursor and others, see [AI assistants](https://github.com/pavankubair/anveshi/blob/main/docs/guide.md#ai-assistants).

## Documentation

| Guide | What is in it |
|---|---|
| [Installation](https://github.com/pavankubair/anveshi/blob/main/docs/install.md) | Step by step for Windows, macOS and Linux; update; remove; problems |
| [User guide](https://github.com/pavankubair/anveshi/blob/main/docs/guide.md) | The page, the terminal, comparing funds, your own documents, AI assistants |
| [Data and method](https://github.com/pavankubair/anveshi/blob/main/docs/data.md) | Sources for each country, which fund houses work, how the numbers are made, limits |
| [Contributing](https://github.com/pavankubair/anveshi/blob/main/CONTRIBUTING.md) | Set up the code, the rules for a change, publish a version |

## Status

Anveshi is young. Version 0.19.0 covers India, and adds Sweden and the USA as a preview. Some fund houses in India permit
only people to download their files, not programs. For these, Anveshi gives you the official link, and you add the file:
see [which ones work](https://github.com/pavankubair/anveshi/blob/main/docs/data.md#fund-houses-in-india).

Does something not work, or is something not clear? [Open an issue](https://github.com/pavankubair/anveshi/issues/new).

## Licence and use

The code has the [MIT licence](https://github.com/pavankubair/anveshi/blob/main/LICENSE). [Third-party notices](https://github.com/pavankubair/anveshi/blob/main/THIRD_PARTY_NOTICES.md) list the libraries.

The data belongs to its sources, and it is for **personal, non-commercial use**: do not republish or sell it. Anveshi shows
facts. It is not investment advice, and it does not tell you what to buy or sell.
