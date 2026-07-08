from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict


class SpreadsheetRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    row_number: int
    report_name: str
    text: str


def read_xls_rows(
    path: str | Path,
    *,
    sheet: int | str = 0,
    column: int | str | None = None,
    skip_header: bool = False,
) -> list[SpreadsheetRow]:
    try:
        import xlrd
    except ImportError as exc:  # pragma: no cover - covered by packaging metadata.
        raise RuntimeError(
            "Reading .xls files requires xlrd. Install package dependencies first."
        ) from exc

    source_path = Path(path).expanduser()
    workbook = xlrd.open_workbook(str(source_path))
    worksheet = (
        workbook.sheet_by_index(sheet)
        if isinstance(sheet, int)
        else workbook.sheet_by_name(sheet)
    )
    column_index = _column_to_index(column) if column is not None else None

    rows: list[SpreadsheetRow] = []
    start_row = 1 if skip_header else 0
    for row_index in range(start_row, worksheet.nrows):
        text = (
            _cell_to_text(
                worksheet.cell(row_index, column_index),
                datemode=getattr(workbook, "datemode", 0),
                xlrd=xlrd,
            )
            if column_index is not None
            else _row_to_text(
                worksheet.row(row_index),
                datemode=getattr(workbook, "datemode", 0),
                xlrd=xlrd,
            )
        )
        if not text:
            continue
        row_number = row_index + 1
        rows.append(
            SpreadsheetRow(
                row_number=row_number,
                report_name=f"{source_path.name}:row-{row_number}",
                text=text,
            )
        )

    return rows


def write_xls_with_extra_column(
    input_path: str | Path,
    output_path: str | Path,
    *,
    values_by_row_number: dict[int, str],
    sheet: int | str = 0,
    header: str = "lesion",
    skip_header: bool = False,
) -> Path:
    try:
        import xlrd
        import xlwt
    except ImportError as exc:  # pragma: no cover - covered by packaging metadata.
        raise RuntimeError(
            "Writing annotated .xls files requires xlrd and xlwt. "
            "Install package dependencies first."
        ) from exc

    source_path = Path(input_path).expanduser()
    destination_path = Path(output_path).expanduser()
    workbook = xlrd.open_workbook(str(source_path))
    selected_sheet_index = _sheet_to_index(workbook, sheet)

    output_workbook = xlwt.Workbook()
    used_sheet_names: set[str] = set()
    for sheet_index in range(workbook.nsheets):
        source_sheet = workbook.sheet_by_index(sheet_index)
        output_sheet = output_workbook.add_sheet(
            _safe_xls_sheet_name(source_sheet.name, used_sheet_names)
        )
        extra_column_index = source_sheet.ncols

        for row_index in range(source_sheet.nrows):
            for column_index, cell in enumerate(source_sheet.row(row_index)):
                value = _cell_value_for_write(
                    cell,
                    datemode=getattr(workbook, "datemode", 0),
                    xlrd=xlrd,
                )
                if value != "":
                    output_sheet.write(row_index, column_index, value)

            if sheet_index != selected_sheet_index:
                continue

            row_number = row_index + 1
            if skip_header and row_index == 0:
                output_sheet.write(row_index, extra_column_index, header)
            elif row_number in values_by_row_number:
                output_sheet.write(
                    row_index,
                    extra_column_index,
                    values_by_row_number[row_number],
                )

    destination_path.parent.mkdir(parents=True, exist_ok=True)
    output_workbook.save(str(destination_path))
    return destination_path


def _column_to_index(column: int | str) -> int:
    if isinstance(column, int):
        if column < 1:
            raise ValueError("column numbers are 1-based")
        return column - 1

    stripped = column.strip()
    if not stripped:
        raise ValueError("column must not be empty")
    if stripped.isdecimal():
        return _column_to_index(int(stripped))

    index = 0
    for char in stripped.upper():
        if not "A" <= char <= "Z":
            raise ValueError("column must be a 1-based number or Excel letters")
        index = index * 26 + (ord(char) - ord("A") + 1)
    return index - 1


def _sheet_to_index(workbook: Any, sheet: int | str) -> int:
    if isinstance(sheet, int):
        if sheet < 0 or sheet >= workbook.nsheets:
            raise IndexError(f"sheet index out of range: {sheet}")
        return sheet
    return workbook.sheet_names().index(sheet)


def _row_to_text(row: list[Any], *, datemode: int, xlrd: Any) -> str:
    values = [
        text
        for cell in row
        if (text := _cell_to_text(cell, datemode=datemode, xlrd=xlrd))
    ]
    return "\t".join(values)


def _cell_to_text(cell: Any, *, datemode: int, xlrd: Any) -> str:
    value = getattr(cell, "value", cell)
    cell_type = getattr(cell, "ctype", None)

    if value in (None, ""):
        return ""

    if cell_type == getattr(xlrd, "XL_CELL_DATE", object()):
        try:
            return xlrd.xldate.xldate_as_datetime(value, datemode).isoformat(
                sep=" "
            )
        except Exception:
            return str(value).strip()

    if cell_type == getattr(xlrd, "XL_CELL_BOOLEAN", object()):
        return "true" if bool(value) else "false"

    if isinstance(value, float) and value.is_integer():
        return str(int(value))

    return str(value).strip()


def _cell_value_for_write(cell: Any, *, datemode: int, xlrd: Any) -> object:
    value = getattr(cell, "value", cell)
    cell_type = getattr(cell, "ctype", None)

    if value in (None, ""):
        return ""
    if cell_type == getattr(xlrd, "XL_CELL_DATE", object()):
        return _cell_to_text(cell, datemode=datemode, xlrd=xlrd)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _safe_xls_sheet_name(name: str, used_names: set[str]) -> str:
    base_name = (name or "Sheet")[:31]
    candidate = base_name
    suffix = 1
    while candidate in used_names:
        suffix_text = f"_{suffix}"
        candidate = f"{base_name[: 31 - len(suffix_text)]}{suffix_text}"
        suffix += 1
    used_names.add(candidate)
    return candidate
