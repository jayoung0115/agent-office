"""Optional session names. Never fall back to previews or first messages."""
from contextlib import closing
import json
import sqlite3

from .antigravity_scan import _connections


def _load(raw):
    try:
        row = json.loads(raw)
        return row if isinstance(row, dict) else {}
    except (ValueError, RecursionError):
        return {}


def _codex(home):
    path = home / ".codex" / "session_index.jsonl"
    if path.is_file():
        with path.open("rb") as stream:
            stream.seek(max(0, path.stat().st_size - 2**21))
            for line in stream:
                row = _load(line)
                yield row.get("id"), row.get("thread_name")


def _claude(home):
    for path in (home / ".claude" / "sessions").glob("*.json"):
        try:
            with path.open("rb") as stream:
                row = _load(stream.read(512 * 1024))
                yield row.get("sessionId"), row.get("name")
        except OSError:
            continue


def _antigravity(home, ids):
    for profile in ("antigravity-cli", "antigravity"):
        path = home / ".gemini" / profile / "conversation_summaries.db"
        if not path.is_file():
            continue
        for uri in _connections(path):
            try:
                with closing(sqlite3.connect(uri, uri=True, timeout=0.05)) as db:
                    for session_id in ids:
                        row = db.execute(
                            "SELECT title FROM conversation_summaries "
                            "WHERE conversation_id = ?",
                            (session_id,),
                        ).fetchone()
                        if row:
                            yield session_id, row[0]
                break
            except sqlite3.Error:
                continue


def add_names(home, sessions):
    for provider in ("Codex", "Claude Code", "Antigravity"):
        by_id = {s["id"]: s for s in sessions if s["provider"] == provider}
        if not by_id:
            continue
        lookup = {
            "Codex": _codex(home),
            "Claude Code": _claude(home),
            "Antigravity": _antigravity(home, by_id),
        }
        try:
            for key, name in lookup[provider]:
                if not isinstance(key, str) or key not in by_id:
                    continue
                if isinstance(name, str) and name.strip():
                    by_id[key]["title"] = " ".join(name.split())[:80]
        except OSError:
            continue
