from __future__ import annotations

import json
import subprocess
import sys

from mylinux.smarthome.providers.alexa_account import AccountError, SignInStart

WINDOW_TIMEOUT_S = 15 * 60
WINDOW_MODULE = "mylinux.smarthome.providers.alexa_window"
NO_CODE = "A janela de login não devolveu o código."


class NoWindow(Exception):
    pass


def sign_in_window(start: SignInStart) -> tuple[str, dict[str, str]] | None:
    try:
        done = subprocess.run([sys.executable, "-m", WINDOW_MODULE, start.url],
                              capture_output=True, text=True, timeout=WINDOW_TIMEOUT_S)
    except subprocess.TimeoutExpired as exc:
        raise AccountError("A janela de login ficou aberta tempo demais. Tente de novo.") from exc
    except OSError as exc:
        raise NoWindow(str(exc)) from exc
    if done.returncode == 0:
        return _result(done.stdout)
    if done.returncode == 1 and "WebKit" not in done.stderr and "Gtk" not in done.stderr:
        return None
    raise NoWindow(done.stderr.strip().splitlines()[-1] if done.stderr.strip() else f"saiu com {done.returncode}")


def _result(stdout: str) -> tuple[str, dict[str, str]]:
    try:
        data = json.loads(stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError) as exc:
        raise AccountError(NO_CODE) from exc
    code = data.get("code") if isinstance(data, dict) else None
    if not isinstance(code, str) or not code:
        raise AccountError(NO_CODE)
    cookies = data.get("cookies") if isinstance(data.get("cookies"), dict) else {}
    return code, {str(k): str(v) for k, v in cookies.items()}
