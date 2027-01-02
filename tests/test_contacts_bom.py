from __future__ import annotations

from pathlib import Path

import pytest

from nanomuse.config import ContactSourceSettings, ContactsSettings
from nanomuse.contacts import ContactBook, parse_vcards


def card(name: str, email: str = "") -> str:
    email_line = f"EMAIL:{email}\r\n" if email else ""
    return f"BEGIN:VCARD\r\nVERSION:4.0\r\nFN:{name}\r\n{email_line}END:VCARD\r\n"


def test_utf8_sig_file_keeps_both_contacts_and_original_bytes(tmp_path: Path) -> None:
    payload = (card("One", "one@example.org") + card("Two", "two@example.org")).encode("utf-8-sig")
    source = tmp_path / "signed.vcf"
    source.write_bytes(payload)
    book = ContactBook(
        ContactsSettings(sources=[ContactSourceSettings(name="Phone", url=str(source))]),
        own_file=tmp_path / "own.vcf",
    )
    assert [c.name for c in book.contacts] == ["One", "Two"]
    assert book.by_email("one@example.org").name == "One"  # type: ignore[union-attr]
    assert source.read_bytes() == payload


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_file_source_and_own_book_agree_with_or_without_signature(
    tmp_path: Path, encoding: str
) -> None:
    payload = (card("One", "one@example.org") + card("Two", "two@example.org")).encode(encoding)
    source = tmp_path / "contacts.vcf"
    source.write_bytes(payload)
    settings = ContactsSettings(sources=[ContactSourceSettings(name="Phone", url=str(source))])
    book = ContactBook(settings, own_file=tmp_path / "own.vcf")
    assert [c.name for c in book.contacts] == ["One", "Two"]

    own_dir = tmp_path / f"own-{encoding}"
    own_dir.mkdir()
    own_file = own_dir / "own.vcf"
    own_file.write_bytes(payload)
    own_book = ContactBook(ContactsSettings(), own_file=own_file)
    assert [c.name for c in own_book.own] == ["One", "Two"]
    assert [c.name for c in own_book.search("one")] == ["One"]
    assert own_file.read_bytes() == payload


@pytest.mark.parametrize(
    "text,expected",
    [
        ("\ufeff" + card("Only"), ["Only"]),
        ("\ufeff" + card("one").lower(), ["one"]),
        ("\ufeff" + card("One") + card("Two"), ["One", "Two"]),
        ("\ufeff", []),
        ("", []),
    ],
)
def test_parse_strips_only_a_leading_signature(text: str, expected: list[str]) -> None:
    assert [c.name for c in parse_vcards(text)] == expected


def test_signature_inside_note_is_preserved() -> None:
    text = card("One")[: -len("END:VCARD\r\n")] + "NOTE:left\ufeffright\r\nEND:VCARD\r\n"
    (contact,) = parse_vcards("\ufeff" + text)
    assert contact.note == "left\ufeffright"
