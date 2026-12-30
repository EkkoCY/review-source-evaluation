import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src/pipeline"), str(ROOT / "tests")]

import check_timestamps  # noqa: E402
import collect  # noqa: E402
import eda  # noqa: E402
import process  # noqa: E402
from fake_play import FakePlay  # noqa: E402
from google_play_scraper.features import reviews as lib  # noqa: E402

APPS = [("com.a", 6), ("com.b", 3), ("com.short", 5)]


def go(tmp_path, monkeypatch, fake, extra=()):
    plan = json.loads((ROOT / "config/collection_plan.json").read_text())
    plan["apps"] = [{"app_id": a, "name": a, "category": "test", "pages": p} for a, p in APPS]
    plan["language_probe"].update(app_ids=["com.a"], langs=["es"])
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    monkeypatch.setattr(lib, "post", fake.post)
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)
    monkeypatch.setattr(collect, "app_details", lambda *a, **k: {"title": "x", "score": 4.1, "histogram": [10, 0, 0, 0, 90]})
    monkeypatch.setattr(sys, "argv", ["collect", "--plan", str(tmp_path / "plan.json"), "--raw-dir", str(tmp_path / "data/raw"), *extra])
    rc = collect.main()
    run = process.latest_run(tmp_path / "data/raw")
    return rc, run, json.loads((run / "manifest.json").read_text())


def test_deep_pagination_retry_and_end_of_history(tmp_path, monkeypatch):
    rc, run, man = go(tmp_path, monkeypatch, FakePlay(fail_on={3}, short_apps={"com.short"}))
    assert rc == 0
    assert man["main"]["com.a"]["records"] == 1200
    assert sum(p["retries"] for p in man["main"]["com.a"]["pages"]) == 1
    assert man["main"]["com.short"]["records"] == 450
    assert man["main"]["com.short"]["stop_reason"] == "history_exhausted"
    raw = process.load_raw(run / "main")
    assert raw.reviewId.is_unique
    assert "Secret Name" not in (run / "main/com.a.jsonl").read_text()


def test_persistent_failure_is_reported_then_resumed(tmp_path, monkeypatch):
    rc, run, man = go(tmp_path, monkeypatch, FakePlay(fail_on={2, 3, 4, 5}))
    assert rc == 1 and man["main"]["com.a"]["stop_reason"] == "error" and man["main"]["com.a"]["records"] == 200
    rc, run2, man = go(tmp_path, monkeypatch, FakePlay(), ("--resume", run.name))
    assert rc == 0 and run2 == run and man["main"]["com.a"]["records"] == 1200


def test_eda_end_to_end_keeps_raw_and_publishes_no_text(tmp_path, monkeypatch):
    _, run, _ = go(tmp_path, monkeypatch, FakePlay(short_apps={"com.short"}))
    f = run / "main/com.a.jsonl"
    with f.open("a") as fh:  # one deliberate repeat ID
        fh.write(f.read_text().splitlines()[0] + "\n")
    before = {p: p.read_bytes() for p in run.rglob("*.jsonl")}
    monkeypatch.setattr(sys, "argv", ["eda", "--root", str(tmp_path)])
    eda.main()
    assert before == {p: p.read_bytes() for p in run.rglob("*.jsonl")}
    out = next((tmp_path / "results").glob("eda_*.json")).read_text()
    R = json.loads(out)
    assert R["rows_raw"] == 2251 and R["rows_processed"] == 2250
    assert R["duplicates"]["extra_copies_of_an_id"] == 1
    assert R["rows_balanced"] == 600 + 600 + 450
    assert R["length_cap"]["max_code_points"] == 500 and R["length_cap"]["payload_has_longer_copy"] == 0
    assert R["recheck"]["held_but_absent_from_reread"] == 0 and R["recheck"]["already_held"] == 600
    public = out + (tmp_path / "docs/eda-tables.md").read_text()
    for private in ("keeps crashing after", "Thanks for writing", "com.a-0"):
        assert private not in public
    csv = (tmp_path / "data/processed" / run.name / "reviews.csv").read_text()
    assert "👍👍" in csv and "Me encanta" in csv  # short and non-English rows survive


def test_longer_copy_in_payload_is_detected():
    from gplay_raw import _LongerTextSpec
    t = "x" * 60
    assert _LongerTextSpec().extract_content([0, 0, 0, 0, t, [t + "more"]]) is True
    assert _LongerTextSpec().extract_content([0, 0, 0, 0, t, []]) is False


@pytest.mark.skipif(sys.platform == "win32", reason="needs time.tzset")
def test_timestamps_do_not_depend_on_machine_timezone():
    c = check_timestamps.run()["checks"]
    assert c["library_datetime_is_naive"] and not c["library_text_identical_across_zones"]
    assert c["raw_epoch_to_utc_identical_across_zones"]


def test_cleaning_keeps_emoji_joiners_and_case():
    assert process.clean_text(" Great\u200b  APP\n👩\u200d💻 ") == "Great APP 👩\u200d💻"
