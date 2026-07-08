from __future__ import annotations

import json
from typing import Any

from report_parser import (
    LLMCompletion,
    LLMConfig,
    ReportParser,
    ReportSummaryTable,
    structure_llm_response,
)


class FakeLLMClient:
    def __init__(self, payload: dict[str, Any]):
        self.payload = payload
        self.last_user_prompt = ""

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
    ) -> LLMCompletion:
        self.last_user_prompt = user_prompt
        return LLMCompletion(
            content=f"```json\n{json.dumps(self.payload)}\n```",
            provider="test",
            model="fake",
            endpoint="memory://fake",
            usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        )


def _sample_payload() -> dict[str, Any]:
    return {
        "summary": {
            "narrative": "Gastroscopy was conducted and a polyp was removed.",
            "conducted": [
                {
                    "action_type": "examination",
                    "name": "Gastroscopy",
                    "status": "conducted",
                },
                {
                    "action_type": "intervention",
                    "name": "Polypectomy",
                    "status": "conducted",
                },
            ],
            "examination_names": ["Gastroscopy"],
            "intervention_names": ["Polypectomy"],
            "salient_findings": ["Antral polyp"],
        },
        "examinations": [
            {
                "name": "Gastroscopy",
                "examination_type": "upper_gi_endoscopy",
                "performed": True,
                "findings": [
                    {
                        "name": "Antral polyp",
                        "finding_type": "polyp",
                        "present": True,
                        "classifications": [
                            {
                                "name": "Location",
                                "classification_type": "location",
                                "choices": [
                                    {
                                        "label": "antrum",
                                        "value": "antrum",
                                        "value_kind": "nominal",
                                    }
                                ],
                            }
                        ],
                        "interventions": [{"name": "Polypectomy", "performed": True}],
                    }
                ],
            }
        ],
    }


def test_structure_llm_response_extracts_json_fence() -> None:
    raw = f"Before\n```json\n{json.dumps(_sample_payload())}\n```\nAfter"
    result = structure_llm_response(raw)
    assert result.summary.examination_names == ["Gastroscopy"]
    assert (
        result.examinations[0].findings[0].classifications[0].choices[0].value
        == "antrum"
    )


def test_parser_forwards_prompt_and_attaches_llm_metadata() -> None:
    client = FakeLLMClient(_sample_payload())
    parser = ReportParser(
        config=LLMConfig(provider="ollama", model="fake"),
        llm_client=client,
    )
    result = parser.parse(
        " Findings: \r\n Antral   polyp. \r\n Therapy: Polypectomy. ",
        report_name="gastroscopy.txt",
    )

    assert "JSON schema" in client.last_user_prompt
    assert "Report name: gastroscopy.txt" in client.last_user_prompt
    assert "Antral polyp." in client.last_user_prompt
    assert result.report_name == "gastroscopy.txt"
    assert result.llm.provider == "test"
    assert result.llm.total_tokens == 15
    assert result.summary.intervention_names == ["Polypectomy"]
    assert result.source_sections


def test_summary_table_row_contains_report_name_and_summary() -> None:
    result = structure_llm_response(_sample_payload(), report_name="report-a.txt")
    row = result.to_summary_table_row()
    table = ReportSummaryTable.from_results([result])

    assert row.report_name == "report-a.txt"
    assert row.summarized_contents == (
        "Gastroscopy was conducted and a polyp was removed."
    )
    assert table.columns == ["report_name", "summarized_contents"]
    assert table.rows == [row]


def test_parser_can_return_summary_table_row() -> None:
    client = FakeLLMClient(_sample_payload())
    parser = ReportParser(
        config=LLMConfig(provider="ollama", model="fake"),
        llm_client=client,
    )
    row = parser.parse_summary_table_row("Report text", report_name="report-b.txt")

    assert row.report_name == "report-b.txt"
    assert row.summarized_contents == (
        "Gastroscopy was conducted and a polyp was removed."
    )
