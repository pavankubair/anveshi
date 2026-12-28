# Install Anveshi

You need the **internet** and about **10 minutes**, the first time only. Phones are not supported.

[Windows](#windows) | [macOS](#macos) | [Linux](#linux) | [Your first fund](#your-first-fund) | [Update](#update) |
[Remove](#remove) | [Problems](#problems)

## Before you start

You copy some lines from this page and paste them into a window called the **terminal**. That is a window where you type to
the computer instead of clicking. You do this only one time. You cannot break anything with these lines.

**To copy a grey box:** move the mouse over it. A small button with two squares appears on its right side. Click it. The
whole box is now copied.

**What the lines do:** the first line gets [uv](https://docs.astral.sh/uv/), a free program that installs Python programs.
The second line uses it to get Python and Anveshi. The third line puts Anveshi in the menu of your computer.

## Windows

For Windows 10 and 11.

**1. Open the terminal.** Press the **Windows key**, type `powershell`, and press **Enter**. A window with text opens.

**2. Install Anveshi.** Copy this box. Click in the terminal window, press **Ctrl** and **V** together, then press **Enter**:

<!-- install: windows -->
```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
& "$HOME\.local\bin\uv.exe" tool install --force --upgrade --python 3.13 --with pip anveshi
& "$HOME\.local\bin\anveshi.exe" web --add-to-menu
```

If Windows asks about pasting more than one line, click **Paste anyway**. Wait until you see
`Anveshi is in the menu of applications now`. This can take some minutes. Then close the terminal.

**3. Open Anveshi.** Press the **Windows key**, type `anveshi`, and press **Enter**. A dark page opens in your internet
browser. A small window with text also appears in the bar at the bottom. Leave it there: it is Anveshi.

Go to [your first fund](#your-first-fund).

## macOS

For macOS 12 or newer, with an Apple or an Intel processor.

**1. Open the terminal.** Press **Command** and **Space** together, type `terminal`, and press **Return**. A window with
text opens.

**2. Install Anveshi.** Copy this box. Click in the terminal window, press **Command** and **V** together, then press
**Return**:

<!-- install: macos -->
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
~/.local/bin/uv tool install --force --upgrade --python 3.13 --with pip anveshi
~/.local/bin/anveshi web --add-to-menu
```

Wait until you see `Anveshi is in the menu of applications now`. This can take some minutes. Then close the terminal.

**3. Open Anveshi.** Press **Command** and **Space** together, type `anveshi`, and press **Return**. A dark page opens in
your internet browser.

Go to [your first fund](#your-first-fund).

## Linux

**1. Open the terminal.** On most computers, press **Ctrl**, **Alt** and **T** together. A window with text opens.

**2. Install Anveshi.** Copy this box. Click in the terminal window, press **Ctrl**, **Shift** and **V** together, then press
**Enter**:

<!-- install: linux -->
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
~/.local/bin/uv tool install --force --upgrade --python 3.13 --with pip anveshi
~/.local/bin/anveshi web --add-to-menu
```

Wait until you see `Anveshi is in the menu of applications now`. This can take some minutes. Then close the terminal.

If the terminal does not know `curl`, run `sudo apt install -y curl` first. It asks for the password of your computer. You
do not see anything while you type it. That is normal.

**3. Open Anveshi.** Press the **Windows key**, type `anveshi`, and click **Anveshi**. A dark page opens in your internet
browser. If you do not see it in the menu, log out of your computer, log in, and try again.

Go to [your first fund](#your-first-fund).

## Your first fund

**1.** Click **Add a fund**. Type a part of its name, for example `icici prudential multicap`, and click the right name in
the list. The first time, this can take a minute.

**2.** Add a second fund in the same way. The page then shows what is the same in both funds. An orange box is the pair
that you look at. Click another box to see another pair.

**3.** To stop, click **q: quit**, then **Stop**. If you only close the page, Anveshi stops by itself after 30 minutes.

Some fund houses do not give their file to programs. The page then shows you a link. Click it, download the file, and drop
the file on the page.

The [user guide](guide.md) shows what else you can do.

## Update

In the terminal, type `anveshi update`, and press **Enter**. It shows what is new, and asks before it installs. Press **Y**,
then **Enter**. If this does not work, do step 2 of the installation again.

`anveshi update --check` only looks. An update does not change your saved data.

## Remove

Copy the box for your computer into the terminal, and press **Enter**.

**Windows**

<!-- remove: windows -->
```powershell
& "$HOME\.local\bin\uv.exe" tool uninstall anveshi
Remove-Item "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Anveshi.lnk"
```

**macOS**

<!-- remove: macos -->
```bash
~/.local/bin/uv tool uninstall anveshi
rm -r ~/Applications/Anveshi.app
```

**Linux**

<!-- remove: linux -->
```bash
~/.local/bin/uv tool uninstall anveshi
rm ~/.local/share/applications/anveshi.desktop
```

The saved fund data is in the folder `.anveshi` in your home folder. If you do not need it any more, delete it too. If you
installed Anveshi on Linux before 28 December 2026, also delete the folder `anveshi-app`.

## Problems

| You see | Do this |
|---|---|
| The terminal does not know `anveshi` | Close the terminal, open it again, and try once more. If it still says this, do step 2 again. |
| Anveshi is not in the menu | Type `anveshi web --add-to-menu` in the terminal, and press **Enter**. |
| The page does not open | Type `anveshi web` in the terminal, and press **Enter**. It also shows the address of the page. |
| Nothing happens for a long time | Wait 2 minutes. To stop, press **Ctrl** and **C** together. This is safe. |
| `The tool did not get the file from …` | See [when a fund house does not give its file](data.md#when-a-fund-house-does-not-give-its-file). |
| `has a problem at this moment` | The website of the source has a fault. Try again tomorrow. |
| Something else | Type `anveshi doctor`, and press **Enter**. It looks for the problem and tells you what to do. |

Still no success? [Open an issue](https://github.com/pavankubair/anveshi/issues/new), and copy the text from the terminal
into it. Do not write passwords, folio numbers or your PAN: everyone can read that page.
