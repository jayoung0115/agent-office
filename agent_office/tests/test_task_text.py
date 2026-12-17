from agent_office.task_text import command_focus, file_label, safe_label


def test_assignment_is_short_and_screens_sensitive_patterns():
    assert safe_label("  배포\n설정 변경  ") == "배포 설정 변경"
    assert len(safe_label("작업" * 55)) == 96
    for value in (
        None, 12, {"subject": "ignore"}, "API_KEY=private", "token: private",
        "/private/path", "https://example.test/page", "a@example.org",
        "Bearer example", "login\npassword: private",
    ):
        assert not safe_label(value)


def test_file_labels_and_command_allowlist():
    assert file_label("/project/data/events.py") == "events.py"
    assert file_label(r"C:\project\code\app.ts") == "app.ts"
    for filename in (".env", "private.key", "secret.json", "credentials.toml"):
        assert not file_label(filename)
    assert command_focus('python3 -m pytest -k private') == "pytest 테스트 실행"
    assert command_focus('git diff /hidden/data') == "Git 변경점 검토"
    assert command_focus('cat /hidden/notes.md') == "notes.md 읽기"
    assert command_focus('python3 /work/run.py --key secret') == "run.py 실행"
    assert not command_focus("unrecognized secret --private")
    assert not command_focus("cat 'unclosed.py")
