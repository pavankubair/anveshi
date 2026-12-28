# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""The page of `anveshi web`: the same answers as the command, in a browser.

  WebApp       answers the questions of the page with `core.Anveshi`
  WebServer    a small web server for this computer only
  add_to_menu  makes an entry in the menu of applications

The page itself is `page.html`. It gets plain data from here and draws it.

The server is only for the person at this computer:

  - It listens on 127.0.0.1, so other computers cannot reach it.
  - Each start has a new key. Only the page knows it, so another website that is
    open in the browser cannot ask questions here.
  - It saves nothing except the portfolios, in the same folder as the command.

To add a question, write a method of `WebApp` and add it to `questions`.
"""

import http.server
import importlib.resources
import json
import os
import pathlib
import plistlib
import secrets
import shlex
import socketserver
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse

import anveshi
from anveshi import core
from anveshi import readers
from anveshi import sources

HOST = "127.0.0.1"
USUAL_PORT = 8765
MAX_UPLOAD_BYTES = 64_000_000
MAX_SUGGESTIONS = 12
ABOUT = "See what is inside a mutual fund or ETF"
IDLE_SECONDS = 30 * 60  # The page says each half minute that it is open.


class WebApp:
    """Answers the questions of the page. It answers one at a time."""

    def __init__(self, tool):
        """Prepares the questions.

        Args:
            tool: A `core.Anveshi`.
        """
        self.tool = tool
        self.lock = threading.Lock()  # The browser can ask two things at one time.
        self.questions = {"suggest": self.suggest, "fund": self.fund, "compare": self.compare, "changes": self.changes}
        self.questions["email"] = self.email
        self.questions["wait"] = self.wait
        self.step = None  # The last file that the user must get.
        self.file_wait = None

    def answer(self, question="", data=None):
        """Answers one question.

        Args:
            question: One of `questions`.
            data: What the page sent, as a dict.

        Returns:
            Two values: the HTTP status, and the answer as a dict. If there is a
            problem, the dict has "error" in place of the result.
        """
        if question not in self.questions or not isinstance(data, dict):
            return 404, {"error": "This page and the tool do not agree. Start Anveshi again."}
        return self._work(self.questions[question], data)

    def add_file(self, name="", content=b""):
        """Reads a portfolio file that the user downloaded, and saves its funds."""
        return self._work(self._import, name, content)

    def _import(self, name, content):
        saved = self.tool.import_bytes(name, content)
        return {"saved": [{"scheme": item["scheme"], "as_of": item["as_of"]} for item in saved]}

    def _work(self, work, *values):
        with self.lock:
            self.tool.notes.clear()
            try:
                result = work(*values)
            except sources.NotFoundError as e:
                return 404, {"error": str(e), "options": e.options}
            except sources.UserStepError as e:
                self.step = e
                step = {"amc": e.amc, "reason": e.reason, "page": e.page, "month": e.month, "scheme": e.scheme}
                return 409, {"error": str(e), "step": step}
            except sources.EmailNeededError as e:
                return 409, {"error": str(e), "needs_email": True}
            except (ValueError, OSError, sources.RefusedError) as e:
                return 400, {"error": str(e)}
            except Exception as e:  # A fault in the tool. The page must show it, and stay open.
                place = traceback.extract_tb(e.__traceback__)[-1]
                file = pathlib.Path(place.filename).name
                text = f"{type(e).__name__}: {e} ({file}, line {place.lineno})"
                return 500, {"error": f"The tool has a fault. Report this text: {text}"}
            return 200, {**result, "notes": list(self.tool.notes)}

    # Questions.

    def suggest(self, data):
        """Returns names of funds that have all the words that the user typed."""
        text, wanted = self.tool.country_in(_text(data, "text"))  # For example "Sweden:avanza".
        words = readers.plain_name(text).lower().split()
        if not words:
            return {"names": []}
        names = []
        if wanted in (None, core.INDIA):
            names = _names_with(words, self.tool.registry())
        foreign = []
        for country in self.tool.countries:  # Only the saved lists: a suggestion must come at once.
            if wanted not in (None, country):
                continue
            for name in _names_with(words, self.tool.foreign_registry(country, False)):
                foreign.append(f"{name} ({country.name})")
        foreign.sort(key=len)
        space = max(MAX_SUGGESTIONS // 3, MAX_SUGGESTIONS - len(names))  # Some lines are always for other countries.
        foreign = foreign[:space]
        return {"names": names[: MAX_SUGGESTIONS - len(foreign)] + foreign}

    def fund(self, data):
        """Returns the holdings of one fund."""
        return self.tool.get(_text(data, "name"), _text(data, "month"))

    def compare(self, data):
        """Returns what two to five funds have in common."""
        names = data.get("names")
        if not isinstance(names, list):
            names = []
        return self.tool.compare([str(name) for name in names], _text(data, "month"))

    def wait(self, data):
        """Looks one time if the user has the file. The page asks again and again, while its window is open."""
        if data.get("start") and self.step is not None:
            self.file_wait = core.FileWait(self.tool, self.step)
        if self.file_wait is None:
            raise ValueError("Ask for the fund again")
        is_found = self.file_wait.look()
        return {"found": is_found, "message": self.file_wait.message, "folder": str(self.file_wait.folder)}

    def email(self, data):
        """Saves the email address that the SEC asks for."""
        address = _text(data, "address")
        if not address:
            raise ValueError("Write your email address")
        self.tool.set_email(address)
        return {}

    def changes(self, data):
        """Returns what the manager of a fund bought and sold."""
        return self.tool.changes(_text(data, "name"))


def _names_with(words, registry):
    """Returns the names that have all the words. The shortest name is usually the one that people mean."""
    names = []
    for scheme in registry.schemes:
        name = readers.plain_name(scheme.name).lower()
        if all(word in name for word in words):
            names.append(scheme.name)
    return sorted(names, key=len)


def _json(body):
    """Returns the data in a request, or None if it is not JSON."""
    try:
        return json.loads(body)
    except ValueError:
        return None


def _text(data, field):
    """Returns a field that the page sent, as text without spaces around it."""
    return str(data.get(field) or "").strip()


class WebServer(http.server.ThreadingHTTPServer):
    """A web server that only this computer can reach.

    Attributes:
        app: Answers the questions.
        key: The secret of this start.
        address: What to open in the browser.
    """

    daemon_threads = True
    allow_reuse_address = False  # Two copies must not share an address.

    def __init__(self, app, port=0):
        """Opens the port.

        Args:
            app: A `WebApp`.
            port: The port. 0 means the usual one, or any free one if it is in use.

        Raises:
            OSError: The port that the user gave is in use.
        """
        self.app = app
        self.key = secrets.token_urlsafe(24)
        self.last_visit = time.monotonic()
        try:
            super().__init__((HOST, port or USUAL_PORT), WebRequest)
        except OSError:
            if port:
                raise
            super().__init__((HOST, 0), WebRequest)
        self.host = f"{HOST}:{self.server_address[1]}"
        self.address = f"http://{self.host}/?key={self.key}"

    def server_bind(self):
        """See base class. The base class asks the network for the name of this computer. A Mac can wait long for it."""
        socketserver.TCPServer.server_bind(self)
        self.server_name = HOST
        self.server_port = self.server_address[1]

    def run(self):
        """Answers until the user stops it, or until nobody has the page open."""
        threading.Thread(target=self._stop_if_idle, daemon=True).start()
        try:
            self.serve_forever()
        finally:
            self.server_close()

    def handle_error(self, request, client_address):
        """See base class. If the user closes the page before the answer comes, that is not a fault."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)

    def _stop_if_idle(self):
        while time.monotonic() - self.last_visit < IDLE_SECONDS:
            time.sleep(5)
        self.shutdown()


class WebRequest(http.server.BaseHTTPRequestHandler):
    """One request of the browser."""

    server_version = "Anveshi"
    sys_version = ""

    def do_GET(self):  # noqa: N802, the name comes from Python.
        """Sends the page. Its address must have the key."""
        address = urllib.parse.urlsplit(self.path)
        key = urllib.parse.parse_qs(address.query).get("key", [""])[0]
        if address.path != "/" or not self._is_from_here() or not self._is_key(key):
            self._send(403, "text/plain", b"Start Anveshi again to get a new address: anveshi web")
            return
        self.server.last_visit = time.monotonic()
        nonce = secrets.token_urlsafe(16)
        page = importlib.resources.files("anveshi").joinpath("page.html").read_text("utf-8")
        page = page.replace("{{NONCE}}", nonce).replace("{{KEY}}", self.server.key)
        page = page.replace("{{VERSION}}", anveshi.__version__).replace("{{USE}}", anveshi.PERSONAL_USE)
        # Only the code of this page can run, and it can speak only to this server.
        policy = (
            f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self';"
            " base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        )
        self._send(200, "text/html", page.encode("utf-8"), policy)

    def do_POST(self):  # noqa: N802, the name comes from Python.
        """Answers a question of the page."""
        if not self._is_from_here() or not self._is_key(self.headers.get("X-Anveshi-Key", "")):
            self._answer(403, {"error": "This page is from an earlier start. Close it, and start Anveshi again."})
            return
        self.server.last_visit = time.monotonic()
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or int(length) > MAX_UPLOAD_BYTES:
            self._answer(413, {"error": "The file is too large."})
            return
        body = self.rfile.read(int(length))
        question = self.path.removeprefix("/api/")
        if question == "open":  # The page is still there.
            self._answer(200, {})
        elif question == "stop":
            self._answer(200, {})
            threading.Thread(target=self.server.shutdown).start()  # It waits for this request, so use a new thread.
        elif question == "import":
            name = urllib.parse.unquote(self.headers.get("X-File-Name", "file"))
            self._answer(*self.server.app.add_file(pathlib.PurePath(name).name, body))
        else:
            self._answer(*self.server.app.answer(question, _json(body)))
        self.server.last_visit = time.monotonic()  # Some answers take minutes.

    def _is_from_here(self):
        """Returns True if the browser used the address of this server, and not a name that points to it."""
        return self.headers.get("Host") == self.server.host

    def _is_key(self, key):
        return secrets.compare_digest(key.encode("utf-8"), self.server.key.encode("utf-8"))

    def _answer(self, status, data):
        self._send(status, "application/json", json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def _send(self, status, kind, content, policy="default-src 'none'"):
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Content-Security-Policy", policy)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *values):
        """Prints nothing. The address has the key, and the terminal is for the user."""


def add_to_menu(command="", home=None, system=""):
    """Makes an entry in the menu of applications, so that the user needs no terminal.

    Args:
        command: Path of the `anveshi` program.
        home: Home folder of the user.
        system: For tests. If not given, the system of this computer, for example "win32".

    Returns:
        The path of the new entry.
    """
    if home is None:
        home = pathlib.Path.home()
    if not system:
        system = sys.platform
    if system == "win32":
        return _add_to_windows(command, home)
    if system == "darwin":
        return _add_to_macos(command, home)
    return _add_to_linux(command, home)


def _add_to_linux(command, home):
    file = home / ".local/share/applications/anveshi.desktop"
    file.parent.mkdir(parents=True, exist_ok=True)
    program = str(command).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        "Name=Anveshi",
        f"Comment={ABOUT}",
        f'Exec="{program}" web',
        "Icon=accessories-calculator",
        "Terminal=false",
        "Categories=Office;Finance;",
    ]
    file.write_text("\n".join(lines) + "\n", "utf-8")
    return file


def _add_to_macos(command, home):
    """Makes a small application: a folder with a description and a script."""
    folder = home / "Applications/Anveshi.app"
    script = folder / "Contents/MacOS/Anveshi"
    script.parent.mkdir(parents=True, exist_ok=True)
    description = {
        "CFBundleName": "Anveshi",
        "CFBundleIdentifier": "io.github.pavankubair.anveshi",
        "CFBundleExecutable": script.name,
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": anveshi.__version__,
        "LSUIElement": True,  # No icon in the Dock: the browser shows the page.
        # Without these two, a Mac with an Apple processor starts a script as a program for Intel.
        "LSArchitecturePriority": ["arm64", "x86_64"],
        "LSRequiresNativeExecution": True,
    }
    (folder / "Contents/Info.plist").write_bytes(plistlib.dumps(description))
    # The script does not wait. If it did, a second click would do nothing while Anveshi runs.
    script.write_text(f"#!/bin/sh\nnohup {shlex.quote(str(command))} web >/dev/null 2>&1 &\n", "utf-8")
    script.chmod(0o755)
    return folder


def _add_to_windows(command, home):
    """Asks PowerShell for a shortcut, because Python cannot make one."""
    file = home / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Anveshi.lnk"
    file.parent.mkdir(parents=True, exist_ok=True)
    steps = [
        "$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:ANVESHI_LINK)",
        "$link.TargetPath = $env:ANVESHI_PROGRAM",
        "$link.Arguments = 'web'",
        "$link.Description = $env:ANVESHI_ABOUT",
        "$link.WindowStyle = 7",  # The terminal stays small, in the bar at the bottom.
        "$link.Save()",
    ]
    # The paths go in the environment, because a path can have characters that PowerShell reads as code.
    names = {"ANVESHI_LINK": str(file), "ANVESHI_PROGRAM": str(command), "ANVESHI_ABOUT": ABOUT}
    program = ["powershell", "-NoProfile", "-NonInteractive", "-Command", "; ".join(steps)]
    answer = subprocess.run(program, env={**os.environ, **names}, capture_output=True, check=False)
    if answer.returncode != 0 or not file.exists():
        raise ValueError("Windows did not make the entry in the menu. To open Anveshi, use the terminal: anveshi web")
    return file
