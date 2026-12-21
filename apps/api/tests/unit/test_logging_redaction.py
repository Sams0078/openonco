from app.core.logging import REDACTED, redact


def test_nested_sensitive_keys_redacted_case_insensitively() -> None:
    payload = {
        "Password": "hunter2",
        "headers": {"Authorization": "Bearer abc", "Set-Cookie": "sid=1", "X-Ok": "fine"},
        "items": [{"api_key": "k"}, {"safe": 1}],
        "nested": {"deep": {"DATABASE_URL": "postgresql+psycopg://u:p@h/db", "n": 2}},
        "raw_cbc": {"wbc": 5},
        "clinical_notes": "free text",
        "access_token": "t",
    }
    out = redact(payload)
    assert out["Password"] == REDACTED
    assert out["headers"] == {"Authorization": REDACTED, "Set-Cookie": REDACTED, "X-Ok": "fine"}
    assert out["items"] == [{"api_key": REDACTED}, {"safe": 1}]
    assert out["nested"]["deep"] == {"DATABASE_URL": REDACTED, "n": 2}
    assert out["raw_cbc"] == REDACTED
    assert out["clinical_notes"] == REDACTED
    assert out["access_token"] == REDACTED
    assert "hunter2" not in repr(out)


def test_redact_does_not_mutate_input() -> None:
    original = {"token": "abc", "ok": [1, 2]}
    redact(original)
    assert original == {"token": "abc", "ok": [1, 2]}
