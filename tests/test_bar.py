import json
import os
from datetime import datetime, timedelta, timezone

from mylinux.bar import claude, model

UTC = timezone.utc


def line(when: datetime, message_id: str, input_tokens=10, output=5, creation=100, read=1000, model_name="claude-opus-5-5"):
    return json.dumps(
        {
            "type": "assistant",
            "timestamp": when.isoformat().replace("+00:00", "Z"),
            "requestId": f"req-{message_id}",
            "message": {
                "id": message_id,
                "model": model_name,
                "usage": {
                    "input_tokens": input_tokens,
                    "output_tokens": output,
                    "cache_creation_input_tokens": creation,
                    "cache_read_input_tokens": read,
                },
            },
        }
    )


def test_parse_line_counts_input_output_and_cache_creation():
    key, entry = claude.parse_line(line(datetime(2026, 10, 23, 12, 0, tzinfo=UTC), "a"))
    assert key == "a:req-a"
    assert entry.tokens == 115
    assert entry.cache_read == 1000
    assert claude.parse_line('{"type": "user", "message": {"content": "hello"}}') is None
    assert claude.parse_line("not json") is None


def test_window_starts_on_the_hour_and_lasts_five_hours():
    t = datetime(2026, 10, 23, 13, 40, tzinfo=UTC)
    entries = [claude.parse_line(line(t + timedelta(minutes=m), f"m{m}"))[1] for m in (0, 30, 200)]
    start, chosen = claude.current_window(entries, t + timedelta(hours=3))
    assert start == datetime(2026, 10, 23, 13, 0, tzinfo=UTC)
    assert len(chosen) == 3
    assert claude.current_window(entries, datetime(2026, 10, 23, 18, 0, tzinfo=UTC)) is None


def test_message_after_the_window_opens_a_new_one():
    t = datetime(2026, 10, 23, 8, 10, tzinfo=UTC)
    entries = [claude.parse_line(line(t, "a"))[1], claude.parse_line(line(t + timedelta(hours=5, minutes=5), "b"))[1]]
    start, chosen = claude.current_window(entries, t + timedelta(hours=6))
    assert start == datetime(2026, 10, 23, 13, 0, tzinfo=UTC)
    assert [e.when for e in chosen] == [t + timedelta(hours=5, minutes=5)]


def test_reader_is_incremental_and_deduplicates(tmp_path):
    now = datetime.now(UTC).replace(microsecond=0)
    project = tmp_path / "projects" / "-home-x"
    project.mkdir(parents=True)
    transcript = project / "s1.jsonl"
    first = line(now - timedelta(minutes=10), "a")
    transcript.write_text(first + "\n" + first + "\n", encoding="utf-8")
    reader = claude.UsageReader(root=tmp_path / "projects")
    assert len(reader.update(now)) == 1

    second = line(now - timedelta(minutes=5), "b", model_name="claude-haiku-5-5")
    with transcript.open("a", encoding="utf-8") as handle:
        handle.write(second[:30])
    assert len(reader.update(now)) == 1
    with transcript.open("a", encoding="utf-8") as handle:
        handle.write(second[30:] + "\n")
    entries = reader.update(now)
    assert len(entries) == 2

    data = claude.summary(entries, now, sessions=2)
    assert data["tokens"] == 230
    assert data["messages"] == 2
    assert data["sessions"] == 2
    assert set(data["models"]) == {"claude-opus-5-5", "claude-haiku-5-5"}
    assert datetime.fromisoformat(data["reset"]) - datetime.fromisoformat(data["start"]) == timedelta(hours=5)


def test_old_transcripts_are_ignored(tmp_path):
    now = datetime.now(UTC)
    project = tmp_path / "projects" / "-home-x"
    project.mkdir(parents=True)
    old = project / "old.jsonl"
    old.write_text(line(now - timedelta(days=2), "z") + "\n", encoding="utf-8")
    stamp = (now - timedelta(days=2)).timestamp()
    os.utime(old, (stamp, stamp))
    assert claude.UsageReader(root=tmp_path / "projects").update(now) == []


def test_usage_follows_the_claude_config_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "account"))
    assert claude.UsageReader().root == tmp_path / "account" / "projects"
    (tmp_path / "account" / "sessions").mkdir(parents=True)
    (tmp_path / "account" / "sessions" / f"{os.getpid()}.json").write_text("{}")
    (tmp_path / "account" / "sessions" / "notes.json").write_text("{}")
    assert claude.active_sessions() == 1
    assert claude.OUTPUT.name == "claude-usage.json"


def test_bar_modules_load_with_defaults(monkeypatch):
    saved = {"modules": [{"type": "claude", "enabled": True, "box": "left", "options": {"limit": 5000}}, {"type": "x"}]}
    monkeypatch.setattr(model.shell, "read_json", lambda key, fallback: saved)
    modules = model.load()
    assert [m["type"] for m in modules][0] == "claude"
    assert {m["type"] for m in modules} == set(model.MODULES)
    claude_module = modules[0]
    assert claude_module["enabled"] and claude_module["box"] == "left" and claude_module["options"]["limit"] == 5000
    assert all(not m["enabled"] for m in modules[1:])
    assert model.enabled("claude") and not model.enabled("media")
    assert model.enabled_kinds() == {"claude"}


def test_module_ids_follow_the_feature_ids():
    assert {"games", "today", "smarthome", "phone"} <= set(model.MODULES)
    assert model.DEFAULTS["games"]["options"] == {"always": True}
    assert model.DEFAULTS["smarthome"]["options"] == {"summary": True}
    assert set(model.WATCHED_MODULES) <= set(model.SERVICE_MODULES) <= set(model.MODULES)


def test_every_bar_module_has_options_on_the_page():
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from mylinux.bar.page import BarPage

    missing = [kind for kind in model.MODULES if not hasattr(BarPage, f"_options_{kind}")]
    assert missing == []
