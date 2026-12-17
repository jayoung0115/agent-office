import json
from pathlib import Path

from agent_office import server
from agent_office.names import add_names


def test_snapshot_scope_privacy_and_source_failure(monkeypatch, tmp_path):
    root = tmp_path / "selected"
    root.mkdir()
    agent = {
        "name": "Codex", "status": "working", "updated": 42,
        "activity": "파일 검색 중", "input": "secret",
    }

    def scan(home, workspace, since, now):
        assert now - since == 7200
        assert workspace == root
        return [
            dict(id="main", cwd=str(root / "nested"), agents=[agent],
                 updated=42, title="secret")
        ]

    def fail(*args):
        raise OSError("secret")

    monkeypatch.setattr(server, "SCANNERS", {"Codex": scan, "Failed": fail})
    path = tmp_path / ".codex" / "session_index.jsonl"
    path.parent.mkdir()
    path.write_text('{"id":"main","thread_name":"개발팀"}\n')
    office = server.Office(root, 2, home=tmp_path)
    data = office.snapshot()
    assert data["sessions"][0]["path"] == "nested"
    assert data["failures"] == ["Failed"]
    assert "title" not in data["sessions"][0]
    assert "secret" not in json.dumps(data)
    assert str(tmp_path) not in json.dumps(data)
    assert office.snapshot() is data

    data = server.Office(root, 2, home=tmp_path, names=True).snapshot()
    assert data["sessions"][0]["title"] == "개발팀"
    assert "secret" not in json.dumps(data)


def test_named_sessions_skip_invalid_and_unrelated_rows(tmp_path):
    folder = tmp_path / ".claude" / "sessions"
    folder.mkdir(parents=True)
    (folder / "1.json").write_text('{"sessionId":"a","name":"one    two"}')
    (folder / "2.json").write_text('{"sessionId":"b","name":"other"}')
    (folder / "3.json").write_text("{")
    sessions = [{"provider": "Claude Code", "id": "a"}]
    add_names(tmp_path, sessions)
    assert sessions == [{"provider": "Claude Code", "id": "a", "title": "one two"}]


def test_demo_is_self_contained_and_has_no_user_data():
    page = server.page().decode()
    assert "/*APP*/" not in page
    assert "const Pixels" in page and "function example()" in page
    assert str(Path.home()) not in page
    assert '<script src=' not in page
    assert "https://" not in page


def test_task_mode_filters_fields_and_never_assigns_main_title_to_children(
    tmp_path, monkeypatch
):
    def scan(home, root, since, now, tasks=False):
        agent = dict(name="a", status="working", activity="파일 편집 중", updated=now)
        agents = [
            dict(agent, focus="app.js 편집", input="private"),
            dict(agent, task="리뷰", focus="secret: private"),
            agent,
        ]
        return [dict(id="team", cwd=str(root), updated=now, agents=agents)]

    monkeypatch.setattr(server, "SCANNERS", {"Codex": scan})
    folder = tmp_path / ".codex"
    folder.mkdir()
    (folder / "session_index.jsonl").write_text(
        '{"id":"team","thread_name":"로그인 구현"}'
    )
    base = server.Office(tmp_path, home=tmp_path).snapshot()["sessions"][0]
    assert all("task" not in a and "focus" not in a for a in base["agents"])
    data = server.Office(tmp_path, home=tmp_path, tasks=True).snapshot()
    assert "private" not in str(data)
    assert "title" not in data["sessions"][0]
    main, child, other = data["sessions"][0]["agents"]
    assert main["task"] == "로그인 구현"
    assert main["focus"] == "app.js 편집"
    assert child["task"] == "리뷰"
    assert "focus" not in child
    assert "task" not in other
