from __future__ import annotations

import json
from typing import Any

from report_parser import (
    LLMCompletion,
    SpreadsheetRow,
    build_line_prompt,
    generate_for_rows,
    normalize_yes_no_response,
)


class FakeLLMClient:
    def __init__(self, responses: list[str]):
        self.responses = responses
        self.prompts: list[str] = []

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
    ) -> LLMCompletion:
        self.prompts.append(user_prompt)
        return LLMCompletion(
            content=self.responses.pop(0),
            provider="test",
            model="fake",
            endpoint="memory://fake",
        )


def test_build_line_prompt_appends_befund_when_no_template() -> None:
    prompt = build_line_prompt("Enthält der Befund eine läsion?.", "Polyp im Kolon.")

    assert prompt == "Enthält der Befund eine läsion?.\n\nBefund:\nPolyp im Kolon."


def test_build_line_prompt_supports_templates() -> None:
    assert build_line_prompt("Answer yes/no: {befund}", "Keine Läsion.") == (
        "Answer yes/no: Keine Läsion."
    )


def test_normalize_yes_no_response() -> None:
    assert normalize_yes_no_response("Ja.") == "yes"
    assert normalize_yes_no_response("no, no lesion") == "no"
    assert normalize_yes_no_response(json.dumps({"answer": "yes"})) == "yes"
    assert normalize_yes_no_response(json.dumps({"contains_lesion": False})) == "no"
    assert normalize_yes_no_response("maybe") == "unknown"


def test_generate_for_rows_records_yes_no_answers() -> None:
    rows = [
        SpreadsheetRow(row_number=2, report_name="input.xls:row-2", text="Polyp."),
        SpreadsheetRow(row_number=3, report_name="input.xls:row-3", text="Normal."),
    ]
    client = FakeLLMClient(["Ja", "Nein"])

    batch = generate_for_rows(
        rows,
        source_file="input.xls",
        prompt="Enthält der Befund eine läsion?.",
        llm_client=client,
    )

    assert [row.answer for row in batch.rows] == ["yes", "no"]
    assert client.prompts == [
        "Enthält der Befund eine läsion?.\n\nBefund:\nPolyp.",
        "Enthält der Befund eine läsion?.\n\nBefund:\nNormal.",
    ]
