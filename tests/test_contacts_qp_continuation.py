from __future__ import annotations

from pathlib import Path

import pytest

from nanomuse.config import ContactsSettings
from nanomuse.contacts import Contact, ContactBook, parse_vcards, render_vcard


def card(*fields: str, version: str = "4.0", sep: str = "\r\n") -> str:
    body = sep.join(["BEGIN:VCARD", f"VERSION:{version}", *fields, "END:VCARD", ""])
    return body


def test_unencoded_trailing_equals_does_not_swallow_the_next_field() -> None:
    text = card(
        "FN:Lee",
        "NOTE:x=",
        "EMAIL:a@example.org",
        "URL:https://example.org/?q=",
    )
    contacts = parse_vcards(text)
    assert len(contacts) == 1
    contact = contacts[0]
    assert contact.note == "x="
    assert contact.emails_plain == ["a@example.org"]
    assert contact.urls == ["https://example.org/?q="]


def test_unencoded_trailing_equals_leaves_end_and_adjacent_card_intact() -> None:
    text = card("FN:One", "NOTE:x=") + card("FN:Two", "EMAIL:two@example.org")
    contacts = parse_vcards(text)
    assert [c.name for c in contacts] == ["One", "Two"]
    assert contacts[0].note == "x="
    assert contacts[1].emails_plain == ["two@example.org"]


def test_render_parse_round_trip_keeps_a_note_ending_in_equals() -> None:
    original = Contact(id="x", name="Lee", note="x=")
    text = render_vcard(original)
    contacts = parse_vcards(text)
    assert len(contacts) == 1
    assert contacts[0].note == "x="
    assert text.endswith("END:VCARD\r\n")


def test_local_add_and_reopen_keep_a_note_ending_in_equals(tmp_path: Path) -> None:
    own_file = tmp_path / "own.vcf"
    book = ContactBook(ContactsSettings(), own_file=own_file)
    added = book.add("Lee", note="x=")
    assert added.note == "x="
    assert book.own[0].note == "x="
    reopened = ContactBook(ContactsSettings(), own_file=own_file)
    assert [c.note for c in reopened.own] == ["x="]


@pytest.mark.parametrize("sep", ["\n", "\r\n"])
def test_quoted_printable_soft_breaks_are_case_insensitive_and_consecutive(sep: str) -> None:
    text = card(
        'FN;CHARSET=UTF-8;encoding="Quoted-Printable":L=',
        "ee=",
        "=20Li",
        "NOTE;ENCODING=QUOTED-PRINTABLE:line=",
        "two=3D",
        "EMAIL:a@example.org",
        version="2.1",
        sep=sep,
    )
    contacts = parse_vcards(text)
    assert len(contacts) == 1
    assert contacts[0].name == "Lee Li"
    assert contacts[0].note == "linetwo="
    assert contacts[0].emails_plain == ["a@example.org"]


def test_quoted_printable_decoding_preserves_equals_and_21_name() -> None:
    text = card(
        "FN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:Hans M=C3=BCller",
        "NOTE;ENCODING=QUOTED-PRINTABLE:x=3D",
        "EMAIL:hans@example.de",
        version="2.1",
    )
    (contact,) = parse_vcards(text)
    assert contact.name == "Hans Müller"
    assert contact.note == "x="
    assert contact.emails_plain == ["hans@example.de"]


def test_a_non_qp_line_after_a_qp_property_keeps_its_trailing_equals() -> None:
    text = card(
        "FN;ENCODING=QUOTED-PRINTABLE:Le=",
        "e",
        "NOTE:x=",
        "EMAIL:a@example.org",
        version="2.1",
    )
    (contact,) = parse_vcards(text)
    assert contact.name == "Lee"
    assert contact.note == "x="
    assert contact.emails_plain == ["a@example.org"]


def test_quoted_parameter_that_mentions_qp_does_not_enable_soft_breaks() -> None:
    text = card(
        "FN:Lee",
        'NOTE;X-LABEL="ENCODING=QUOTED-PRINTABLE":x=',
        "EMAIL:a@example.org",
    )
    (contact,) = parse_vcards(text)
    assert contact.note == "x="
    assert contact.emails_plain == ["a@example.org"]


def test_ordinary_folded_chinese_lines_keep_working() -> None:
    long_name = "北京联系人姓名测试" * 6
    folded = long_name[:24] + "\r\n " + long_name[24:]
    text = card(f"FN:{folded}", "EMAIL:cn@example.org")
    (contact,) = parse_vcards(text)
    assert contact.name == long_name
    assert contact.emails_plain == ["cn@example.org"]
