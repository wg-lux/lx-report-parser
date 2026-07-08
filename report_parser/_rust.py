from __future__ import annotations

import re

try:
    import report_parser_rust_backend as _backend
except ImportError:  # pragma: no cover - exercised only without compiled extension.
    _backend = None


def normalize_report_text(text: str) -> str:
    if _backend is not None:
        return _backend.normalize_report_text(text)

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines: list[str] = []
    previous_blank = False
    for raw_line in normalized.splitlines():
        compact = " ".join(raw_line.split())
        if not compact:
            if not previous_blank:
                lines.append("")
            previous_blank = True
            continue
        previous_blank = False
        lines.append(compact)

    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def _is_section_header(line: str) -> bool:
    stripped = line.strip()
    if not 3 <= len(stripped) <= 96:
        return False
    if stripped.endswith(":"):
        return True
    letters = [char for char in stripped if char.isalpha()]
    return (
        len(letters) >= 3
        and sum(char.isupper() for char in letters) / len(letters) >= 0.8
    )


def extract_report_sections(text: str) -> list[tuple[str, str]]:
    if _backend is not None:
        return list(_backend.extract_report_sections(text))

    normalized = normalize_report_text(text)
    if not normalized:
        return []

    sections: list[tuple[str, list[str]]] = []
    current_title = "report"
    current_lines: list[str] = []
    for line in normalized.splitlines():
        if _is_section_header(line):
            if current_lines:
                sections.append((current_title, current_lines))
                current_lines = []
            current_title = re.sub(r"\s+", " ", line.strip().rstrip(":"))
            continue
        current_lines.append(line)

    if current_lines:
        sections.append((current_title, current_lines))

    if not sections:
        return [("report", normalized)]
    return [
        (title, "\n".join(lines).strip())
        for title, lines in sections
        if "\n".join(lines).strip()
    ]


def report_text_stats(text: str) -> tuple[int, int, int]:
    if _backend is not None:
        return _backend.report_text_stats(text)

    normalized = normalize_report_text(text)
    if not normalized:
        return (0, 0, 0)
    return (len(normalized), len(normalized.split()), len(normalized.splitlines()))


def build_report_prompt(report_text: str, schema_json: str) -> str:
    if _backend is not None:
        return _backend.build_report_prompt(report_text, schema_json)

    normalized = normalize_report_text(report_text)
    sections = "\n\n".join(
        f"## {title}\n{body}" for title, body in extract_report_sections(normalized)
    )
    return (
        "Parse the medical report into the requested STANDARD.md structure.\n"
        "Use only facts present in the report text. If a value is not present, "
        'use null, an empty list, or status "unknown". Preserve short evidence '
        "fragments for findings, classifications, requirements, and interventions.\n\n"
        "The target structure separates terminology-level concepts from "
        "patient-instance observations: examinations, findings, classifications, "
        "classification types, classification choices, requirements, and "
        "interventions.\n\n"
        "Return exactly one JSON object that validates against this JSON schema:\n"
        f"{schema_json}\n\n"
        "Normalized report text:\n"
        f"{normalized}\n\n"
        "Detected sections:\n"
        f"{sections}"
    )


def extract_json_object(text: str) -> str:
    if _backend is not None:
        return _backend.extract_json_object(text)

    start_index: int | None = None
    depth = 0
    in_string = False
    escaped = False

    for idx, char in enumerate(text):
        if start_index is None:
            if char == "{":
                start_index = idx
                depth = 1
            continue

        if escaped:
            escaped = False
            continue
        if char == "\\" and in_string:
            escaped = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start_index : idx + 1]

    raise ValueError("no JSON object found in LLM response")
