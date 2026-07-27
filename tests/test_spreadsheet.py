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


