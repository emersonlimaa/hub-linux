import json

import pytest

from mylinux import cli
from mylinux.remote import config as remote_config


@pytest.mark.parametrize("argv, command", [
    (["phone"], "phone"),
    (["phone", "share", "video.mp4", "--network", "tiktok", "--caption", "oi"], "phone"),
    (["today", "done", "abc123"], "today"),
    (["smarthome", "on", "luz da sala"], "smarthome"),
    (["voice", "on"], "voice"),
    (["ai", "search", "on"], "ai"),
    (["alexa", "add", "routine", "Cinema", "cinema"], "alexa"),
    (["claude", "install-hook"], "claude"),
    (["ask", "abra", "o", "YouTube"], "ask"),
    (["remote", "serve", "--port", "0", "--no-mdns"], "remote"),
])
def test_english_commands_parse(argv, command):
    args = cli._parser().parse_args(argv)
    assert args.command == command and command in cli.COMMANDS


@pytest.mark.parametrize("argv", [["celular"], ["hoje"], ["casa", "lista"], ["pedir", "x"], ["voz"], ["ligar", "x"],
                                  ["phone", "rotina"], ["phone", "share", "--publicar"]])
def test_old_and_removed_commands_are_refused(argv):
    with pytest.raises(SystemExit):
        cli._parser().parse_args(argv)


@pytest.mark.parametrize("argv", [["phone", "--no-mirror"], ["phone", "open", "--no-mirror"]])
def test_phone_no_mirror_works_with_and_without_open(argv):
    assert cli._parser().parse_args(argv).no_mirror is True


def test_every_smarthome_action_maps_to_a_device_action():
    assert set(cli.SMARTHOME_ACTIONS.values()) == {"turn_on", "turn_off", "toggle", "brightness", "color", "white"}


def test_share_without_video_answers_in_json(capsys):
    assert cli.main(["phone", "share", "--network", "tiktok"]) == 1
    assert "vídeo" in json.loads(capsys.readouterr().out)["error"]


def test_today_mark_needs_an_item(capsys):
    assert cli.main(["today", "done"]) == 2
    assert "id do item" in capsys.readouterr().out


def test_remote_on_and_status(tmp_path, monkeypatch, capsys):
    from mylinux import service

    monkeypatch.setattr(remote_config, "DIR", tmp_path / "remote")
    monkeypatch.setattr(remote_config, "CONFIG_FILE", tmp_path / "remote" / "remote.json")
    monkeypatch.setattr(service, "sync", lambda: "serviço sincronizado")
    monkeypatch.setattr("mylinux.remote.network.lan_addresses", lambda: ["192.0.2.10"])
    monkeypatch.setattr("mylinux.remote.network.firewall_enabled", lambda: False)
    monkeypatch.setattr("mylinux.remote.tls.fingerprint", lambda: "ab" * 32)
    assert cli.main(["remote", "on"]) == 0
    out = capsys.readouterr().out
    assert "ligado, porta 47380" in out and "192.0.2.10" in out and "ABAB ABAB" in out
    assert remote_config.RemoteConfig.load().enabled


def test_service_status_prints_a_portuguese_label(monkeypatch, capsys):
    from mylinux import service

    monkeypatch.setattr(service, "status", lambda: service.ACTIVE)
    assert cli.main(["service", "status"]) == 0
    assert capsys.readouterr().out.strip() == "serviço: ativo"


def test_shell_status_prints_a_portuguese_label(monkeypatch, capsys):
    from mylinux import shell

    monkeypatch.setattr(shell, "state", lambda: shell.NEEDS_RELOGIN)
    monkeypatch.setattr(shell, "installed_version", lambda: 3)
    monkeypatch.setattr(shell, "packaged_version", lambda: 4)
    assert cli.main(["shell", "status"]) == 0
    assert capsys.readouterr().out.startswith(f"extensão: {shell.STATE_TEXT[shell.NEEDS_RELOGIN]} (versão 3 instalada")


def test_hook_state_follows_the_settings_file(tmp_path):
    from mylinux.claude import settings

    path = tmp_path / "settings.json"
    assert cli._hook_state(path).startswith("desligado")
    settings.install(path, tmp_path / settings.SCRIPT_NAME, tmp_path / "inbox")
    assert cli._hook_state(path) == "ligado"


def test_gui_help_lists_every_page(capsys):
    from mylinux.features import FEATURES

    with pytest.raises(SystemExit):
        cli.main(["gui", "--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert all(feature.id in out for feature in FEATURES)
