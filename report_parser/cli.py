from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .batch import DEFAULT_LESION_PROMPT, generate_for_rows, read_input_rows
from .client import LLMConfig
from .models import ReportSummaryTable
from .parser import ReportParser
from .spreadsheet import write_xls_with_extra_column


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Parse a report into STANDARD.md JSON."
    )
    parser.add_argument(
        "report",
        type=Path,
        help="Path to a UTF-8 text report or .xls workbook.",
    )
    parser.add_argument(
        "--input-format",
        choices=["auto", "text", "xls"],
        default="auto",
        help="Input reader to use. Auto treats .xls as spreadsheet rows.",
    )
    parser.add_argument(
        "--xls-sheet",
        default="0",
        help="Sheet index, zero-based, or sheet name for .xls input.",
    )
    parser.add_argument(
        "--xls-column",
        help="Optional 1-based column number or Excel letters, e.g. 1 or A.",
    )
    parser.add_argument(
        "--skip-header",
        action="store_true",
        help="Skip the first row of .xls input.",
    )
    parser.add_argument("--provider", choices=["ollama", "openai-compatible"])
    parser.add_argument("--transport", choices=["http", "ssh-curl"])
    parser.add_argument("--ssh-host")
    parser.add_argument("--base-url")
    parser.add_argument("--model")
    parser.add_argument("--api-key")
    parser.add_argument("--endpoint-path")
    parser.add_argument("--timeout-seconds", type=float)
    parser.add_argument(
        "--raw-prompt",
        nargs="?",
        const=DEFAULT_LESION_PROMPT,
        help=(
            "Send each input row directly to the LLM. If no value is supplied, "
            "uses the lesion prompt."
        ),
    )
    parser.add_argument(
        "--output",
        type=Path,
        help=(
            "Output path for annotated .xls raw-prompt runs. Defaults to "
            "<input>_with_results.xls."
        ),
    )
    parser.add_argument(
        "--result-column-header",
        default="lesion",
        help="Header for the appended yes/no column when --skip-header is used.",
    )
    parser.add_argument(
        "--table",
        action="store_true",
        help="Return a table with report_name and summarized_contents.",
    )
    args = parser.parse_args(argv)

    config_data = LLMConfig.from_env().model_dump()
    for key in (
        "provider",
        "transport",
        "ssh_host",
        "base_url",
        "model",
        "api_key",
        "endpoint_path",
        "timeout_seconds",
    ):
        value = getattr(args, key)
        if value is not None:
            config_data[key] = value

    report_path = args.report.expanduser()
    rows = read_input_rows(
        report_path,
        input_format=args.input_format,
        sheet=_parse_sheet(args.xls_sheet),
        column=args.xls_column,
        skip_header=args.skip_header,
    )

    if args.raw_prompt is not None:
        config_data["response_format_mode"] = "none"
        if config_data["provider"] == "ollama" and args.endpoint_path is None:
            config_data["endpoint_path"] = "/api/generate"
        payload = generate_for_rows(
            rows,
            source_file=str(report_path),
            prompt=args.raw_prompt,
            config=LLMConfig.model_validate(config_data),
        )
        if _is_xls_input(report_path, args.input_format):
            output_path = (
                args.output.expanduser()
                if args.output is not None
                else _default_xls_output_path(report_path)
            )
            _check_not_same_file(report_path, output_path)
            write_xls_with_extra_column(
                report_path,
                output_path,
                values_by_row_number={
                    row.row_number: row.answer for row in payload.rows
                },
                sheet=_parse_sheet(args.xls_sheet),
                header=args.result_column_header,
                skip_header=args.skip_header,
            )
            payload.output_file = str(output_path)
        _dump_json(payload.model_dump(mode="json"))
        return 0

    parser_client = ReportParser(LLMConfig.model_validate(config_data))
    results = [
        parser_client.parse(row.text, report_name=row.report_name) for row in rows
    ]
    if args.table:
        payload: Any = ReportSummaryTable.from_results(results)
    elif len(results) == 1:
        payload = results[0]
    else:
        payload = results
    _dump_json(_payload_to_json(payload))
    return 0


def _parse_sheet(value: str) -> int | str:
    try:
        return int(value)
    except ValueError:
        return value


def _is_xls_input(path: Path, input_format: str) -> bool:
    return input_format == "xls" or (
        input_format == "auto" and path.suffix.lower() == ".xls"
    )


def _default_xls_output_path(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}_with_results.xls")


def _check_not_same_file(input_path: Path, output_path: Path) -> None:
    try:
        same_file = input_path.resolve() == output_path.resolve()
    except FileNotFoundError:
        same_file = False
    if same_file:
        raise ValueError("Refusing to overwrite the input .xls file")


def _payload_to_json(payload: Any) -> Any:
    if isinstance(payload, list):
        return [item.model_dump(mode="json") for item in payload]
    return payload.model_dump(mode="json")


def _dump_json(payload: Any) -> None:
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    raise SystemExit(main())
