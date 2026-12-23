from __future__ import annotations

try:
    import report_parser_rust_backend as _backend
except ImportError:  # pragma: no cover - exercised only without compiled extension.
    _backend = None


def normalize_report_text(text: str) -> str:
    if _backend is not None:
        return _backend.normalize_report_text(text)

    lines: list[str] = []
    for line in text.splitlines():
        compact = " ".join(line.split())
        if compact or (lines and lines[-1]):
            lines.append(compact)
    return "\n".join(lines).rstrip("\n")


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

    return _sections_from_normalized(normalize_report_text(text))


def _sections_from_normalized(normalized: str) -> list[tuple[str, str]]:
    if not normalized:
        return []

    sections: list[tuple[str, list[str]]] = []
    current_title = "report"
    current_lines: list[str] = []
    for line in normalized.splitlines():
        if _is_section_header(line):
            current_title = line.rstrip(":")
            current_lines = []
            continue
        if not current_lines:
            sections.append((current_title, current_lines))
        current_lines.append(line)

    if not sections:
        return [("report", normalized)]
    return [
        (title, body) for title, lines in sections if (body := "\n".join(lines).strip())
    ]


def report_text_stats(text: str) -> tuple[int, int, int]:
    if _backend is not None:
        return _backend.report_text_stats(text)

    normalized = normalize_report_text(text)
    return (len(normalized), len(normalized.split()), len(normalized.splitlines()))


def build_report_prompt(report_text: str, schema_json: str) -> str:
    if _backend is not None:
        return _backend.build_report_prompt(report_text, schema_json)

    normalized = normalize_report_text(report_text)
    sections = "\n\n".join(
        f"## {title}\n{body}" for title, body in _sections_from_normalized(normalized)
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

    error = "no JSON object found in LLM response"
    start = text.find("{")
    if start < 0:
        raise ValueError(error)

    depth = 0
    in_string = escaped = False
    for idx in range(start, len(text)):
        char = text[idx]
        if escaped:
            escaped = False
        elif in_string and char == "\\":
            escaped = True
        elif char == '"':
            in_string = not in_string
        elif not in_string:
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return text[start : idx + 1]

    raise ValueError(error)
