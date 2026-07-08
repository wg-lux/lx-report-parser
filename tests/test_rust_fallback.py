from __future__ import annotations

from report_parser._rust import (
    extract_json_object,
    extract_report_sections,
    normalize_report_text,
    report_text_stats,
)


def test_normalize_report_text() -> None:
    assert normalize_report_text("  A   report\r\n\r\n\r\n B ") == "A report\n\nB"


def test_extract_report_sections() -> None:
    sections = extract_report_sections("Indication:\nPain\nFindings:\nPolyp")
    assert sections == [("Indication", "Pain"), ("Findings", "Polyp")]


def test_report_text_stats() -> None:
    assert report_text_stats("One two\nthree") == (13, 3, 2)


def test_extract_json_object() -> None:
    assert extract_json_object('prefix {"a": {"b": "}"}} suffix') == (
        '{"a": {"b": "}"}}'
    )
