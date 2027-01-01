# Contributing

Thank you for helping. A good bug report is worth as much as code:
[open an issue](https://github.com/pavankubair/anveshi/issues/new) and, if you can, attach the report from `anveshi selftest`.

## Set up the code

You need git, and Python 3.10 or newer. On macOS and Linux:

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

Because of `-e`, the command runs straight from this folder, so `git pull` is enough to update it.

## Where to find things

| File in `src/anveshi` | What it does | Start with |
|---|---|---|
| `core.py` | Answers each question and saves data | `Anveshi`, `Store` |
| `sources.py` | Gets data from Indian fund houses, AMFI, NSE and BSE | `AmcSource`, `SchemeRegistry` |
| `regulators.py` | Gets data from the authorities of other countries, one class for each | `Regulator`, `FiRegulator`, `CvmRegulator` |
| `readers.py` | Reads portfolios, factsheets and statements | `PortfolioReader`, `FundDocument` |
| `document.py` | Collects the facts of two funds and writes the sections of the PDF report | `FundFacts`, `Analysis` |
| `document.typ` | The look of the PDF report, in [Typst](https://typst.app/docs/). It has no numbers of its own | `draw` |
| `fonts/` | Inter, the font of the PDF report. With it, the file is the same on each computer | |
| `cli.py` | Commands, the full screen, the doctor and the self-test | `Command`, `FullScreen`, `Doctor` |
| `ui.py` | The shared look, without any fund code | `UI`, `Screen` |
| `web.py` | Passes the answers from `core.py` to the browser page | `WebApp`, `WebServer` |
| `page.html` | The browser page. It mirrors `FullScreen` in `cli.py`, so change both | `draw`, `LEFT`, `RIGHT` |
| `mcp_server.py` | Tools for AI assistants | `get_fund` |

The text at the top of each file explains how to extend it, for example with a fund house, a country, a file layout or a
command. To correct the page address of a fund house, edit `amcs.json`.

| Document | Who it is for |
|---|---|
| `README.md` | Everyone. It is also the front page on PyPI, so keep it short |
| `docs/install.md` | People who have never used a terminal. GitHub runs its installation boxes on real computers |
| `docs/guide.md`, `docs/data.md` | Users who want to do more, or to know where the numbers come from |
| `docs/anveshi-user-guide.pdf` | The User Guide, a book for everyone. It is made from `docs/manual/anveshi-user-guide.tex` |

## Before you send a change

```bash
ruff format src tests && ruff check src tests && pytest
```

The tests do not use the internet. To try the live websites, run `anveshi selftest`. GitHub runs the tests on Windows, macOS
and Linux, and runs the installation boxes from `docs/install.md` on a new computer of each kind.

- **Keep the code plain.** A newcomer should be able to read every line. Put one step on each line, write simple function
  lines such as `def get(self, name="", month="")`, and keep settings in `__init__`. Avoid one-line `if` statements and loops
  inside one-line loops. Use `try` only where a website, a file or a library can fail and there is no simple check.
- **Follow the style guides:** Google's [Python style guide](https://google.github.io/styleguide/pyguide.html) and
  [code review guide](https://google.github.io/eng-practices/review/), with two exceptions. Lines can have 120 characters, and
  there are no type hints, except in `mcp_server.py`, where assistants need them. A name that starts with `_` is a helper for
  its own file only. Keep changes small, and include tests.
- **Keep one look.** Print results only with `UI` from `ui.py`: `table`, `facts`, `checks`, `bar`, `text`, `info`, `warning`
  and `error`. It knows nothing about funds, so other tools can use it: `from anveshi.ui import UI`, then `UI("MYTOOL")`.
- **Respect the logo:** a line that climbs, and the yellow point that it finds. The colours are `#0e0f12`, `#ffffff` and
  `#ffc928`. The drawing is at the top of `page.html` (SVG), and the pictures are `src/anveshi/icon.png` and
  `.claude-plugin/icon.png`. If you change one, change all three.
- **Messages in the tool:** short, active sentences with one instruction each, in the style of ASD-STE100.
- **The PDF report** is the exception: it uses the terms of the finance industry, as a fund house does, and explains them in its
  glossary. Each number needs a source or a formula. Without one, write `n.d.`.
- **Documents:** plain, natural English. Speak to the reader as "you", start with what they want to do, and explain any term
  that a new investor may not know.
- **The manual:** if you change a command, an option, a tool or a setting, also change the `.tex` file, and make the PDF again. A
  test compares them with the program.
- **Never guess.** If a fact is missing, say so. If a name matches several funds, let the user choose.
- **Respect websites.** Obey `robots.txt` and the terms. Do not imitate a browser or use keys from a website's code.
- **Protect privacy.** Never save, log or send a statement. Do not commit files that belong to a fund house or a person.

## Publish a version

1. Change the version in `__init__.py`, `pyproject.toml`, `README.md`, this file, `.claude-plugin/plugin.json` (in two
   places) and `docs/manual/anveshi-user-guide.tex`. There, also add a line to the revision history.
2. Make the PDF of the manual again. The first lines of the `.tex` file show the command.
3. Merge the change into `main`.
4. Run `gh release create v0.23.0 --generate-notes`, with the same version. `anveshi update` finds only these releases.

GitHub then publishes the version on [PyPI](https://pypi.org/project/anveshi/) and in the
[MCP Registry](https://registry.modelcontextprotocol.io): see `.github/workflows/publish.yml`. Each version number can be used
only once there.
