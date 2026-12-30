"""统一响应封装与入参解析（与历史接口契约保持一致：{code, msg, data}）。"""

from __future__ import annotations

import math
import re
from typing import Any

from fastapi import Request


class BizError(Exception):
    """业务异常：统一转 400 {code:1, msg}。"""

    def __init__(self, msg: str):
        super().__init__(msg)
        self.msg = msg


def ok(data: Any = None, msg: str = "success") -> dict:
    return {"code": 0, "msg": msg, "data": data}


def page_resp(list_: list, total: int) -> dict:
    return {"code": 0, "msg": "success", "data": {"list": list_, "total": total}}


_INT_RE = re.compile(r"^\s*[+-]?\d+")


def parse_int(value: Any, default: int = 0) -> int:
    """近似 JS parseInt：取开头连续数字；无法解析时返回 default。"""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if math.isfinite(value) else default
    m = _INT_RE.match(str(value or ""))
    return int(m.group(0)) if m else default


def page_of(request: Request, default_size: int = 30, max_size: int = 200) -> tuple[int, int, int]:
    """分页参数：page ≥ 1；page_size 默认 default_size，夹在 1..max_size。返回 (page, size, offset)。"""
    q = request.query_params
    page = max(1, parse_int(q.get("page"), 1))
    size = min(max_size, max(1, parse_int(q.get("page_size"), default_size)))
    return page, size, (page - 1) * size


def js_round(x: float) -> int:
    """JS Math.round 语义（四舍五入，.5 向上），用于金额与折旧的两位小数取整。"""
    return math.floor(x + 0.5) if x >= 0 else -math.floor(-x + 0.5)


def round2(x: float) -> float:
    return js_round(x * 100) / 100


def to_number(value: Any) -> float | None:
    """JS Number() 语义：None → None；非法 → None。"""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def path_id(value: str) -> int:
    """路径参数转整数 ID；非数字返回 -1（查询必不命中，与字符串比较的旧行为一致）。"""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return -1
