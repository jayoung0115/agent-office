"""Read local Codex rollout metadata and summarize recent activity."""

import json
import math
import os
import re
import shlex
import stat
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Optional

from .task_text import command_focus, file_label, safe_label


TAIL_BYTES = 2 * 1024 * 1024
WORKING_TIMEOUT = 180
WAITING_TIMEOUT = 900
SAFE_ID = re.compile(r"[a-zA-Z0-9_-]{1,80}\Z")
ROLLOUT_ID = re.compile(
    r"([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\.jsonl\Z"
)
TOOL_REFERENCE = re.compile(r"\btools\.([a-zA-Z0-9_]+)\s*\(")
PATCH_TARGET = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.MULTILINE)

INPUT_REQUESTS = (
    "request_user_input",
    "request_user_input_async",
    "user_input_requested",
)
APPROVAL_REQUESTS = (
    "request_approval",
    "approval_requested",
    "exec_approval_request",
    "apply_patch_approval_request",
    "request_permissions",
)
TOOL_ACTIVITIES = {
    "apply_patch": "파일 편집 중",
    "exec_command": "명령 실행 중",
    "write_stdin": "명령 실행 중",
    "read_file": "파일 읽는 중",
    "spawn_agent": "보조 에이전트 시작 중",
    "followup_task": "보조 에이전트와 협업 중",
    "wait_agent": "보조 에이전트 결과 대기 중",
}
ITEM_ACTIVITIES = {
    "AgentMessage": "답변 작성 중",
    "ContextCompaction": "대화 맥락 정리 중",
    "Extension": "도구 실행 중",
    "FileChange": "파일 편집 중",
    "ImageView": "이미지 확인 중",
    "Reasoning": "생각 정리 중",
    "SubAgentActivity": "보조 에이전트와 협업 중",
    "CollabAgentToolCall": "보조 에이전트와 협업 중",
    "WebSearch": "자료 검색 중",
}


def _object(value):
    return value if isinstance(value, dict) else {}


def _safe_id(value):
    if isinstance(value, str) and SAFE_ID.fullmatch(value):
        return value
    return None


def _timestamp(value, fallback):
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed.timestamp() if parsed.tzinfo else fallback
        except (ValueError, OverflowError, OSError):
            return fallback
    if isinstance(value, (int, float)):
        try:
            if math.isfinite(value):
                return float(value)
        except OverflowError:
            pass
    return fallback


def _record(line):
    try:
        return _object(json.loads(line))
    except (ValueError, UnicodeError, RecursionError):
        return {}


def _tool_activity(payload):
    name = payload.get("name")
    if not isinstance(name, str):
        return "working", "도구 실행 중"
    if name == "exec" and isinstance(payload.get("input"), str):
        names = TOOL_REFERENCE.findall(payload["input"])
    else:
        names = [name]
    for tool_name in names:
        short_name = tool_name.rsplit("__", 1)[-1]
        if short_name in INPUT_REQUESTS:
            return "waiting", "사용자 입력 대기"
        if short_name in APPROVAL_REQUESTS:
            return "waiting", "승인 대기"
    for tool_name in names:
        if tool_name in TOOL_ACTIVITIES:
            return "working", TOOL_ACTIVITIES[tool_name]
    return "working", "도구 실행 중"


def _item_activity(item):
    kind = item.get("type")
    if kind == "CommandExecution":
        commands = item.get("parsed_cmd")
        if isinstance(commands, list):
            kinds = [_object(command).get("type") for command in commands]
            if kinds and all(kind in ("read", "list_files") for kind in kinds):
                return "파일 읽는 중"
            if kinds and all(kind == "search" for kind in kinds):
                return "파일 검색 중"
        return "명령 실행 중"
    return ITEM_ACTIVITIES.get(kind) if isinstance(kind, str) else None


def _plan_step(payload):
    steps = payload.get("plan")
    if isinstance(steps, list):
        for step in map(_object, steps):
            if step.get("status") == "in_progress":
                label = safe_label(step.get("step"))
                if label:
                    return label
    return ""


def _command_label(command):
    if isinstance(command, list) and command and all(
        isinstance(arg, str) for arg in command
    ):
        if (
            len(command) == 3
            and Path(command[0]).name in ("bash", "zsh", "sh", "dash")
            and command[1] in ("-c", "-lc", "-cl")
        ):
            command = command[2]
        else:
            command = shlex.join(command)
    return command_focus(command) if isinstance(command, str) else ""


def _file_focus(path, action):
    name = file_label(path)
    return f"{name} {action}" if name else ""


def _item_focus(item):
    kind = item.get("type")
    if kind == "CommandExecution":
        label = _command_label(item.get("command"))
        if label:
            return label
        parsed = item.get("parsed_cmd")
        if isinstance(parsed, list):
            for command in map(_object, parsed):
                if command.get("type") == "read":
                    label = _file_focus(command.get("path"), "읽기")
                    if label:
                        return label
    elif kind == "FileChange":
        changes = item.get("changes")
        if isinstance(changes, dict):
            paths = changes
        elif isinstance(changes, list):
            paths = (_object(change).get("path") for change in changes)
        else:
            paths = ()
        for path in paths:
            label = _file_focus(path, "편집")
            if label:
                return label
    return ""


def _call_focus(name, args, raw_input):
    if name == "exec_command":
        return _command_label(args.get("cmd"))
    if name == "read_file":
        return _file_focus(args.get("path") or args.get("file_path"), "읽기")
    if name == "apply_patch":
        patch = args.get("patch") or raw_input
        target = PATCH_TARGET.search(patch) if isinstance(patch, str) else None
        if target:
            return _file_focus(target[1], "편집")
    return ""


@dataclass
class Rollout:
    id: str
    cwd: Path
    parent_id: Optional[str]
    is_subagent: bool
    updated: float
    offset: int
    state: str = "idle"
    activity: str = "세션 시작"
    turn_id: Optional[str] = None
    waiting_call: Optional[str] = None
    body_stamp: Optional[tuple] = None
    tasks: bool = False
    assignment: str = ""
    turn_task: str = ""
    plan: str = ""
    focus: str = ""

    def _mark(self, state, activity, updated, waiting_call=None):
        self.state = state
        self.activity = activity
        self.updated = max(self.updated, updated)
        self.waiting_call = waiting_call

    def _work(self, activity, updated):
        if self.state != "waiting":
            self._mark("working", activity, updated)

    def _reset_task(self):
        self.turn_task = self.plan = self.focus = ""

    def consume(self, record, fallback):
        payload = _object(record.get("payload"))
        kind = record.get("type")
        if kind in ("event_msg", "response_item"):
            event = payload.get("type")
            timestamp = _timestamp(record.get("timestamp"), fallback)
            if kind == "event_msg":
                self._event(event, payload, timestamp)
            else:
                self._response(event, payload, timestamp)
        elif self.tasks and kind == "turn_context":
            turn_id = _safe_id(payload.get("turn_id"))
            if turn_id and turn_id != self.turn_id:
                self.turn_id = turn_id
                self._reset_task()

    def _event(self, event, payload, updated):
        thread_id = payload.get("thread_id")
        if isinstance(thread_id, str) and thread_id != self.id:
            return
        turn_id = _safe_id(payload.get("turn_id"))
        if event in ("task_started", "turn_started"):
            self.turn_id = turn_id
            self._reset_task()
            if self.tasks:
                self.turn_task = safe_label(payload.get("task_name"))
            self._mark("working", "요청 처리 중", updated)
            return
        if turn_id and self.turn_id and turn_id != self.turn_id:
            return
        if event in ("task_complete", "turn_completed"):
            self._reset_task()
            self._mark("done", "작업 완료", updated)
        elif event == "turn_aborted":
            self._reset_task()
            self._mark("idle", "작업 중단됨", updated)
        elif event in ("error", "task_failed", "turn_failed"):
            if not payload.get("will_retry"):
                self._reset_task()
                self._mark("error", "작업 오류", updated)
        elif event in INPUT_REQUESTS:
            self._mark("waiting", "사용자 입력 대기", updated)
        elif event in APPROVAL_REQUESTS:
            self._mark("waiting", "승인 대기", updated)
        elif event in ("user_message", "user_input_response", "approval_response"):
            if event == "user_message":
                self.focus = ""
            self._mark("working", "요청 처리 중", updated)
        elif event == "agent_message":
            self._work("답변 작성 중", updated)
        elif self.tasks and event in (
            "plan_update", "plan_updated", "turn_plan_updated"
        ):
            self.plan = _plan_step(payload)
        elif event in ("item_started", "item_completed"):
            item = _object(payload.get("item"))
            if item.get("type") == "UserMessage":
                self.focus = ""
                self._mark("working", "요청 처리 중", updated)
            else:
                if self.tasks:
                    if item.get("type") == "Plan" and "plan" in item:
                        self.plan = _plan_step(item)
                    self.focus = _item_focus(item) or self.focus
                activity = _item_activity(item)
                if activity:
                    self._work(activity, updated)

    def _response(self, event, payload, updated):
        if event in ("function_call", "custom_tool_call"):
            if self.tasks:
                name = payload.get("name")
                if isinstance(name, str):
                    name = name.rsplit("__", 1)[-1]
                if name in ("update_plan", "exec_command", "read_file", "apply_patch"):
                    arguments = payload.get("arguments") or payload.get("input")
                    args = (
                        _record(arguments)
                        if isinstance(arguments, str)
                        else _object(arguments)
                    )
                    if name == "update_plan":
                        self.plan = _plan_step(args)
                    self.focus = (
                        _call_focus(name, args, payload.get("input")) or self.focus
                    )
            state, activity = _tool_activity(payload)
            if state == "waiting":
                self._mark(state, activity, updated, _safe_id(payload.get("call_id")))
            else:
                self._work(activity, updated)
        elif event in ("function_call_output", "custom_tool_call_output"):
            if self.waiting_call and payload.get("call_id") == self.waiting_call:
                self._mark("working", "응답 확인 중", updated)
            else:
                self._work("도구 결과 확인 중", updated)
        elif event == "reasoning":
            self._work("생각 정리 중", updated)
        elif event == "message":
            if payload.get("role") == "user":
                self.focus = ""
                self._mark("working", "요청 처리 중", updated)
            elif payload.get("role") == "assistant":
                self._work("답변 작성 중", updated)

    def agent(self, name, now):
        state, activity = self.state, self.activity
        age = now - self.updated
        if (state == "working" and age > WORKING_TIMEOUT) or (
            state == "waiting" and age > WAITING_TIMEOUT
        ):
            state, activity = "unknown", "최근 상태 확인 불가"
        agent = {
            "name": name,
            "status": state,
            "activity": activity,
            "updated": self.updated,
        }
        if self.tasks:
            task = self.plan or self.turn_task or self.assignment
            if task:
                agent["task"] = task
            if self.focus and state in ("working", "waiting"):
                agent["focus"] = self.focus
        return agent


def _metadata(handle, fallback, tasks):
    line = handle.readline(TAIL_BYTES)
    if not line.endswith(b"\n"):
        return None
    record = _record(line)
    if record.get("type") != "session_meta":
        return None
    meta = _object(record.get("payload"))
    session_id = _safe_id(meta.get("id"))
    cwd = meta.get("cwd")
    if not session_id or not isinstance(cwd, str):
        return None
    try:
        path = Path(cwd)
        if not path.is_absolute():
            return None
        path = path.resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    source = _object(meta.get("source"))
    spawn = _object(_object(source.get("subagent")).get("thread_spawn"))
    parent_id = _safe_id(meta.get("parent_thread_id"))
    parent_id = parent_id or _safe_id(spawn.get("parent_thread_id"))
    updated = _timestamp(meta.get("timestamp"), fallback)
    updated = _timestamp(record.get("timestamp"), updated)
    is_subagent = bool(parent_id or "subagent" in source)
    assignment = ""
    if tasks:
        assignment = safe_label(meta.get("task_name") or spawn.get("task_name"))
        if not assignment and is_subagent:
            agent_path = meta.get("agent_path") or spawn.get("agent_path")
            if isinstance(agent_path, str):
                assignment = safe_label(agent_path.rstrip("/").rsplit("/", 1)[-1])
        if not assignment and not is_subagent:
            assignment = safe_label(meta.get("thread_name"))
    return Rollout(
        session_id, path, parent_id, is_subagent, updated, handle.tell(),
        tasks=tasks, assignment=assignment,
    )


def _files(directory):
    paths = [directory]
    while paths:
        try:
            with os.scandir(paths.pop()) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            paths.append(entry.path)
                        elif entry.name.endswith(".jsonl"):
                            stamp = entry.stat(follow_symlinks=False)
                            if stat.S_ISREG(stamp.st_mode):
                                yield Path(entry.path), stamp
                    except OSError:
                        continue
        except OSError:
            continue


_cache = {}
_cache_lock = Lock()


def _load(path, stamp, root, tasks):
    identity = stamp.st_dev, stamp.st_ino, tasks
    signature = stamp.st_mtime_ns, stamp.st_size
    cached = _cache.get(path)
    if cached:
        old_identity, old_signature, rollout = cached
        if identity == old_identity and signature == old_signature:
            if rollout is None or not rollout.cwd.is_relative_to(root):
                return None
            if rollout.body_stamp == signature:
                return rollout
        else:
            _, old_size = old_signature
            if identity != old_identity or stamp.st_size <= old_size:
                rollout = None
    else:
        rollout = None

    try:
        with path.open("rb") as handle:
            if rollout is None:
                rollout = _metadata(handle, stamp.st_mtime, tasks)
            _cache[path] = identity, signature, rollout
            if rollout is None or not rollout.cwd.is_relative_to(root):
                return None
            _read_tail(handle, rollout, stamp)
            rollout.body_stamp = signature
            return rollout
    except OSError:
        return None


def _read_tail(handle, rollout, stamp):
    start = max(rollout.offset, stamp.st_size - TAIL_BYTES)
    if start > rollout.offset:
        # Skip the fragment at the beginning of a bounded tail.
        handle.seek(start - 1)
        if handle.read(1) != b"\n":
            handle.readline(stamp.st_size - start)
    else:
        handle.seek(start)
    while handle.tell() < stamp.st_size:
        line = handle.readline(stamp.st_size - handle.tell())
        if not line.endswith(b"\n"):
            break
        rollout.consume(_record(line), stamp.st_mtime)
        rollout.offset = handle.tell()


def scan(
    home: Path, root: Path, since: float, now: float, tasks: bool = False
) -> list[dict]:
    """Summarize recent Codex threads whose working directory is inside root."""
    root = root.resolve()
    with _cache_lock:
        files = dict(_files(home / ".codex" / "sessions"))
        by_id = {}
        unresolved = {}
        for path, stamp in files.items():
            if stamp.st_mtime >= since:
                rollout = _load(path, stamp, root, tasks)
                if rollout:
                    by_id[rollout.id] = rollout
            else:
                match = ROLLOUT_ID.search(path.name)
                if match:
                    unresolved[match[1]] = path

        recent = [rollout for rollout in by_id.values() if rollout.updated >= since]
        groups = {}
        for rollout in recent:
            parent = rollout
            ancestors = {rollout.id}
            while parent.parent_id and parent.parent_id not in ancestors:
                parent_id = parent.parent_id
                ancestor = by_id.get(parent_id)
                if ancestor is None and parent_id in unresolved:
                    path = unresolved.pop(parent_id)
                    ancestor = _load(path, files[path], root, tasks)
                    if ancestor:
                        by_id[ancestor.id] = ancestor
                if ancestor is None:
                    break
                parent = ancestor
                ancestors.add(parent.id)
            groups.setdefault(parent.id, []).append(rollout)

        for path in _cache.keys() - files.keys():
            del _cache[path]

        sessions = []
        for parent_id, rollouts in groups.items():
            parent = by_id[parent_id]
            name = "보조 에이전트" if parent.is_subagent else "Codex"
            agents = [parent.agent(name, now)]
            children = sorted(
                (rollout for rollout in rollouts if rollout.id != parent.id),
                key=lambda rollout: rollout.id,
            )
            agents.extend(
                child.agent(f"보조 에이전트 {index}", now)
                for index, child in enumerate(children, start=1)
            )
            sessions.append(
                {
                    "id": parent.id,
                    "cwd": str(parent.cwd),
                    "updated": max(agent["updated"] for agent in agents),
                    "agents": agents,
                }
            )
        sessions.sort(key=lambda session: (-session["updated"], session["id"]))
        return sessions
