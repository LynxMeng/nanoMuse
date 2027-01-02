from __future__ import annotations

from pathlib import Path

import pytest

from nanomuse.config import ContactsSettings
from nanomuse.contacts import ContactBook


def book_at(path: Path) -> ContactBook:
    return ContactBook(ContactsSettings(), own_file=path / "own.vcf")


def fail_target(monkeypatch: pytest.MonkeyPatch, target: Path, state: dict[str, bool]) -> None:
    real = Path.write_text

    def failing(self: Path, data: str, *args: object, **kwargs: object) -> int:
        if self == target and not state.get("failed"):
            state["failed"] = True
            state["triggered"] = True
            raise OSError("simulated write failure for the own contacts file")
        return real(self, data, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "write_text", failing)


def test_failed_update_publishes_nothing_to_memory_lookup_or_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "data"
    book = book_at(root)
    created = book.add("Lee", email="old@example.org", phone="100", note="old note")
    old_ref = book.own[0]
    old_lookup = book.get(created.id)
    assert old_lookup is not None
    target = root / "own.vcf"
    before = target.read_bytes()
    state = {"triggered": False}
    fail_target(monkeypatch, target, state)

    with pytest.raises(OSError, match="simulated write failure"):
        book.add("Lee", email="new@example.org", phone="200", note="new note")

    assert state["triggered"]
    assert [c.name for c in book.own] == ["Lee"]
    assert book.own[0].emails_plain == ["old@example.org"]
    assert book.own[0].phones_plain == ["100"]
    assert book.own[0].note == "old note"
    assert book.get(created.id).emails_plain == ["old@example.org"]  # type: ignore[union-attr]
    assert book.by_email("old@example.org").name == "Lee"  # type: ignore[union-attr]
    assert book.by_email("new@example.org") is None
    assert old_ref.emails_plain == ["old@example.org"]
    assert old_ref.phones_plain == ["100"] and old_ref.note == "old note"
    assert old_lookup.emails_plain == ["old@example.org"]
    assert target.read_bytes() == before


def test_failed_update_of_phone_or_note_alone_keeps_old_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for changes, unchanged in [
        ({"phone": "200"}, lambda c: c.phones_plain == ["100"]),
        ({"note": "new note"}, lambda c: c.note == "old note"),
    ]:
        root = tmp_path / f"case-{len(changes)}-{list(changes)[0]}"
        book = book_at(root)
        book.add("Lee", email="old@example.org", phone="100", note="old note")
        ref = book.own[0]
        target = root / "own.vcf"
        before = target.read_bytes()
        state = {"triggered": False}
        fail_target(monkeypatch, target, state)
        with pytest.raises(OSError):
            book.add("Lee", **changes)
        assert state["triggered"]
        assert unchanged(book.own[0]) and unchanged(ref)
        assert book.own[0].emails_plain == ["old@example.org"]
        assert target.read_bytes() == before


def test_retry_after_failure_adds_each_new_value_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "data"
    book = book_at(root)
    book.add("Lee", email="old@example.org", phone="100", note="old note")
    target = root / "own.vcf"
    state = {"triggered": False}
    fail_target(monkeypatch, target, state)
    with pytest.raises(OSError):
        book.add("Lee", email="new@example.org", phone="200", note="new note")
    assert state["triggered"]

    updated = book.add("Lee", email="new@example.org", phone="200", note="new note")
    assert updated.emails_plain == ["old@example.org", "new@example.org"]
    assert updated.phones_plain == ["100", "200"]
    assert updated.note == "old note\nnew note"
    reopened = book_at(root)
    assert len(reopened.own) == 1
    assert reopened.own[0].emails_plain == ["old@example.org", "new@example.org"]
    assert reopened.own[0].phones_plain == ["100", "200"]
    assert reopened.own[0].note == "old note\nnew note"


def test_failed_new_contact_leaves_existing_book_and_file_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "data"
    book = book_at(root)
    book.add("Lee", email="old@example.org")
    old_ref = book.own[0]
    target = root / "own.vcf"
    before = target.read_bytes()
    state = {"triggered": False}
    fail_target(monkeypatch, target, state)
    with pytest.raises(OSError):
        book.add("Newcomer", email="new@example.org")
    assert state["triggered"]
    assert [c.name for c in book.own] == ["Lee"]
    assert book.by_email("new@example.org") is None
    assert old_ref.emails_plain == ["old@example.org"]
    assert target.read_bytes() == before


def test_normal_add_returns_the_published_contact_and_successful_update_is_reopenable(
    tmp_path: Path,
) -> None:
    root = tmp_path / "data"
    book = book_at(root)
    created = book.add("New Person", email="new@example.org", phone="123", note="met")
    assert created.id == "own-new-person"
    assert book.get(created.id) == created
    assert book.by_email("new@example.org") == created
    assert book_at(root).get(created.id) == created

    old_ref = created
    updated = book.add("new person", email="later@example.org")
    assert updated.id == created.id
    assert updated.emails_plain == ["new@example.org", "later@example.org"]
    assert old_ref.emails_plain == ["new@example.org"]
    reopened = book_at(root)
    assert reopened.get(created.id) == updated
    assert len(reopened.own) == 1


def test_reload_failure_reports_a_read_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    b = book_at(tmp_path)
    b.add("Lee", phone="101")
    real = Path.read_text

    def fail_read(path: Path, *args: object, **kwargs: object) -> str:
        if path == b.own_file:
            raise OSError("simulated read failure")
        return real(path, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", fail_read)
    with pytest.raises(RuntimeError, match="cannot read"):
        b.add("Lee", phone="102")
    assert b.own[0].phones == ["101"]
