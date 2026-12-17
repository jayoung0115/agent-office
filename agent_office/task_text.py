"""Conservative display text for opt-in task details."""
import re
import shlex


_SENSITIVE = re.compile(
    r"(?:https?://|file://|[/\\]?(?:\.env\b|id_rsa|id_ed25519)|"
    r"\b(?:authorization|bearer|password|passwd|secret|token|api[_ -]?key)\b"
    r"\s*[:= ]\s*\S|(?:sk-|ghp_|github_pat_|AKIA)[\w-]{10,}|"
    r"[\w.+-]+@[\w.-]+\.\w+|[a-zA-Z0-9_-]{36,}|-----BEGIN |\x00)",
    re.I,
)
_FILE = re.compile(r"[\w][\w. +()-]{0,70}\.[\w]{1,12}")
_COMMANDS = {
    "pytest": "pytest 테스트 실행",
    "unittest": "단위 테스트 실행",
    "ruff": "Ruff 코드 검사",
    "mypy": "mypy 타입 검사",
    "tsc": "TypeScript 컴파일",
    "eslint": "ESLint 코드 검사",
    "rg": "코드 검색",
    "grep": "텍스트 검색",
    "find": "파일 검색",
    "ls": "폴더 확인",
    "snakemake": "Snakemake 파이프라인 실행",
    "squeue": "작업 대기열 확인",
    "sacct": "작업 이력 확인",
}
_GIT = {
    "diff": "Git 변경점 검토",
    "status": "Git 상태 확인",
    "log": "Git 이력 확인",
    "show": "Git 변경 내역 확인",
    "commit": "Git 커밋",
}


def safe_label(value):
    """Accept short task metadata, never free-form conversation or command text."""
    if not isinstance(value, str) or len(value) > 4096 or _SENSITIVE.search(value):
        return ""
    if re.search(r"(^|[\s(])(?:[a-zA-Z]:[\\/]|~/|/)|[\x1b\u202a-\u202e]", value):
        return ""
    text = " ".join(value.split())
    return text if len(text) <= 96 else text[:95].rstrip() + "…"


def file_label(path):
    if not isinstance(path, str) or "://" in path or "\x00" in path:
        return ""
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    special = ("Makefile", "Dockerfile", "Snakefile")
    if not _FILE.fullmatch(name) and name not in special:
        return ""
    if re.search(r"(?i)(credential|password|secret|token|\.pem$|\.key$)", name):
        return ""
    return safe_label(name)


def command_focus(command):
    """Classify a command without executing it or returning arbitrary arguments."""
    if not isinstance(command, str) or len(command) > 16384:
        return ""
    try:
        words = shlex.split(command)
    except ValueError:
        return ""
    if not words:
        return ""
    tool = words[0].rsplit("/", 1)[-1]
    args = words[1:]
    if tool in ("python", "python3") and args[:1] == ["-m"]:
        return _COMMANDS.get(args[1], "") if len(args) > 1 else ""
    if tool == "git" and args:
        return _GIT.get(args[0], "")
    if tool in ("npm", "pnpm", "yarn"):
        if args[:1] == ["run"]:
            args = args[1:]
        if args and args[0] in ("test", "build", "lint", "dev"):
            return f"{tool} {args[0]} 실행"
    if tool in ("cat", "head", "tail", "less", "python", "python3", "node",
                "bash", "sh", "Rscript", "sbatch") and args:
        name = file_label(args[0])
        if name:
            action = "읽기" if tool in ("cat", "head", "tail", "less") else "실행"
            return f"{name} {action}"
    return _COMMANDS.get(tool, "")
