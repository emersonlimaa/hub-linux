# Architecture

[Português](../pt-BR/architecture.md)

A map of the code for contributors: where things live, how the parts talk to each other, and the conventions the code
base follows.

- [Repository layout](#repository-layout)
- [The Python package](#the-python-package)
- [Features, areas and pages](#features-areas-and-pages)
- [The background service](#the-background-service)
- [The GNOME Shell extension](#the-gnome-shell-extension)
- [The remote API](#the-remote-api)
- [Data files](#data-files)
- [Smart-home providers](#smart-home-providers)
- [Tests](#tests)
- [Code style](#code-style)

## Repository layout

```
src/mylinux/            Python package; the `mylinux` command
src/mylinux/shell/extension/
                        GNOME Shell extension (JavaScript, GJS)
android/                Android app (Kotlin, Jetpack Compose), package io.github.emersonlimaa.mylinux
data/                   .desktop launchers (MyLinux, Celular), the app icon and the Monitor's polkit action
tests/                  Python tests (pytest)
tools/                  install scripts and development helpers
docs/                   user guide, integrations, architecture (English and Portuguese)
.github/workflows/      CI on GitHub Actions: tests, packages, APK and releases
pyproject.toml          package metadata; the `tuya` extra installs tinytuya
```

Useful scripts in `tools/`:

| Script | Use |
|---|---|
| `install-local.sh` | Installs MyLinux for the current user (pipx, launchers, icon, Shell extension, service) |
| `install-helper.sh` | Installs the Monitor's root helper and polkit action (run with `sudo`) |
| `headless-shell.sh` | Runs a GNOME Shell without a window, isolated from your session, to test the extension |
| `make_previews.py` | Renders the look previews inside the headless Shell |
| `screenshot.py` | Renders a page of the window to a PNG |
| `docs_screenshots.py` | Regenerates `docs/images` from the demo data in `docs_demo.py`: PC pages in a private Broadway display with a throwaway home and D-Bus, phone screens from the Android screenshot tests (`--pc` skips Android; image names pick single images) |
| `test_windows.py`, `test_routines.py`, `test_screencast.py` | End-to-end checks of window placement and routines in the headless Shell |
| `check_shell_css.js` | Checks that the extension's stylesheet parses in St (`gjs -m tools/check_shell_css.js file.css`) |
| `check_css_classes.py` | Lists GTK CSS classes used in `src/mylinux` but never defined, or defined but never used; prints nothing when all is well (`tests/test_css_classes.py` runs it too) |
| `make_icon.py` | Draws the app icon |

## The Python package

Shared modules at the top of `src/mylinux`:

| Module | Owns |
|---|---|
| `cli.py`, `__main__.py` | The `mylinux` command (argparse). Without a command it opens the window |
| `app.py` | The window: the area bar at the bottom, the header, area pages, Ctrl+K, the narrow layout |
| `features.py` | The list of features: id, title, subtitle, icon and module |
| `design/` | The design kit: `areas.py` (areas and sections), `components.py`, `icons.py` (vector icons), `style.py` (CSS, fonts, accent), `dashboard.py` (side panel and request panel), `data.py` (readings for cards), `sizes.py` (Início card sizes), `prefs.py` and `settings.py` (the window's Ajustes) |
| `ui.py` | Small libadwaita helpers shared by pages |
| `paths.py` | The XDG folders (`CONFIG_DIR`, `DATA_DIR`, `CACHE_DIR`) and how to call `mylinux` |
| `service.py` | The `mylinux.service` systemd user unit |
| `daemon.py` | `mylinux watch`: starts every feature's watcher on a GLib main loop |
| `power.py` | Lock, suspend, restart and shut down through GNOME's session manager |
| `appicons.py` | Finds app icons in the icon theme |

Feature packages:

| Package | Owns |
|---|---|
| `home` | The Início page and its cards |
| `looks` | Ready-made and saved looks, applying and undoing them, export and import |
| `theme` | System colors: palette math (OKLab, Material 3), GTK 4, GTK 3, Shell, icons, Flatpak, terminal |
| `screen` | Top bar style, screen corners, windows, desktop icons, text size |
| `dock` | Dock folders and Ubuntu Dock appearance |
| `bar` | Top-bar modules; watchers for Claude usage, Steam games and the phone |
| `widgets` | Desktop widgets and the desktop map |
| `wallpapers` | Gallery, online sources, rotation, shaped wallpapers |
| `mural` | One wallpaper per monitor, composed into a spanned image |
| `aura` | Live wallpapers: shaders, videos, 3D photos, the sound listener |
| `webapps` | Web app launchers |
| `status` | Followed services, machine readings, network |
| `monitor` | The system monitor; `resources/core/helper.py` is the privileged helper, which `tools/install-helper.sh` copies to `/usr/local/libexec/mylinux` and the app runs through `pkexec` |
| `routines` | Routines: model, launching and placing windows, smart-home steps, app-grid shortcuts |
| `transfer` | Clipboard history shared with the phone |
| `today` | The Hoje list: reading transcripts, asking Ollama, the store and the summary |
| `claude` | Claude Code sessions, the hook, replies, waking idle windows, alerts and the amber light |
| `downloads` | Download sources (qBittorrent, Transmission, aria2) behind one interface |
| `servers` | Home-lab registry and checks (MyLinux peers, SSH, HTTP) |
| `smarthome` | The smart-home registry, providers, the Casa page and its D-Bus service |
| `alexa_bridge` | The Matter bridge that puts the PC in the Alexa app (`bridge/` holds the Node.js side) |
| `ask` | Pedir ao PC: rules, the local AI, Claude Code, the Whisper voice listener |
| `remote` | The HTTPS API for the phone and peers: TLS, pairing, routes, mDNS |
| `phone` | The phone over USB: adb, mirroring, the phone's D-Bus service, sharing, the accessibility "hands" (`control.py`), phone scripts (`scripts.py` model and storage, `script_runner.py` runner, `scripts_cli.py`; the window section is `remote/phone_scripts.py`) |
| `shell` | Installing and talking to the Shell extension; the "needs the extension" banner |

## Features, areas and pages

A feature is a package whose `__init__.py` has three functions:

```python
def create_page(window): ...      # the page widget, created when first shown
def watcher(): ...                # an object with start(), run by the background service, or None
def needs_service() -> bool: ...  # whether the background service must run for this feature's current settings
```

`features.FEATURES` registers each feature (id, title, subtitle, icon, module path). `design/areas.py` places features in
areas and sections; a section can hold inner pages (Papéis holds `wallpapers`, `mural` and `aura`). `mylinux gui <id>`
and the app's desktop actions open any feature id. Imports inside these functions are lazy so the CLI and the service
start fast and do not load GTK when they do not need it.

To add a feature: create the package with the three functions, add a `Feature` to `FEATURES`, place it in an area, and
add tests.

## The background service

`mylinux.service` is a systemd **user** unit that runs `mylinux watch`. `service.sync()` installs and starts it when any
feature's `needs_service()` is true and removes it otherwise; pages call it when a setting changes it.

`mylinux watch` starts each feature's watcher on one GLib main loop. Watchers include the theme (light and dark
switch, wallpaper colors), wallpaper rotation and Mural, the remote API server, the Alexa bridge process, the voice
listener, transfer, Hoje, Claude sessions, downloads, top-bar data (Claude usage, games), and the D-Bus services the
extension calls (`io.github.emersonlimaa.MyLinux.SmartHome` and `io.github.emersonlimaa.MyLinux.Phone`).

**Threads.** The remote API serves each request in its own thread. Code that runs there must never import or touch GTK:
the service has no window, and GTK calls from other threads hang. When a request needs the main loop (GSettings
signals, D-Bus objects owned by the main thread), the API hands the work to `remote.watch.run_on_main`, which runs it
with `GLib.idle_add` and waits for the result. `tests/test_remote_without_gtk.py` fails if the API loads GTK.

## The GNOME Shell extension

`src/mylinux/shell/extension` (UUID `mylinux@emersonlimaa.github.io`, GNOME Shell 50):

| File | Does |
|---|---|
| `extension.js` | The loader (see below) |
| `main.js` | Starts the parts and exports the D-Bus interface |
| `panel.js`, `corners.js` | Top-bar style and rounded screen corners |
| `bar.js`, `bar/*.js` | Top-bar modules (music, resources, weather, network, caffeine, Claude, downloads, games, today, smart home, phone) |
| `folders.js` | Dock folders |
| `widgets.js`, `desk/*.js` | Desktop widgets |
| `aura.js`, `aura/*.js` | Live wallpapers (shaders, sound, video through mpv) |
| `clipboard.js` | Clipboard changes for Transferência |
| `windows.js` | Placing windows of other apps (used by routines) |
| `screencast.js` | Keeps full-screen apps visible to screen sharing |
| `settings.js`, `types.js`, `app.js` | Settings access, unique GType names, calling the `mylinux` command |
| `schemas/` | The GSettings schema `org.gnome.shell.extensions.mylinux` |

**Settings.** The app writes the extension's configuration as JSON strings in GSettings keys (`folders`, `widgets`,
`widget-prefs`, `palette`, `bar`, `corners`, `panel`), through `mylinux.shell.write_json`. The extension follows the
changes live.

**D-Bus.** The extension exports `/io/github/emersonlimaa/MyLinux` with interface `io.github.emersonlimaa.MyLinux` on
the Shell's session connection: `ShowFolder`, `GetWidgetSizes`, `ArrangeWindows`, `ListWindows`, `GetClipboard`,
`SetClipboard` and the `ClipboardChanged` signal. For example:

```bash
gdbus call --session --dest org.gnome.Shell --object-path /io/github/emersonlimaa/MyLinux \
  --method io.github.emersonlimaa.MyLinux.ListWindows
```

**Files shared with Python:** the extension reads `~/.cache/mylinux/claude-usage.json`, `games.json`, `today.json`,
`downloads.json`, `~/.local/share/mylinux/todo.json` and `~/.config/mylinux/aura/active.json`, and writes
`~/.cache/mylinux/aura/state.json`. Album covers are cached in `~/.cache/mylinux/covers/`.

**The loader.** GNOME Shell imports an extension's `extension.js` once per session. So `extension.js` is a small,
stable loader, and the real code lives in `code/<folder>/` inside the installed extension. `mylinux shell install`
copies the code into a new folder named after a hash of its contents and then rewrites `code/current.json`. The loader
watches that file, imports the new `main.js` (a new path means a fresh module), disables the old code and enables the
new one with its stylesheet. If the new code fails to start, the previous one is started again and the error is shown
in the app.

A log out is only needed on the first install and when the loader itself changes: bump `LOADER_VERSION` in
`extension.js` and `mylinux-loader` in `metadata.json` together. GObject classes defined in the code must use
`typeName()` from `types.js`, because GJS cannot register the same type name twice in one session.

To try the extension without touching your session, use `tools/headless-shell.sh` (`start`, `env`, `update`,
`shot`, `eval`, `relogin`, `stop`).

## The remote API

`remote/server.py` is an HTTPS server (`ThreadingHTTPServer` wrapped in TLS 1.2+) on port 47380, started by the
service when remote control is on. `remote/api.py` implements the routes; `remote/mdns.py` announces
`_mylinux._tcp` through Avahi with the certificate fingerprint and version in the TXT record.

**TLS.** `remote/tls.py` creates a self-signed EC P-256 certificate on first use (`~/.config/mylinux/remote/`). Clients
pin its SHA-256 fingerprint; there is no certificate authority.

**Pairing.** `POST /pair/request` with the device name creates a request and shows a desktop notification with a
6-digit code, valid for 3 minutes (at most 3 open requests). The client answers `POST /pair/confirm` with a proof:
PBKDF2-HMAC-SHA256 of the code, salted with the fingerprint and the request id, 200 000 iterations. After 5 wrong
proofs the request is dropped. On success the PC returns a random token and stores only its SHA-256 hash in
`remote.json`.

**Requests.** Every other route needs `Authorization: Bearer <token>`. Bodies and answers are JSON; errors are
`{"error": "<message>"}` with an HTTP status. Route groups:

| Group | Routes |
|---|---|
| Pairing (no token) | `GET /hello`, `POST /pair/request`, `POST /pair/confirm` |
| Dashboard | `GET /state` |
| Colors and looks | `/colors`, `/colors/reset`, `/mode`, `/themes`, `/themes/<id>/preview`, `/themes/<id>/apply` |
| Wallpapers | `/wallpapers`, `/wallpapers/thumbnail`, `/wallpapers/use`, `/wallpapers/next`, `/wallpapers/auto-rotate`, `/wallpapers/upload` |
| Tasks (desktop widget) | `/tasks`, `/tasks/<id>/toggle`, `DELETE /tasks/<id>` |
| Music, volume, power | `/music/<action>`, `/music/cover`, `/volume`, `/lock`, `/pc/<action>` |
| Routines | `/routines`, `/routines/options`, `/routines/<id>/edit`, `/routines/<id>/start`, `/routines/stop`, `/routines/templates/<id>/create`, `DELETE /routines/<id>`, `/apps/icon` |
| Services | `/services/<unit>/<action>` (user units only) |
| Servers and downloads | `/servers`, `/servers/action`, `/downloads`, `/downloads/<action>` |
| Today and Claude | `/today`, `/today/<id>`, `/claude`, `/claude/alerts`, `/claude/<session>`, `/claude/<session>/reply` |
| Requests | `/requests`, `/requests/voice` |
| Smart home | `/smarthome`, `/smarthome/action`, `/smarthome/kinds`, `/smarthome/providers`, `/smarthome/providers/add`, `/smarthome/providers/remove` |
| Clipboard | `/transfer`, `/transfer/text`, `/transfer/image`, `/transfer/<id>/text`, `/transfer/<id>/image`, `/transfer/<id>/thumbnail`, `/transfer/<id>/pc`, `DELETE /transfer/<id>` |

Some routes long-poll (`/claude/alerts`, `/claude/<session>` with `wait`). Power actions that end the session require
`"confirmed": true`.

The smart-home connection routes (`remote/smarthome_wire.py`) give the phone the kinds with their form fields and the
list of connections, never the saved secrets. The Alexa kind is marked `signIn`: `/smarthome/providers/add` refuses it
with "Entre na conta Alexa pelo MyLinux no PC.", since its sign-in only happens on the PC.

**Adding a route:** register it with `route(method, pattern, handler)` in `server.py`, implement the method in `Api`
without GTK, add the call to `android/app/src/main/java/io/github/emersonlimaa/mylinux/net/MyLinuxClient.kt` with its
models in `net/*Models.kt`, and test both sides. JSON keys are English and must be identical on both sides.

Other MyLinux PCs use the same API as peers (`servers/peer.py`): they pair like a phone, read `/state` and call
`/lock` and `/pc/<action>`.

**The Android app** (`android/app/src/main/java/io/github/emersonlimaa/mylinux`): `net/` (client, TLS pinning,
discovery, pairing, models), `data/` (stored pairing and preferences), `ui/` (Compose screens by area), `alerts/`
(Claude notifications service), `desk/` (Mesa), `apps/` (the launcher shown on the mirror), `automation/`
(`HandsService`, the accessibility service), `share/` (post preparation) and `ShareActivity` ("Mandar ao PC").

## Data files

| Path | Contents |
|---|---|
| `~/.config/mylinux/mylinux.json` | Window preferences (theme, accent, Início card sizes) |
| `~/.config/mylinux/theme.json`, `~/.local/share/mylinux/theme-state.json` | Colors and what was applied |
| `~/.config/mylinux/looks/` | Saved looks |
| `~/.local/share/mylinux/look-backup.json` | State before the last look, for "Voltar ao anterior" |
| `~/.config/mylinux/wallpapers.json`, `mural.json` | Gallery and per-monitor wallpaper settings |
| `~/.config/mylinux/aura/` | Live wallpaper settings, videos and the active wallpaper |
| `~/.config/mylinux/routines.json`, `~/.local/share/mylinux/routine-active.json` | Routines and the running one |
| `~/.config/mylinux/status.json` | Followed services |
| `~/.config/mylinux/transfer.json`, `~/.local/share/mylinux/transfer/` | Clipboard setting and items |
| `~/.config/mylinux/today.json`, `~/.local/share/mylinux/today.json`, `~/.cache/mylinux/today.json` | Hoje settings, items and summary |
| `~/.config/mylinux/claude.json` | Extra Claude Code configuration folders |
| `~/.config/mylinux/claude-alerts.json` | Amber light settings |
| `~/.local/share/mylinux/claude-hook.py`, `claude-inbox/` | The hook script and messages waiting for delivery |
| `~/.config/mylinux/downloads.json` (0600) | Download sources and their credentials |
| `~/.config/mylinux/servers.json` (0600) | Servers, peer tokens and fingerprints |
| `~/.config/mylinux/smarthome/providers.json` (0600) | Smart-home connections and their secrets |
| `~/.config/mylinux/remote/` (0700) | `remote.json` (paired devices, token hashes), certificate and key |
| `~/.config/mylinux/phone/scripts.json` (0600) | Phone automation scripts |
| `~/.local/share/mylinux/alexa_bridge/`, `matter-bridge/` | Alexa bridge settings and Matter data; the Node.js bridge and its packages |
| `~/.local/share/mylinux/ask/` | Requests, local AI and voice settings |
| `~/.local/share/mylinux/voice/` | Whisper's Python environment (`venv/`) |
| `~/.local/share/mylinux/aura/` | 3D photos (`photos3d/`) and the depth model's Python environment (`venv/`) |
| `~/.local/share/mylinux/todo.json` | Desktop tasks (widget and phone) |
| `~/.cache/mylinux/` | Thumbnails, previews, covers, summaries for the extension, logs (`window.log`, `voice-listener.log`, `alexa_bridge.log`) |

Outside these folders MyLinux writes only what the desktop needs: launchers and icons in `~/.local/share/applications`
and `~/.local/share/icons`, the GTK files in `~/.config/gtk-4.0` and `~/.local/share/themes`, the Ptyxis palette, the
Flatpak override, the Claude Code `settings.json` hooks, and the systemd user unit. The optional
`sudo tools/install-helper.sh` adds the Monitor helper in `/usr/local/libexec/mylinux` and its polkit action in
`/usr/share/polkit-1/actions`; `--remove` deletes both.

## Smart-home providers

`smarthome/registry.py` (`SmartHome`) keeps the list of connections, merges their devices, caches states, finds devices
by name and runs actions. Pages, the CLI, the remote API, routines, Pedir ao PC and the D-Bus service all go through it
(`smarthome.shared()`).

A provider is a class that follows the `Provider` protocol in `smarthome/providers/base.py`:

```python
class Provider(Protocol):
    kind: ClassVar[str]                # stable id, e.g. "hue"
    title: ClassVar[str]               # shown in the kind picker, in Portuguese
    fields: ClassVar[tuple[Field, ...]]  # the form
    id: str                            # this connection's id, given by the registry
    name: str                          # shown in Conexões

    @classmethod
    def create(cls, provider_id: str, values: dict) -> Provider: ...   # validate, connect, raise SmartHomeError
    @classmethod
    def from_config(cls, data: dict) -> Provider: ...                  # rebuild from the saved config
    def to_config(self) -> dict: ...                                    # what to save
    def devices(self, fresh: bool = False) -> list[Device]: ...
    def states(self, devices: list[Device], fresh: bool = False) -> dict[str, State]: ...
    def control(self, device: Device, action: str, value: object = None) -> None: ...
```

- `Field(name, label, kind="text"|"choice", required, choices, placeholder, secret)` describes one input. The PC dialog
  and the phone sheet both build their forms from `fields`; `secret` fields are shown as password entries and are not
  sent back to the phone.
- `Device` describes what a device can do (`brightness`, `color`, `white`, `temperature`, `modes`); its `id` is scoped
  as `<provider id>:<native id>`. `State` holds the current values.
- Actions are `turn_on`, `turn_off`, `toggle`, `brightness` (1–100), `color` (`#rrggbb`), `white` (kelvin),
  `temperature` (°C) and `mode`. The registry validates values before calling `control`.
- Errors the user should see are `SmartHomeError(message, status)` with a Portuguese message;
  `DeviceUnreachable` marks a device offline.
- An optional `discover()` classmethod adds the network search button next to a `host` field.
- `providers/values.py`, `http_json.py`, `recent.py` and `color_space.py` have helpers for checking values, HTTP calls,
  short-lived caches and color conversion.

**Adding a provider:**

1. Write `src/mylinux/smarthome/providers/<name>.py` with the class.
2. Register it in `KINDS` in `providers/__init__.py` as `"<kind>": "mylinux.smarthome.providers.<name>:<Class>"`. A kind
   whose module fails to import is simply not offered. Import optional libraries inside `create` or lazily, as `tuya.py`
   does with `tinytuya`.
3. Write `tests/test_smarthome_<name>.py`. `tests/fake_http_server.py` gives you a local fake HTTP service.
4. Document the connection steps in both `integrations.md` files.

## Tests

**Python:**

```bash
python3 -m pytest -q -p no:cacheprovider
```

`tests/conftest.py` isolates every run before anything is imported: `HOME` and all `XDG_*` folders point to a throwaway
directory, GSettings uses the memory backend, `CLAUDE_CONFIG_DIR` is unset and `PATH` loses the entries in your home.
Fixtures make sure no test can reach the real session's power actions, a real Ollama or the Alexa bridge. Tests never
touch your desktop, your files or your phone.

**Android:**

```bash
cd android
./gradlew --no-daemon :app:testDebugUnitTest
```

The unit tests use Robolectric. Some start the real Python server (`python3 -m mylinux remote serve --port 0
--no-mdns`) in a throwaway home and talk to it end to end, so they need the repository's `src/` folder.

**Shell extension:** `tools/headless-shell.sh start`, then `eval "$(tools/headless-shell.sh env)"` and run `mylinux` or
the `tools/test_*.py` scripts inside it.

**CI:** `.github/workflows/build.yml` runs on every push to `main`, every pull request, every `v*` tag and by hand. One
job runs the Python suite in an Ubuntu 26.04 container (GNOME 50 libraries, Xvfb, a regular user; the St checks of the
Shell stylesheet are skipped there) and builds the sdist and the wheel; another runs the Android unit tests and builds
`mylinux-<versionName>.apk`. On a tag, a third job publishes a GitHub release with the APK, the wheel and the sdist; the
tag must match the version in `pyproject.toml` and `android/app/build.gradle.kts` (keep `src/mylinux/__init__.py` in
step). The APK is signed with the release key only when the repository secrets `ANDROID_KEYSTORE_BASE64` (the keystore
file in base64), `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` and `ANDROID_KEY_PASSWORD` are set: the job writes
them to `~/.android/mylinux-signing.properties`. Without them, each run signs with a throwaway debug key.

## Code style

- **No comments and no docstrings.** Names and small functions carry the meaning. Keep `# noqa` only where a tool needs
  it.
- **Every CSS class is defined and used**: `python3 tools/check_css_classes.py` must print nothing.
- **English identifiers everywhere**: Python, JavaScript, Kotlin, file names, JSON keys, GSettings keys, D-Bus members,
  routes.
- **User-facing text in Brazilian Portuguese**: labels, toasts, notifications, CLI help and error messages. CLI
  subcommands and options are English (`mylinux smarthome on`), their help is Portuguese.
- Keep pages free of blocking work: read in a thread and update the UI with `GLib.idle_add`.
- Keep type hints, small modules with one job, and tests next to every new piece of logic.
