from __future__ import annotations

from pathlib import Path

import pytest

from nanomuse.config import ContactSourceSettings, ContactsSettings
from nanomuse.contacts import ContactBook
from nanomuse.tools import Contacts


def book_at(root: Path, *sources: ContactSourceSettings) -> ContactBook:
    root.mkdir(parents=True, exist_ok=True)
    return ContactBook(
        ContactsSettings(sources=list(sources)),
        own_file=root / "own.vcf",
        cache_file=root / "cache.json",
    )


def own_card(name: str, email: str, uid: str = "dup") -> str:
    return f"BEGIN:VCARD\r\nVERSION:4.0\r\nUID:{uid}\r\nFN:{name}\r\nEMAIL:{email}\r\nEND:VCARD\r\n"


def test_names_with_empty_slugs_get_distinct_stable_ids_and_remove_one(tmp_path: Path) -> None:
    book = book_at(tmp_path / "data")
    lin = book.add("林青", phone="101")
    zhou = book.add("周宁", phone="202")

    assert lin.id.startswith("own-") and zhou.id.startswith("own-")
    assert lin.id != zhou.id

    reopened = book_at(tmp_path / "data")
    assert reopened.get(zhou.id).name == "周宁"  # type: ignore[union-attr]
    removed = reopened.remove(zhou.id)
    assert removed is not None and removed.name == "周宁"
    assert [c.name for c in reopened.own] == ["林青"]

    final = book_at(tmp_path / "data")
    assert [c.name for c in final.own] == ["林青"]
    assert final.get(zhou.id) is None
    surviving = final.get(lin.id)
    assert surviving is not None and surviving.name == "林青"


def test_legacy_ids_survive_conflicts_long_prefix_and_restart_updates(tmp_path: Path) -> None:
    root = tmp_path / "data"
    book = book_at(root)
    bob = book.add("Bob Li", email="bob@example.org")
    same = book.add("bob li", phone="100")
    dashed = book.add("A-B", email="dash@example.org")
    spaced = book.add("A B", email="space@example.org")

    assert bob.id == same.id == "own-bob-li"
    assert dashed.id == "own-a-b" and spaced.id != dashed.id
    first = book.add("X" * 40 + "One", email="one@example.org")
    second = book.add("X" * 40 + "Two", email="two@example.org")
    assert first.id != second.id

    reopened = book_at(root)
    assert reopened.get(spaced.id).name == "A B"  # type: ignore[union-attr]
    assert reopened.get(second.id).name == "X" * 40 + "Two"  # type: ignore[union-attr]
    updated = reopened.add("a b", org="Studio")
    assert updated.id == spaced.id
    assert reopened.add("x" * 40 + "one", phone="101").id == first.id
    again = book_at(root)
    assert again.get(spaced.id).org == "Studio"  # type: ignore[union-attr]
    assert len(again.own) == 5


def test_new_id_avoids_a_legacy_id_already_in_the_file(tmp_path: Path) -> None:
    root = tmp_path / "data"
    root.mkdir()
    (root / "own.vcf").write_text(
        own_card("Legacy A-B", "legacy@example.org", "own-a-b"), encoding="utf-8"
    )
    book = book_at(root)
    added = book.add("A B", email="new@example.org")
    assert added.id != "own-a-b"

    reopened = book_at(root)
    assert reopened.get("own-a-b").name == "Legacy A-B"  # type: ignore[union-attr]
    assert reopened.get(added.id).name == "A B"  # type: ignore[union-attr]
    assert len(reopened.own) == 2


def test_handwritten_duplicate_uids_are_ambiguous_and_never_batch_deleted(tmp_path: Path) -> None:
    root = tmp_path / "data"
    root.mkdir()
    own_file = root / "own.vcf"
    original = own_card("Alpha", "alpha@example.org") + own_card("Beta", "beta@example.org")
    own_file.write_text(original, encoding="utf-8")
    raw_before = own_file.read_bytes()
    book = book_at(root)

    assert [c.name for c in book.own] == ["Alpha", "Beta"]
    assert own_file.read_bytes() == raw_before
    with pytest.raises(ValueError, match="ambiguous"):
        book.get("dup")
    with pytest.raises(ValueError, match="ambiguous"):
        book.remove("dup")
    assert own_file.read_bytes() == raw_before
    assert [c.name for c in book.own] == ["Alpha", "Beta"]


async def test_contacts_tool_reports_ambiguous_duplicate_ids_without_deleting(
    tmp_path: Path,
) -> None:
    root = tmp_path / "data"
    root.mkdir()
    own_file = root / "own.vcf"
    original = own_card("Alpha", "alpha@example.org") + own_card("Beta", "beta@example.org")
    own_file.write_text(original, encoding="utf-8")
    before = own_file.read_bytes()
    book = book_at(root)
    tool = Contacts(book=book)

    looked = await tool.execute(action="get", contact_id="dup")
    assert not looked.ok and "ambiguous" in (looked.error or "")
    removed = await tool.execute(action="remove", contact_id="dup")
    assert not removed.ok and "ambiguous" in (removed.error or "")
    assert own_file.read_bytes() == before
    assert [c.name for c in book.own] == ["Alpha", "Beta"]


def test_duplicate_uids_from_readonly_source_are_ambiguous_without_rewriting(
    tmp_path: Path,
) -> None:
    external = tmp_path / "shared.vcf"
    original = own_card("Alpha", "alpha@example.org") + own_card("Beta", "beta@example.org")
    external.write_text(original, encoding="utf-8")
    raw_before = external.read_bytes()
    book = book_at(
        tmp_path / "data",
        ContactSourceSettings(name="Shared", url=str(external)),
    )

    assert [c.name for c in book.contacts] == ["Alpha", "Beta"]
    assert external.read_bytes() == raw_before
    with pytest.raises(ValueError, match="ambiguous"):
        book.get("dup")
    assert external.read_bytes() == raw_before


async def test_tool_remove_keeps_the_other_contact_with_a_colliding_slug(tmp_path: Path) -> None:
    root = tmp_path / "data"
    book = book_at(root)
    lin = book.add("林青", phone="101")
    zhou = book.add("周宁", phone="202")
    tool = Contacts(book=book_at(root))

    result = await tool.execute(action="remove", contact_id=zhou.id)
    assert result.ok and "周宁" in result.output
    assert (await tool.execute(action="get", contact_id=zhou.id)).ok is False
    assert (await tool.execute(action="get", contact_id=lin.id)).ok is True
    assert [c.name for c in book_at(root).own] == ["林青"]


def test_duplicate_uid_is_not_hidden_by_display_deduplication(tmp_path: Path) -> None:
    path = tmp_path / "own.vcf"
    path.write_text(own_card("Lee", "lee@example.org") * 2, encoding="utf-8")
    b = book_at(tmp_path)
    assert len(b.contacts) == 1
    with pytest.raises(ValueError, match="ambiguous"):
        b.get("dup")


def test_hidden_source_uid_is_not_reused(tmp_path: Path) -> None:
    path = tmp_path / "shared.vcf"
    path.write_text(
        own_card("Lee", "lee@example.org", "first") + own_card("Lee", "lee@example.org", "own-bob"),
        encoding="utf-8",
    )
    b = book_at(tmp_path / "local", ContactSourceSettings(name="Shared", url=str(path)))
    assert b.add("Bob", phone="123").id != "own-bob"
