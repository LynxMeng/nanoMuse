from __future__ import annotations

from pathlib import Path

import pytest

from nanomuse.config import ContactsSettings
from nanomuse.contacts import Contact, ContactBook, parse_vcards, render_vcard


def book_at(path: Path) -> ContactBook:
    return ContactBook(ContactsSettings(), own_file=path / "own.vcf")


@pytest.mark.parametrize("separator", ["\n", "\r\n", "\r"])
def test_render_parse_normalizes_text_newlines(separator: str) -> None:
    contact = Contact(id="x", name="Lee", note="one" + separator + "two")
    text = render_vcard(contact)
    assert "\r\r\n" not in text
    assert "\n" not in text.replace("\r\n", "")
    assert "\r" not in text.replace("\r\n", "")
    (back,) = parse_vcards(text)
    assert back.note == "one\ntwo"


def test_render_parse_keeps_blank_lines_literal_backslashes_and_long_chinese() -> None:
    note = "第一行\r\n\r\nC:\\notes\\new literal \\n 与反斜线" + "长备注" * 40 + "\n末尾"
    contact = Contact(id="x", name="Lee", note=note)
    text = render_vcard(contact)
    physical = text.split("\r\n")
    assert all(len(line.encode("utf-8")) <= 75 for line in physical)
    (back,) = parse_vcards(text)
    expected = note.replace("\r\n", "\n")
    assert back.note == expected


@pytest.mark.parametrize("separator", ["\n", "\r\n", "\r"])
def test_add_returns_stores_and_reopens_the_same_multiline_note(
    tmp_path: Path, separator: str
) -> None:
    root = tmp_path / "data"
    book = book_at(root)
    returned = book.add("Lee", note="one" + separator + "two")
    assert returned.note == "one\ntwo"
    assert book.own[0].note == "one\ntwo"

    raw = (root / "own.vcf").read_bytes()
    assert b"\r\r\n" not in raw
    assert b"\n" not in raw.replace(b"\r\n", b"")
    assert book_at(root).own[0].note == "one\ntwo"


def test_consecutive_saves_keep_lines_without_duplicating_sections(tmp_path: Path) -> None:
    root = tmp_path / "data"
    book = book_at(root)
    book.add("Lee", note=r"path C:\temp\n" + "\r\nsecond")
    updated = book.add("Lee", note="third\rfourth")
    assert updated.note == "path C:\\temp\\n\nsecond\nthird\nfourth"
    assert book.own[0].note == updated.note
    reopened = book_at(root)
    assert len(reopened.own) == 1
    assert reopened.own[0].note == updated.note


def test_non_text_url_and_uid_rules_are_unchanged() -> None:
    contact = Contact(
        id="keep-id",
        name="Lee",
        urls=["https://example.org/a=b&c,d;e"],
    )
    text = render_vcard(contact)
    assert "\r\nUID:keep-id\r\n" in text
    assert "\r\nURL:https://example.org/a=b&c,d;e\r\n" in text
    (back,) = parse_vcards(text)
    assert back.id == "keep-id"
    assert back.urls == ["https://example.org/a=b&c,d;e"]


def test_own_file_write_disables_platform_newline_translation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[object] = []
    real = Path.write_text

    def recording(self: Path, data: str, *args: object, **kwargs: object) -> int:
        seen.append(kwargs.get("newline", "<default>"))
        return real(self, data, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "write_text", recording)
    book = book_at(tmp_path / "data")
    book.add("Lee", note="one\r\ntwo")
    assert seen == [""]
