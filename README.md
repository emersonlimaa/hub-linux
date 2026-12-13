# MyLinux

**English** · [Português (Brasil)](README.pt-BR.md)

MyLinux is a desktop hub for Ubuntu with GNOME on Wayland. One window brings together the look of your desktop, what
the PC is doing, your smart home, your home-lab servers and downloads, your Claude Code sessions, and an Android app
that controls the PC from the couch.

It has three parts that work together:

- **The `mylinux` app and command** (Python, GTK 4, libadwaita): the window, the command line and a small background
  service.
- **A GNOME Shell extension** for everything that has to live inside the Shell: top-bar modules, dock folders, desktop
  widgets, rounded screen corners, live wallpapers, window placement and the shared clipboard.
- **An Android app** (Kotlin, Jetpack Compose) that talks to the PC over HTTPS on your local network, or over the USB
  cable.

> **Language:** the interface of the PC app, the Shell extension and the phone app is in Brazilian Portuguese, and the
> PC voice listener understands Portuguese. This documentation is in English and Portuguese. Labels are quoted as they
> appear in the app, with a translation when it helps.

![The Início screen](docs/images/home.png)

## What it does

A bar at the bottom of the window switches between seven areas and **Ajustes** (settings). Each area has a few sections
at the top. Press **Ctrl+K** anywhere to ask the PC for something.

### Início (Home)

One screen with the PC and your day: processor, NVIDIA GPU, memory and storage rings, uptime and the active routine,
the music that is playing, the air conditioner and the lights, servers that are up, your routines as one-click scenes,
today's tasks and active downloads. An alert card appears when a server goes down. Every card can be resized.

### PC

- **Monitor**: a system monitor with resources, hardware components, installed apps (deb, Snap, Flatpak) with
  uninstall, disk usage and a cleanup tab (trash, caches, old Snap versions, old logs, unused Flatpak runtimes, SSD
  TRIM).
- **Status**: the services you follow (start, stop, restart, read the journal), the computer at a glance, available
  updates and your addresses on the home network and on Tailscale.
- **Rotinas** (routines): one click opens a set of apps and sites, each window on the monitor and in the part of the
  screen you chose, and sets Do Not Disturb, the power profile, lights and the air conditioner. Stopping a routine puts
  those settings back.
- **Tela** (screen): top-bar style, rounded screen corners, clock options, window buttons, desktop icons, animations and
  text size.
- **Transferência** (clipboard): a clipboard history shared between the PC and the phone.

### Casa (smart home)

![Casa](docs/images/smarthome.png)

- **Aparelhos** (devices): lights, plugs, switches, fans and air conditioners from an Alexa account, Home Assistant,
  Philips Hue, Tuya / Smart Life (local) and simple webhook devices. Turn on and off, brightness, color, white
  temperature, target temperature and mode. The same devices are in the top bar, in routines, in "Pedir ao PC" and on
  the phone, which can also add connections (except the Alexa account, which can only be connected on the PC).
- **Alexa** ("PC na Alexa"): the PC becomes a set of Matter devices in the Alexa app, through a local bridge, so you can
  say "Alexa, desliga o Som do PC" (mute the PC) or start a routine by voice. No cloud skill is involved.

### Trabalho (work)

- **Hoje** (today): a to-do list built from your Claude Code sessions. A local model in Ollama reads each finished
  answer and extracts what is left to do: open a pull request, deploy, test, reply. It also lists projects with commits
  waiting to be pushed.
- **Sessões** (sessions): what each Claude Code session is doing, which ones are waiting for you, and a box to reply or
  redirect a session from the PC or the phone. Optionally, a lamp turns amber when a session needs you.

### Servidores (servers)

- **No ar** (up): your home lab in one list: other PCs running MyLinux (with lock, suspend, restart and shut down),
  machines you reach over SSH (load, memory, disk, uptime, Docker containers) and HTTP checks for web services.
- **Downloads**: qBittorrent, Transmission and aria2 on this PC or another one, with pause, resume and remove.

### Visual

![Temas](docs/images/themes.png)

- **Temas** (looks): ready-made looks that set colors, top bar, dock, widgets and wallpaper in one go, with "Voltar ao
  anterior" (undo). Save your own looks and share them as `.zip` files.
- **Cores** (colors): accent and background tint across GTK 4, GTK 3, GNOME Shell, icons, Flatpak apps and the
  terminal, either picked by hand, from a palette (Catppuccin, Dracula, Nord, Gruvbox and more) or taken from the
  wallpaper, Material You style.
- **Barra e dock** (bar and dock): top-bar modules (music with synced lyrics, resources, weather, network speed,
  caffeine, Claude usage, downloads, Steam games, today, smart home, phone battery) and folders of apps inside the dock.
- **Widgets**: clocks, world clocks, calendar, notes, tasks, timer, music, system, weather, user, photo in a shape and
  text, placed on each monitor.
- **Papéis** (wallpapers): your folder, Wallhaven and two curated collections, automatic rotation, an image framed in a
  shape, one wallpaper per monitor ("Por monitor") and live wallpapers ("Vivo": animated shaders, music-reactive
  shaders, videos, 3D photos).
- **Web apps**: turn a site into an app with its own window and icon.

### Acesso (access)

- **Celular** (phone): turn remote control on, pair phones and see the paired ones.
- **Pedir e voz** (ask and voice): type or say what you want, in Portuguese ("abre o YouTube", "muta o PC", "acende a
  luz da sala"), and the PC does it. Requests are understood by rules first, then by a local model in Ollama; Claude
  Code can be used for web searches. The PC microphone can listen for a wake word with Whisper running locally.
  Without Ollama or Claude Code, it still opens addresses (`youtube.com`) and apps by their exact name, controls the
  smart home and runs the fixed commands (mute, volume, music, lock, suspend, routines).

### The phone app

![The phone app](docs/images/phone-home.png)

The Android app mirrors the areas of the window: Início, PC, Casa, Trabalho, Servidores, Visual and Acesso. It also
offers a "Mandar ao PC" share target, Claude alerts as notifications, a full-screen clock and music screen ("Mesa"), and
an accessibility service ("Mãos do MyLinux") that lets the PC operate the phone over the USB cable. Phone automation
scripts use it: lists of steps (open an app, tap, type, wait, swipe, back, home) that you write in "Roteiros do celular"
on the PC's Celular page and run from there or with `mylinux phone scripts run`.

## How it helps day to day

- **Less hunting through settings**: the parts of GNOME people usually change with several tools (colors, top bar, dock,
  desktop icons, wallpapers per monitor) are in one window, and a look can be undone.
- **Start your work with one click**: a routine opens the editor, the terminal and the right sites on the right monitors
  and silences notifications until you stop it.
- **The house and the PC in the same place**: lights and the air conditioner from the top bar, from a routine, from a
  typed request or from the phone.
- **Keep an eye on things**: servers, services, downloads and updates without opening a terminal.
- **Phone and PC together**: copy on one, paste on the other; control music, volume and power from the couch; mirror the
  phone on a separate screen over USB.

## Requirements

- **Ubuntu 26.04 LTS** or another distribution with **GNOME Shell 50** on Wayland (the extension declares Shell 50). Some
  parts assume Ubuntu: the Yaru-based color themes, the Ubuntu Dock options, desktop icons and the update count.
- **Python 3.10 or newer** with PyGObject (GTK 4 and libadwaita), Pillow and cryptography, and **pipx**.

Optional, only for the features that use them:

| Feature | Needs |
|---|---|
| Alexa sign-in in a window | `gir1.2-webkit2-4.1` (otherwise the browser is used and you paste the final address) |
| Tuya / Smart Life devices | `pipx inject mylinux tinytuya` |
| PC in the Alexa app | Node.js 20 or newer with npm, and an Echo that supports Matter |
| Local AI (Pedir ao PC, Hoje) | [Ollama](https://ollama.com), on this PC or another one |
| Claude sessions, web searches, Claude usage | [Claude Code](https://docs.anthropic.com/en/docs/claude-code) |
| PC voice | `uv` (it installs Whisper into a private environment) and a microphone; with the NVIDIA driver installed, it runs on the GPU |
| 3D photos (live wallpaper) | `uv` (it installs PyTorch and the depth model into a private environment, several GB) |
| Phone over USB | `adb`, and `scrcpy` 3.0 or newer for mirroring |
| Video wallpapers | `mpv` (and `ffmpeg` for thumbnails) |
| Shell colors | The User Themes extension (`gnome-shell-extension-user-theme`) |
| Web apps | A Chromium-based browser (Chrome, Chromium, Brave, Edge, Vivaldi) |
| GPU ring on Início | `nvidia-smi` |
| Power profiles in routines | `power-profiles-daemon` |

## Downloads

Each version has a page under [Releases](https://github.com/emersonlimaa/hub-linux/releases) with the Android app
(`mylinux-<version>.apk`) and the Python packages (wheel and sdist). GitHub Actions also builds every push to `main` and
every pull request: open a run under [Actions](https://github.com/emersonlimaa/hub-linux/actions) and download its APK
and packages (kept for 30 days; you must be signed in to GitHub). On the PC, install from the cloned folder as shown
below, so the launchers, the Shell extension and the service come along. If Android refuses to install a newer APK
over an older one, the two were signed with different keys: uninstall the app first.

## Install

```bash
sudo apt install git pipx python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 python3-pil python3-cryptography
git clone https://github.com/emersonlimaa/hub-linux.git
cd hub-linux
tools/install-local.sh
```

`tools/install-local.sh` installs MyLinux with `pipx` (using the system PyGObject), adds the **MyLinux** and
**Celular** launchers and the icon, installs and enables the GNOME Shell extension, and turns on the background service
(`mylinux.service`, a systemd user unit) when a feature needs it. On a fresh system `pipx` warns that `~/.local/bin` is
not on your PATH: you can ignore it, because Ubuntu adds that folder to the PATH when you log in, so the `mylinux`
command works after the next step.

**Log out and log back in once** after the first install. GNOME Shell only loads a new extension when the session
starts. Later updates of the extension's code are swapped in while the session is running.

Then open **MyLinux** from the app grid, or run `mylinux`. `mylinux gui <page>` opens a page directly, for example
`mylinux gui smarthome`.

**Optional:** the Monitor page can remove packages, clean system caches and logs, run TRIM and read memory modules.
Those actions go through a small helper owned by root and a polkit action. From the folder you cloned, install them
with:

```bash
sudo tools/install-helper.sh
```

Without the helper, those buttons explain how to install it. Everything else works without root.

### Set it up with Claude Code

If you use [Claude Code](https://docs.anthropic.com/en/docs/claude-code), open it in a terminal and paste the prompt
below. It installs MyLinux with you and then helps you connect what you want, one step at a time, asking before any
command that needs `sudo`.

```text
Install and set up MyLinux (https://github.com/emersonlimaa/hub-linux) on this computer, step by step, with me.

1. Check that this computer runs GNOME on Wayland and tell me the GNOME Shell version. If it is not GNOME Shell 50,
   tell me what may not work before going on.
2. Install the requirements from the "Requirements" and "Install" sections of the README with apt. Show me the
   command and ask me before running anything with sudo.
3. Clone the repository into ~/hub-linux (or update it with git pull if it is already there) and run
   tools/install-local.sh. If something fails, read the error, explain it to me and fix it.
4. Tell me to log out and log back in once so GNOME loads the MyLinux extension, and wait until I say I am back.
5. Check that it works: run `mylinux status` and open MyLinux with `mylinux`.
6. Ask me which of these I want and set up only those, one at a time, following docs/en/integrations.md:
   smart home devices (Alexa account, Home Assistant, Philips Hue, Tuya / Smart Life, webhook), Ollama for
   "Pedir ao PC" and "Hoje", the Claude Code hook (`mylinux claude install-hook`), download managers
   (qBittorrent, Transmission, aria2), home-lab servers (another PC with MyLinux, SSH, web services), the optional
   Monitor helper (`sudo tools/install-helper.sh`) and pairing the Android app.
7. Never type my passwords or tokens for me and never change anything outside MyLinux without asking first.
   At the end, summarize what is installed and what is still optional.
```

### Update

```bash
git pull
tools/install-local.sh
```

Close the MyLinux window before updating, or reopen it afterwards, so it runs the new version. If you installed the
Monitor helper, run `sudo tools/install-helper.sh` again after each update so it matches the new version. You only
need to log out again if the extension's loader changed; MyLinux tells you when.

### Uninstall

First put back what you changed (Cores › "Restaurar", Temas › "Voltar ao anterior"), then, from the folder you cloned:

```bash
sudo tools/install-helper.sh --remove
mylinux service uninstall
gnome-extensions uninstall mylinux@emersonlimaa.github.io
pipx uninstall mylinux
rm ~/.local/share/applications/io.github.emersonlimaa.MyLinux*.desktop
rm ~/.local/share/icons/hicolor/*/apps/mylinux.png
rm -r ~/.config/mylinux ~/.local/share/mylinux ~/.cache/mylinux
dconf reset -f /org/gnome/shell/extensions/mylinux/
```

Dock folders, web apps and routine shortcuts are `.desktop` files starting with `mylinux-` in
`~/.local/share/applications`; delete them in the app before uninstalling, or remove those files.

## The Android app

### Build and install

A ready-made APK is on the [Releases](https://github.com/emersonlimaa/hub-linux/releases) page (see
[Downloads](#downloads)). To build it yourself, you need JDK 17 and the Android SDK (with platform 37), with
`ANDROID_HOME` set or `sdk.dir` in `android/local.properties`.

```bash
cd android
./gradlew :app:assembleRelease
adb install -r app/build/outputs/apk/release/app-release.apk
```

The app runs on Android 8.0 and newer. Without `~/.android/mylinux-signing.properties` (with `storeFile`,
`storePassword`, `keyAlias` and `keyPassword`), the release APK is signed with your local debug key, which is fine for
your own phone. The debug build (`./gradlew :app:assembleDebug`) has its own package id, ending in `.debug`, so it can
sit next to the release one. The USB features (Mesa, mirroring, the accessibility service, phone scripts) work with
either build and use the release one when both are installed.

### Pair the phone

1. On the PC, open **Acesso › Celular** and turn on **"Deixar o celular controlar este PC"**.
2. If the page shows a **Firewall** row, run the `ufw` command it gives you once (it opens TCP port 47380 to your local
   network only).
3. On the phone, pick the PC under **"PCs na rede"**, or type its address under **"Endereço do PC"**.
4. The PC shows a notification with a 6-digit code, valid for 3 minutes. Type it on the phone and check that the
   fingerprint shown on the phone matches **"Impressão digital"** on the PC page.

After that the phone reaches the PC by itself, even if the PC's address changes. With the phone on the USB cable,
`mylinux phone` also routes the app through the cable. See [Integrations › The phone](docs/en/integrations.md#the-phone).

## Privacy

MyLinux has no account and no telemetry. Settings and data stay in `~/.config/mylinux`, `~/.local/share/mylinux` and
`~/.cache/mylinux`. Passwords, tokens and keys you enter (smart-home connections, download managers, servers) are kept
in files only your user can read (mode 0600). For paired phones the PC keeps only a hash of each token.

The **clipboard history** (PC › Transferência) is off until you turn it on. When on, what you copy on the PC is kept in
`~/.local/share/mylinux/transfer`, up to 100 items, and shared only with your paired phones.

**Remote control** is off until you turn it on. When on, it listens on TCP port 47380 with TLS (a self-signed
certificate that the phone pins), announces itself on the local network with mDNS, and only answers paired phones.

**What reaches the internet, and when:**

| When | Where |
|---|---|
| Weather in the top bar, widgets and looks | Open-Meteo (no key) |
| Synced lyrics for the music playing | lrclib.net |
| Album covers | The image address the music player provides |
| "On-line" wallpapers tab | Wallhaven and GitHub (raw.githubusercontent.com) |
| Creating a web app | Google's favicon service, for the site's icon |
| Alexa account connection | Amazon, to sign in and to read and control your devices |
| Looking for a Hue bridge | Philips Hue discovery service, only if it is not found on the local network |
| Pedir ao PC with Claude, Claude sessions | Claude Code, with your own Claude login |
| Preparing the PC voice | `uv`'s downloads (Python 3.12 if missing, the Whisper package and, with an NVIDIA driver, the CUDA libraries from PyPI) and Hugging Face (the model), once |
| Preparing 3D photos | `uv`'s downloads (Python 3.12 if missing, PyTorch and Transformers from PyPI) and Hugging Face (the Depth Anything model), once |
| Preparing the Alexa bridge | The npm registry, once |

Home Assistant, Hue, Tuya, webhooks, Ollama, download managers and servers are reached only at the addresses you type,
usually on your own network. On the phone, **"Falar o pedido"** uses Android's own speech recognizer.

## Documentation

- [User guide](docs/en/user-guide.md): every area and page, with tips, and a section for people coming from Windows or
  macOS.
- [Integrations](docs/en/integrations.md): step by step for Alexa, Home Assistant, Hue, Tuya, webhooks, Claude Code,
  Ollama, voice, download managers, servers and the phone.
- [Architecture](docs/en/architecture.md): for contributors.

## License

[PolyForm Noncommercial 1.0.0](LICENSE). You may use, study, change and share MyLinux for any noncommercial
purpose: personal use, hobby projects, research, education, and charities or other noncommercial organizations.
Commercial use is not allowed: selling it, shipping it inside a paid product or service, or using it to make money.

The bundled Plus Jakarta Sans font keeps its own license (SIL Open Font License 1.1), and the Matter bridge's npm
dependencies keep theirs.
