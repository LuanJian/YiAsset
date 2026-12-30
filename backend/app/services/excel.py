"""Excel（.xlsx）导入导出辅助。"""

from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from zipfile import BadZipFile, ZipFile

from fastapi import Response
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from app.core.respond import BizError

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# 文本单元格若以这些字符开头，Excel 会当成公式执行（公式注入）：写入时加 ' 前缀
_FORMULA_PREFIX = ("=", "+", "-", "@", "\t", "\r")


def build_xlsx(sheet_name: str, headers: list[str], rows: list[list], widths: list[int] | None = None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        cells = []
        for v in row:
            if v is None:
                cells.append("")
            elif isinstance(v, str) and v.startswith(_FORMULA_PREFIX):
                cells.append("'" + v)
            else:
                cells.append(v)
        ws.append(cells)
    for i, w in enumerate(widths or [], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def xlsx_response(content: bytes, filename: str) -> Response:
    return Response(
        content=content,
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def read_xlsx_rows(data: bytes, max_rows: int) -> list[list[str]]:
    """读取第一个工作表，从第 2 行起最多 max_rows 行，单元格统一为字符串。"""
    try:
        with ZipFile(BytesIO(data)) as zf:
            total = sum(info.file_size for info in zf.infolist())
    except BadZipFile:
        raise BizError("Excel 解析失败：不是有效的 .xlsx 文件")
    if total > 50 * 1024 * 1024:
        raise BizError("Excel 文件解压后过大，已拒绝")
    try:
        wb = load_workbook(BytesIO(data), data_only=True, read_only=True)
    except Exception as exc:  # noqa: BLE001
        raise BizError(f"Excel 解析失败：{str(exc)[:120]}")
    try:
        if not wb.worksheets:
            raise BizError("Excel 中没有工作表")
        ws = wb.worksheets[0]
        max_row = min(ws.max_row or 1, 1 + max_rows)
        rows = []
        for row in ws.iter_rows(min_row=2, max_row=max_row, values_only=True):
            rows.append([_cell_text(v) for v in row])
        return rows
    finally:
        wb.close()
