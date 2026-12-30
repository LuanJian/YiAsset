"""时间工具：统一使用本机本地时间，字符串格式与历史数据保持一致。"""

from __future__ import annotations

from datetime import date, datetime, timedelta

FMT_DT = "%Y-%m-%d %H:%M:%S"
FMT_DATE = "%Y-%m-%d"


def now_str() -> str:
    """当前本地时间 'YYYY-MM-DD HH:MM:SS'。"""
    return datetime.now().strftime(FMT_DT)


def today_str() -> str:
    """当前本地日期 'YYYY-MM-DD'。"""
    return date.today().strftime(FMT_DATE)


def days_ago_str(days: int) -> str:
    """N 天前的日期（'YYYY-MM-DD'），对应原 datetime('now','localtime','-N day') 的日期部分。"""
    return (date.today() - timedelta(days=days)).strftime(FMT_DATE)


def datetime_days_ago_str(days: int) -> str:
    """N 天前的本地时间（'YYYY-MM-DD HH:MM:SS'）。"""
    return (datetime.now() - timedelta(days=days)).strftime(FMT_DT)


def days_from_today(days: int) -> str:
    """N 天后的日期。"""
    return (date.today() + timedelta(days=days)).strftime(FMT_DATE)


def parse_date(value: str | None) -> date | None:
    """解析 'YYYY-MM-DD'（容忍带时间部分）；失败返回 None。"""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def diff_days(later: date, earlier: date) -> int:
    return (later - earlier).days
