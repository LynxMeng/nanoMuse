from __future__ import annotations

from pathlib import Path

from nanomuse.config import ContactSourceSettings, ContactsSettings
from nanomuse.contacts import ContactBook, parse_vcards


def card(*fields: str) -> str:
    return "BEGIN:VCARD\r\nVERSION:4.0\r\n" + "\r\n".join(fields) + "\r\nEND:VCARD\r\n"


def test_quoted_label_with_colon_semicolon_and_comma_keeps_email_value() -> None:
    text = card(
        "FN:Lee",
        'item1.EMAIL;X-LABEL="Desk: A; B,C";TYPE=work:a@example.org',
    )
    (contact,) = parse_vcards(text)
    assert contact.emails == ["a@example.org (work)"]
    assert contact.emails_plain == ["a@example.org"]


def test_book_lookup_by_email_with_quoted_parameters(tmp_path: Path) -> None:
    source = tmp_path / "source.vcf"
    source.write_text(
        card("FN:Lee", 'item1.EMAIL;X-LABEL="Desk: A; B,C";TYPE=work:a@example.org'),
        encoding="utf-8",
    )
    book = ContactBook(
        ContactsSettings(sources=[ContactSourceSettings(name="Lab", url=str(source))]),
        own_file=tmp_path / "own.vcf",
    )
    found = book.by_email("A@EXAMPLE.ORG")
    assert found is not None and found.name == "Lee"
    assert found.emails_plain == ["a@example.org"]


def test_standard_adr_label_does_not_move_the_value_start() -> None:
    text = card(
        "FN:Lee",
        'ADR;LABEL="Office: East; 2":;;Road;Town;;;',
    )
    (contact,) = parse_vcards(text)
    assert contact.addresses == ["Road, Town"]
    assert contact.addresses_plain == ["Road, Town"]


def test_quoted_tel_parameters_keep_tel_uri_and_work_type() -> None:
    text = card(
        "FN:Lee",
        'TEL;X-LABEL="Call: A; B,C";TYPE=work:tel:+1-555-0100',
        "TEL;TYPE=cell:tel:+1-555-0101",
    )
    (contact,) = parse_vcards(text)
    assert contact.phones == ["+1-555-0100 (work)", "+1-555-0101 (mobile)"]
    assert contact.phones_plain == ["+1-555-0100", "+1-555-0101"]


def test_unquoted_values_colons_commas_and_semicolons_are_not_delimiters() -> None:
    text = card(
        "FN:Lee",
        "NOTE:https://example.org/a:b,c;d",
        "EMAIL;TYPE=work,home:multi@example.org",
        "URL:https://example.org/a:b?x=1,2;3",
    )
    (contact,) = parse_vcards(text)
    assert contact.note == "https://example.org/a:b,c;d"
    assert contact.emails == ["multi@example.org (work)"]
    assert contact.urls == ["https://example.org/a:b?x=1,2;3"]


def test_v21_bare_types_pref_and_apple_grouped_label_still_parse() -> None:
    text = card(
        "VERSION:2.1",
        "FN:Lee",
        "EMAIL;WORK;PREF:a@example.org",
        "TEL;CELL:+1-555-0100",
        "item1.EMAIL;type=INTERNET;type=pref:group@example.org",
        "item1.X-ABLabel:_$!<Other>!$_",
    )
    (contact,) = parse_vcards(text)
    assert contact.emails == ["a@example.org (work)", "group@example.org (other)"]
    assert contact.phones == ["+1-555-0100 (mobile)"]


def test_unclosed_quote_is_skipped_without_affecting_the_next_card() -> None:
    bad = card("FN:Bad", 'item1.EMAIL;X-LABEL="Broken: A;TYPE=work:bad@example.org')
    good = card("FN:Good", "EMAIL:good@example.org")
    contacts = parse_vcards(bad + good)
    assert [c.name for c in contacts] == ["Bad", "Good"]
    assert contacts[0].emails_plain == []
    assert contacts[1].emails_plain == ["good@example.org"]


def test_quoted_type_list_keeps_the_mobile_label() -> None:
    (c,) = parse_vcards(card("FN:Lee", 'TEL;TYPE="cell,voice":tel:+123'))
    assert c.phones == ["+123 (mobile)"]
