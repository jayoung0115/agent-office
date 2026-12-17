"""Read Claude Code workspace activity from local registration and transcript files."""

from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Optional

from .task_text import command_focus, file_label, safe_label


TAIL_BYTES = 2 * 1024 * 1024
ACTIVE_SECONDS = 180
TOOL_ACTIVITIES = {
    "Agent": "하위 에이전트 실행 중",
    "Task": "하위 에이전트 실행 중",
    "Bash": "명령 실행 중",
    "Read": "파일 읽는 중",
    "Edit": "파일 편집 중",
    "MultiEdit": "파일 편집 중",
    "Write": "파일 편집 중",
    "NotebookEdit": "노트북 편집 중",
    "Glob": "파일 찾는 중",
    "Grep": "파일 검색 중",
    "WebFetch": "웹 자료 읽는 중",
    "WebSearch": "웹 검색 중",
}
STATUS_ACTIVITIES = {
    "working": "작업 중",
    "waiting": "사용자 입력 대기 중",
    "idle": "대기 중",
    "done": "작업 완료",
    "error": "오류 발생",
    "unknown": "상태 확인 불가",
}
REGISTRATION_STATUSES = {
    "active": "working",
    "busy": "working",
    "running": "working",
    "working": "working",
    "waiting": "waiting",
    "waiting_for_input": "waiting",
    "idle": "idle",
    "done": "done",
    "error": "error",
}
FILE_ACTIONS = {
    "Read": "읽기",
    "Edit": "편집",
    "MultiEdit": "편집",
    "Write": "편집",
    "NotebookEdit": "편집",
}


@dataclass(frozen=True)
class Activity:
    status: str
    label: str
    updated: float


class TranscriptDetails:
    """Collect opt-in labels while traversing one transcript from newest to oldest."""

    def __init__(self, child: bool):
        self.title = ""
        self.assignment = None
        self.focus = ""
        self.turn_closed = False
        self.child = child

    def add(self, row: dict):
        kind = row.get("type")
        if not self.child and not self.title and kind in (
            "ai-title", "auto-title", "custom-title"
        ):
            self.title = (
                safe_label(row.get("customTitle"))
                or safe_label(row.get("autoTitle"))
                or safe_label(row.get("aiTitle"))
            )
        if (
            self.turn_closed
            or row.get("isMeta")
            or row.get("isVisibleInTranscriptOnly")
        ):
            return

        message = row.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if kind == "user" and not row.get("isCompactSummary"):
            if not row.get("sourceToolAssistantUUID") and not (
                isinstance(content, list) and any(
                    isinstance(block, dict) and block.get("type") == "tool_result"
                    for block in content
                )
            ):
                self.turn_closed = True
            return
        if kind != "assistant" or not isinstance(content, list):
            return
        for block in reversed(content):
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            tool = block.get("name")
            inputs = block.get("input")
            if not isinstance(tool, str) or not isinstance(inputs, dict):
                continue
            if not self.focus:
                self.focus = _tool_focus(tool, inputs)
            if self.assignment is None and tool in ("TodoWrite", "TaskUpdate"):
                self.assignment = _active_assignment(tool, inputs)

    def complete(self) -> bool:
        return self.turn_closed and (self.child or bool(self.title))

    def labels(self) -> dict:
        return {
            key: value
            for key, value in (
                ("task", self.assignment or self.title), ("focus", self.focus)
            )
            if value
        }


def _tool_focus(tool: str, inputs: dict) -> str:
    if tool == "Bash":
        return command_focus(inputs.get("command"))
    if tool in FILE_ACTIONS:
        target = file_label(inputs.get("file_path") or inputs.get("notebook_path"))
        return safe_label(f"{target} {FILE_ACTIONS[tool]}") if target else ""
    return ""


def _active_assignment(tool: str, inputs: dict) -> str:
    if tool == "TaskUpdate":
        if inputs.get("status") == "in_progress":
            return (
                safe_label(inputs.get("activeForm"))
                or safe_label(inputs.get("subject"))
            )
        return ""
    todos = inputs.get("todos")
    if isinstance(todos, list):
        for item in todos:
            if isinstance(item, dict) and item.get("status") == "in_progress":
                label = (
                    safe_label(item.get("content"))
                    or safe_label(item.get("activeForm"))
                )
                if label:
                    return label
    return ""


def _epoch(value) -> float:
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        try:
            value = float(value)
            if math.isfinite(value):
                return value / 1000 if value >= 1e11 else value
        except OverflowError:
            pass
    if isinstance(value, str):
        try:
            stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return stamp.replace(tzinfo=stamp.tzinfo or timezone.utc).timestamp()
        except (ValueError, OverflowError, OSError):
            pass
    return 0.0


def _absolute_path(value) -> Optional[Path]:
    if isinstance(value, str) and "\x00" not in value:
        path = Path(value)
        if path.is_absolute():
            try:
                return path.resolve()
            except (OSError, RuntimeError):
                pass
    return None


def _json_dict(line: bytes) -> dict:
    try:
        value = json.loads(line)
    except (ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


def _signature(path: Path):
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_ino, stat.st_size, stat.st_mtime_ns


def _mtime(signature) -> float:
    return signature[2] / 1e9 if signature else 0.0


@lru_cache(maxsize=256)
def _read_metadata(path: Path, signature) -> dict:
    if not signature or signature[1] > 512 * 1024:
        return {}
    try:
        with path.open("rb") as stream:
            return _json_dict(stream.read(512 * 1024))
    except OSError:
        return {}


def _activity(row: dict, timestamp: float, child: bool) -> Optional[Activity]:
    kind = row.get("type")
    if kind == "system":
        if row.get("subtype") == "turn_duration":
            status = "done" if child else "idle"
            return Activity(status, STATUS_ACTIVITIES[status], timestamp)
        return None
    if kind not in ("assistant", "user") or row.get("isMeta"):
        return None

    msg = row.get("message")
    if not isinstance(msg, dict):
        return None
    if kind == "user":
        if row.get("isCompactSummary") or row.get("isVisibleInTranscriptOnly"):
            return None
        return Activity("working", "요청 처리 중", timestamp)

    if row.get("isApiErrorMessage") or msg.get("stop_reason") == "refusal":
        return Activity("error", STATUS_ACTIVITIES["error"], timestamp)

    content = msg.get("content")
    if isinstance(content, list):
        for block in reversed(content):
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            tool = block.get("name")
            if tool in ("AskUserQuestion", "ExitPlanMode"):
                return Activity("waiting", STATUS_ACTIVITIES["waiting"], timestamp)
            if isinstance(tool, str):
                label = TOOL_ACTIVITIES.get(tool, "도구 실행 중")
                return Activity("working", label, timestamp)
    if msg.get("stop_reason") in ("end_turn", "stop_sequence", "max_tokens"):
        status = "done" if child else "idle"
        return Activity(status, STATUS_ACTIVITIES[status], timestamp)
    return Activity("working", "응답 작성 중", timestamp)


@lru_cache(maxsize=256)
def _read_transcript(path: Path, signature, child: bool, tasks: bool):
    cwd = event = None
    details = TranscriptDetails(child) if tasks else None
    if not signature:
        return cwd, event, {}
    try:
        with path.open("rb") as stream:
            start = max(0, signature[1] - TAIL_BYTES)
            stream.seek(start)
            if start:
                stream.readline(TAIL_BYTES)
            tail = stream.read(TAIL_BYTES)
            for line in reversed(tail.splitlines()):
                row = _json_dict(line)
                if not row or (not child and row.get("isSidechain")):
                    continue
                if cwd is None:
                    cwd = _absolute_path(row.get("cwd"))
                if event is None:
                    stamp = _epoch(row.get("timestamp")) or _mtime(signature)
                    event = _activity(row, stamp, child)
                if details is not None:
                    details.add(row)
                if cwd is not None and event is not None and (
                    details is None or details.complete()
                ):
                    break
    except OSError:
        pass
    return cwd, event, details.labels() if details is not None else {}


def _registrations(claude: Path) -> dict:
    sessions = {}
    for path in (claude / "sessions").glob("*.json"):
        signature = _signature(path)
        entry = _read_metadata(path, signature)
        session_id = entry.get("sessionId")
        cwd = _absolute_path(entry.get("cwd"))
        if not isinstance(session_id, str) or not session_id or cwd is None:
            continue
        status = entry.get("status")
        status = REGISTRATION_STATUSES.get(status) if isinstance(status, str) else None
        status_updated = _epoch(entry.get("statusUpdatedAt"))
        updated = max(
            status_updated,
            _epoch(entry.get("updatedAt")),
            _epoch(entry.get("startedAt")),
        ) or _mtime(signature)
        event = None
        if status:
            event = Activity(
                status, STATUS_ACTIVITIES[status], status_updated or updated
            )
        previous = sessions.get(session_id)
        if previous is None or updated > previous[1]:
            sessions[session_id] = (cwd, updated, event)
    return sessions


def _agent(name: str, event: Optional[Activity], updated: float, now: float) -> dict:
    if event is None or (
        event.status in ("working", "waiting") and now - event.updated > ACTIVE_SECONDS
    ):
        event = Activity("unknown", STATUS_ACTIVITIES["unknown"], updated)
    return dict(
        name=name, status=event.status, activity=event.label, updated=event.updated
    )


def _subagents(
    directory: Path, root: Path, since: float, now: float, tasks: bool
) -> list:
    agents = []
    for path in sorted(directory.glob("agent-*.jsonl")):
        signature = _signature(path)
        meta = path.with_suffix(".meta.json")
        meta_signature = _signature(meta)
        if max(_mtime(signature), _mtime(meta_signature)) < since:
            continue
        cwd, event, labels = _read_transcript(path, signature, child=True, tasks=tasks)
        if cwd is not None and not cwd.is_relative_to(root):
            continue
        updated = event.updated if event else _mtime(signature)
        metadata = _read_metadata(meta, meta_signature)
        if metadata.get("finished") is True:
            updated = max(updated, _mtime(meta_signature))
            if event is None or event.status != "error":
                event = Activity("done", STATUS_ACTIVITIES["done"], updated)
        if updated >= since:
            if tasks and "task" not in labels:
                description = safe_label(metadata.get("description"))
                if description:
                    labels = dict(labels, task=description)
            agent = _agent(f"하위 에이전트 {len(agents) + 1}", event, updated, now)
            agents.append(dict(agent, **labels))
    return agents


def _session(path, session_id, registration, root, since, now, tasks):
    cwd, registration_updated, registration_event = registration or (None, 0.0, None)
    if cwd is not None and not cwd.is_relative_to(root):
        return None
    signature = _signature(path) if path else None
    has_recent_parent = max(_mtime(signature), registration_updated) >= since
    children = []
    if path:
        children = _subagents(
            path.with_suffix("") / "subagents", root, since, now, tasks
        )
    if not has_recent_parent and not children:
        return None

    log_cwd, event, labels = _read_transcript(path, signature, child=False, tasks=tasks)
    cwd = cwd or log_cwd
    if cwd is None or not cwd.is_relative_to(root):
        return None

    if registration_event and (
        event is None or registration_event.updated >= event.updated
    ):
        # Keep the transcript's activity label when both sources agree on status.
        if event and event.status == registration_event.status:
            event = Activity(event.status, event.label, registration_event.updated)
        else:
            event = registration_event

    parent_updated = max(
        event.updated if event else _mtime(signature), registration_updated
    )
    updated = max([parent_updated] + [agent["updated"] for agent in children])
    if updated < since:
        return None
    agents = [dict(_agent("Claude", event, parent_updated, now), **labels), *children]
    return dict(id=session_id, cwd=str(cwd), updated=updated, agents=agents)


def scan(
    home: Path, root: Path, since: float, now: float, tasks: bool = False
) -> list[dict]:
    """Return Claude Code sessions whose working directory is within the workspace."""
    root = root.resolve()
    claude = home / ".claude"
    registrations = _registrations(claude)
    sessions = {}
    seen = set()
    for path in (claude / "projects").glob("*/*.jsonl"):
        session_id = path.stem
        registration = registrations.get(session_id)
        item = _session(path, session_id, registration, root, since, now, tasks)
        previous = sessions.get(session_id)
        if item and (previous is None or item["updated"] > previous["updated"]):
            sessions[session_id] = item
        seen.add(session_id)
    for session_id in registrations.keys() - seen:
        item = _session(
            None, session_id, registrations[session_id], root, since, now, tasks
        )
        if item:
            sessions[session_id] = item
    return sorted(sessions.values(), key=lambda item: (-item["updated"], item["id"]))
