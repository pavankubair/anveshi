# Contributing

Thank you for your help. A bug report is as useful as code: [open an issue](https://github.com/pavankubair/anveshi/issues/new),
and attach the report of `anveshi selftest` if you can.

## Set up the code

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

## Where is what?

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

| Document | For |
|---|---|
| `README.md` | The first page, also on PyPI. Keep it short |
| `docs/install.md` | People without computer experience. GitHub runs its installation boxes on real computers |
| `docs/guide.md`, `docs/data.md` | How to use it, and where the numbers come from |

## Before you send a change

```bash
ruff format src tests && ruff check src tests && pytest
```

The tests do not use the internet. To try the real websites, run `anveshi selftest`. GitHub runs the tests on Windows,
macOS and Linux, and it runs the installation boxes of `docs/install.md` on a new computer of each kind.

- **Keep it plain:** a newcomer must be able to read each line. One step on each line, simple function lines such as
  `def get(self, name="", month="")`, and settings in `__init__`. No one-line `if`, no loops inside a one-line loop.
  Use `try` only where a website, a file or a library can fail and there is no simple check.
- **Style:** the [Google Python Style Guide](https://google.github.io/styleguide/pyguide.html) and
  [code review guide](https://google.github.io/eng-practices/review/), with two exceptions: lines can have 120
  characters, and there are no type hints, except in `mcp_server.py`, where the assistants need them. A name that starts
  with `_` is a helper: only its own file uses it. Keep a change small, and include its tests.
- **One look:** print results only with `UI` in `ui.py`: `table`, `facts`, `checks`, `bar`, `text`, and `info`, `warning` and `error`.
  It knows nothing about funds, so other tools can use it: `from anveshi.ui import UI`, then `UI("MYTOOL")`.
- **Logo:** a line that climbs, and the yellow point that it finds. Colours: `#0e0f12`, `#ffffff` and `#ffc928`. The drawing is at
  the top of `page.html` (SVG), and the pictures are `src/anveshi/icon.png` and `.claude-plugin/icon.png`. If you change one,
  change all.
- **Messages:** short, active sentences with one instruction each, in the style of ASD-STE100.
- **Never guess:** if a fact is missing, say so. If a name fits several funds, let the user select.
- **Websites:** obey `robots.txt` and the terms. No browser imitation, and no keys from the code of a site.
- **Privacy:** never save, log or send a statement. Do not commit files that belong to an AMC or a person.

## Publish a version

Change the version in `__init__.py`, `pyproject.toml`, `README.md` and `.claude-plugin/plugin.json` (two times), merge that into `main`, then run
`gh release create v0.22.0 --generate-notes` with the same version. `anveshi update` finds only such releases.

GitHub then sends the version to [PyPI](https://pypi.org/project/anveshi/) and to the
[MCP Registry](https://registry.modelcontextprotocol.io): see `.github/workflows/publish.yml`. A version number can be used
only one time there.
