from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from agent_office.antigravity_scan import scan


NOW = datetime(2026, 12, 17, 5, 0, tzinfo=timezone.utc).timestamp()
SINCE = NOW - 86_400
IDLE = "CASCADE_RUN_STATUS_IDLE"
BUSY = "CASCADE_RUN_STATUS_BUSY"


def workspace(path):
    return json.dumps([path.as_uri()])


def row(session_id, paths, age=15, status=IDLE, parent="", killed=0,
        title="private title"):
    stamp = datetime.fromtimestamp(NOW - age, timezone.utc).isoformat(sep=" ")
    return session_id, paths, stamp, status, parent, killed, title


def make_store(home, rows, profile="antigravity-cli"):
    store = home / ".gemini" / profile
    (store / "conversations").mkdir(parents=True)
    with closing(sqlite3.connect(store / "conversation_summaries.db")) as db:
        db.execute("""CREATE TABLE conversation_summaries (
            conversation_id TEXT PRIMARY KEY, workspace_uris TEXT,
            last_modified_time DATETIME, status TEXT, parent_conversation_id TEXT,
            killed INTEGER, title TEXT
        )""")
        db.executemany(
            "INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?,?)", rows,
        )
        db.commit()
    return store


def make_step(store, session_id, step_type, status):
    path = store / "conversations" / f"{session_id}.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute("""CREATE TABLE steps (
            idx INTEGER PRIMARY KEY, step_type INTEGER, status INTEGER,
            step_payload BLOB, metadata BLOB
        )""")
        db.execute("INSERT INTO steps VALUES (0, ?, ?, ?, ?)", (
            step_type, status, b"private command", b"private argument",
        ))
        db.commit()
    return path


def test_scope_and_grouping_with_an_older_parent(tmp_path):
    root = tmp_path / "workspace with spaces"
    member = root / "nested"
    member.mkdir(parents=True)
    external = tmp_path / "workspace with spaces external"
    external.mkdir()
    (root / "link").symlink_to(external, target_is_directory=True)
    store = make_store(tmp_path, [
        row("main", workspace(root), age=90_000),
        row("child-one", workspace(member), status=BUSY, parent="main"),
        row("child-two", "[]", age=5, parent="child-one"),
        row("outside-child", workspace(external), parent="main"),
        row("ancestor", workspace(tmp_path)),
        row("escaped", workspace(root / "link")),
        row("remote", '["file://remote.example' + root.as_posix() + '"]'),
        row("malformed", "{", parent="main"),
        row("unknown-cwd", "[]"),
        row("unrelated-old", workspace(root), age=90_000),
    ])
    make_step(store, "child-one", 86, 2)
    make_step(store, "child-two", 2, 3)
    result = scan(tmp_path, root, SINCE, NOW)
    assert result == [{
        "id": "main",
        "cwd": str(root),
        "updated": NOW - 5,
        "agents": [
            {"name": "메인 에이전트", "status": "idle", "activity": "대기 중",
             "updated": NOW - 90_000},
            {"name": "보조 에이전트 1", "status": "working", "activity": "파일 편집 중",
             "updated": NOW - 15},
            {"name": "보조 에이전트 2", "status": "done", "activity": "작업 완료",
             "updated": NOW - 5},
        ],
    }]


def test_safe_activities_and_stale_states(tmp_path):
    root = tmp_path / "workspace"
    paths = workspace(root)
    store = make_store(tmp_path, [
        row("command", paths, status=BUSY),
        row("waiting", paths),
        row("error", paths),
        row("stale", paths, age=600, status=BUSY),
        row("stale-wait", paths, age=600),
        row("killed", paths, status=BUSY, killed=1),
        row("partial", paths, status=""),
    ], profile="antigravity")
    make_step(store, "command", 21, 2)
    make_step(store, "waiting", 138, 9)
    make_step(store, "error", 17, 3)
    make_step(store, "stale-wait", 138, 9)
    (store / "conversations" / "partial.db").write_bytes(b"incomplete")
    result = scan(tmp_path, root, SINCE, NOW)
    assert "private" not in repr(result)
    assert {item["id"]: item["agents"][0]["status"] for item in result} == {
        "command": "working",
        "waiting": "waiting",
        "error": "error",
        "stale": "unknown",
        "stale-wait": "unknown",
        "killed": "done",
        "partial": "unknown",
    }


def test_recent_wal_updates_are_visible(tmp_path):
    root = tmp_path / "workspace"
    store = make_store(tmp_path, [row("live", workspace(root), status=BUSY)])
    path = make_step(store, "live", 86, 2)
    with closing(sqlite3.connect(path)) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        initial = scan(tmp_path, root, SINCE, NOW)
        assert initial[0]["agents"][0]["status"] == "working"
        writer.execute("INSERT INTO steps VALUES (1, 138, 9, NULL, NULL)")
        writer.commit()
        assert scan(tmp_path, root, SINCE, NOW)[0]["agents"][0]["status"] == "waiting"


def test_incomplete_summaries_and_no_source_writes(tmp_path):
    root = tmp_path / "workspace"
    store = make_store(tmp_path, [row("idle", workspace(root))])
    path = store / "conversation_summaries.db"
    with closing(sqlite3.connect(path)) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        writer.execute("UPDATE conversation_summaries SET title = 'private note'")
        writer.commit()
    mtime = path.stat().st_mtime_ns
    assert scan(tmp_path, root, SINCE, NOW)[0]["agents"][0]["status"] == "idle"
    assert all(not Path(f"{path}-{suffix}").exists() for suffix in ("wal", "shm"))
    assert path.stat().st_mtime_ns == mtime
    path.write_bytes(b"incomplete")
    assert scan(tmp_path, root, SINCE, NOW) == []


def test_task_titles_are_opt_in_and_scoped_to_the_agent(tmp_path):
    root = tmp_path / "workspace"
    paths = workspace(root)
    store = make_store(tmp_path, [
        row("main", paths, age=90_000),
        row("child-one", paths, parent="main", title="테스트 확인"),
        row("child-two", paths, parent="main", title=""),
        row("child-three", paths, parent="main", title="api key=private-example"),
        row("other", workspace(tmp_path / "outside")),
    ])
    with closing(sqlite3.connect(store / "conversation_summaries.db")) as db:
        # Invalid UTF-8 in excluded fields catches accidental broad reads.
        db.execute("ALTER TABLE conversation_summaries ADD COLUMN preview TEXT")
        db.execute("UPDATE conversation_summaries SET preview = CAST(X'FF' AS TEXT)")
        db.execute(
            "UPDATE conversation_summaries SET title = CAST(X'FF' AS TEXT) "
            "WHERE conversation_id IN ('main', 'other')"
        )
        db.commit()
    make_step(store, "child-two", 21, 2)

    default = scan(tmp_path, root, SINCE, NOW)
    with closing(sqlite3.connect(store / "conversation_summaries.db")) as db:
        db.execute(
            "UPDATE conversation_summaries SET title = ? "
            "WHERE conversation_id = 'main'",
            ("  결과 정리  ",),
        )
        db.commit()
    extended = scan(tmp_path, root, SINCE, NOW, tasks=True)
    assert [a.pop("task", None) for a in extended[0]["agents"]] == [
        "결과 정리", "테스트 확인", None, None,
    ]
    assert extended == default
