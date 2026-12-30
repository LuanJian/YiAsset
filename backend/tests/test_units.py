"""单元测试（不依赖数据库与网络）：pytest tests -q（在 backend 目录执行）。"""

from __future__ import annotations

import sys
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.respond import BizError, js_round, parse_int, round2, to_number  # noqa: E402
from app.services.depreciation import calc_depreciation  # noqa: E402
from app.services.excel import build_xlsx, read_xlsx_rows  # noqa: E402
from app.services.filetype import ATTACHMENT_TYPES, IMAGE_TYPES, detect_upload  # noqa: E402
from app.services.im import validate_webhook_url  # noqa: E402
from app.services.status import ASSET_STATUS_TEXT  # noqa: E402

PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489")
HTML = b"<html><script>alert(1)</script></html>"


def test_parse_int_and_numbers():
    assert parse_int("12abc") == 12
    assert parse_int("abc", 7) == 7
    assert parse_int(True) == 1
    assert parse_int(float("nan"), 5) == 5
    assert to_number("12.5") == 12.5
    assert to_number("nan") is None
    assert js_round(2.5) == 3 and js_round(-2.5) == -3
    assert round2(1.2345) == 1.23
    assert round2(1.005) == 1.0  # 与 JS Math.round(1.005*100)/100 一致


def test_depreciation_straight_line():
    asset = {"price": 6000, "depreciation_years": 5, "residual_rate": 0.05,
             "depreciation_start": "2025-01-01", "status": "in_use"}
    d = calc_depreciation(asset, today="2025-07-01")
    assert d["months"] == 6
    assert d["monthly"] == 95.0
    assert d["accumulated"] == 570.0
    assert d["net_value"] == 5430.0


def test_status_map_covers_all_states():
    for code in ("in_stock", "in_use", "repair", "return_pending", "scrap_pending", "scrapped"):
        assert code in ASSET_STATUS_TEXT


def test_upload_detection_blocks_disguised_html():
    with pytest.raises(BizError):
        detect_upload("evil.html", HTML, ATTACHMENT_TYPES, "附件")
    with pytest.raises(BizError):
        detect_upload("evil.png", HTML, ATTACHMENT_TYPES, "附件")
    with pytest.raises(BizError):
        detect_upload("evil.png", HTML, IMAGE_TYPES, "图片")
    ext, mime = detect_upload("photo.PNG", PNG, IMAGE_TYPES, "图片")
    assert ext == "png" and mime == "image/png"


def test_upload_detection_accepts_pdf_and_office():
    assert detect_upload("a.pdf", b"%PDF-1.4 ...", ATTACHMENT_TYPES, "附件")[0] == "pdf"
    assert detect_upload("a.docx", b"PK\x03\x04zip...", ATTACHMENT_TYPES, "附件")[0] == "docx"
    assert detect_upload("a.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1...", ATTACHMENT_TYPES, "附件")[0] == "xls"


@pytest.mark.parametrize("url", [
    "http://localhost:9000/hook",
    "http://127.0.0.1/hook",
    "http://192.168.1.10/hook",
    "http://2130706433/hook",          # 十进制 127.0.0.1
    "http://0x7f000001/hook",          # 十六进制 127.0.0.1
    "http://[::ffff:127.0.0.1]/hook",  # IPv6 映射
    "ftp://example.com/hook",
    "http://metadata.google.internal/x",
])
def test_webhook_ssrf_blocked(url):
    with pytest.raises(BizError):
        validate_webhook_url(url)


def test_excel_formula_injection_guarded():
    content = build_xlsx("t", ["名称"], [["=HYPERLINK(\"http://evil\")"], ["正常"]])
    ws = load_workbook(BytesIO(content)).active
    assert ws["A2"].value == "'=HYPERLINK(\"http://evil\")"
    assert ws["A3"].value == "正常"


def test_excel_rejects_non_xlsx():
    with pytest.raises(BizError):
        read_xlsx_rows(b"not a zip file", 10)
