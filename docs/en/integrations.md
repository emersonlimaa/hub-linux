# Integrations

[Português](../pt-BR/integrations.md)

Everything in MyLinux that needs connecting to an account, a device, another program or another machine, step by step.
Labels are quoted as they appear in the (Portuguese) interface.

- [Smart home](#smart-home)
  - [Alexa account](#alexa-account)
  - [Home Assistant](#home-assistant)
  - [Philips Hue](#philips-hue)
  - [Tuya / Smart Life](#tuya--smart-life)
  - [Webhook devices](#webhook-devices)
- [Alexa → PC (Matter bridge)](#alexa--pc-matter-bridge)
- [Claude Code](#claude-code)
- [Ollama](#ollama)
- [Whisper voice](#whisper-voice)
- [Download managers](#download-managers)
- [Home-lab servers](#home-lab-servers)
- [The phone](#the-phone)

## Smart home

Smart-home connections are added in **Casa › Aparelhos › "Conexões" › "Adicionar dispositivo"**. Pick the kind, fill in
the form and click **"Conectar"**. MyLinux talks to the device or service before saving the connection (for webhooks,
only when there is a state address), so a wrong address or key shows an error right away.

![Adicionar dispositivo](../images/add-device.png)

You can add as many connections as you like, of any kind. Their devices show up together in Casa, in the **Casa**
top-bar module, in routines, in Pedir ao PC, in the phone app and in `mylinux smarthome`.

The phone app has the same **"Adicionar dispositivo"** sheet (Casa › "Conexões" › "Adicionar"), with the kinds and
fields the PC offers, and lists the connections so you can remove them. The exceptions:

- **Alexa account**: the sign-in opens Amazon's page on the PC, so the phone only says "Entre na conta Alexa pelo
  MyLinux no PC" (sign in to Alexa through MyLinux on the PC).
- **Philips Hue**: there is no network search on the phone; type the bridge's IP.

The phone sends what you type to the PC, which tests and saves the connection. Passwords, tokens and keys stay on the
PC and are never sent to the phone.

Connections are saved in `~/.config/mylinux/smarthome/providers.json`, a file only your user can read. It holds the
tokens and keys you enter, in plain text, so treat it like a password file.

### Alexa account

Reads and controls the devices of your Amazon Alexa account: lights, plugs, air conditioners and others that turn on
and off (with brightness, color, white, temperature and mode when the device has them).

1. In **"Adicionar dispositivo"**, choose **"Conta Alexa"** and click **"Entrar"**.
2. A window opens with Amazon's sign-in page. Sign in as usual, including the verification code if Amazon asks for one.
   Your password and code go only to Amazon.
3. When the window closes, MyLinux is registered as a device of your account (it appears as "MyLinux" in your Amazon
   devices) and your devices are listed. Your account's country is detected automatically.

The sign-in window needs WebKitGTK (`sudo apt install gir1.2-webkit2-4.1`). Without it, MyLinux opens the page in your
browser instead: sign in, and at the end Amazon shows a blank page. Copy that page's address (it contains
`/ap/maplanding`) and paste it in the field that appears in the dialog. The same flow works in the terminal with
`mylinux smarthome sign-in`.

If Amazon stops accepting the saved access (you changed the password or removed the device), the connection shows
**"Conta Alexa: entre de novo"** with **"Entrar de novo"**. **"Sair"** (or `mylinux smarthome sign-out`) forgets the
access on this PC; to revoke it completely, also remove "MyLinux" from your devices on Amazon's website.

> This connection uses the same web service as the Alexa app, which Amazon does not document for third parties. If
> Amazon changes it, the connection may stop working until MyLinux is updated.

### Home Assistant

Brings in the `light`, `switch`, `input_boolean`, `fan` and `climate` entities of your Home Assistant.

1. In Home Assistant, open your **profile** (click your name at the bottom of the sidebar), go to the **Security** tab
   and, under **Long-lived access tokens**, click **Create token**. Give it a name such as "MyLinux" and copy the token;
   Home Assistant shows it only once.
2. In MyLinux, choose **"Home Assistant"** and fill in:
   - **"Endereço"** (address): for example `http://homeassistant.local:8123`, or your Home Assistant's IP and port.
   - **"Token de acesso"**: the token you copied.
3. Click **"Conectar"**.

To hide entities from MyLinux, remove them from Home Assistant or revoke the token and create a new one for a different
user.

### Philips Hue

Brings in the lights and smart plugs of a Hue bridge (on, off, brightness, color and white for lights that support
them).

1. Choose **"Philips Hue"**.
2. In **"IP da ponte"**, type the bridge's IP or click the search button (**"Procurar na rede"**). The search uses mDNS
   (`avahi-browse`, from the `avahi-utils` package) and, if nothing is found, the Philips Hue discovery service on the
   internet. The search is only on the PC; on the phone, type the IP.
3. **Press the round link button on top of the bridge**, then click **"Conectar"** within about 30 seconds.

If you click before pressing the button, MyLinux says "Aperte o botão da ponte Hue e tente de novo" (press the button
and try again). If the bridge is reset later and forgets MyLinux, remove the connection and add it again.

### Tuya / Smart Life

Controls Tuya-based lamps and plugs (sold under many brands and used with the Smart Life or Tuya Smart apps) directly on
your local network, without going through the cloud. Each device is added on its own.

**1. Install the optional library** into MyLinux's environment:

```bash
pipx inject mylinux tinytuya
```

Without it, the form says it needs `tinytuya`.

**2. Get the device id and local key.** Tuya devices encrypt local traffic with a per-device "local key" that only Tuya's
cloud knows. The usual way to get it is the [tinytuya](https://github.com/jasonacox/tinytuya) wizard, once:

1. Create a free account on the [Tuya IoT Platform](https://iot.tuya.com), create a cloud project for your region and,
   in it, link your Smart Life / Tuya Smart app account (scan the QR code with the app).
2. Copy the project's **Access ID** and **Access Secret**.
3. On the PC, in any Python environment with tinytuya (for example a virtual environment created just for this), run
   `python -m tinytuya wizard` and answer with the Access ID, the secret and your region. It writes a `devices.json`
   file with each device's `id` and `key` (the local key).
4. `python -m tinytuya scan` lists the devices on your network with their IP address and protocol version.

The local key changes if you remove the device from the app and pair it again; if a device stops answering after that,
run the wizard again.

**3. Add the device in MyLinux.** Choose **"Tuya / Smart Life"** and fill in:

| Field | What to put |
|---|---|
| "Nome" | The name you want, such as "Luz da sala" |
| "ID do dispositivo" | The device `id` |
| "IP do dispositivo" | Its IP on your network. Give it a fixed address in your router so it does not change |
| "Chave local" | The `key` (local key) |
| "Versão do protocolo" | 3.3, 3.4 or 3.5, as shown by the scan |
| "Tipo" | "Lâmpada" (lamp) or "Tomada" (plug) |

For lamps, MyLinux reads the device when connecting and turns on brightness, color and white only if the lamp has them.

### Webhook devices

For anything that turns on and off by opening an address: Shelly, Tasmota and ESPHome devices, a script on a Raspberry
Pi, a home-made relay, a Node-RED flow.

| Field | What to put |
|---|---|
| "Nome" | The device name |
| "Tipo" | "Lâmpada", "Tomada", "Interruptor", "Ventilador" or "Outro" |
| "Endereço para ligar" | The address that turns it on |
| "Endereço para desligar" | The address that turns it off |
| "Método" | `GET` or `POST` |
| "Corpo do pedido (só POST)" | Optional body for POST. If it is valid JSON it is sent as `application/json`, otherwise as plain text |
| "Endereço do estado" (optional) | An address that reports whether it is on |
| "Chave do estado no JSON" (optional) | The key in that answer that holds the state |

The state address may answer with JSON or plain text. With a key, MyLinux reads that key of a JSON object; without one,
it reads the whole answer. `true`, any non-zero number and the texts `on`, `true`, `1` and `yes` (in any case) mean on.
Without a state address, MyLinux shows the last state it set.

Test the addresses with `curl` first; if they work there, they work in MyLinux. Some common devices (check your
device's documentation, firmware versions differ):

**Shelly (first generation), relay 0:**

```bash
curl "http://shelly-plug.local/relay/0?turn=on"
curl "http://shelly-plug.local/relay/0?turn=off"
curl "http://shelly-plug.local/relay/0"          # {"ison": true, ...}
```

Method `GET`, state address `http://shelly-plug.local/relay/0`, state key `ison`.

**Tasmota:**

```bash
curl "http://tasmota-lamp.local/cm?cmnd=Power%20On"
curl "http://tasmota-lamp.local/cm?cmnd=Power%20Off"
curl "http://tasmota-lamp.local/cm?cmnd=Power"     # {"POWER": "ON"}
```

Method `GET`, state address `http://tasmota-lamp.local/cm?cmnd=Power`, state key `POWER`.

**ESPHome with the web server component, a switch with id `relay`:**

```bash
curl -X POST "http://esphome-device.local/switch/relay/turn_on"
curl -X POST "http://esphome-device.local/switch/relay/turn_off"
curl "http://esphome-device.local/switch/relay"   # {"id": "switch-relay", "value": true, "state": "ON"}
```

Method `POST` with an empty body, state address `http://esphome-device.local/switch/relay`, state key `value`.

**Your own endpoint with a JSON body:**

```bash
curl -X POST -H "Content-Type: application/json" -d '{"on": true}' "http://raspberrypi.local:8000/fan"
```

Method `POST`, body `{"on": true}` for the "on" address. Since the body is the same for both addresses, use two
different paths (for example `/fan/on` and `/fan/off`) when your endpoint needs to tell them apart.

## Alexa → PC (Matter bridge)

Casa › **Alexa** makes the PC a set of devices in the Alexa app, so an Echo can mute it, set the volume, play or pause
music, start routines, open apps and sites, lock the screen or suspend. It works over Matter on your local network: the
Echo talks straight to the PC, without a skill and without the Alexa account from the previous section.

**What you need:**

- An Echo (or another Alexa device) that works as a **Matter controller**, on the same network as the PC.
- **Node.js 20 or newer with npm** on the PC (`sudo apt install nodejs npm`, or Node from `nvm` in your user).

**Steps:**

1. Open Casa › **Alexa** and turn on **"Deixar a Alexa controlar o PC"**. The first time, MyLinux prepares the bridge:
   it copies the bridge into `~/.local/share/mylinux/matter-bridge` and installs its npm dependencies (about 150 MB). In
   the terminal: `mylinux alexa prepare`, then `mylinux alexa on`.
2. If the page shows **"Firewall"**, copy the command and run it once. It opens UDP port 5540 on the network interface of
   your default route, for example:

   ```bash
   sudo ufw allow in on wlp3s0 to any port 5540 proto udp comment 'MyLinux: Alexa'
   ```

   Matter also uses mDNS (UDP 5353) to be found. If your firewall blocks multicast, allow mDNS on the local network
   too.
3. In the Alexa app on your phone: **Devices › + › Add Device**, choose **Matter** (or "Other" › Matter) and say the
   device has the Matter logo.
4. Scan the QR code shown on the MyLinux page, or choose "Try another way" and type the 11-digit code.
5. Alexa finds all the commands at once ("Som do PC", "Volume do PC", "Música do PC", one per routine). Keep the names:
   they are what you say.

When pairing works, the page says **"Pareado com a Alexa"**.

**Commands.** Alexa only understands on, off and percentages, so each command is a device with a name. Add more with
**"Novo comando"** (or `mylinux alexa add TYPE NAME [TARGET]`):

| Type (`add`) | What it does | Say |
|---|---|---|
| `routine` | Starts a MyLinux routine; "off" stops it | "Alexa, liga o Modo gamer" |
| `app` | Opens an app | "Alexa, liga o \<name\>" |
| `site` | Opens a site | "Alexa, liga o \<name\>" |
| `request` | Runs a text as a Pedir ao PC request | "Alexa, liga o \<name\>" |
| `volume` | Sets the volume | "Alexa, coloca o Volume do PC em 30%" |
| `music` | Plays or pauses | "Alexa, liga a Música do PC" |
| `lock` | Locks the screen | "Alexa, liga o Bloqueio do PC" |
| `suspend` | Suspends the PC | "Alexa, liga o Descanso do PC" |

"Som do PC" (mute) is always there. One-shot commands (app, site, request, lock, suspend) switch back to off by
themselves after a moment. A new command shows up in Alexa within a few seconds; if not, say "Alexa, descobrir
dispositivos".

To use your own phrasing ("Alexa, abre o Spotify"), create an Alexa routine: **More › Routines › +**, trigger **Voice**,
action **Smart Home** › the command.

**Removing.** Removing a command makes the PC stop answering it; delete the device in the Alexa app too. **"Esquecer o
pareamento"** (`mylinux alexa forget`) takes the PC out of Alexa and creates a new code; delete the PC's devices in the
Alexa app as well.

Matter data is kept in `~/.local/share/mylinux/alexa_bridge/`; the bridge log is `~/.cache/mylinux/alexa_bridge.log`.

## Claude Code

MyLinux reads your [Claude Code](https://docs.anthropic.com/en/docs/claude-code) sessions for **Trabalho › Sessões**,
**Hoje**, the **"Uso do Claude"** top-bar module and the phone's Claude screens. It also runs Claude Code for some
requests in Pedir ao PC.

**1. Install Claude Code** and sign in, following Anthropic's instructions. MyLinux finds it at `~/.local/bin/claude`
(the native installer's location) or inside the VS Code or Cursor extension.

**2. Install the MyLinux hook:**

```bash
mylinux claude install-hook
```

This adds MyLinux's hooks to Claude Code's `settings.json`, keeping a dated backup of the previous file next to it
(`settings.json.before-mylinux-…`). The hook script is copied to `~/.local/share/mylinux/claude-hook.py`. With the hook:

- replies you send from the PC or the phone reach the session at its next step;
- a session window that went idle can be woken up to read your message (MyLinux runs a short headless Claude Code call
  with the Haiku model to nudge it);
- alerts (amber light and phone notifications) know when a session is waiting for permission or an answer.

`mylinux claude status` shows whether the hook is on for each configuration folder; `mylinux claude remove-hook` takes
it out.

**3. Extra configuration folders.** By default MyLinux uses `$CLAUDE_CONFIG_DIR` or `~/.claude`. If you run Claude Code
with other configuration folders (for example one per account), list them in `~/.config/mylinux/claude.json`:

```json
{"config_dirs": ["~/.claude-work", "~/.claude-personal"]}
```

Only folders that exist are used. Run `mylinux claude install-hook` again afterwards to add the hook to them too.

**4. Usage in the top bar.** Turn on **"Uso do Claude"** in Visual › Barra. The background service adds up the tokens
(input, output and cache creation) of the current 5-hour window from the transcripts in the default configuration
folder, every minute. Set **"Limite da janela (mil tokens)"** to see a percentage instead of the total.

**5. Amber light.** In Sessões › **"Avisos"**, turn on **"Acender quando o Claude espera você"** and choose colored
lamps from Casa. **"Testar a luz"** (or `mylinux claude test-light`) tries it.

**Hoje** needs the project folders and a local model; see [Ollama](#ollama).

## Ollama

[Ollama](https://ollama.com) runs language models on your own hardware. MyLinux uses it in two places:

| Where | Setting | Default model |
|---|---|---|
| Pedir ao PC ("IA do PC") | Acesso › Pedir e voz › "Endereço do Ollama", "Modelo" | `gemma4:e4b-it-qat` |
| Hoje | Trabalho › Hoje › "Ajustes" › "IA local (Ollama)" | `gemma4:12b-it-qat` |

The default address is `http://127.0.0.1:11434` (Ollama on this PC), but it can point to another machine. Any model you
have pulled can be chosen.

When the address is on this PC and Ollama is not answering, Pedir ao PC starts it only if you have a systemd **user**
unit for it (`ollama.service` under `systemctl --user`). Otherwise the error tells you to start it yourself:
`sudo systemctl start ollama` (the service Ollama's installer creates) or `ollama serve` in a terminal. Hoje never
starts Ollama: while it does not answer, the Hoje page and the "Para hoje" card on Início show a notice with what to do.

**On this PC:**

1. Install Ollama following the instructions on its website.
2. Pull the models: `ollama pull gemma4:e4b-it-qat` and `ollama pull gemma4:12b-it-qat` (or others you prefer).
3. In Hoje › "Ajustes", click **"Testar"**. If the model is missing, MyLinux tells you the `ollama pull` command.

**On another machine** (for example a desktop with a bigger GPU):

1. On that machine, make Ollama listen on the network, for example with `sudo systemctl edit ollama` and
   `Environment="OLLAMA_HOST=0.0.0.0"`, then restart it. Ollama has no password: only do this on a network you trust.
2. In MyLinux, set the address to `http://<machine>:11434` in both places.

When Ollama is local, Hoje skips reading while a Steam game is running, so it does not compete with the game for the
GPU.

**From the terminal:** `mylinux ai status`, `mylinux ai model` (lists models), `mylinux ai model <name>`,
`mylinux ai search on|off` and `mylinux ai parse "muta o PC"` (shows what the model would do, without doing it).

With **"IA do PC"** off, Pedir ao PC sends the requests it cannot solve by itself to Claude Code instead, which can only
open apps and sites. With it on, Claude Code is used only for requests that need a web search, and only if
**"Pesquisar na internet pelo Claude"** is on.

## Whisper voice

The PC can listen to its microphone and turn what you say into requests, with
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) running locally. It understands Portuguese.

1. Install `uv`, the Python installer MyLinux uses to set up Whisper, for example with `pipx install uv`.
2. In Acesso › Pedir e voz › **"Voz"**, click **"Preparar"** (or run `mylinux voice prepare`). MyLinux creates a
   Python 3.12 environment in `~/.local/share/mylinux/voice/venv` and installs `faster-whisper` there. When the PC has
   the NVIDIA driver and the system lacks the CUDA libraries, it also installs `nvidia-cublas-cu12` and
   `nvidia-cudnn-cu12` there. The model is downloaded from Hugging Face the first time the listener starts.
3. Turn on **"Ouvir o microfone do PC"** (or `mylinux voice on`).
4. Say the wake word, then the request: "PC, abre o YouTube". "PC" is the default; **"Nome da chamada"** (or
   `mylinux voice name <name>`) replaces it with your own (2 to 24 letters). Saying only the name waits a few seconds
   for the request. "Para de ouvir" turns listening off.

**"Reconhecimento"** chooses the model:

- **"Preciso"** (`large-v3-turbo`): best quality; on a GPU it answers in well under a second, on the processor it takes
  a few seconds per phrase.
- **"Leve"** (`small`): faster on the processor, with more mistakes.

To use an NVIDIA GPU, Whisper needs the CUDA 12 cuBLAS and cuDNN 9 libraries. MyLinux uses the ones "Preparar"
installed into the voice environment or, if they are not there, the system's own (the ones `ldconfig` knows). Without
them it runs on the processor. If the GPU fails, it falls back to the processor.

The microphone is read with `pw-record` (PipeWire), so GNOME shows the microphone indicator while it listens. The
listener's log is `~/.cache/mylinux/voice-listener.log`.

## Download managers

Servidores › **Downloads** › **"Adicionar gerenciador"**. Choose the **"Programa"**, fill in the fields and click
**"Testar"** (it answers "Conectado. N downloads na lista.") or **"Adicionar"**, which also tests first. Each manager
can run on this PC or on another machine on your network. Passwords and secrets are saved in
`~/.config/mylinux/downloads.json`, readable only by your user.

| Program | "Endereço" (default) | Credentials |
|---|---|---|
| qBittorrent | `http://127.0.0.1:8080` | "Usuário" and "Senha" of the Web UI |
| Transmission | `http://127.0.0.1:9091` (`/transmission/rpc` is added when there is no path) | "Usuário" and "Senha", if RPC authentication is on |
| aria2 | `http://127.0.0.1:6800/jsonrpc` | "Segredo (rpc-secret)" |

**qBittorrent:** in the desktop app, open **Tools › Options › Web UI**, turn on the Web UI, keep or change the port and
set a username and password. `qbittorrent-nox` has the Web UI on by default.

**Transmission:** in the GTK app, **Edit › Preferences › Remote** › "Allow remote access". With `transmission-daemon`,
RPC is on by default on port 9091; set `rpc-username`, `rpc-password` and, for another machine, `rpc-whitelist` in its
`settings.json` (with the daemon stopped).

**aria2:** start it with RPC on, for example:

```bash
aria2c --enable-rpc --rpc-secret=choose-a-secret --dir ~/Downloads
```

Add `--rpc-listen-all=true` to reach it from another machine.

The actions are **"Pausar"**, **"Continuar"** and **"Tirar da lista (os arquivos ficam)"**. MyLinux never deletes
files. **"Tirar este gerenciador"** removes the connection.

## Home-lab servers

Servidores › **No ar** › **"Adicionar servidor"** › **"Tipo"**.

### Another PC with MyLinux

Shows the other PC's processor, memory, disk, load and uptime, and lets you lock, suspend, restart or shut it down.

1. On the **other** PC, open Acesso › Celular and turn on **"Deixar o celular controlar este PC"** (and run the firewall
   command if the page shows one).
2. On **this** PC, choose **"PC com MyLinux"**, type the other PC's address in **"Endereço do outro PC"** (port 47380
   if you do not give one) and click **"Parear"**.
3. The other PC shows a notification with a 6-digit code. Type it in **"Código de 6 números"** and click
   **"Confirmar"**.

This PC then appears among the other PC's paired devices, where it can be forgotten. Suspend, restart and shut down ask
for confirmation; only the actions the other PC's session allows are offered.

### SSH server

Shows load, memory, disk, uptime and, when Docker is there, the containers. MyLinux runs `ssh` in batch mode, so login
must work **with a key and without a password prompt**:

```bash
ssh-keygen -t ed25519                 # once, if you do not have a key
ssh-copy-id user@server.local         # copies the key to the server
ssh user@server.local                 # once, to accept the server's host key
```

Then choose **"Servidor SSH"** and fill in **"Endereço"**, **"Porta"** (22), **"Usuário"** and, if it is not your
default key, **"Chave SSH (opcional, ex.: ~/.ssh/id_ed25519)"**. If the key has a passphrase, load it in your SSH agent
(GNOME's keyring usually does this at login).

MyLinux only reads: `/proc/loadavg`, `/proc/meminfo`, `/proc/uptime`, `df` for `/` and `docker ps`. For the containers
to show, the user must be allowed to run `docker` (usually by being in the `docker` group).

### Site or web service

Choose **"Site ou serviço web"**, type the address (`http://` or `https://`) and the **"Status esperado"** (200 by
default). The service counts as up when the answer has exactly that status code; the response time is shown. Use a
3xx code to check a redirect without following it.

## The phone

### Pairing over Wi-Fi

1. On the PC: Acesso › **Celular** › turn on **"Deixar o celular controlar este PC"**.
2. If the page shows **"Firewall"**, run the command it gives once. It allows TCP port 47380 from your local network
   only, for example:

   ```bash
   sudo ufw allow from 192.168.1.0/24 to any port 47380 proto tcp comment 'MyLinux'
   ```

3. Open the app on the phone. The PC appears under **"PCs na rede"**: the app looks for it with mDNS (`_mylinux._tcp`,
   announced through Avahi) and by scanning the local network. If it does not appear, type the address under
   **"Endereço do PC"** (`ip` or `ip:port`).
4. The PC shows a notification with a 6-digit code, valid for 3 minutes. Type it on the phone.
5. Check that the fingerprint shown on the phone matches **"Impressão digital"** on the PC page. If it does not, do
   not pair.

The code itself never travels over the network: the phone proves it knows the code, bound to the PC's certificate. After
5 wrong codes, the request is canceled. The phone then keeps a token and pins the PC's certificate; if the certificate
ever changes, the app warns you and stops. To unpair, use **"Esquecer"** on the PC or **"Desparear este PC"** on the
phone.

The phone works wherever it can reach the PC's address: on the same Wi-Fi, or through a VPN such as Tailscale (if
the firewall is on, allow port 47380 on that network too).

### Over the USB cable

`mylinux phone` (or the **Celular** launcher in the app grid) connects a phone on the USB cable:

1. On the phone, turn on **USB debugging**: Settings › About phone › tap **Build number** seven times, then Settings ›
   Developer options › **USB debugging**. Connect the cable and allow the PC when the phone asks.
2. Install `adb` and, for mirroring, `scrcpy` 3.0 or newer: `sudo apt install adb scrcpy`.
3. Run `mylinux phone`. It:
   - routes the app's connection through the cable (`adb reverse`), so the app works even without Wi-Fi; the app shows
     "pelo cabo";
   - opens **Mesa** on the phone (a full-screen clock with music controls);
   - opens a mirror of the phone in a window called "Celular", on a separate virtual display, with the app's launcher
     ("Apps do celular") on it, so you can use phone apps on the PC while Mesa stays on the phone.

`mylinux phone --no-mirror` does the first two steps without the mirror. With the cable connected, the **Celular**
top-bar module shows the phone's battery and has volume, music, brightness, Do Not Disturb, Wi-Fi, Bluetooth, screen,
Mesa and mirror controls.

These features work with the release build of the app (package `io.github.emersonlimaa.mylinux`) or the debug build
(`io.github.emersonlimaa.mylinux.debug`); when both are installed, they use the release one. See the
[README](../../README.md#build-and-install).

### "Mãos do MyLinux" (accessibility)

The phone app has an accessibility service, **"Mãos do MyLinux"**, that lets the PC read the phone's screen, tap, type,
swipe and go back. Only commands sent by the PC through the USB cable (adb) are accepted; other apps on the phone cannot
use it.

To turn it on: in the app, **Acesso › "Mãos do MyLinux" › "Ligar"** opens Android's accessibility settings; choose
"Mãos do MyLinux" and turn it on. If Android grays out the switch (Android 13 and newer, for apps installed from a
file), open the app's **App info**, tap **⋮ › Allow restricted settings** and try again.

### Phone automation scripts

With the phone on the cable and "Mãos do MyLinux" on, the PC can run short scripts on the phone. Write and run them in
the **"Roteiros do celular"** section of the PC's **Celular** page, or from the terminal:

```bash
mylinux phone scripts                          # list: id, name and number of steps
mylinux phone scripts show <id>                # the steps of one script
mylinux phone scripts run <id>                 # run it, one line per step; Ctrl+C stops it
mylinux phone scripts delete <id>
mylinux phone scripts import camera.json       # add a script from a JSON file
mylinux phone scripts export <id> camera.json  # save one script as JSON
```

Scripts are kept in `~/.config/mylinux/phone/scripts.json` (`{"scripts": [...]}`). MyLinux ships none. An exported or
imported file holds one script, with a name (up to 80 characters) and 1 to 100 steps; `id` is optional on import, and
a new one is made from the name when it is missing or taken:

```json
{
  "id": "camera",
  "name": "Tirar uma foto",
  "steps": [
    {"type": "open_app", "package": "com.android.camera"},
    {"type": "wait_for", "text": "Foto", "timeout": 10},
    {"type": "tap", "description": "Tirar foto"}
  ]
}
```

| Step `type` | Fields | What it does |
|---|---|---|
| `open_app` | `package` | Opens the app by its package name |
| `tap` | one of `text`, `description`, `resource_id`; optional `index` (from 0) | Taps the item whose text, accessibility description or element id contains the value; `index` picks among several. Waits up to 5 s for it to show up |
| `type_text` | `text` | Types into the focused field (up to 2000 characters) |
| `wait` | `seconds` (0.1 to 60) | Pauses |
| `wait_for` | `text`; `timeout` (1 to 60 s, 15 by default) | Waits until the text, or a description containing it, is on the screen |
| `swipe` | `direction`: `up`, `down`, `left` or `right` | Swipes across the middle of the screen |
| `back` | | Presses Back |
| `home` | | Goes to the home screen |

Texts are matched as typed, ignoring case. Steps run in order with a short pause between them. A run stops at the first
step that fails and says which step and why. **"Parar"** in the window cancels it between steps or during a wait; Ctrl+C
stops `run` in the terminal. Only one script runs at a time, from the window or the terminal. Before running, MyLinux
checks that a phone is on the cable (with USB debugging allowed), that the MyLinux app is installed and that "Mãos do
MyLinux" answers, and says which one is missing.

Scripts are a way to automate repetitive taps in apps that have no other way to be controlled. They run on the phone's
real screen, so leave the phone unlocked while one runs.

### Other phone features

- **"Avisos do Claude"** (Acesso): notifications when a Claude session waits for you. Android asks for notification
  permission the first time.
- **"Mandar ao PC"**: share text or images from any app to the PC's clipboard list.
- **Mesa's music** can control the phone's own player after you allow notification access (**"Permitir"**).
- **Preparing a post**: `mylinux phone share video.mp4 --network instagram --caption "text" --account @name` (or
  `--photos a.jpg b.jpg` for a carousel, `--network tiktok`) copies the media to the phone, opens the Instagram or
  TikTok composer with it and copies the caption to the phone's clipboard. You check the account, paste the caption and
  publish yourself.
