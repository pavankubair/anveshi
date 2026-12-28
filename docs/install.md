# Install Anveshi

Set aside about **10 minutes** and make sure you are connected to the **internet**. You need a computer: Anveshi does not
run on phones.

[Windows](#windows) | [macOS](#macos) | [Linux](#linux) | [Your first fund](#your-first-fund) | [Update](#update) |
[Remove](#remove) | [Problems](#problems)

## Before you start

You will copy a few lines from this page and paste them into the **terminal**: a window where you type instructions instead
of clicking. You only do this once, and you can [remove](#remove) everything again.

**To copy a grey box,** move the mouse over it. A small button with two squares appears on the right. Click it, and the
whole box is copied.

**What the lines do.** The first one installs [uv](https://docs.astral.sh/uv/), a free program that installs Python
programs. The second one uses uv to install Python and Anveshi. The third one adds Anveshi to your computer's menu.

## Windows

For Windows 10 and 11.

**1. Open the terminal.** Press the **Windows key**, type `powershell`, and press **Enter**. A window with text opens.

**2. Install Anveshi.** Copy this box. Click inside the terminal window, press **Ctrl** and **V** together, then press
**Enter**:

<!-- install: windows -->
```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
& "$HOME\.local\bin\uv.exe" tool install --force --upgrade --python 3.13 --with pip anveshi
& "$HOME\.local\bin\anveshi.exe" web --add-to-menu
```

If Windows warns you about pasting more than one line, click **Paste anyway**. Wait until you see
`Anveshi is in the menu of applications now`. This can take a few minutes. Then close the terminal.

**3. Open Anveshi.** Press the **Windows key**, type `anveshi`, and press **Enter**. A dark page opens in your browser. A
small window with text also appears in the bar at the bottom of the screen. Leave it open: it is Anveshi at work.

Next: [your first fund](#your-first-fund).

## macOS

For macOS 12 or newer, on Macs with an Apple or Intel processor.

**1. Open the terminal.** Press **Command** and **Space** together, type `terminal`, and press **Return**. A window with
text opens.

**2. Install Anveshi.** Copy this box. Click inside the terminal window, press **Command** and **V** together, then press
**Return**:

<!-- install: macos -->
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
~/.local/bin/uv tool install --force --upgrade --python 3.13 --with pip anveshi
~/.local/bin/anveshi web --add-to-menu
```

Wait until you see `Anveshi is in the menu of applications now`. This can take a few minutes. Then close the terminal.

**3. Open Anveshi.** Press **Command** and **Space** together, type `anveshi`, and press **Return**. A dark page opens in
your browser.

Next: [your first fund](#your-first-fund).

## Linux

**1. Open the terminal.** On most computers, press **Ctrl**, **Alt** and **T** together. A window with text opens.

**2. Install Anveshi.** Copy this box. Click inside the terminal window, press **Ctrl**, **Shift** and **V** together, then
press **Enter**:

<!-- install: linux -->
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
~/.local/bin/uv tool install --force --upgrade --python 3.13 --with pip anveshi
~/.local/bin/anveshi web --add-to-menu
```

Wait until you see `Anveshi is in the menu of applications now`. This can take a few minutes. Then close the terminal.

If the terminal says that it cannot find `curl`, run `sudo apt install -y curl` first. It asks for your computer's password.
Nothing appears on the screen while you type it, and that is normal.

**3. Open Anveshi.** Press the **Windows key**, type `anveshi`, and click **Anveshi**. A dark page opens in your browser. If
Anveshi is not in the menu, log out of your computer, log back in, and try again.

Next: [your first fund](#your-first-fund).

## Your first fund

**1. Add a fund.** Click **Add a fund**, type part of its name, for example `icici prudential multicap`, and click the right
one in the list. The first time, this can take a minute.

**2. Add a second fund** in the same way. The page now shows how much the two funds have in common. When you compare more
funds, the orange box marks the pair you are looking at. Click another box to see another pair.

**3. Stop Anveshi.** Click **q: quit**, then **Stop**. If you just close the page, Anveshi stops by itself after 30 minutes.

A few fund houses do not let programs download their files. For those, the page shows a button that opens the official
website. Download the file there, and Anveshi continues with it.

The page [Everyday use and examples](guide.md) shows what else you can do.

## Update

Type `anveshi update` in the terminal and press **Enter**. Anveshi shows what is new and asks before it installs anything.
Press **Y**, then **Enter**. If that does not work, repeat step 2 of the installation.

`anveshi update --check` only tells you if there is a new version. Updating does not change your saved data.

## Remove

Copy the box for your computer, paste it into the terminal, and press **Enter**.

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

Your saved fund data stays in the folder `.anveshi` in your home folder. Delete that folder too if you no longer need it. If
you installed Anveshi on Linux before version 0.19.0, also delete the folder `anveshi-app`.

## Problems

| What you see | What to do |
|---|---|
| The terminal does not recognise `anveshi` | Close the terminal, open it again, and try once more. If that does not help, repeat step 2. |
| Anveshi is not in the menu | Type `anveshi web --add-to-menu` in the terminal and press **Enter**. |
| The page does not open | Type `anveshi web` in the terminal and press **Enter**. It also shows the address of the page. |
| Nothing happens for a long time | Wait 2 minutes. To stop, press **Ctrl** and **C** together. This is safe. |
| `The tool did not get the file from …` | See [when a fund house does not give its file](data.md#when-a-fund-house-does-not-give-its-file). |
| `has a problem at this moment` | The source's website is having trouble. Try again tomorrow. |
| Something else | Type `anveshi doctor` and press **Enter**. It looks for the cause and tells you how to fix it. |

Still stuck? [Open an issue](https://github.com/pavankubair/anveshi/issues/new) and paste the text from the terminal. Never
include passwords, folio numbers or your PAN, because everyone can read that page.
