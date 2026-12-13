import json
import subprocess

import pytest

from mylinux.phone import share
from mylinux.phone.device import NAMESPACE, Device, PhoneError, component

DEVICES = ("List of devices attached\n192.0.2.4:5555 device model:FireTV transport_id:3\n"
           "SERIAL0001 device usb:1-1.2 model:Pixel_7 transport_id:1\n")
READ = """==app io.github.emersonlimaa.mylinux
    versionName=1.0.0
==app io.github.emersonlimaa.mylinux.debug
==com.instagram.android
package:/data/app/x/base.apk
==com.zhiliaoapp.musically
==com.ss.android.ugc.trill
package:/data/app/y/base.apk
==displays
DisplayInfo{"scrcpy", displayId 11
"""
NO_MIRROR = READ.replace('DisplayInfo{"scrcpy", displayId 11', "")


def test_reads_app_apps_and_mirror_display():
    state = share.parse(READ, Device("SERIAL0001", "device", "Pixel 7"))
    assert state["can_share"] and state["app_version"] == "1.0.0" and state["package"] == NAMESPACE
    assert state["apps"] == {"instagram": True, "tiktok": True}
    assert state["mirror"] == 11
    missing = share.parse(READ.replace("    versionName=1.0.0\n", ""), Device("SERIAL0001", "device"))
    assert not missing["can_share"]
    assert share.parse(NO_MIRROR, Device("SERIAL0001", "device"))["mirror"] is None


def test_debug_build_is_used_when_the_release_is_missing(tmp_path):
    debug = READ.replace("    versionName=1.0.0\n", "").replace(".debug\n", ".debug\n    versionName=1.0.0\n")
    state = share.parse(debug, Device("SERIAL0001", "device"))
    assert state["can_share"] and state["package"] == f"{NAMESPACE}.debug"
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0")
    done = []
    share.share(video, "tiktok", run=_adb(done, read=debug))
    pushed = [c[5] for c in done if c[3:4] == ["push"]]
    assert pushed and all(p.startswith(share.folder(f"{NAMESPACE}.debug") + "/") for p in pushed)
    assert f"{NAMESPACE}.debug/{NAMESPACE}.share.PostActivity" in done[-1][-1]


def _adb(done, read=READ, pushed=None):
    def run(cmd, **_kwargs):
        done.append(cmd)
        if cmd[1:3] == ["devices", "-l"]:
            return subprocess.CompletedProcess(cmd, 0, DEVICES, "")
        if cmd[-1] == share.READ_SCRIPT:
            return subprocess.CompletedProcess(cmd, 0, read, "")
        if cmd[3] == "push" and cmd[4].endswith(".json") and pushed is not None:
            pushed.update(json.loads(open(cmd[4], encoding="utf-8").read()))
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return run


def test_share_sends_video_and_request_and_opens_on_the_mirror(tmp_path):
    video = tmp_path / "final.mp4"
    video.write_bytes(b"0" * 10)
    done, request = [], {}
    result = share.share(video, "instagram", "Legenda\n\n#tag", "@account", run=_adb(done, pushed=request))
    assert result["screen"] == "mirror" and result["network"] == "instagram"
    assert request == {"network": "instagram", "caption": "Legenda\n\n#tag", "account": "@account"}
    actions = [c[3:] for c in done if c[1:3] == ["-s", "SERIAL0001"] and c[-1] != share.READ_SCRIPT]
    assert actions[1] == ["push", str(video), f"{share.folder(NAMESPACE)}/{result['id']}.mp4"]
    activity = "io.github.emersonlimaa.mylinux/io.github.emersonlimaa.mylinux.share.PostActivity"
    assert actions[-1] == ["shell", f"am start --display 11 -n {activity} --es id {result['id']}"]
    assert not any("KEYCODE_WAKEUP" in c[-1] for c in done)
    assert not any("192.0.2.4:5555" in c for c in done)


def test_without_mirror_it_wakes_the_phone_screen(tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0")
    done = []
    result = share.share(video, "tiktok", run=_adb(done, read=NO_MIRROR))
    assert result["screen"] == "phone"
    assert done[-1][-1] == f"am start -n {component(NAMESPACE, share.SHARE_ACTIVITY)} --es id {result['id']}"
    assert any(c[-1] == "input keyevent KEYCODE_WAKEUP" for c in done)


def test_photos_go_in_slide_order(tmp_path):
    photos = [tmp_path / "b.png", tmp_path / "a.jpg"]
    for photo in photos:
        photo.write_bytes(b"0")
    done, request = [], {}
    result = share.share(None, "tiktok", run=_adb(done, pushed=request), photos=photos)
    assert request["photos"] == [f"{result['id']}-01.png", f"{result['id']}-02.jpg"]


@pytest.mark.parametrize("read, network, error", [
    (READ.replace("    versionName=1.0.0\n", ""), "instagram", "instale o app MyLinux"),
    (READ.replace("==com.instagram.android\npackage:/data/app/x/base.apk", "==com.instagram.android"), "instagram",
     "não está instalado"),
    (READ, "youtube", "rede desconhecida"),
])
def test_checks_before_sending(tmp_path, read, network, error):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0")
    done = []
    with pytest.raises(PhoneError, match=error):
        share.share(video, network, run=_adb(done, read=read))
    assert not any(len(c) > 3 and c[3] == "push" for c in done)


def test_phone_that_refuses_becomes_an_error(tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0")

    def run(cmd, **kwargs):
        if "am start" in cmd[-1]:
            return subprocess.CompletedProcess(cmd, 0, "Security exception: Permission Denial", "")
        return _adb([])(cmd, **kwargs)

    with pytest.raises(PhoneError, match="recusou"):
        share.share(video, "instagram", run=run)


def test_state_without_adb_says_so_in_portuguese():
    def no_adb(command, **_kwargs):
        raise FileNotFoundError(2, "No such file or directory", "adb")

    assert share.state(run=no_adb) == {"connected": False, "error": share.ADB_MISSING}
