from __future__ import annotations

from pathlib import Path

import xlrd
import xlwt

from report_parser import read_xls_rows, write_xls_with_extra_column


def _write_sample_xls(path: Path) -> None:
    workbook = xlwt.Workbook()
    sheet = workbook.add_sheet("Reports")
    sheet.write(0, 0, "id")
    sheet.write(0, 1, "befund")
    sheet.write(1, 0, 1)
    sheet.write(1, 1, "Polyp im Colon.")
    sheet.write(2, 0, 2)
    sheet.write(2, 1, "Unauffälliger Befund.")
    workbook.save(str(path))


def test_read_xls_rows_from_selected_column_and_write_result_column(
    tmp_path: Path,
) -> None:
    input_path = tmp_path / "Brand_Kolon.xls"
    output_path = tmp_path / "Brand_Kolon_with_results.xls"
    _write_sample_xls(input_path)

    rows = read_xls_rows(input_path, column="B", skip_header=True)

    assert [(row.row_number, row.text) for row in rows] == [
        (2, "Polyp im Colon."),
        (3, "Unauffälliger Befund."),
    ]

    write_xls_with_extra_column(
        input_path,
        output_path,
        values_by_row_number={2: "yes", 3: "no"},
        header="lesion",
        skip_header=True,
    )

    workbook = xlrd.open_workbook(str(output_path))
    sheet = workbook.sheet_by_index(0)
    assert sheet.cell_value(0, 2) == "lesion"
    assert sheet.cell_value(1, 2) == "yes"
    assert sheet.cell_value(2, 2) == "no"
    assert sheet.cell_value(1, 1) == "Polyp im Colon."
