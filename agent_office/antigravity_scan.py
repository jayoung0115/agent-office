"""Read Antigravity's on-disk status metadata for the selected workspace."""

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json
from pathlib import Path
import re
import sqlite3
from typing import Iterator, Optional
from urllib.parse import urlsplit
from urllib.request import url2pathname

from .task_text import safe_label


ACTIVE_FOR = 300
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")

# CortexStepType values recorded in Antigravity's SQLite trajectory store.
STEP_ACTIVITY = {
    5: "파일 편집 중",
    7: "코드 검색 중",
    8: "파일 읽는 중",
    9: "디렉터리 확인 중",
    10: "빌드 중",
    13: "코드 읽는 중",
    21: "명령 실행 중",
    25: "파일 검색 중",
    28: "명령 상태 확인 중",
    33: "웹 검색 중",
    38: "도구 실행 중",
    73: "코드 검색 중",
    86: "파일 편집 중",
    112: "명령 실행 중",
    126: "노트북 편집 중",
    127: "보조 에이전트 호출 중",
    129: "노트북 읽는 중",
    134: "노트북 실행 중",
}


@dataclass(frozen=True)
class Conversation:
    id: str
    parent_id: str
    updated: float
    workspaces: Optional[str]
    status: str
    killed: bool


def _timestamp(value: str) -> float:
    # Antigravity serializes Go timestamps with up to nine fractional digits.
    try:
        stamp = re.sub(r"\.(\d+)", lambda m: "." + m[1][:6].ljust(6, "0"), value)
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return max(0.0, parsed.timestamp())
    except (TypeError, ValueError, OSError, OverflowError):
        return 0.0


def _workspace(uri: str) -> Optional[Path]:
    try:
        if uri.startswith("file:"):
            parts = urlsplit(uri)
            if parts.netloc not in {"", "localhost"} or parts.query or parts.fragment:
                return None
            uri = url2pathname(parts.path)
        path = Path(uri)
        if path.is_absolute():
            return path.resolve()
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def _paths(value: Optional[str]) -> Optional[tuple[Path, ...]]:
    """Return an empty tuple for absent workspaces and None for invalid metadata."""
    if value is None or value == "":
        return ()
    try:
        uris = json.loads(value)
    except (TypeError, ValueError, RecursionError):
        return None
    if not isinstance(uris, list):
        return None
    paths = tuple(_workspace(uri) for uri in uris if isinstance(uri, str))
    resolved = tuple(path for path in paths if path is not None)
    return resolved if resolved or not uris else None


def _signature(path: Path) -> Optional[tuple[int, ...]]:
    try:
        stat = path.stat()
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns
    except OSError:
        return None


def _connections(path: Path) -> Iterator[str]:
    # Mode=ro sees committed WAL updates while the writer's sidecars are present.
    # Immutable mode avoids creating sidecars after Antigravity has closed its DB.
    if _signature(Path(f"{path}-wal")) and _signature(Path(f"{path}-shm")):
        yield path.as_uri() + "?mode=ro"
    yield path.as_uri() + "?mode=ro&immutable=1"


def _conversation(row: tuple) -> Optional[Conversation]:
    session_id, workspaces, modified, status, parent, killed = row
    if not isinstance(session_id, str) or not SESSION_ID.fullmatch(session_id):
        return None
    return Conversation(
        session_id, parent or "", _timestamp(modified), workspaces, status or "",
        killed in (1, "1"),
    )


def _summaries(
    path: Path, root: Path, since: float, tasks: bool,
) -> tuple[dict[str, Conversation], dict, dict[str, str]]:
    if not _signature(path):
        return {}, {}, {}
    # Keep the indexed text filter broad enough for any UTC offset in the DB.
    start = datetime.fromtimestamp(since, timezone.utc) - timedelta(days=1)
    for uri in _connections(path):
        try:
            with closing(sqlite3.connect(uri, uri=True, timeout=0.05)) as connection:
                if tasks:
                    # Read workspace membership and optional titles in one snapshot.
                    connection.execute("BEGIN")
                columns = {row[1] for row in connection.execute(
                    "PRAGMA table_info(conversation_summaries)"
                )}
                fields = ["conversation_id", "workspace_uris", "last_modified_time"]
                fields.extend(name if name in columns else "NULL" for name in (
                    "status", "parent_conversation_id", "killed",
                ))
                select = f"SELECT {', '.join(fields)} FROM conversation_summaries"
                recent = connection.execute(
                    f"{select} WHERE last_modified_time >= ?",
                    (start.date().isoformat(),),
                )
                entries = {
                    entry.id: entry for row in recent if (entry := _conversation(row))
                    and entry.updated >= since
                }
                pending = [e.parent_id for e in entries.values() if e.parent_id]
                checked = set(entries)
                while pending:
                    parent = pending.pop()
                    if not isinstance(parent, str) or parent in checked:
                        continue
                    checked.add(parent)
                    row = connection.execute(
                        f"{select} WHERE conversation_id = ?", (parent,)
                    ).fetchone()
                    entry = _conversation(row) if row else None
                    if entry:
                        entries[entry.id] = entry
                        if entry.parent_id:
                            pending.append(entry.parent_id)
                groups = _groups(entries, root, since)
                labels = _task_labels(connection, groups) if tasks else {}
                return entries, groups, labels
        except (sqlite3.Error, OSError):
            continue
    return {}, {}, {}


def _task_labels(connection: sqlite3.Connection, groups: dict) -> dict[str, str]:
    ids = set(groups)
    ids.update(entry.id for _, group in groups.values() for entry in group)
    ordered = sorted(ids)
    labels = {}
    # Bound each query below even the older SQLite parameter limit.
    for start in range(0, len(ordered), 500):
        batch = ordered[start:start + 500]
        placeholders = ", ".join("?" for _ in batch)
        try:
            rows = connection.execute(
                "SELECT conversation_id, title FROM conversation_summaries "
                f"WHERE conversation_id IN ({placeholders})", batch,
            )
            for session_id, title in rows:
                label = safe_label(title)
                if label:
                    labels[session_id] = label
        except sqlite3.Error:
            continue
    return labels


@lru_cache(maxsize=256)
def _step(path: Path, signature: tuple) -> tuple[Optional[int], Optional[int]]:
    for uri in _connections(path):
        try:
            with closing(sqlite3.connect(uri, uri=True, timeout=0.05)) as connection:
                return connection.execute(
                    "SELECT step_type, status FROM steps ORDER BY idx DESC LIMIT 1"
                ).fetchone() or (None, None)
        except (sqlite3.Error, OSError):
            continue
    raise sqlite3.OperationalError("Unable to read Antigravity step metadata")


def _state(entry: Conversation, store: Path, now: float) -> tuple[str, str]:
    if entry.killed:
        return "done", "작업 중단됨"
    active = entry.status in {
        "CASCADE_RUN_STATUS_RUNNING", "CASCADE_RUN_STATUS_BUSY",
        "CASCADE_RUN_STATUS_CANCELING",
    }
    fresh = now - entry.updated <= ACTIVE_FOR
    if active and not fresh:
        return "unknown", "최근 활동 확인 불가"
    if entry.status == "CASCADE_RUN_STATUS_CANCELING":
        return "working", "작업 중단 중"
    path = store / "conversations" / f"{entry.id}.db"
    signature = _signature(path)
    step_type, step_status = None, None
    if signature:
        wal_signature = _signature(Path(f"{path}-wal"))
        try:
            step_type, step_status = _step(path, (signature, wal_signature))
        except sqlite3.Error:
            pass
    if step_status == 9:  # CORTEX_STEP_STATUS_WAITING
        if fresh:
            return "waiting", "입력 또는 승인 대기 중"
        return "unknown", "최근 활동 확인 불가"
    if active:
        if step_status in {1, 2, 8, 11}:  # PENDING / RUNNING / GENERATING / QUEUED
            return "working", STEP_ACTIVITY.get(step_type, "작업 중")
        return "working", "작업 중"
    if step_status == 7 or step_type == 17:  # ERROR / ERROR_MESSAGE
        return "error", "오류 기록됨"
    if step_type == 2 and step_status == 3:  # FINISH / DONE
        return "done", "작업 완료"
    if entry.status == "CASCADE_RUN_STATUS_IDLE":
        return "idle", "대기 중"
    return "unknown", "상태 확인 불가"


def _groups(entries: dict[str, Conversation], root: Path, since: float) -> dict:
    # Resolve each workspace spelling once during a poll. Missing workspaces may
    # inherit from a parent, whereas an explicit external workspace stops a chain.
    workspaces = {}
    cwd = {}
    for entry in entries.values():
        if entry.workspaces not in workspaces:
            workspaces[entry.workspaces] = _paths(entry.workspaces)
        paths = workspaces[entry.workspaces]
        if paths == ():
            cwd[entry.id] = None
        elif paths:
            local = next((path for path in paths if path.is_relative_to(root)), None)
            if local:
                cwd[entry.id] = local
    groups = {}
    for entry in entries.values():
        if entry.updated < since or entry.id not in cwd:
            continue
        current = entry
        main = entry if cwd[entry.id] else None
        seen = set()
        while current.id not in seen:
            seen.add(current.id)
            parent = entries.get(current.parent_id)
            if not parent or parent.id not in cwd:
                break
            if cwd[parent.id]:
                main = parent
            current = parent
        else:
            main = entry if cwd[entry.id] else None
        if main:
            groups.setdefault(main.id, []).append(entry)
    return {key: (cwd[key], group) for key, group in groups.items()}


def scan(
    home: Path, root: Path, since: float, now: float, tasks: bool = False,
) -> list[dict]:
    """Return workspace sessions and optionally their explicit conversation titles."""
    root = root.resolve()
    sessions = {}
    for profile in ("antigravity-cli", "antigravity"):
        store = home / ".gemini" / profile
        summaries = store / "conversation_summaries.db"
        entries, groups, labels = _summaries(summaries, root, since, tasks)
        for session_id, (cwd, group) in groups.items():
            main = entries[session_id]
            ordered = [main] + sorted(
                (entry for entry in group if entry.id != session_id),
                key=lambda entry: entry.id,
            )
            agents = []
            for index, entry in enumerate(ordered):
                name = f"보조 에이전트 {index}" if index else "메인 에이전트"
                status, activity = _state(entry, store, now)
                agent = dict(
                    name=name, status=status, activity=activity, updated=entry.updated,
                )
                if entry.id in labels:
                    agent["task"] = labels[entry.id]
                agents.append(agent)
            updated = max(agent["updated"] for agent in agents)
            if session_id not in sessions or updated > sessions[session_id]["updated"]:
                sessions[session_id] = dict(
                    id=session_id, cwd=str(cwd), updated=updated, agents=agents,
                )
    return sorted(sessions.values(), key=lambda item: (-item["updated"], item["id"]))
