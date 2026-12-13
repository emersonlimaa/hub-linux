import subprocess

from mylinux.phone import panel

DEVICES = ("List of devices attached\n192.0.2.4:5555 device model:FireTV transport_id:3\n"
           "SERIAL0001 device usb:1-1.2 model:Pixel_7 transport_id:1\n")

READ = """==battery
  status: 2
  level: 28
==volume
volume is 6 in range [0..15]
==brightness
217
0
==zen
1
==wifi
1
==bluetooth
0
==screen
  mWakefulness=Awake
==media
    package=com.spotify.music
      state=PlaybackState {state=3, position=1000}
      description=Canção, Artista, Álbum
    package=com.google.android.youtube
      state=PlaybackState {state=2, position=0}
      description=Vídeo, Canal, null
"""


def test_reads_the_whole_state():
    state = panel.parse(READ, "Pixel 7")
    assert state["battery"] == {"level": 28, "loading": True}
    assert state["volume"] == {"level": 6, "max": 15}
    assert state["brightness"] == 85 and state["brightness_auto"] is False
    assert state["dnd"] and state["wifi"] and not state["bluetooth"] and state["screen"]
    assert state["music"] == {"app": "com.spotify.music", "title": "Canção", "artist": "Artista", "playing": True}


def test_without_playback_the_first_titled_session_wins():
    state = panel.parse(READ.replace("state=3", "state=2"))
    assert state["music"]["app"] == "com.spotify.music" and not state["music"]["playing"]
    assert panel.parse("==media\n")["music"] is None


def test_commands_of_each_action():
    current = {"volume": {"level": 3, "max": 15}}
    assert panel._commands("volume", "40", current) == ["cmd media_session volume --stream 3 --set 6"]
    assert panel._commands("volume", "300", current) == ["cmd media_session volume --stream 3 --set 15"]
    assert panel._commands("brightness", "0", current)[-1] == "settings put system screen_brightness 1"
    assert panel._commands("play", "", current) == ["input keyevent 85"]
    assert panel._commands("muted", "", current) == ["input keyevent 164"]
    assert panel._commands("wifi", "off", current) == ["cmd wifi set-wifi-enabled disabled"]
    assert panel._commands("bluetooth", "on", current) == ["cmd bluetooth_manager enable"]
    assert panel._commands("dnd", "on", current) == ["cmd notification set_dnd on"]
    assert panel._commands("screen", "off", current) == ["input keyevent KEYCODE_SLEEP"]


def _adb(done, read=READ):
    def run(cmd, **_kwargs):
        done.append(cmd)
        if cmd[1:3] == ["devices", "-l"]:
            return subprocess.CompletedProcess(cmd, 0, DEVICES, "")
        if cmd[-1] == panel.READ_SCRIPT:
            return subprocess.CompletedProcess(cmd, 0, read, "")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return run


def test_control_uses_only_the_usb_phone_and_returns_the_new_state():
    done = []
    state = panel.control("volume", "100", run=_adb(done))
    changes = [c for c in done if c[0] == "adb" and c[1] == "-s" and c[-1] != panel.READ_SCRIPT]
    assert changes == [["adb", "-s", "SERIAL0001", "shell", "cmd media_session volume --stream 3 --set 15"]]
    assert not any("192.0.2.4:5555" in c for c in done)
    assert state["connected"] and state["model"] == "Pixel 7"


def test_unknown_action_and_phone_off_the_cable():
    assert "desconhecida" in panel.control("format", "", run=_adb([]))["error"]

    def nothing(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 0, "List of devices attached\n", "")

    assert panel.state(run=nothing)["connected"] is False


def test_respond_never_leaves_the_bar_waiting():
    def broken(cmd, **_kwargs):
        raise RuntimeError("adb sumiu")

    reply = panel.respond("State", (), run=broken)
    assert reply["connected"] is False and reply["error"]
    assert "desconhecido" in panel.respond("Erase", (), run=_adb([]))["error"]


def test_desk_comes_from_the_phone_and_mirror_from_the_pc():
    desk_line = "==desk\n    topResumedActivity=ActivityRecord{1 u0 io.github.emersonlimaa.mylinux/.desk.DeskActivity}\n"
    state = panel.parse(READ + desk_line)
    assert state["desk"] is True and state["mirror"] is False
    assert panel.parse(READ)["desk"] is False
    desk = "io.github.emersonlimaa.mylinux.desk.DeskActivity"
    assert panel._commands("desk", "", {})[-1] == f"am start -n io.github.emersonlimaa.mylinux/{desk}"
    debug = panel.parse(READ + "==packages\npackage:io.github.emersonlimaa.mylinux.debug\n")
    assert debug["package"] == "io.github.emersonlimaa.mylinux.debug"
    assert panel._commands("desk", "", debug)[-1] == f"am start -n io.github.emersonlimaa.mylinux.debug/{desk}"

    done, opened = [], []

    def run(cmd, **kwargs):
        done.append(cmd)
        if cmd[:2] == ["pgrep", "-f"]:
            return subprocess.CompletedProcess(cmd, 1, "", "")
        return _adb([])(cmd, **kwargs)

    state = panel.control("mirror", "on", run=run, popen=lambda cmd, **k: opened.append(cmd))
    assert opened and opened[0][-2:] == ["mylinux", "phone"] and state["alert"] == "Abrindo o espelho"
    assert any(c[:2] == ["pgrep", "-f"] and c[2] == "^scrcpy -s SERIAL0001 --new-display" for c in done)
    panel.control("mirror", "off", run=run, popen=lambda cmd, **k: opened.append(cmd))
    assert ["pkill", "-f", "^scrcpy -s SERIAL0001 --new-display"] in done
    assert len(opened) == 1


def test_dbus_interface_uses_english_names():
    assert panel.BUS_NAME == "io.github.emersonlimaa.MyLinux.Phone"
    assert panel.OBJECT_PATH == "/io/github/emersonlimaa/MyLinux/Phone"
    for member in ('method name="State"', 'method name="Control"', 'signal name="Changed"'):
        assert member in panel.XML
