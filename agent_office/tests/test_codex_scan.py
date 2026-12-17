import json
import os

from agent_office import codex_scan


NOW = 1_800_000_000.0
SINCE = NOW - 24 * 3600
ROOT_ID = "12345678-1234-1234-1234-123456789abc"


def record(kind, timestamp=NOW, **payload):
    return json.dumps({"type": kind, "timestamp": timestamp, "payload": payload})


def event(name, timestamp=NOW, **payload):
    return record("event_msg", timestamp, type=name, **payload)


def response(kind, timestamp=NOW, **payload):
    return record("response_item", timestamp, type=kind, **payload)


def rollout(
    home, cwd, thread_id, *rows, metadata_time=NOW - 3600, mtime=NOW, **metadata
):
    path = (
        home / ".codex" / "sessions" / "2027" / "01" / "15"
        / f"rollout-2027-01-15T00-00-00-{thread_id}.jsonl"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    header = record(
        "session_meta",
        metadata_time,
        id=thread_id,
        cwd=str(cwd),
        **metadata,
    )
    path.write_text("\n".join([header, *rows, ""]), encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


def append(path, text, timestamp):
    with path.open("a", encoding="utf-8") as handle:
        handle.write(text)
    os.utime(path, (timestamp, timestamp))


def test_groups_nested_subagents_and_filters_workspace(tmp_path):
    root = tmp_path / "project"
    rollout(
        tmp_path, root, ROOT_ID, event("task_complete", SINCE - 1),
        metadata_time=SINCE - 20, mtime=SINCE - 1,
    )
    rollout(
        tmp_path, root / "subdir", "child",
        event("task_complete", NOW - 20),
        source={
            "subagent": {
                "thread_spawn": {
                    "parent_thread_id": ROOT_ID,
                    "agent_nickname": "PRIVATE NICKNAME",
                }
            }
        },
        session_id="different-session-id",
    )
    rollout(
        tmp_path, root / "subdir", "nested",
        event("task_started", NOW - 30),
        response("reasoning", NOW - 10, content="PRIVATE THOUGHT"),
        parent_thread_id="child",
    )
    rollout(tmp_path, tmp_path / "project-other", "outside", event("task_complete"))
    rollout(tmp_path, tmp_path, "ancestor", event("task_complete"))
    root.mkdir()
    (root / "outside").symlink_to(tmp_path / "project-other", target_is_directory=True)
    rollout(tmp_path, root / "outside", "escaped", event("task_complete"))

    sessions = codex_scan.scan(tmp_path, root, SINCE, NOW)
    assert len(sessions) == 1
    session = sessions[0]
    assert session["id"] == ROOT_ID
    assert session["cwd"] == str(root)
    assert session["updated"] == NOW - 10
    assert [agent["status"] for agent in session["agents"]] == [
        "done", "done", "working"
    ]
    assert "PRIVATE" not in json.dumps(sessions)


def test_waiting_staleness_and_terminal_events(tmp_path):
    root = tmp_path / "project"
    rollout(
        tmp_path, root, "waiting",
        event("task_started", NOW - 220, turn_id="turn"),
        response("custom_tool_call", NOW - 200, call_id="call", name="exec",
                 input="await tools.mcp__message_user__request_user_input({});"),
        event("token_count", NOW - 10),
        event("task_complete", NOW - 5, turn_id="past-turn"),
        metadata_time=NOW - 300,
    )
    rollout(
        tmp_path, root, "stale",
        event("task_started", NOW - 200),
        event("token_count"),
        metadata_time=NOW - 300,
    )
    rollout(tmp_path, root, "stopped", event("turn_aborted"))
    rollout(tmp_path, root, "failed", event("error", message="PRIVATE ERROR"))
    rollout(
        tmp_path, root, "warning",
        event("task_started"),
        event("error", will_retry=True),
    )
    agents = {
        session["id"]: session["agents"][0]
        for session in codex_scan.scan(tmp_path, root, SINCE, NOW)
    }
    assert agents["waiting"]["status"] == "waiting"
    assert agents["waiting"]["activity"] == "사용자 입력 대기"
    assert agents["waiting"]["updated"] == NOW - 200
    assert agents["stale"]["status"] == "unknown"
    assert agents["stopped"]["status"] == "idle"
    assert agents["failed"]["status"] == "error"
    assert agents["warning"]["status"] == "working"

    sessions = codex_scan.scan(tmp_path, root, SINCE, NOW + codex_scan.WAITING_TIMEOUT)
    waiting = next(session for session in sessions if session["id"] == "waiting")
    assert waiting["agents"][0]["status"] == "unknown"


def test_resumes_partial_line_and_discards_invalid_records(tmp_path):
    root = tmp_path / "project"
    path = rollout(
        tmp_path, root, "append",
        "garbage",
        response("custom_tool_call", call_id="call", name="exec",
                 input="await tools.apply_patch('PRIVATE PATCH');"),
    )

    def agent():
        return codex_scan.scan(tmp_path, root, SINCE, NOW + 2)[0]["agents"][0]

    assert agent()["activity"] == "파일 편집 중"
    completion = event("task_complete", NOW + 1, last_agent_message="PRIVATE FINAL")
    append(path, completion[:25], NOW + 1)
    assert agent()["activity"] == "파일 편집 중"
    append(path, completion[25:] + "\n", NOW + 2)
    assert agent() == {
        "name": "Codex",
        "status": "done",
        "activity": "작업 완료",
        "updated": NOW + 1,
    }


def test_approval_response_and_tail_start(tmp_path, monkeypatch):
    root = tmp_path / "project"
    monkeypatch.setattr(codex_scan, "TAIL_BYTES", 512)
    path = rollout(
        tmp_path, root, "long",
        response("message", role="developer", content="x" * 2500),
        response("function_call", call_id="approval-call", name="request_approval"),
    )

    def agent():
        return codex_scan.scan(tmp_path, root, SINCE, NOW + 2)[0]["agents"][0]

    assert agent()["activity"] == "승인 대기"
    append(
        path, response("function_call_output", NOW + 1, call_id="other") + "\n", NOW + 1
    )
    assert agent()["status"] == "waiting"
    append(
        path,
        response("function_call_output", NOW + 2, call_id="approval-call") + "\n",
        NOW + 2,
    )
    assert agent()["status"] == "working"


def test_opt_in_task_details_follow_turn_and_keep_only_safe_targets(tmp_path):
    root = tmp_path / "project"
    path = rollout(
        tmp_path, root, "task",
        event("task_started", NOW - 5, turn_id="one"),
        response("message", NOW - 4, role="user", content="PRIVATE PROMPT"),
        response(
            "function_call", NOW - 3, name="update_plan",
            arguments=json.dumps(
                {"plan": [{"step": "Verify API", "status": "in_progress"}]}
            ),
        ),
        event(
            "item_completed", NOW - 2, turn_id="one",
            item={
                "type": "CommandExecution",
                "command": ["/bin/bash", "-lc", "python -m pytest PRIVATE_ARGUMENT"],
            },
        ),
        response("reasoning", NOW - 1, summary="PRIVATE REASONING"),
        thread_name="API maintenance",
    )

    def agent(tasks=False):
        sessions = codex_scan.scan(tmp_path, root, SINCE, NOW + 4, tasks=tasks)
        return sessions[0]["agents"][0]

    assert agent().keys() == {"name", "status", "activity", "updated"}
    details = agent(tasks=True)
    assert (details["task"], details["focus"]) == (
        "Verify API", "pytest 테스트 실행"
    )
    assert "PRIVATE" not in json.dumps(details)
    assert agent().keys() == {"name", "status", "activity", "updated"}

    append(path, event("task_started", NOW + 1, turn_id="two") + "\n", NOW + 1)
    details = agent(tasks=True)
    assert details["task"] == "API maintenance"
    assert "focus" not in details

    change = {
        "type": "FileChange",
        "changes": {"/PRIVATE_DIRECTORY/server.py": {"diff": "PRIVATE PATCH"}},
    }
    append(
        path,
        event("item_completed", NOW + 2, turn_id="two", item=change) + "\n",
        NOW + 2,
    )
    details = agent(tasks=True)
    assert details["focus"] == "server.py 편집"
    assert "PRIVATE" not in json.dumps(details)


def test_subagent_metadata_and_structured_plan_priority(tmp_path):
    root = tmp_path / "project"
    rollout(tmp_path, root, ROOT_ID, event("task_started", NOW - 3))
    path = rollout(
        tmp_path, root, "worker",
        event("task_started", NOW - 2),
        event(
            "plan_updated", NOW - 1,
            plan=[
                {"step": "Future step", "status": "pending"},
                {"step": "Run compatibility checks", "status": "in_progress"},
            ],
        ),
        parent_thread_id=ROOT_ID,
        agent_path="/PRIVATE_PARENT/compat_worker",
    )

    def worker():
        sessions = codex_scan.scan(tmp_path, root, SINCE, NOW + 2, tasks=True)
        return sessions[0]["agents"][1]

    assert worker()["task"] == "Run compatibility checks"
    append(path, event("plan_updated", NOW + 1, plan=[]) + "\n", NOW + 1)
    assert worker()["task"] == "compat_worker"
