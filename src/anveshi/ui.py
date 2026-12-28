# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""The common look of the terminal. It has no fund code, so other tools can use it.

  UI        prints messages, tables, fact lists, check lists and bars
  Screen    uses the full terminal: draws lines and reads keys

This file needs only standard Python, and works on Linux, macOS and Windows. The two kinds of terminal are in
`PosixTerminal` (Linux and macOS) and `WindowsTerminal`.

Messages have a tag and a colour:

  ANVESHI-INFO:      green    a fact that is good to know
  ANVESHI-WARNING:   orange   look at this before you use the result
  ANVESHI-ERROR:     red      the command did not do its work

Messages go to the error stream, and results go to the output stream.

Example:
  look = UI("MYTOOL")
  look.info("Hello")
  look.table("Fruit", ["Name", "Weight %"], [["Apple", 60], ["Pear", 40]])
  look.facts("Shop", [["Town", "Lund"], ["Open", "Each day"]])
"""

import codecs
import itertools
import os
import re
import select
import shutil
import signal
import sys
import textwrap
import time

if os.name == "posix":
    import termios
    import tty
else:
    import ctypes
    import msvcrt


class UI:
    """Prints messages, tables, fact lists, check lists and bars."""

    def __init__(self, name="ANVESHI", max_width=80):
        """Sets the look.

        Args:
            name: The first word of each message, for example ANVESHI-INFO.
            max_width: Number of characters in a frame. A small terminal makes
                the frames smaller.
        """
        self.name = name
        self.max_width = max_width
        # The numbers that a terminal uses for each colour.
        self.green = "32"
        self.orange = "38;5;208"
        self.red = "31"
        self.blue = "38;5;75"
        self.grey = "38;5;244"
        self.bold = "1"
        self.selected = "30;48;5;208"  # Black on orange.
        # Backgrounds for a table of percentages, from low to high.
        self.shades = ["", "97;48;5;238", "97;48;5;24", "97;48;5;25", "97;48;5;27"]
        if os.name == "nt":
            _turn_on_colours()

    # Messages.

    def info(self, message=""):
        """Prints a message in green."""
        self._message("INFO", message, self.green)

    def warning(self, message=""):
        """Prints a message in orange."""
        self._message("WARNING", message, self.orange)

    def error(self, message=""):
        """Prints a message in red."""
        self._message("ERROR", message, self.red)

    def _message(self, level, message, colour):
        sys.stdout.flush()  # Keep results and messages in order.
        line = self.paint(f"{self.name}-{level}: {message}", colour, sys.stderr)
        print(line, file=sys.stderr, flush=True)

    def can_ask(self):
        """Returns True if a person is at the terminal. A script must never wait for an answer."""
        return sys.stdin.isatty() and sys.stderr.isatty()

    def ask(self, question=""):
        """Asks a question until the answer is y or n. Returns True for y."""
        while True:
            line = self.paint(f"{self.name}-WARNING: {question} [y/n] ", self.orange, sys.stderr)
            print(line, end="", file=sys.stderr, flush=True)
            answer = input().strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False

    def ask_text(self, question=""):
        """Asks for a line of text."""
        print(
            self.paint(f"{self.name}-WARNING: {question} ", self.orange, sys.stderr),
            end="",
            file=sys.stderr,
            flush=True,
        )
        return input().strip()

    # Results.

    def text(self, line=""):
        """Prints a part of the result."""
        print(line)

    def table(self, title="", headings=(), rows=(), shaded=(), step=20):
        """Prints a table in a frame. See `table_lines`."""
        for line in self.table_lines(title, headings, rows, shaded, step):
            print(line)

    def facts(self, title="", rows=()):
        """Prints names and values in a frame. See `facts_lines`."""
        for line in self.facts_lines(title, rows):
            print(line)

    def checks(self, title="", rows=()):
        """Prints a list of checks in a frame.

        Args:
            title: Text in the top line of the frame.
            rows: For each check: its name, OK, NOTE or FAULT, and the details.
        """
        colours = {"OK": self.green, "NOTE": self.orange, "FAULT": self.red}
        inside = self.width() - 4
        name_width = max(len(self._cell(name)) for name, _, _ in rows)
        detail_width = inside - name_width - 9  # The state needs 5 characters and two spaces on each side.
        print(self._frame_top(title, inside))
        for name, state, detail in rows:
            for part in textwrap.wrap(self._cell(detail), detail_width) or [""]:
                left = self.paint(self._cell(name).ljust(name_width), self.grey)
                middle = self.paint(state.ljust(5), colours.get(state, ""))
                print(self._frame_line(f"{left}  {middle}  {part.ljust(detail_width)}"))
                name = ""  # Only the first line has the name and the state.
                state = ""
        print(self._frame_bottom(inside))

    def table_lines(self, title="", headings=(), rows=(), shaded=(), step=20, selected=(), width=0):
        """Returns a table in a frame. Columns of numbers are aligned to the right.

        Args:
            title: Text in the top line of the frame.
            headings: Name of each column.
            rows: The lines. Each line has one value for each column.
            shaded: Headings of the columns with percentages that get a
                background. A stronger blue means a higher percentage.
            step: The background changes at each step of this many per cent.
            selected: Line and column of the cell that gets the orange
                background. The first line and the first column are 0.
            width: Number of characters in the frame. If not given, `width`.

        Returns:
            The lines of the frame.
        """
        lines = []
        for row in rows:
            lines.append([self._cell(value) for value in row])
        numeric = []
        widths = []
        for column, heading in enumerate(headings):
            cells = [line[column] for line in lines]
            numeric.append(self._is_numeric(cells))
            longest = max([heading, *cells], key=len)
            widths.append(len(longest))
        self._fit(widths, numeric, width or self.width())
        inside = sum(widths) + 2 * (len(widths) - 1)

        result = [self._frame_top(title, inside)]
        cells = []
        for column, heading in enumerate(headings):
            text = self._pad(heading.upper(), widths[column], numeric[column])
            cells.append(self.paint(text, self.bold))
        result.append(self._frame_line("  ".join(cells)))
        for number, line in enumerate(lines):
            cells = []
            for column, cell in enumerate(line):
                text = self._pad(cell, widths[column], numeric[column])
                if (number, column) == tuple(selected):
                    text = self.paint(text, self.selected)
                elif numeric[column] and headings[column] in shaded:
                    text = self._shade(text, step)
                cells.append(self._paint_bar(text))
            result.append(self._frame_line("  ".join(cells)))
        result.append(self._frame_bottom(inside))
        return result

    def facts_lines(self, title="", rows=(), width=0):
        """Returns names and values in a frame. Long values continue on the next line.

        Args:
            title: Text in the top line of the frame.
            rows: One name and one value for each fact.
            width: Number of characters in the frame. If not given, `width`.

        Returns:
            The lines of the frame.
        """
        inside = (width or self.width()) - 4
        names = [self._cell(name) for name, _ in rows]
        name_width = min(max(len(name) for name in names), inside // 2)
        value_width = inside - name_width - 2
        result = [self._frame_top(title, inside)]
        for name, value in rows:
            left = textwrap.wrap(self._cell(name), name_width)
            right = []
            for paragraph in str(value).splitlines():
                right += textwrap.wrap(self._cell(paragraph), value_width)
            for name_part, value_part in itertools.zip_longest(left, right, fillvalue=""):
                name_part = self.paint(name_part.ljust(name_width), self.grey)
                result.append(self._frame_line(f"{name_part}  {self._paint_bar(value_part.ljust(value_width))}"))
        result.append(self._frame_bottom(inside))
        return result

    def bar(self, percent=0.0, length=20):
        """Returns a bar for a percentage. The full bar is 100%."""
        filled = round(percent / 100 * length)
        if percent > 0 and filled == 0:
            filled = 1  # Show that there is something.
        filled = max(0, min(filled, length))
        if self.can_draw():
            return "█" * filled + "░" * (length - filled)
        return "#" * filled + "." * (length - filled)

    def beside(self, left=(), right=()):
        """Returns two frames next to each other.

        Args:
            left: Lines of the first frame. All of them have the same length.
            right: Lines of the second frame.
        """
        left_width = 0
        for line in left:
            left_width = max(left_width, self.length(line))
        lines = []
        for first, second in itertools.zip_longest(left, right, fillvalue=""):
            space = " " * (left_width - self.length(first) + 1)
            lines.append(first + space + second)
        return lines

    def length(self, line=""):
        """Returns the number of characters that the user sees, without the colour codes."""
        return len(re.sub(r"\033\[[0-9;]*m", "", line))

    # The terminal.

    def width(self):
        """Returns the usual number of characters in one line of a frame."""
        return max(40, min(shutil.get_terminal_size().columns, self.max_width))

    def can_draw(self):
        """Returns False if the terminal does not have the characters for frames and bars."""
        encoding = str(getattr(sys.stdout, "encoding", ""))
        return encoding.lower().startswith("utf")

    def paint(self, message, colour, stream=None):
        """Returns a message with colour codes, if the stream can show them.

        Args:
            message: The text.
            colour: One of the colours in `__init__`.
            stream: If not given, the output stream.
        """
        if stream is None:
            stream = sys.stdout
        if colour == "" or not self._has_colour(stream):
            return message
        return f"\033[{colour}m{message}\033[0m"

    def _has_colour(self, stream):
        """Returns False for a file or a pipe, and if the user wants no colour.

        NO_COLOR and FORCE_COLOR are usual settings: see https://no-color.org.
        """
        if os.environ.get("NO_COLOR"):
            return False
        return bool(os.environ.get("FORCE_COLOR")) or stream.isatty()

    # Frames.

    def _frame_top(self, title, inside):
        left, right, flat = "╭", "╮", "─"
        if not self.can_draw():
            left, right, flat = "+", "+", "-"
        title = self.cut(self._cell(title), inside - 1)
        start = self.paint(left + flat, self.grey)
        end = self.paint(flat * (inside - len(title) - 1) + right, self.grey)
        return f"{start} {self.paint(title, self.blue)} {end}"

    def _frame_line(self, text):
        side = "│"
        if not self.can_draw():
            side = "|"
        side = self.paint(side, self.grey)
        return f"{side} {text} {side}"

    def _frame_bottom(self, inside):
        left, right, flat = "╰", "╯", "─"
        if not self.can_draw():
            left, right, flat = "+", "+", "-"
        return self.paint(left + flat * (inside + 2) + right, self.grey)

    # Cells.

    def _fit(self, widths, numeric, width):
        """Changes the widths, so that the table fills the frame.

        Only columns with text become smaller: a number that is cut is a wrong
        number. If there is still not sufficient space, the frame is wider than
        the terminal.
        """
        room = width - 4 - 2 * (len(widths) - 1)
        text_columns = [column for column, is_number in enumerate(numeric) if not is_number]
        if not text_columns:
            text_columns = [0]
        while sum(widths) != room:
            widest = max(text_columns, key=lambda column: widths[column])
            if sum(widths) < room:
                widths[widest] += room - sum(widths)
            elif widths[widest] > 8:
                widths[widest] -= 1
            else:
                return

    def _cell(self, value):
        """Returns a value as text for one line."""
        if value is None:
            return ""
        if isinstance(value, float):
            return f"{value:.2f}"
        text = " ".join(str(value).split())
        return "".join(letter for letter in text if letter.isprintable())

    def cut(self, text, width):
        """Returns a text that is not longer than the width. A mark shows that it was cut."""
        if len(text) <= width:
            return text
        mark = "…"
        if not self.can_draw():
            mark = "."
        return text[: width - 1] + mark

    def _pad(self, text, width, is_number=False):
        text = self.cut(text, width)
        if is_number:
            return text.rjust(width)
        return text.ljust(width)

    def _shade(self, text, step):
        """Gives a percentage its background."""
        number = text.strip()
        if number in ("", "-"):
            return text
        shade = int(float(number) // step)
        shade = max(0, min(shade, len(self.shades) - 1))
        return self.paint(text, self.shades[shade])

    def _paint_bar(self, text):
        """Gives the two parts of a bar their colours."""
        text = re.sub("█+", lambda part: self.paint(part.group(), self.blue), text)
        return re.sub("░+", lambda part: self.paint(part.group(), self.grey), text)

    def _is_numeric(self, cells):
        """Returns True if a column has numbers and nothing else. "-" means: no number here."""
        has_number = False
        for cell in cells:
            if cell in ("", "-"):
                continue
            if not re.fullmatch(r"-?\d+(\.\d+)?", cell):
                return False
            has_number = True
        return has_number


def _turn_on_colours():
    """Tells Windows to show colours. Without this, some terminals show the numbers of the colours."""
    windows = ctypes.WinDLL("kernel32")
    windows.GetStdHandle.restype = ctypes.c_void_p
    for stream in (-11, -12):  # The output stream and the error stream.
        handle = ctypes.c_void_p(windows.GetStdHandle(stream))
        mode = ctypes.c_uint32()
        if windows.GetConsoleMode(handle, ctypes.byref(mode)):  # 0 for a file or a pipe.
            windows.SetConsoleMode(handle, mode.value | 4)  # 4: ENABLE_VIRTUAL_TERMINAL_PROCESSING


class PosixTerminal:
    """Gets the keys from the terminal of Linux or macOS."""

    def __init__(self):
        """Prepares the terminal. `open` changes it."""
        self.settings = None  # The settings of the terminal before `open`.
        self.stop_signal = None
        self.decoder = codecs.getincrementaldecoder("utf-8")("ignore")

    def open(self):
        """Makes the terminal give each key at once, and not show it."""
        self.settings = termios.tcgetattr(sys.stdin)
        self.stop_signal = signal.signal(signal.SIGTSTP, signal.SIG_IGN)  # Ctrl-Z would leave a strange terminal.
        tty.setcbreak(sys.stdin)

    def close(self):
        """Gives the terminal its old settings."""
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self.settings)
        signal.signal(signal.SIGTSTP, self.stop_signal)

    def read(self, seconds=0.5):
        """Waits for keys.

        Returns:
            What the terminal sent, "" if there was no key, or None if the terminal is not there any more.
        """
        ready, _, _ = select.select([sys.stdin], [], [], seconds)
        if not ready:
            return ""
        data = os.read(sys.stdin.fileno(), 1024)
        if not data:
            return None
        return self.decoder.decode(data)


class WindowsTerminal:
    """Gets the keys from the terminal of Windows. It has the same methods as `PosixTerminal`."""

    def __init__(self):
        """Sets what Linux sends for the special keys. Windows sends one of two marks and then a letter."""
        self.marks = ("\0", "\xe0")
        self.letters = {"H": "\033[A", "P": "\033[B", "M": "\033[C", "K": "\033[D", "I": "\033[5~", "Q": "\033[6~"}

    def open(self):
        """Windows needs no other settings."""

    def close(self):
        """Windows needs no other settings."""

    def read(self, seconds=0.5):
        """See `PosixTerminal`."""
        end = time.monotonic() + seconds
        while not msvcrt.kbhit():
            if time.monotonic() > end:
                return ""
            time.sleep(0.01)
        letter = msvcrt.getwch()
        if letter == "\x03":  # Ctrl-C.
            raise KeyboardInterrupt
        if letter in self.marks:  # The second part is always there, but `kbhit` does not know that.
            return self.letters.get(msvcrt.getwch(), "")
        return letter


class Screen:
    """The full terminal, for a tool with windows and keys.

    Example:
      screen = Screen(UI("MYTOOL"))
      screen.open()
      try:
          screen.draw(["Hello. Press a key."])
          screen.key()
      finally:
          screen.close()  # Without this, the terminal of the user stays strange.
    """

    def __init__(self, look):
        """Sets the look and the names of the keys.

        Args:
            look: A UI.
        """
        self.ui = look
        if os.name == "posix":
            self.terminal = PosixTerminal()
        else:
            self.terminal = WindowsTerminal()
        self.typed = ""  # Characters that the user typed and nobody read yet.
        # What a terminal sends for each key.
        self.names = {
            "\033[A": "up",
            "\033[B": "down",
            "\033[C": "right",
            "\033[D": "left",
            "\033[5~": "page up",
            "\033[6~": "page down",
            "\033": "escape",
            "\r": "enter",
            "\n": "enter",
            "\x7f": "backspace",
            "\b": "backspace",
        }

    def is_possible(self):
        """Returns False for a pipe or a file."""
        return sys.stdin.isatty() and sys.stdout.isatty()

    def open(self):
        """Starts to use the full terminal. What was in it comes back after `close`."""
        self.terminal.open()
        # Another page of the terminal, no cursor, and no new line for a long line.
        self._write("\033[?1049h\033[?25l\033[?7l")

    def close(self):
        """Gives the terminal back to the user."""
        self._write("\033[?7h\033[?25h\033[?1049l")
        self.terminal.close()

    def size(self):
        """Returns the number of columns and lines."""
        size = shutil.get_terminal_size()
        # Some terminals do not know their size and say 0. Python 3.10 passes that on.
        return size.columns or 80, size.lines or 24

    def draw(self, lines=()):
        """Shows these lines, and nothing else."""
        lines = lines[: self.size()[1]]
        # Go to the top, clear the end of each line, then clear what is below.
        self._write("\033[H" + "\033[K\r\n".join(lines) + "\033[K\033[J")

    def _write(self, text):
        sys.stdout.write(text)
        sys.stdout.flush()

    def key(self):
        """Waits for a key, but not longer than half a second.

        Returns:
            A character, a name such as "up" or "enter", "" if there was no key,
            or "end" if the terminal is not there any more.
        """
        if not self.typed:
            typed = self.terminal.read()
            if typed is None:
                return "end"
            self.typed = typed
        if not self.typed:  # No key, or only a part of a character.
            return ""
        special = re.match(r"\033[\[O][0-9;]*[A-Za-z~]", self.typed)
        code = self.typed[0]
        if special:
            code = special.group()
        self.typed = self.typed[len(code) :]
        code = code.replace("\033O", "\033[")  # Some terminals send O for the arrows.
        if code in self.names:
            return self.names[code]
        if code.isprintable():
            return code
        return ""

    def wait(self, lines=()):
        """Shows these lines until the user presses a key. Returns the key."""
        key = ""
        while not key:
            self.draw(lines)
            key = self.key()
        return key

    def ask(self, title="", question=""):
        """Asks for a line of text.

        Returns:
            The text, or "" if the user pressed Escape.
        """
        text = ""
        while True:
            rows = [[question, f"{text}_"], ["Keys", "Enter: ready   Escape: back"]]
            key = self.wait(self.ui.facts_lines(title, rows))
            if key == "enter":
                return text.strip()
            if key in ("escape", "end"):
                return ""
            if key == "backspace":
                text = text[:-1]
            elif len(key) == 1 and len(text) < 100:
                text += key

    def choose(self, title="", options=()):
        """Lets the user select one line of a list.

        Returns:
            The option, or "" if the user pressed Escape.
        """
        number = 0
        while True:
            rows = [[option] for option in options]
            lines = self.ui.table_lines(title, ["Name"], rows, selected=(number, 0))
            key = self.wait([*lines, "Arrows: select   Enter: ready   Escape: back"])
            if key == "enter":
                return options[number]
            if key in ("escape", "end"):
                return ""
            if key == "up":
                number = max(0, number - 1)
            if key == "down":
                number = min(len(options) - 1, number + 1)
