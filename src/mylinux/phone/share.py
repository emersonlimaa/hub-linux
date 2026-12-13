from __future__ import annotations

import json
import re
import shlex
import subprocess
import tempfile
import uuid
from pathlib import Path

from mylinux.phone.device import PACKAGES, Device, PhoneError, adb, component, sections, usb_device

SHARE_ACTIVITY = "share.PostActivity"
APP_SECTION = "app "
NETWORKS = {"instagram": "Instagram", "tiktok": "TikTok"}
ADB_MISSING = "o adb não está instalado (sudo apt install adb)"
APPS = {"instagram": ("com.instagram.android",), "tiktok": ("com.zhiliaoapp.musically", "com.ss.android.ugc.trill")}
VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v"}
PHOTO_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
MAX_PHOTOS = 35
KEEP_DAYS = 3
VIDEO_PUSH_TIMEOUT_S = 600
PHOTO_PUSH_TIMEOUT_S = 120
MIRROR_DISPLAY = re.compile(r'DisplayInfo\{"scrcpy", displayId (\d+)')
VERSION_NAME = re.compile(r"versionName=(\d+(?:\.\d+)*)")
ADB_FAILURE = re.compile(r"^(Error|Exception|Security exception|java\.lang\.)", re.M | re.I)

READ_SCRIPT = ("".join(f"echo =={APP_SECTION}{p}; dumpsys package {p} | grep -m1 versionName; " for p in PACKAGES)
               + "".join(f"echo =={p}; pm path --user 0 {p} 2>/dev/null; " for ps in APPS.values() for p in ps)
               + "echo ==displays; dumpsys display | grep -o 'DisplayInfo{\"scrcpy\", displayId [0-9]*'; true")


def folder(package: str) -> str:
    return f"/sdcard/Android/data/{package}/files/share"


def _app_version(text: str) -> str:
    match = VERSION_NAME.search(text)
    return match[1] if match else ""


def _app(found: dict[str, list[str]]) -> tuple[str, str]:
    for package in PACKAGES:
        version = _app_version(" ".join(found.get(APP_SECTION + package, [])))
        if version:
            return package, version
    return "", ""


def _installed(found: dict[str, list[str]], packages: tuple[str, ...]) -> bool:
    return any(any(line.startswith("package:") for line in found.get(p, [])) for p in packages)


def parse(output: str, device: Device) -> dict:
    found = sections(output)
    package, version = _app(found)
    displays = [int(m[1]) for m in map(MIRROR_DISPLAY.search, found.get("displays", [])) if m]
    return {
        "connected": True,
        "model": device.model,
        "app_version": version,
        "package": package,
        "can_share": bool(version),
        "apps": {network: _installed(found, packages) for network, packages in APPS.items()},
        "mirror": displays[-1] if displays else None,
    }


def state(run=subprocess.run) -> dict:
    try:
        device = usb_device(run)
    except FileNotFoundError:
        return {"connected": False, "error": ADB_MISSING}
    except (PhoneError, OSError, subprocess.SubprocessError) as exc:
        return {"connected": False, "error": str(exc)}
    result = adb(device.serial, "shell", READ_SCRIPT, run=run)
    if result.returncode != 0:
        return {"connected": False, "error": "o celular não respondeu pelo cabo"}
    return parse(result.stdout, device)


def _check_network(network: str) -> None:
    if network not in NETWORKS:
        raise PhoneError(f"rede desconhecida: {network} (instagram ou tiktok)")


def _check_phone(network: str, current: dict) -> None:
    if not current.get("connected"):
        raise PhoneError(current.get("error") or "nenhum celular no cabo")
    if not current.get("can_share"):
        raise PhoneError("instale o app MyLinux no celular")
    if not current["apps"].get(network):
        raise PhoneError(f"o {NETWORKS[network]} não está instalado no celular: instale e entre na conta")


def _check_video(video: Path) -> None:
    if not video.is_file():
        raise PhoneError(f"o vídeo não existe: {video}")
    if video.suffix.lower() not in VIDEO_SUFFIXES:
        raise PhoneError("só vídeo mp4, mov ou m4v")


def _check_photos(photos: list[Path]) -> None:
    if not 1 <= len(photos) <= MAX_PHOTOS:
        raise PhoneError(f"o carrossel vai de 1 a {MAX_PHOTOS} fotos")
    for photo in photos:
        if not photo.is_file() or photo.suffix.lower() not in PHOTO_SUFFIXES:
            raise PhoneError(f"foto que não dá para mandar: {photo}")


class _Sender:
    def __init__(self, device: Device, run, package: str) -> None:
        self._device = device
        self._run = run
        self._package = package
        self._folder = folder(package)

    def adb(self, *args: str, timeout: int = 30) -> subprocess.CompletedProcess:
        result = adb(self._device.serial, *args, run=self._run, timeout=timeout)
        output = (result.stderr or "") + (result.stdout or "")
        if result.returncode != 0 or ADB_FAILURE.search(output):
            raise PhoneError(f"o celular recusou: {output.strip()[:200] or result.returncode}")
        return result

    def push_media(self, share_id: str, video: Path | None, photos: list[Path]) -> list[str]:
        self.adb("shell", f"mkdir -p {self._folder} && find {self._folder} -type f -mtime +{KEEP_DAYS} -delete")
        if not photos:
            self.adb("push", str(video), f"{self._folder}/{share_id}.mp4", timeout=VIDEO_PUSH_TIMEOUT_S)
            return []
        names = []
        for index, photo in enumerate(photos, 1):
            name = f"{share_id}-{index:02d}{photo.suffix.lower()}"
            self.adb("push", str(photo), f"{self._folder}/{name}", timeout=PHOTO_PUSH_TIMEOUT_S)
            names.append(name)
        return names

    def push_request(self, share_id: str, request: dict) -> None:
        with tempfile.TemporaryDirectory(prefix="mylinux-share-") as folder:
            path = Path(folder) / f"{share_id}.json"
            path.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
            self.adb("push", str(path), f"{self._folder}/{share_id}.json")

    def open(self, share_id: str, display: int | None) -> None:
        if display is None:
            self.adb("shell", "input keyevent KEYCODE_WAKEUP")
        target = f"--display {display} " if display is not None else ""
        activity = component(self._package, SHARE_ACTIVITY)
        self.adb("shell", f"am start {target}-n {activity} --es id {shlex.quote(share_id)}")


def share(video: str | Path | None, network: str, caption: str = "", account: str = "", run=subprocess.run,
          photos: list[str | Path] | None = None) -> dict:
    photo_paths = [Path(p).expanduser() for p in photos or []]
    video_path = Path(video).expanduser() if video else Path("")
    current = state(run)
    _check_network(network)
    if photo_paths:
        _check_photos(photo_paths)
    else:
        _check_video(video_path)
    _check_phone(network, current)

    share_id = uuid.uuid4().hex[:12]
    sender = _Sender(usb_device(run), run, current["package"])
    request = {"network": network, "caption": caption, "account": account}
    names = sender.push_media(share_id, video_path, photo_paths)
    if names:
        request["photos"] = names
    sender.push_request(share_id, request)
    display = current.get("mirror")
    sender.open(share_id, display)
    where = "na janela do espelho" if display is not None else "na tela do celular"
    return {"id": share_id, "network": network, "screen": "mirror" if display is not None else "phone",
            "message": f"{NETWORKS[network]} aberto {where} com o vídeo e a legenda copiada: confira a conta, "
                       "cole a legenda e toque em Publicar"}
