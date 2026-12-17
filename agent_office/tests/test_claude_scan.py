from datetime import datetime, timezone
import json
import os
import time

from agent_office.claude_scan import ACTIVE_SECONDS, scan


def _row(cwd, timestamp, kind="assistant", *, stop="end_turn", content=None):
    return {
        "cwd": str(cwd),
        "timestamp": datetime.fromtimestamp(timestamp, timezone.utc).isoformat(),
        "type": kind,
        "message": {"stop_reason": stop, "content": content or "private text"},
    }


def _write(path, *rows, mtime=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    if mtime is not None:
        os.utime(path, (mtime, mtime))


def test_scope_groups_subagents_and_ignores_private_fields(tmp_path):
    now = int(time.time())
    root = tmp_path / "office"
    cwd = root / "nested"
    project = tmp_path / ".claude" / "projects" / "any-encoding"
    _write(project / "main.jsonl", _row(cwd, now - 20))
    _write(project / "sibling.jsonl", _row(tmp_path / "office-other", now - 5))
    _write(project / "old.jsonl", _row(root, now - 86_401), mtime=now - 86_401)
    child = project / "main" / "subagents" / "agent-private-name.jsonl"
    _write(child, _row(cwd, now - 5, "user"))
    _write(
        child.with_suffix(".meta.json"),
        {"finished": True, "description": "private description"},
        mtime=now - 4,
    )
    _write(child.with_name("agent-outside.jsonl"), _row(tmp_path, now - 5))

    assert scan(tmp_path, root, now - 86_400, now) == [
        {
            "id": "main",
            "cwd": str(cwd),
            "updated": now - 4,
            "agents": [
                {"name": "Claude", "status": "idle", "activity": "대기 중",
                 "updated": now - 20},
                {"name": "하위 에이전트 1", "status": "done", "activity": "작업 완료",
                 "updated": now - 4},
            ],
        }
    ]


def test_question_changes_to_working_after_tool_result_and_ages_out(tmp_path):
    now = int(time.time())
    root = tmp_path / "office"
    log = tmp_path / ".claude" / "projects" / "office" / "session.jsonl"
    _write(
        log,
        _row(
            root, now, stop="tool_use",
            content=[{"type": "tool_use", "name": "AskUserQuestion",
                      "input": {"question": "private question"}}],
        ),
    )
    with log.open("ab") as stream:
        stream.write(b'{"type":"assistant","message":')
    session, = scan(tmp_path, root, now - 60, now)
    assert session["agents"][0]["status"] == "waiting"
    assert "private question" not in str(session)

    with log.open("a") as stream:
        stream.write("\n")
        stream.write(json.dumps(
            _row(root, now + 1, "user", content=[{"type": "tool_result"}])
        ))
        stream.write("\n")
    session, = scan(tmp_path, root, now - 60, now + 1)
    assert session["agents"][0]["status"] == "working"
    session, = scan(tmp_path, root, now - 60, now + ACTIVE_SECONDS + 2)
    assert session["agents"][0]["status"] == "unknown"


def test_registered_session_without_transcript(tmp_path):
    now = int(time.time())
    root = tmp_path / "office"
    _write(
        tmp_path / ".claude" / "sessions" / "42.json",
        {"sessionId": "registered", "cwd": str(root), "status": "working",
         "statusUpdatedAt": (now - 2) * 1000, "updatedAt": now * 1000,
         "name": "private title"},
    )
    session, = scan(tmp_path, root, now - 60, now)
    assert session["id"] == "registered"
    assert session["updated"] == now
    assert session["agents"][0]["status"] == "working"
    assert "private title" not in str(session)


def _tool(cwd, timestamp, name, inputs):
    return _row(
        cwd, timestamp, stop="tool_use",
        content=[{"type": "tool_use", "name": name, "input": inputs}],
    )


def test_opt_in_assignments_and_focus_clear_on_next_turn(tmp_path):
    now = int(time.time())
    root = tmp_path / "office"
    project = tmp_path / ".claude" / "projects" / "office"
    log = project / "session.jsonl"
    child = project / "session" / "subagents" / "agent-1.jsonl"
    rows = [
        {"type": "ai-title", "aiTitle": "Update service"},
        _row(root, now - 8, "user", content="private prompt"),
        _tool(root, now - 7, "TodoWrite", {"todos": [
            {"status": "completed", "content": "Finished work"},
            {"status": "in_progress", "content": "Fix route handling"},
        ]}),
        _tool(root, now - 6, "Edit", {
            "file_path": "/private/location/server.py", "new_string": "private content",
        }),
        _row(
            root, now - 5, "user",
            content=[{"type": "tool_result", "content": "private"}]
        ),
    ]
    _write(log, *rows)
    _write(child, _tool(root, now - 3, "Bash", {
        "command": "python -m pytest /private/arguments",
        "description": "private shell description",
    }))
    _write(child.with_suffix(".meta.json"), {"description": "Check route behavior"})

    session, = scan(tmp_path, root, now - 60, now)
    assert all(
        "task" not in agent and "focus" not in agent for agent in session["agents"]
    )

    session, = scan(tmp_path, root, now - 60, now, tasks=True)
    main, worker = session["agents"]
    assert main["task"] == "Fix route handling"
    assert main["focus"] == "server.py 편집"
    assert worker["task"] == "Check route behavior"
    assert worker["focus"] == "pytest 테스트 실행"
    assert "private" not in str(session)

    _write(log, *rows, _row(root, now, "user", content="next private prompt"))
    session, = scan(tmp_path, root, now - 60, now, tasks=True)
    assert session["agents"][0]["task"] == "Update service"
    assert "focus" not in session["agents"][0]


def test_unsafe_labels_and_free_form_messages_are_omitted(tmp_path):
    now = int(time.time())
    root = tmp_path / "office"
    log = tmp_path / ".claude" / "projects" / "office" / "session.jsonl"
    _write(
        log,
        {"type": "custom-title", "customTitle": "token: private"},
        _row(root, now - 2, "user", content="this is a private user request"),
        _tool(root, now - 1, "Read", {"file_path": "/tmp/key.pem"}),
        _row(root, now, content="this is a private assistant response"),
    )
    session, = scan(tmp_path, root, now - 60, now, tasks=True)
    assert "task" not in session["agents"][0]
    assert "focus" not in session["agents"][0]
