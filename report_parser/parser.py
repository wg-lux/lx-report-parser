from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from ._rust import (
    build_report_prompt,
    extract_json_object,
    extract_report_sections,
    normalize_report_text,
)
from .client import LLMClient, LLMCompletion, LLMConfig, build_llm_client
from .models import LLMMetadata, ReportParseResult, ReportSummaryTableRow


SYSTEM_PROMPT = (
    "You are a strict medical report structuring service. Return valid JSON only. "
    "Do not infer facts that are not supported by the report text."
)


class ReportParserError(RuntimeError):
    pass


class ReportParser:
    def __init__(
        self,
        config: LLMConfig | None = None,
        llm_client: LLMClient | None = None,
    ):
        self.config = config or LLMConfig.from_env()
        self.llm_client = llm_client or build_llm_client(self.config)

    def parse(
        self, report_text: str, *, report_name: str | None = None
    ) -> ReportParseResult:
        normalized_text = normalize_report_text(report_text)
        schema = ReportParseResult.model_json_schema()
        prompt = build_report_prompt(
            normalized_text,
            json.dumps(schema, ensure_ascii=False),
        )
        if report_name:
            prompt = f"Report name: {report_name}\n\n{prompt}"
        completion = self.llm_client.complete(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=prompt,
            response_schema=schema,
        )
        result = self.structure_llm_response(
            completion.content,
            completion=completion,
            report_name=report_name,
        )
        if not result.source_sections:
            result.source_sections = dict(extract_report_sections(normalized_text))
        return result

    def parse_summary_table_row(
        self, report_text: str, *, report_name: str
    ) -> ReportSummaryTableRow:
        return self.parse(report_text, report_name=report_name).to_summary_table_row()

    def structure_llm_response(
        self,
        raw_response: str | dict[str, Any],
        *,
        completion: LLMCompletion | None = None,
        report_name: str | None = None,
    ) -> ReportParseResult:
        return structure_llm_response(
            raw_response,
            completion=completion,
            report_name=report_name,
        )


def parse_report_text(
    report_text: str,
    config: LLMConfig | None = None,
    llm_client: LLMClient | None = None,
    report_name: str | None = None,
) -> ReportParseResult:
    return ReportParser(config=config, llm_client=llm_client).parse(
        report_text,
        report_name=report_name,
    )


def structure_llm_response(
    raw_response: str | dict[str, Any],
    *,
    completion: LLMCompletion | None = None,
    report_name: str | None = None,
) -> ReportParseResult:
    if isinstance(raw_response, dict):
        payload = raw_response
    else:
        try:
            payload = json.loads(extract_json_object(raw_response))
        except (json.JSONDecodeError, ValueError) as exc:
            raise ReportParserError("LLM response did not contain valid JSON") from exc

    try:
        result = ReportParseResult.model_validate(payload)
    except ValidationError as exc:
        raise ReportParserError("LLM response did not match ReportParseResult") from exc

    if report_name:
        result.report_name = report_name

    if completion is not None:
        usage = completion.usage or {}
        result.llm = LLMMetadata(
            provider=completion.provider,
            model=completion.model,
            endpoint=completion.endpoint,
            response_id=completion.response_id,
            prompt_tokens=_optional_int(usage.get("prompt_tokens")),
            completion_tokens=_optional_int(usage.get("completion_tokens")),
            total_tokens=_optional_int(usage.get("total_tokens")),
            raw_usage=usage or None,
        )
    return result


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
