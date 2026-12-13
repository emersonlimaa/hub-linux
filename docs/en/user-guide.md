# MyLinux user guide

[Português](../pt-BR/user-guide.md)

This guide walks through every area and page of MyLinux. The interface is in Brazilian Portuguese, so labels are quoted
as they appear in the app, with a translation. For accounts and devices that need connecting, see
[Integrations](integrations.md).

- [Getting around](#getting-around)
- [Início](#início-home)
- [PC](#pc): Monitor, Status, Rotinas, Tela, Transferência
- [Casa](#casa-smart-home): Aparelhos, Alexa
- [Trabalho](#trabalho-work): Hoje, Sessões
- [Servidores](#servidores-servers): No ar, Downloads
- [Visual](#visual): Temas, Cores, Barra e dock, Widgets, Papéis, Web apps
- [Acesso](#acesso-access): Celular, Pedir e voz
- [The phone app](#the-phone-app)
- [Command line](#command-line)
- [Coming from Windows or macOS](#coming-from-windows-or-macos)
- [Tips](#tips)

## Getting around

A floating bar at the bottom of the window lists the areas: **Início**, **PC**, **Casa**, **Trabalho**, **Servidores**,
**Visual** and **Acesso**, with **Ajustes** (settings) at its end. The Trabalho button shows how many Claude sessions are
waiting for you. When the window is narrower than 1120 pixels, only the current area keeps its name; the others show
just their icon.

The header shows the area's title and its sections as buttons, and on the right:

- the status chip ("O PC agora"), which opens the Status page;
- **"Pedir…"**, which opens the request box. **Ctrl+K** does the same from anywhere in the window.

**Ajustes** only changes the MyLinux window itself: **"Tema"** ("Do sistema", "Escuro", "Claro") and **"Cor de
destaque"**. It also has the button to resize the Início cards and the version number.

Pages that need the GNOME Shell extension show a banner when it is missing, off, or waiting for you to log out and back
in, with a button that fixes it ("Instalar", "Ligar", "Sair da sessão").

Some features keep working with the window closed: the background service (`mylinux.service`) starts by itself when a
feature needs it, such as the remote control, the Alexa bridge, wallpaper rotation, colors that follow the wallpaper,
or the Hoje list.

Every page can be opened directly with `mylinux gui <id>`:

| Area | Section | id |
|---|---|---|
| Início | | `home` |
| PC | Monitor, Status, Rotinas, Tela, Transferência | `monitor`, `status`, `routines`, `screen`, `transfer` |
| Casa | Aparelhos, Alexa | `smarthome`, `alexa_bridge` |
| Trabalho | Hoje, Sessões | `today`, `claude` |
| Servidores | No ar, Downloads | `servers`, `downloads` |
| Visual | Temas, Cores, Barra, Dock, Widgets, Galeria, Por monitor, Vivo, Web apps | `looks`, `theme`, `bar`, `dock`, `widgets`, `wallpapers`, `mural`, `aura`, `webapps` |
| Acesso | Celular, Pedir e voz | `remote`, `ask` |

## Início (home)

![Início](../images/home.png)

The first screen gathers what MyLinux already knows, in cards:

- **"Precisa de você"** (needs you): appears only when a server in Servidores is down, with **"Ver o servidor"**.
- The **request bar** ("Peça ao PC ou à casa…"), with a microphone button that turns on the PC voice listener.
- **PC**: rings for the processor, the NVIDIA GPU (when `nvidia-smi` is available), memory and storage, how long the PC
  has been on, the active routine, and buttons to lock, suspend, restart and shut down. Suspend, restart and shut down
  need a second click within a few seconds.
- **"Tocando no PC"** (playing on the PC): cover, previous, play or pause, next, mute and volume, for any player that
  supports MPRIS (Spotify, browsers, Rhythmbox…).
- **Smart home**: the air conditioner ("Ar") and each light. A click turns it on or off; the menu opens brightness
  and color. With no devices, the card shows **"Adicionar dispositivo"** (add device), or **"Abrir a Casa"** when a
  connection already exists.
- **"Servidores"**, **"Cenas"** (up to four routines, start and stop), **"Para hoje"** (the first tasks from Hoje) and
  **"Baixando"** (only while something downloads).

**Resizing cards:** click **"Editar"** in the header and choose **"Pequeno"**, **"Médio"**, **"Grande"** or
**"Inteiro"** on each card. **"Pronto"** finishes, **"Voltar ao padrão"** undoes everything. The alert and the request
bar always take the full width.

## PC

### Monitor

A system monitor in five tabs. **F5** or **Ctrl+R** refreshes.

- **"Recursos"** (resources): processor and each core, memory and swap, disks, network and system information. The list
  of processes using the most ("Quem está consumindo agora") lets you end your own programs.
- **"Componentes"** (hardware): the PC's parts, with a button to copy the whole list. Reading the memory modules asks
  for your password.
- **"Aplicativos"** (apps): everything installed, filtered by apps, all packages, Snap, Flatpak or system components,
  sorted by size or name, with uninstall. System parts cannot be removed.
- **"Disco"** (disk): what takes space in your home folder, in a disk or in a folder you choose.
- **"Limpeza"** (cleanup): trash, image thumbnails, app caches, downloaded installers, unused dependencies, old Snap
  versions, old system logs (keeps 200 MB), crash reports and unused Flatpak runtimes, each with its size. **"Otimizar o
  SSD agora"** runs TRIM.

Actions that change the system (removing packages, system cleanup, TRIM, memory modules, scanning system folders) ask
for your password through polkit and need the helper installed with `sudo tools/install-helper.sh`, from the folder
you cloned. Run it again after updating MyLinux; `sudo tools/install-helper.sh --remove` takes it out. Without the
helper, those buttons explain how to install it.

### Status

A live panel, refreshed every few seconds while you look at it:

- **"Agora"** (now): the active routine (with **"Parar"**), the state of the MyLinux extension and how many phones are
  paired.
- **"Serviços"** (services): the systemd services you follow, with their state and since when. Start, stop and restart
  them, open their web page when the description has an address, read the journal ("Ver registro"), or take them off
  the list. The **+** button adds user or system services; system services ask for your password. At first the list
  has the well-known services found on the PC (such as Docker, Ollama, Tailscale, SSH, Syncthing, Jellyfin).
- **"Computador"**: processor and temperature, memory, system disk, uptime with the power menu, and available updates
  with a shortcut to the Software Updater.
- **"Rede"** (network): internet connectivity and your addresses on the home network and on Tailscale, each with copy.

`mylinux status` prints the same summary in the terminal.

### Rotinas (routines)

A routine opens what you need for a moment and puts the PC back when you stop it. Start from a template ("Modo gamer",
"Cinema", "Dormir", "Trabalho", "Estudo") or from scratch ("Em branco").

Each routine has a name, an icon and a color, and a list of things to open:

- **"App"**: any installed app, optionally with a folder or file. For Cursor and VS Code there is **"Abrir o Claude
  junto"**.
- **"Sites no navegador"**: one site per line, in your default browser or a chosen one, in a browser profile (Chromium
  family) and optionally each site as an app window.
- **"Comando"**: a shell command.

For each item, **"Onde a janela fica"** picks the monitor and the part of the screen (full, halves, thirds, quarters).
MyLinux waits for the window and places it, which needs the Shell extension.

**"Ao começar"** (on start) can turn on Do Not Disturb and set the power profile. **"Luzes e ar"** sets lights (on, off,
brightness, color or white) and the air conditioner (on, temperature, mode). **"Atalho na grade de aplicativos"** adds
the routine to the app grid, with a right-click action to stop it.

**Stopping** a routine restores Do Not Disturb, the power profile and the lights and air conditioner it touched. It does
not close apps or windows. Starting another routine stops the active one first.

From the terminal: `mylinux routine list`, `mylinux routine start <id or name>`, `mylinux routine stop`.

### Tela (screen)

- **"Barra superior"** (top bar): style ("Padrão do Ubuntu", in the theme color, transparent, floating, or glass that
  blurs what is behind), background opacity, seconds, weekday and date in the clock, battery percentage and hot corner.
- **"Cantos da tela"**: rounded screen corners, their size, and hiding them in full screen.
- **"Janelas"** (windows): the layout of the window buttons, opening new windows in the center, animations.
- **"Área de trabalho"** (desktop, when Ubuntu's desktop icons are installed): icon size and showing the home folder,
  the trash and drives.
- **"Texto"**: text size.

### Transferência (clipboard)

Turn on **"Guardar o que eu copio no PC"** (it starts off) and everything you copy (text and images) goes into a list
shared with the paired phone. From the list you can copy an item again, delete it, or clear everything on both sides. Passwords copied
from password managers and files copied in Files are never stored. The list keeps up to 100 items. It needs the Shell
extension.

On the phone, the PC area has **"Mandar o que copiei"** and the option to send whatever you copy automatically.

## Casa (smart home)

### Aparelhos (devices)

![Casa](../images/smarthome.png)

The page lists your lights, plugs, switches, fans and air conditioners from every connection, lights first. For each
device you get what it supports: on and off, brightness, color (a palette or any color), white temperature, target
temperature and mode for air conditioners.

**"Conexões"** (connections) lists the accounts and devices connected to MyLinux. **"Adicionar dispositivo"** opens the
dialog to add one:

![Adicionar dispositivo](../images/add-device.png)

| Kind | What you need |
|---|---|
| **Conta Alexa** | Sign in to your Amazon account |
| **Home Assistant** | Its address and a long-lived access token |
| **Philips Hue** | The bridge's IP (on the PC there is a search button) and a press of the bridge's link button |
| **Tuya / Smart Life** | Device id, IP, local key and protocol version, one device at a time |
| **Webhook** | The addresses that turn a device on and off, and optionally one that reports its state |

Each connection can be removed; an Alexa account can also be signed out or signed in again. Step-by-step instructions
for each kind are in [Integrations](integrations.md#smart-home).

On the phone, Casa › "Conexões" › **"Adicionar"** opens the same **"Adicionar dispositivo"** sheet, with the kinds and
fields the PC offers, and each connection can be removed there too. The differences:

- The Alexa account cannot be added from the phone. Choosing it shows "Entre na conta Alexa pelo MyLinux no PC" (sign
  in to Alexa through MyLinux on the PC), because Amazon's sign-in page opens on the PC.
- Hue has no network search on the phone: type the bridge's IP.
- What you type is sent to the PC and saved only there. Passwords, tokens and keys are never sent back to the phone.

The same devices are available in:

- the **Casa** top-bar module (on, off, brightness, temperature and mode from the menu);
- **routines** ("Luzes e ar");
- **Pedir ao PC** ("acende a luz da sala", "deixa a luz do quarto em 30%", "põe o ar em 22 graus");
- the **phone app**;
- the terminal: `mylinux smarthome list`, `mylinux smarthome on "living room"`, `mylinux smarthome brightness
  "living room" 40`, `mylinux smarthome color "living room" blue`, `mylinux smarthome white "living room" warm_white`. A
  part of the name is enough.

### Alexa (PC na Alexa)

This page does the opposite of the previous one: it makes the PC appear as devices in the Alexa app, so an Echo can
control it. A small Matter bridge runs on the PC; no cloud skill is needed.

Turn on **"Deixar a Alexa controlar o PC"**. The first time, MyLinux prepares the bridge (it needs Node.js 20 or newer
and downloads about 150 MB from npm). Then pair it in the Alexa app with the QR code or the 11-digit code shown on the
page. Details in [Integrations › Alexa → PC](integrations.md#alexa--pc-matter-bridge).

Each command becomes a device in Alexa:

| Command | You say |
|---|---|
| "Som do PC" (always there) | "Alexa, desliga o Som do PC" (mute) |
| Volume | "Alexa, coloca o Volume do PC em 30%" |
| Music | "Alexa, liga a Música do PC" (play or pause) |
| A routine | "Alexa, liga o Modo gamer" / "desliga" stops it |
| Open an app or a site, lock the screen, suspend, a typed request | "Alexa, liga o \<name\>" |

**"Novo comando"** adds commands: a routine, an app, a site, a "Pedir ao PC" request, volume, music, lock or suspend.
Alexa only understands on, off and percentages, which is why each command has its own name. For other phrasings, create
an Alexa routine that turns on one of these devices.

## Trabalho (work)

### Hoje (today)

![Hoje](../images/today.png)

Hoje turns your Claude Code sessions into a to-do list. Every two minutes, the background service reads the latest
answers in the project folders you chose and sends each finished answer to a local model in Ollama, which writes down
what is still left: open the pull request, merge, deploy, test the new version, publish, reply to a question. Things
that depend on someone else go under "Esperando outra pessoa".

The page shows:

- **"Esperando você"**: questions a session left for you.
- **"Esperando o seu ok"**: projects with local commits that were not pushed yet.
- the tasks by project, new today, and what was solved or done today.

Each task can be marked **"Feita"** (done), dismissed, or copied as a command when it is one. Use **"Ler as conversas
agora"** to read right away.

In **"Ajustes"** choose the project folders, the Ollama address and model (with **"Testar"**), and words to hide from
the list, the top bar and the phone. See [Integrations › Ollama](integrations.md#ollama).

When Ollama does not answer at **"Endereço do Ollama"** (or is not installed on this PC), the top of the page and the
**"Para hoje"** card on Início say that the to-do list needs it: install Ollama or point the address to another PC.
Commits waiting for a push still show up.

Also in the **Hoje** top-bar module and on the phone. From the terminal: `mylinux today`, `mylinux today collect`,
`mylinux today done <id>`.

### Sessões (Claude sessions)

![Sessões](../images/claude.png)

Lists your Claude Code sessions: **"Esperando você"** (waiting for you), **"Trabalhando agora"** (working) and
**"Rodadas que terminaram"** (finished headless `claude -p` runs, kept for 24 hours). Open one to read the conversation
and:

- **"Responder"** (Ctrl+Enter) sends a message that the session receives at its next step;
- **"Mandar seguir para outra coisa"** asks it to drop what it is doing and move on to your message.

If a window was left idle, MyLinux can wake it up to deliver your message, and finished headless runs can be resumed.
This needs the MyLinux hook in Claude Code: `mylinux claude install-hook`.

**"Avisos"** (alerts) turns on an amber light: the colored lamps you choose in Casa turn amber while a session waits for
your permission or answer, and go back to how they were afterwards. **"Testar a luz"** tries it for 4 seconds. The
phone app can also show a notification. Setup in [Integrations › Claude Code](integrations.md#claude-code).

## Servidores (servers)

### No ar (up)

![Servidores](../images/servers.png)

Your home lab in one list, refreshed every 30 seconds. **"Adicionar servidor"** offers three kinds:

- **"PC com MyLinux"**: another PC running MyLinux with remote control on, paired with a 6-digit code like a phone.
  Shows processor, memory, disk, load and uptime, and can lock, suspend, restart or shut it down (with confirmation).
- **"Servidor SSH"**: any machine you reach with an SSH key. Shows load, memory, disk, uptime and Docker containers.
- **"Site ou serviço web"**: an HTTP or HTTPS address and the status code that means "up".

Click a server for details. **"Remover servidor"** only removes it from the list. When a server goes down, Início
shows the "Precisa de você" card. Setup in [Integrations › Home-lab servers](integrations.md#home-lab-servers).

### Downloads

![Downloads](../images/downloads.png)

Shows the downloads of **qBittorrent**, **Transmission** and **aria2**, on this PC or another one on your network:
**"Baixando"**, **"Na fila"** and **"Terminados"**, with progress, speed and time left. Each item can be paused,
resumed or taken off the list (the files stay). **"Abrir a pasta"** works when the folder is on this PC.

**"Adicionar gerenciador"** connects a program; see [Integrations › Download managers](integrations.md#download-managers).
The **Downloads** top-bar module shows the count and speed and hides when nothing is downloading.

## Visual

### Temas (looks)

![Temas](../images/themes.png)

A look sets several things at once. Open one to choose what to apply: **"Cores"**, **"Barra superior e janelas"**,
**"Dock"**, **"Widgets"** and **"Papel de parede"** (looks with a weather widget also ask for the city).

- **"Temas prontos"**: Mac, Oceano, Material, Meia-noite and Estúdio, and **"Padrão do Ubuntu"** to go back to stock.
  Looks draw their own wallpaper; nothing is copied from other systems.
- **"Voltar ao anterior"** undoes the last look: MyLinux saves the colors, bar, dock, windows, corners, widgets and
  wallpaper before applying.
- **"Seus temas"**: **"Salvar o visual atual"** keeps your current setup as a look, including the exact widget
  positions and per-monitor wallpapers. Your looks can be exported to a `.zip` and imported on another PC.

### Cores (colors)

Pick the colors and click **"Aplicar"**. **"Restaurar"** goes back to the Ubuntu default.

- **"Paletas prontas"**: Ubuntu, Uva, Oceano, Meia-noite, Floresta, Menta, Âmbar, Vinho, Rosa, Grafite, Catppuccin,
  Dracula, Everforest, Gruvbox, Nord, One Dark, Rosé Pine and Tokyo Night.
- **"Cores do papel de parede"**: with **"Seguir o papel de parede"**, colors come from the wallpaper and follow every
  change, like Material You. **"Estilo das cores"** picks the scheme (Automático, Tonal, Vibrante, Expressivo, Fiel à
  imagem, Conteúdo, Salada de frutas, Arco-íris, Neutro, Monocromático) and **"Cor de partida"** one of the image's main
  colors.
- **"Cores"**: accent color, background tint and tint strength, and dark mode.
- **"Onde aplicar"**: GTK 4 and libadwaita apps, GTK 3 apps, GNOME Shell (needs the User Themes extension), icons and
  the system accent, Flatpak apps and the terminal (Ptyxis).

GTK 4 apps pick up the new colors when reopened; GTK 3, the Shell and icons change right away. Light and dark mode both
get their own version, and the background service switches when the mode changes.

From the terminal: `mylinux theme presets`, `mylinux theme apply --preset nord`, `mylinux theme apply --accent
'#2ec27e' --tone '#2190a4' --amount 20`, `mylinux theme apply --wallpaper --variant vibrant`, `mylinux theme reset`.

### Barra e dock (bar and dock)

**"Barra"** (top bar): turn modules on, choose where they sit (left, center next to the clock, right) and their order.

| Module | Shows |
|---|---|
| "Música" | The song playing, with synced lyrics in the bar or in the menu |
| "Recursos" | Processor, memory and processor temperature |
| "Clima" | Temperature now and the forecast in the menu |
| "Rede" | Download and upload speed |
| "Cafeína" | One click keeps the screen on and the PC awake |
| "Uso do Claude" | Claude Code tokens in the current 5-hour window, optionally as a percentage of a limit you set |
| "Downloads" | How many downloads are running and the speed |
| "Jogos" | The Steam game that is open and Steam downloads; recent games in the menu |
| "Hoje" | The Hoje count; the menu lists tasks and marks them done |
| "Casa" | Lights, plugs and the air conditioner, controlled from the menu |
| "Celular" | The battery of the phone on the USB cable; volume, music, brightness, Do Not Disturb, Wi-Fi, Bluetooth and mirroring in the menu |

**"Dock"**:

- **"Pastas"** (folders): put apps into a folder that sits in the dock. Clicking it opens a menu with the apps. Choose
  whether the apps leave the dock when they go into the folder.
- **"Aparência"** (appearance, with the Ubuntu Dock): position, icon size, when it shows, full edge, background and
  opacity, click behavior, trash and drives in the dock, the apps button at the start, dock on all screens.

### Widgets

Add widgets with **+**: **"Relógio"** (clock), **"Relógios do mundo"**, **"Calendário"**, **"Nota"**, **"Tarefas"**,
**"Cronômetro"** (pomodoro, stopwatch or countdown), **"Música"** (with lyrics), **"Sistema"**, **"Clima"**,
**"Usuário"**, **"Foto"** (in a shape: circle, flower, heart and more) and **"Texto"**.

Place them on a map of your screens or with the quick-position arrows, choose a style ("Cores do tema", dark, light,
glass or content only) and a size. With **"Travar no lugar"** off you can also drag them on the desktop itself. Tasks
are the same list as the phone's "Tarefas".

### Papéis (wallpapers)

![Papéis de parede](../images/wallpapers.png)

**"Galeria"** has four tabs:

- **"Meus"** (mine): the images in your wallpaper folder (by default a "Papéis de parede" folder inside Pictures). One
  click sets it on every screen.
- **"On-line"**: Wallhaven (popular, random, newest or a search in English; safe-for-work only) and two curated
  collections from GitHub. Clicking downloads the image into your folder and applies it.
- **"Automático"**: change the wallpaper every N minutes, in random or name order.
- **"Com forma"** (shaped): an image cut into a shape, centered on a color taken from it.

**"Por monitor"** (per monitor): click each screen on the map and choose its image; MyLinux composes them into one
spanned wallpaper. **"Refazer ao mudar o arranjo de telas"** rebuilds it when you plug or move monitors. From the
terminal: `mylinux mural status`, `mylinux mural set DP-1 ~/Pictures/a.jpg`, `mylinux mural apply`.

**"Vivo"** (live wallpaper), drawn by the Shell extension:

- **"Animados"**: shaders that follow the mouse (Aurora, Horizonte, Partículas, Céu do dia, Ondas).
- **"Música"**: shaders that react to the sound playing (Aurora sonora, Pulso). GNOME shows the recording icon while it
  listens.
- **"Vídeos"**: your videos, played by `mpv`.
- **"Fotos em 3D"**: a photo with depth that moves with the mouse. The depth comes from the Depth Anything V2 Small
  model, run on this PC (on the GPU when PyTorch can use it, otherwise on the processor). The first time, **"Preparar"**
  (or `mylinux aura prepare`) creates a private Python environment in `~/.local/share/mylinux/aura/venv` with PyTorch
  and Transformers and downloads the model: a large download, several GB, that needs `uv`. After that it works
  offline.
- **"Ajustes"**: frames per second, mouse strength, and pausing with a maximized window or a Steam game.

**"Parar"** goes back to the normal wallpaper. From the terminal: `mylinux aura list`, `mylinux aura use <id>`,
`mylinux aura stop`, `mylinux aura prepare`, `mylinux aura photo3d <photo> --use`, `mylinux aura video <file>`.

### Web apps

Give a name and an address, pick a browser and click **"Criar web app"**. The site gets its own launcher, window and
icon (the site's favicon, or its initial). Supported browsers: Chrome, Chromium, Brave, Edge and Vivaldi, and the
Flatpak versions of Chrome, Chromium, Brave and Edge. Firefox has no app mode, so it is not offered.

## Acesso (access)

### Celular (phone)

This page (titled "Controle remoto") turns remote control on and lists the paired phones:

- **"Deixar o celular controlar este PC"**: the switch.
- **"Endereço na rede"** and **"Impressão digital"**: the address and fingerprint the phone will show when pairing.
- **"Pedido de pareamento"**: the code for a phone that is pairing now.
- **"Firewall"**: when `ufw` is on, the command that opens the port to your local network, with a copy button.
- **"Aparelhos pareados"**: each phone with when it was last seen, and **"Esquecer"** to unpair it.

**"Roteiros do celular"** (phone scripts): short automation scripts that the PC runs on the phone on the USB cable,
through the "Mãos do MyLinux" accessibility service. MyLinux ships none; the empty list suggests an example such as
opening the camera app and taking a photo.

- **"Novo roteiro"** opens a form: **"Nome"** and the **"Passos"**, which run in order. **"Adicionar passo"** offers
  **"Abrir app"** (by package name, such as `com.android.camera`), **"Tocar"** (a text on the screen, an accessibility
  description or an element id, and which one when several match), **"Digitar texto"** (into the focused field),
  **"Esperar"** (0.1 to 60 seconds), **"Esperar aparecer"** (until a text shows up, for at most 1 to 60 seconds),
  **"Deslizar"** (up, down, left or right), **"Voltar"** and **"Tela inicial"**. Each step can be moved up or down,
  edited (click it) or removed. A script has 1 to 100 steps.
- Each script in the list shows its number of steps, with **"Rodar"**, edit and delete buttons. While it runs, the row
  shows the current step and a **"Parar"** button; at the end a message says it finished, or at which step it stopped
  and why.
- Before running, MyLinux checks that a phone is on the cable, that the MyLinux app is installed and that "Mãos do
  MyLinux" answers, and says which one is missing. Only one script runs at a time.

From the terminal: `mylinux phone scripts`. See
[Integrations › Phone automation scripts](integrations.md#phone-automation-scripts).

### Pedir e voz (ask and voice)

Type what you want in **"O que fazer no PC?"** (or press Ctrl+K anywhere):

- "abre o YouTube", "abre o Spotify", a site address or an app name;
- "muta o PC", "volume em 30", "próxima música", "bloqueia a tela", "suspende";
- "começa a rotina Modo gamer", "para a rotina";
- "acende a luz da sala", "deixa a luz do quarto em 20%", "põe o ar em 23 graus".

How a request is understood:

1. Smart-home phrases go straight to Casa.
2. An address, a domain or an exact app name opens right away.
3. With **"IA do PC"** on, fixed rules handle the common commands and a local model in Ollama handles the rest. If a
   request needs a web search (for example, finding a channel's live stream), it goes to Claude Code when **"Pesquisar
   na internet pelo Claude"** is on.
4. With "IA do PC" off, Claude Code understands the request and can only open apps and sites.

Without Ollama and without Claude Code, steps 1 and 2 and the fixed commands (mute, volume, music, lock, suspend,
routines) still work: type `youtube.com` instead of "abre o YouTube". When Ollama is not installed, the answer and the
"Modelo" row say so.

**"Pedidos"** keeps the recent requests, from the PC and from the phone.

**"Voz"** (voice): **"Preparar"** installs Whisper into a private environment (once); on a PC with the NVIDIA driver it
also installs the CUDA libraries that let Whisper use the GPU. Then **"Ouvir o microfone do PC"** listens all the time
and turns into a request whatever starts with the wake word set in **"Nome da chamada"**: "PC" unless you change it.
Saying only the name waits a few seconds for the request. "Para de ouvir" turns it off. **"Reconhecimento"** chooses
the precise model (`large-v3-turbo`, best with a GPU) or the light one (`small`). The voice listener understands
Portuguese. Details in [Integrations › Whisper voice](integrations.md#whisper-voice).

## The phone app

![The phone app: home](../images/phone-home.png)

The app follows the same areas as the window:

- **Início**: request bar, PC usage and power (suspend, restart, shut down, lock), the music playing with lyrics and
  volume, air conditioner, lights, servers, scenes and today's tasks. Cards can be resized.
- **PC**: "Agora" (sound, processor, services, power), "Rotinas" (start, stop, create from a template, edit) and
  "Arquivos" (the shared clipboard and sending what you copied).
- **Casa**: scenes and devices, and adding or removing connections.
- **Trabalho**: Hoje, Claude sessions with replies, and the desktop task list.
- **Servidores**: servers and downloads.
- **Visual**: looks, colors and wallpapers, including sending a photo from the phone as the PC wallpaper.
- **Acesso**: "Avisos do Claude" (notifications when a session waits for you), "Mandar ao PC" (share from any app),
  sending what you copy automatically, "Mesa", "Mãos do MyLinux", and the paired PC with "Desparear este PC".

![The phone app: Casa](../images/phone-smarthome.png)

The search button opens "Pedir": type, or tap **"Falar o pedido"** to use the phone's speech recognition, or turn the
PC microphone on and off.

**Mesa** is a full-screen clock with the music controls (of the PC or of the phone), which keeps the screen on. It is
meant for a phone resting on the desk next to the PC.

The phone cannot turn the PC on again after shutting it down.

## Command line

`mylinux` without arguments opens the window. The main commands:

| Command | Does |
|---|---|
| `mylinux gui [page]` | Opens the window, optionally on a page |
| `mylinux status` | Services, computer, network and active routine |
| `mylinux theme status\|presets\|apply\|reset` | System colors |
| `mylinux mural status\|set\|clear\|apply\|auto` | Wallpaper per monitor |
| `mylinux aura list\|use\|stop\|state\|prepare\|photo3d\|video` | Live wallpaper |
| `mylinux routine list\|start\|stop` | Routines |
| `mylinux smarthome list\|on\|off\|toggle\|brightness\|color\|white` | Smart-home devices |
| `mylinux smarthome sign-in\|sign-out` | Alexa account |
| `mylinux alexa status\|on\|off\|prepare\|forget\|commands\|add\|remove` | The PC in the Alexa app |
| `mylinux ask <text>` | A request, as if typed in Pedir ao PC |
| `mylinux ai status\|on\|off\|model\|search\|parse` | The local AI for requests |
| `mylinux voice status\|on\|off\|prepare\|name\|model` | The PC voice listener |
| `mylinux today [list\|collect\|done\|dismiss\|reopen]` | The Hoje list |
| `mylinux claude status\|install-hook\|remove-hook\|alerts\|test-light` | Claude Code sessions and hook |
| `mylinux remote status\|on\|off` | Remote control |
| `mylinux phone [open]` | Phone on USB: cable link, Mesa and mirroring |
| `mylinux phone scripts [list]\|show\|run\|delete\|import\|export` | Phone automation scripts |
| `mylinux shell status\|install` | The GNOME Shell extension |
| `mylinux service status\|sync\|uninstall` | The background service |

`mylinux <command> --help` shows the options. Help texts are in Portuguese.

## Coming from Windows or macOS

| You are used to | In MyLinux |
|---|---|
| Task Manager / Activity Monitor | PC › Monitor › "Recursos" |
| Apps & features / dragging an app to the Trash | PC › Monitor › "Aplicativos" |
| Disk Cleanup, Storage Sense / Storage settings | PC › Monitor › "Disco" and "Limpeza" |
| Services console | PC › Status › "Serviços" |
| Personalization, accent color / Appearance | Visual › Cores, Visual › Temas |
| A macOS-like desktop | Visual › Temas › "Mac": transparent bar, glass dock, buttons on the left |
| Widgets / Notification Center widgets | Visual › Widgets, on the desktop |
| Folders and stacks in the taskbar or Dock | Visual › Dock › "Pastas" |
| Different wallpaper per monitor | Visual › Papéis › "Por monitor" |
| Installing a site as an app | Visual › Web apps |
| Snap layouts, a workspace you restore | PC › Rotinas, with "Onde a janela fica" |
| Phone Link / Continuity, Universal Clipboard | The phone app, PC › Transferência |
| Searching for anything with a shortcut | Ctrl+K, "Pedir ao PC" |
| Google Home or the Alexa app on the computer | Casa |

Some differences worth knowing on GNOME:

- Apps start from the app grid (the **Super** key) rather than from desktop shortcuts. PC › Tela › "Área de
  trabalho" chooses whether the home folder, the trash and drives appear on the desktop.
- On Wayland, apps cannot move other apps' windows. That is why window placement in routines goes through the MyLinux
  Shell extension.
- Shell extensions load when you log in, so the first install needs one log out.

## Tips

- **Undo is always one click away**: Temas › "Voltar ao anterior" and Cores › "Restaurar".
- **Save before experimenting**: Temas › "Salvar o visual atual" keeps your setup, widgets positions included.
- **One routine per moment**: a "Cinema" routine can dim the lights, set the air conditioner and open the media app;
  "Dormir" can turn everything off and set power saving.
- **Make a routine a launcher**: "Atalho na grade de aplicativos", then pin it to the dock.
- **Keep secrets out of Hoje**: Hoje › "Ajustes" › "Esconder" hides words from the list, the bar and the phone.
- **Server down?** Início shows it first; the details panel has the address and, for MyLinux PCs, the power actions.
- **Firewall on?** The Celular and Alexa pages show the exact `ufw` command to copy.
- **Logs**: the window writes warnings to `~/.cache/mylinux/window.log`; the service's log is in
  `journalctl --user -u mylinux.service`.
