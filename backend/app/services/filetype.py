"""上传文件类型校验：扩展名白名单 + 文件头魔数判定（不信任客户端 Content-Type）。

只允许图片 / PDF / Office / Zip；按文件头确认内容与扩展名一致，杜绝把 HTML 等
可执行内容伪装成图片上传后经 /uploads 静态目录在同源下执行（存储型 XSS）。
"""

from __future__ import annotations

import os

from app.core.respond import BizError

IMAGE_TYPES: dict[str, str] = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
}

ATTACHMENT_TYPES: dict[str, str] = {
    **IMAGE_TYPES,
    "pdf": "application/pdf",
    "zip": "application/zip",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

# 扩展名 → 期望的文件头签名
_SIG_BY_EXT = {
    "jpg": "jpg",
    "jpeg": "jpg",
    "png": "png",
    "gif": "gif",
    "webp": "webp",
    "pdf": "pdf",
    "zip": "zip",
    "docx": "zip",
    "xlsx": "zip",
    "doc": "ole",
    "xls": "ole",
}


def sniff_signature(data: bytes) -> str | None:
    """按文件头识别类型：jpg / png / gif / webp / pdf / zip / ole。"""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        return "zip"
    if data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "ole"
    return None


def detect_upload(filename: str | None, data: bytes, allowed: dict[str, str], kind_label: str) -> tuple[str, str]:
    """校验并返回 (扩展名, MIME)。扩展名不在白名单或文件头与扩展名不符时抛 BizError。"""
    ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
    if ext not in allowed:
        raise BizError(f"仅支持 {kind_label}")
    expected = _SIG_BY_EXT.get(ext)
    if not expected or sniff_signature(data) != expected:
        raise BizError("文件内容与扩展名不符，已拒绝")
    return ext, allowed[ext]
