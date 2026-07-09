from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .client import LLMClient, LLMCompletion, LLMConfig, build_llm_client
from .models import LLMMetadata
from .spreadsheet import SpreadsheetRow, read_xls_rows


DEFAULT_LESION_PROMPT = (
    "Enthält der Befund eine läsion > 20 mm oder > 2 cm?. Antworte ausschließlich mit ja oder nein."
)


class LineGenerateResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    row_number: int
    report_name: str
    source_text: str
    response: str
    answer: str
    llm: LLMMetadata = Field(default_factory=LLMMetadata)


class LineGenerateBatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_file: str
    output_file: str | None = None
    rows: list[LineGenerateResult] = Field(default_factory=list)


def read_input_rows(
    path: str | Path,
    *,
    input_format: str = "auto",
    sheet: int | str = 0,
    column: int | str | None = None,
    skip_header: bool = False,
) -> list[SpreadsheetRow]:
    source_path = Path(path).expanduser()
    resolved_format = input_format
    if resolved_format == "auto":
        resolved_format = "xls" if source_path.suffix.lower() == ".xls" else "text"

    if resolved_format == "xls":
        return read_xls_rows(
            source_path,
            sheet=sheet,
            column=column,
            skip_header=skip_header,
        )
    if resolved_format == "text":
        text = source_path.read_text(encoding="utf-8").strip()
        return [
            SpreadsheetRow(
                row_number=1,
                report_name=source_path.name,
                text=text,
            )
        ] if text else []

    raise ValueError(f"unsupported input format: {input_format}")


def generate_for_rows(
    rows: list[SpreadsheetRow],
    *,
    source_file: str,
    prompt: str = DEFAULT_LESION_PROMPT,
    config: LLMConfig | None = None,
    llm_client: LLMClient | None = None,
) -> LineGenerateBatch:
    llm_config = config or LLMConfig.from_env()
    client = llm_client or build_llm_client(llm_config)
    results: list[LineGenerateResult] = []

    for row in rows:
        completion = client.complete(
            system_prompt="",
            user_prompt=build_line_prompt(prompt, row.text),
            response_schema={},
        )
        results.append(_line_result_from_completion(row, completion))

    return LineGenerateBatch(source_file=source_file, rows=results)


def build_line_prompt(prompt: str, source_text: str) -> str:
    if any(token in prompt for token in ("{line}", "{report}", "{befund}")):
        return (
            prompt.replace("{line}", source_text)
            .replace("{report}", source_text)
            .replace("{befund}", source_text)
        )
    return f"{prompt}\n\nBefund:\n{source_text}"


def normalize_yes_no_response(response: str) -> str:
    stripped = response.strip()
    if not stripped:
        return "unknown"

    parsed = _parse_json_answer(stripped)
    if parsed is not None:
        return parsed

    normalized = stripped.casefold()
    first_token = re.split(r"[\s,.;:!?]+", normalized, maxsplit=1)[0].strip('"\'`')
    if first_token in {"yes", "ja", "true", "1"}:
        return "ja"
    if first_token in {"no", "nein", "false", "0"}:
        return "nein"
    return "unbekannt"


def _line_result_from_completion(
    row: SpreadsheetRow,
    completion: LLMCompletion,
) -> LineGenerateResult:
    usage = completion.usage or {}
    return LineGenerateResult(
        row_number=row.row_number,
        report_name=row.report_name,
        source_text=row.text,
        response=completion.content,
        answer=normalize_yes_no_response(completion.content),
        llm=LLMMetadata(
            provider=completion.provider,
            model=completion.model,
            endpoint=completion.endpoint,
            response_id=completion.response_id,
            prompt_tokens=_optional_int(usage.get("prompt_tokens")),
            completion_tokens=_optional_int(usage.get("completion_tokens")),
            total_tokens=_optional_int(usage.get("total_tokens")),
            raw_usage=usage or None,
        ),
    )


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_json_answer(response: str) -> str | None:
    try:
        payload = json.loads(response)
    except json.JSONDecodeError:
        return None

    if isinstance(payload, bool):
        return "yes" if payload else "no"
    if isinstance(payload, str):
        parsed = normalize_yes_no_response(payload)
        return parsed if parsed != "unknown" else None
    if isinstance(payload, dict):
        for key in ("answer", "lesion", "contains_lesion", "result"):
            value = payload.get(key)
            if isinstance(value, bool):
                return "yes" if value else "no"
            if isinstance(value, str):
                parsed = normalize_yes_no_response(value)
                if parsed != "unknown":
                    return parsed
    return None
