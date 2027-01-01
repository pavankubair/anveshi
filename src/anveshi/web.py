# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""The page of `anveshi web`: the same answers as the command, in a browser.

  WebApp           answers the questions of the page with `core.Anveshi`
  WebServer        a small web server for this computer only
  DownloadWindow   a browser window that saves files directly in a folder of Anveshi
  add_to_menu      makes an entry in the menu of applications

The page itself is `page.html`. It gets plain data from here and draws it.

The server is only for the person at this computer:

  - It listens on 127.0.0.1, so other computers cannot reach it.
  - Each start has a new key. Only the page knows it, so another website that is
    open in the browser cannot ask questions here.
  - It saves nothing except the portfolios, in the same folder as the command.

To add a question, write a method of `WebApp` and add it to `questions`.
"""

import base64
import http.server
import importlib.resources
import json
import os
import pathlib
import plistlib
import secrets
import shlex
import shutil
import socketserver
import struct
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
ICON = pathlib.Path(__file__).with_name("icon.png")  # The logo, 256 x 256.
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
        self.questions["document"] = self.document
        self.questions["email"] = self.email
        self.questions["wait"] = self.wait
        self.factsheets = {}  # What the user added for the document, by name. It is never saved.
        self.step = None  # The last file that the user must get.
        self.file_wait = None
        self.window = None
        self.has_window = False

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

    def add_factsheet(self, name="", content=b""):
        """Keeps a factsheet for the next documents, until Anveshi stops."""
        return self._work(self._keep_factsheet, name, content)

    def _keep_factsheet(self, name, content):
        document = readers.FundDocument(name, data=content)
        self.factsheets[name] = document
        return {"fund": document.read().get("fund") or name}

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
                step = {
                    "amc": e.amc,
                    "reason": e.reason,
                    "page": e.page,
                    "month": e.month,
                    "scheme": e.scheme,
                    "file": e.file,
                    "link": e.link,
                }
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

    def document(self, data):
        """Returns a PDF that compares two funds. The page gets it as text (base64) and saves it."""
        names = data.get("names")
        if not isinstance(names, list):
            names = []
        result = self.tool.document([str(name) for name in names], _text(data, "month"), list(self.factsheets.values()))
        return {**result, "pdf": base64.b64encode(result["pdf"]).decode("ascii")}

    def wait(self, data):
        """Looks one time if the user has the file. The page asks again and again, while its window is open."""
        if data.get("start") and self.step is not None:
            self.window = DownloadWindow(self.tool.store.root)
            self.file_wait = core.FileWait(self.tool, self.step, self.window.folder)
            self.has_window = self.window.open(self.step.page, self.step.link)
        if self.file_wait is None:
            raise ValueError("Ask for the fund again")
        is_found = self.file_wait.look()
        if is_found:
            self.window.close()
        answer = {"found": is_found, "message": self.file_wait.message, "folder": str(self.file_wait.folder)}
        return {**answer, "has_window": self.has_window}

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
            " img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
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
        elif question in ("import", "factsheet"):
            name = pathlib.PurePath(urllib.parse.unquote(self.headers.get("X-File-Name", "file"))).name
            add = {"import": self.server.app.add_file, "factsheet": self.server.app.add_factsheet}[question]
            self._answer(*add(name, body))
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


class DownloadWindow:
    """A window of the user's browser that saves files directly in a folder of Anveshi.

    Some fund houses permit only people to download their files. The user sees the official website in this window and
    clicks there. Anveshi does not control the window: it only sets the folder. The window has its own settings, so the
    usual browser of the user stays as it is.

    Attributes:
        folder: Where the window saves files.
    """

    def __init__(self, root, home=None, system=""):
        """Finds a browser: Chrome, Edge, Chromium, Brave or Firefox.

        Args:
            root: The data folder of Anveshi.
            home: Home folder of the user.
            system: For tests. If not given, the system of this computer, for example "win32".
        """
        self.home = home or pathlib.Path.home()
        self.system = system or sys.platform
        self.program = self._find_program()
        self.process = None
        place = pathlib.Path(root).resolve()
        name = _snap_name(self.program)
        if name:  # Ubuntu does not let these browsers write in a hidden folder.
            place = self.home / "snap" / name / "common/anveshi"
        self.folder = place / "files"
        self.is_firefox = "firefox" in pathlib.PurePath(self.program).name.lower()
        self.settings = place / "browser"
        if self.is_firefox:
            self.settings = place / "browser-firefox"

    def _find_program(self):
        """Returns the path of a browser, or "" if there is none that Anveshi can use, for example only Safari."""
        if self.system == "win32":
            places = []
            for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
                if os.environ.get(name):
                    places.append(pathlib.Path(os.environ[name]))
            programs = (
                "Google/Chrome/Application/chrome.exe",
                "Microsoft/Edge/Application/msedge.exe",
                "BraveSoftware/Brave-Browser/Application/brave.exe",
                "Mozilla Firefox/firefox.exe",
            )
        elif self.system == "darwin":
            places = [pathlib.Path("/Applications"), self.home / "Applications"]
            programs = (
                "Google Chrome.app/Contents/MacOS/Google Chrome",
                "Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                "Brave Browser.app/Contents/MacOS/Brave Browser",
                "Chromium.app/Contents/MacOS/Chromium",
                "Firefox.app/Contents/MacOS/firefox",
            )
        else:
            names = ("google-chrome", "google-chrome-stable", "microsoft-edge", "brave-browser", "chromium")
            for name in (*names, "chromium-browser", "firefox"):
                if shutil.which(name):
                    return shutil.which(name)
            return ""
        for program in programs:
            for place in places:
                if (place / program).exists():
                    return str(place / program)
        return ""

    def open(self, page="", link=""):
        """Opens an official page. Call this only if the user asked for it.

        Args:
            page: Address of the page.
            link: Address of the file itself, if it is known. It opens next to the page, and the download starts.

        Returns:
            False if this is not possible. Then the user needs the usual browser.
        """
        if not self.program or not page:
            return False
        addresses = [page]
        if link:
            addresses.append(link)
        self.folder.mkdir(parents=True, exist_ok=True)
        if self.is_firefox:
            self._set_firefox()
            command = [self.program, "-no-remote", "-profile", str(self.settings), *addresses]
        else:
            self._set_chrome()
            options = ["--no-first-run", "--no-default-browser-check", "--new-window"]
            command = [self.program, f"--user-data-dir={self.settings}", *options, *addresses]
        quiet = subprocess.DEVNULL
        try:
            self.process = subprocess.Popen(command, stdin=quiet, stdout=quiet, stderr=quiet, start_new_session=True)
        except OSError:
            return False
        time.sleep(1.5)  # Without a screen, a browser stops at once.
        return self.process.poll() in (None, 0)  # 0: the window was open already, and it shows the page.

    def close(self):
        """Closes the window, if it is still open."""
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()

    def _set_chrome(self):
        """Chrome, Edge, Chromium and Brave have the same settings file."""
        file = self.settings / "Default/Preferences"
        file.parent.mkdir(parents=True, exist_ok=True)
        settings = readers.read_json(file)
        if not isinstance(settings, dict):
            settings = {}
        settings["download"] = {"default_directory": str(self.folder), "prompt_for_download": False}
        settings.setdefault("profile", {})["exit_type"] = "Normal"  # `close` is not a crash.
        file.write_text(json.dumps(settings), "utf-8")

    def _set_firefox(self):
        self.settings.mkdir(parents=True, exist_ok=True)
        settings = {
            "browser.download.folderList": 2,  # Use the folder in the next line.
            "browser.download.dir": str(self.folder),
            "browser.download.useDownloadDir": True,
            "browser.download.always_ask_before_handling_new_types": False,
            "browser.shell.checkDefaultBrowser": False,
            "browser.aboutwelcome.enabled": False,
            "datareporting.policy.dataSubmissionPolicyBypassNotification": True,
        }
        lines = [f"user_pref({json.dumps(name)}, {json.dumps(value)});" for name, value in settings.items()]
        (self.settings / "user.js").write_text("\n".join(lines) + "\n", "utf-8")


def _snap_name(program):
    """Returns the name of a browser that came as a snap package of Ubuntu, for example "firefox", or ""."""
    if not program or not sys.platform.startswith("linux"):
        return ""
    with open(program, "rb") as file:
        start = file.read(5000)
    is_script = start.startswith(b"#!") and b"/snap/bin/" in start  # Ubuntu has a small script for some browsers.
    if program.startswith("/snap/") or os.path.realpath(program) == "/usr/bin/snap" or is_script:
        return pathlib.PurePath(program).name.removesuffix("-browser")
    return ""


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
        f"Icon={ICON}",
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
        "CFBundleIconFile": "anveshi",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": anveshi.__version__,
        "LSUIElement": True,  # No icon in the Dock: the browser shows the page.
        # Without these two, a Mac with an Apple processor starts a script as a program for Intel.
        "LSArchitecturePriority": ["arm64", "x86_64"],
        "LSRequiresNativeExecution": True,
    }
    (folder / "Contents/Info.plist").write_bytes(plistlib.dumps(description))
    icon = folder / "Contents/Resources/anveshi.icns"
    icon.parent.mkdir(exist_ok=True)
    icon.write_bytes(_mac_icon(ICON.read_bytes()))
    # The script does not wait. If it did, a second click would do nothing while Anveshi runs.
    script.write_text(f"#!/bin/sh\nnohup {shlex.quote(str(command))} web >/dev/null 2>&1 &\n", "utf-8")
    script.chmod(0o755)
    return folder


def _mac_icon(png):
    """Returns an .icns file with one picture of 256 x 256. The file and the picture start with a mark and a size."""
    picture = b"ic08" + (len(png) + 8).to_bytes(4, "big") + png
    return b"icns" + (len(picture) + 8).to_bytes(4, "big") + picture


def _windows_icon(png):
    """Returns an .ico file with one picture of 256 x 256. The picture starts after 22 bytes."""
    head = struct.pack("<HHH", 0, 1, 1)  # An icon, with one picture.
    entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), len(head) + 16)  # Size 0 means 256.
    return head + entry + png


def _add_to_windows(command, home):
    """Asks PowerShell for a shortcut, because Python cannot make one."""
    file = home / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Anveshi.lnk"
    file.parent.mkdir(parents=True, exist_ok=True)
    steps = [
        "$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:ANVESHI_LINK)",
        "$link.TargetPath = $env:ANVESHI_PROGRAM",
        "$link.Arguments = 'web'",
        "$link.Description = $env:ANVESHI_ABOUT",
        "$link.IconLocation = $env:ANVESHI_ICON",
        "$link.WindowStyle = 7",  # The terminal stays small, in the bar at the bottom.
        "$link.Save()",
    ]
    icon = home / ".anveshi/anveshi.ico"
    icon.parent.mkdir(exist_ok=True)
    icon.write_bytes(_windows_icon(ICON.read_bytes()))
    # The paths go in the environment, because a path can have characters that PowerShell reads as code.
    names = {
        "ANVESHI_LINK": str(file),
        "ANVESHI_PROGRAM": str(command),
        "ANVESHI_ABOUT": ABOUT,
        "ANVESHI_ICON": str(icon),
    }
    program = ["powershell", "-NoProfile", "-NonInteractive", "-Command", "; ".join(steps)]
    answer = subprocess.run(program, env={**os.environ, **names}, capture_output=True, check=False)
    if answer.returncode != 0 or not file.exists():
        raise ValueError("Windows did not make the entry in the menu. To open Anveshi, use the terminal: anveshi web")
    return file
