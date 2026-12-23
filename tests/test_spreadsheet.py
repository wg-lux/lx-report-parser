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


def test_read_and_annotate_rows(tmp_path: Path) -> None:
    source = tmp_path / "input.xls"
    _write_sample_xls(source)
    rows = read_xls_rows(source, sheet="Reports", column="B", skip_header=True)
    assert [row.row_number for row in rows] == [2, 3]
    assert [row.text for row in rows] == ["Polyp im Colon.", "Unauffälliger Befund."]
    output = write_xls_with_extra_column(
        source,
        tmp_path / "output.xls",
        values_by_row_number={3: "no"},
        skip_header=True,
    )
    sheet = xlrd.open_workbook(str(output)).sheet_by_index(0)
    assert sheet.col_values(2) == ["lesion", "", "no"]
    assert read_xls_rows(output)[2].text == "2\tUnauffälliger Befund.\tno"
    assert xlrd.open_workbook(str(source)).sheet_by_index(0).ncols == 2
