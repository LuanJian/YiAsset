"""年限平均法折旧计算。

月折旧 = 原值 × (1 - 残值率) / (年限 × 12)，累计折旧封顶为应提总额。
口径与原 Node 实现（calcDepreciation / accumulatedAtMonth）保持一致。
"""

from __future__ import annotations

from app.core.respond import round2, to_number
from app.core.clock import today_str


def _month_diff(start_str: str | None, end_str: str | None) -> int:
    if not start_str or not end_str:
        return 0
    s = str(start_str)
    e = str(end_str)
    try:
        sy, sm, sd = int(s[0:4]), int(s[5:7]), int(s[8:10] or 1)
        ey, em, ed = int(e[0:4]), int(e[5:7]), int(e[8:10] or 1)
    except ValueError:
        return 0
    m = (ey - sy) * 12 + (em - sm)
    if ed < sd:
        m -= 1
    return max(0, m)


def _params(asset: dict) -> tuple[float, float, float, float, str | None]:
    price = to_number(asset.get("price")) or 0.0
    years = to_number(asset.get("depreciation_years")) or 5.0
    rate = asset.get("residual_rate")
    rate = 0.05 if rate is None else (to_number(rate) or 0.0)
    total_dep = price * (1 - rate)
    monthly = total_dep / (years * 12) if years > 0 else 0.0
    start = asset.get("depreciation_start") or asset.get("purchase_date")
    if not start and asset.get("created_at"):
        start = str(asset["created_at"])[:10]
    return price, years, total_dep, monthly, start


def calc_depreciation(asset: dict, scrapped_at: str | None = None, today: str | None = None) -> dict:
    """asset：资产行（含 price / depreciation_years / residual_rate / depreciation_start / purchase_date / status）。"""
    price, years, total_dep, monthly, start = _params(asset)
    if asset.get("status") == "scrapped" and scrapped_at:
        end = str(scrapped_at)[:10]
    else:
        end = today or today_str()
    months = min(_month_diff(start, end), round(years * 12))
    accumulated = min(round2(monthly * months), round2(total_dep))
    return {
        "monthly": round2(monthly),
        "months": months,
        "total_depreciable": round2(total_dep),
        "accumulated": accumulated,
        "net_value": round2(price - accumulated),
    }


def accumulated_at_month(asset: dict, month_end: str) -> float:
    """某历史月份月末的累计折旧（用于折旧趋势）。"""
    _price, years, total_dep, monthly, start = _params(asset)
    cap = month_end
    if asset.get("status") == "scrapped" and asset.get("_scrapped_at"):
        cap = str(asset["_scrapped_at"])[:10]
    end = cap if cap < month_end else month_end
    months = min(_month_diff(start, end), round(years * 12))
    return min(round2(monthly * months), round2(total_dep))
