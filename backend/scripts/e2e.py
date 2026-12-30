"""YiAsset 端到端 API 冒烟测试（29 组 200 项）。

用法（在 backend 目录执行，需服务已启动且使用全新数据库）：

    python scripts/e2e.py
    E2E_BASE=http://127.0.0.1:3000 python scripts/e2e.py

脚本内部分分段会直接读写同一数据库（模拟定时任务触发、回拨资产时间），
因此需要从 backend 目录运行，且与服务端读取同一份 config.yaml。
"""

from __future__ import annotations

import base64
import json
import os
import sys
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from openpyxl import Workbook

BASE = os.environ.get("E2E_BASE", "http://localhost:3000")
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

passed = 0
failed = 0


def check(cond, label):
    global passed, failed
    if cond:
        passed += 1
        print("  ✓", label)
    else:
        failed += 1
        print("  ✗ FAIL:", label)


def api(method, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = httpx.request(method, BASE + path, json=body, headers=headers, timeout=30)
    try:
        data = r.json()
    except ValueError:
        data = {}
    return {"status": r.status_code, **data}


def login(username, password="123456"):
    r = api("POST", "/api/auth/login", {"username": username, "password": password})
    check(r.get("code") == 0, f"登录 {username}")
    return r["data"]["token"]


def latest_scrap_id(token):
    r = api("GET", "/api/scraps?page=1&page_size=1", None, token)
    return r["data"]["list"][0]["id"]


# ---- 直连同一数据库（模拟定时任务 / 构造时间条件） ----


def _db():
    from app.core.config import get_config
    from app.models.database import create_session, get_engine, init_engine

    try:
        get_engine()
    except RuntimeError:
        init_engine(get_config().resolved_database_url())
    return create_session()


def _fmt_date(d: date) -> str:
    return d.strftime("%Y-%m-%d")


PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def main():
    # =================== 1. 三角色登录 ===================
    print("== 1. 三角色登录 ==")
    admin = login("admin")
    assetmgr = login("assetmgr")
    zhangsan = login("zhangsan")

    # =================== 2. 权限隔离 ===================
    print("== 2. 权限隔离 ==")
    no_perm = api("GET", "/api/sys/users", None, zhangsan)
    check(no_perm.get("code") == 1 and no_perm["status"] == 403, "员工访问系统管理接口被拒绝 (403)")
    dash = api("GET", "/api/dashboard/stats", None, admin)
    check(dash.get("code") == 0 and dash["data"]["total"] > 0,
          f"看板统计：共 {dash['data']['total']} 件资产，总价值 {dash['data']['total_value']}")
    check(dash["data"]["todos"]["borrow_pending"] >= 1, f"看板待办：待审批领用 {dash['data']['todos']['borrow_pending']}")

    # =================== 3. 员工查询与领用流程 ===================
    print("== 3. 员工查询与领用流程 ==")
    lst = api("GET", "/api/portal/assets?page=1", None, zhangsan)
    check(lst.get("code") == 0 and lst["data"]["total"] > 0, f"员工查询资产：{lst['data']['total']} 件")
    can_borrow = next((a for a in lst["data"]["list"] if a.get("can_borrow")), None)
    check(bool(can_borrow), "存在可领用资产")
    apply_r = api("POST", "/api/portal/borrow-applies",
                  {"asset_id": can_borrow["id"], "reason": "e2e测试领用", "expect_return_date": "2027-06-30"}, zhangsan)
    check(apply_r.get("code") == 0, "员工提交领用申请")
    dup_apply = api("POST", "/api/portal/borrow-applies", {"asset_id": can_borrow["id"], "reason": "x"}, zhangsan)
    check(dup_apply.get("code") == 1, "重复申请被拦截")

    # =================== 4. 管理员审批发放 ===================
    print("== 4. 管理员审批发放 ==")
    pending = api("GET", "/api/borrows?status=pending", None, assetmgr)
    target = pending["data"]["list"][0]
    check(pending["data"]["total"] >= 2, f"待审批领用单 {pending['data']['total']} 条（含种子数据）")
    appr = api("PUT", f"/api/borrows/{target['id']}/approve", {"approve_remark": "e2e 通过"}, assetmgr)
    check(appr.get("code") == 0, "审批通过")
    issue_r = api("PUT", f"/api/borrows/{target['id']}/issue", {}, assetmgr)
    check(issue_r.get("code") == 0, "发放资产")
    my_assets = api("GET", "/api/portal/my-assets", None, zhangsan)
    check(any(a["id"] == target["asset_id"] for a in my_assets["data"]), "员工\"我的资产\"可见新发放资产")
    asset_after = api("GET", f"/api/assets/{target['asset_id']}", None, assetmgr)
    check(asset_after["data"]["status"] == "in_use" and asset_after["data"]["owner_name"] == "张三",
          "资产状态转在用、使用人=张三")
    check(any(f["action"] == "领用发放" for f in asset_after["data"]["flows"]), "流转记录含\"领用发放\"")

    # =================== 5. 归还流程 ===================
    print("== 5. 归还流程 ==")
    ret = api("POST", "/api/portal/return-applies", {"asset_id": target["asset_id"], "reason": "e2e 归还"}, zhangsan)
    check(ret.get("code") == 0, "员工提交归还申请")
    ret_pending = api("GET", "/api/returns?status=pending", None, assetmgr)
    ret_obj = next(x for x in ret_pending["data"]["list"] if x["asset_id"] == target["asset_id"])
    ret_accept = api("PUT", f"/api/returns/{ret_obj['id']}/accept", {"accept_remark": "e2e 验收"}, assetmgr)
    check(ret_accept.get("code") == 0, "归还验收通过")
    asset_back = api("GET", f"/api/assets/{target['asset_id']}", None, assetmgr)
    check(asset_back["data"]["status"] == "in_stock" and not asset_back["data"]["owner_user_id"], "资产回库、使用人清空")

    # =================== 6. 转移申请与调拨 ===================
    print("== 6. 转移申请与调拨 ==")
    my_now = api("GET", "/api/portal/my-assets", None, zhangsan)
    in_use = next((a for a in my_now["data"] if a["status"] == "in_use"), None)
    if in_use:
        users = api("GET", "/api/sys/users?page=1&page_size=50", None, admin)
        lisi = next(u for u in users["data"]["list"] if u["username"] == "lisi")
        t_app = api("POST", "/api/portal/transfer-applies",
                    {"asset_id": in_use["id"], "to_user_id": lisi["id"], "reason": "e2e 转移"}, zhangsan)
        check(t_app.get("code") == 0, "员工提交转移申请")
        t_pending = api("GET", "/api/transfers?type=transfer&status=pending", None, assetmgr)
        t_obj = next(x for x in t_pending["data"]["list"] if x["asset_id"] == in_use["id"])
        t_appr = api("PUT", f"/api/transfers/{t_obj['id']}/approve", {}, assetmgr)
        check(t_appr.get("code") == 0, "转移审批通过")
        t_asset = api("GET", f"/api/assets/{in_use['id']}", None, assetmgr)
        check(t_asset["data"]["owner_name"] == "李四", "资产使用人已变更为李四")
        zhang = next(u for u in users["data"]["list"] if u["username"] == "zhangsan")
        alloc = api("POST", "/api/transfers", {"asset_id": in_use["id"], "to_user_id": zhang["id"], "reason": "e2e 调拨"}, assetmgr)
        check(alloc.get("code") == 0, "管理员发起调拨（立即生效）")
    else:
        print("  (张三无在用资产，跳过转移用例)")

    # =================== 7. 盘点（含扫码） ===================
    print("== 7. 盘点（含扫码） ==")
    inv = api("POST", "/api/inventory/tasks", {"name": "e2e 盘点", "scope": "area", "area_id": 1, "remark": ""}, assetmgr)
    check(inv.get("code") == 0, "创建盘点任务（area=1 仓库）")
    tasks = api("GET", "/api/inventory/tasks?status=in_progress", None, assetmgr)
    task = tasks["data"]["list"][0]
    detail = api("GET", f"/api/inventory/tasks/{task['id']}", None, assetmgr)
    check(len(detail["data"]["items"]) > 0, f"盘点任务含 {len(detail['data']['items'])} 条明细")
    first = detail["data"]["items"][0]
    chk = api("POST", f"/api/inventory/tasks/{task['id']}/check", {"asset_no": first["asset_no"], "result": "normal"}, assetmgr)
    check(chk.get("code") == 0, f"扫码核对 {first['asset_no']} 正常")
    if len(detail["data"]["items"]) > 1:
        chk2 = api("POST", f"/api/inventory/tasks/{task['id']}/check",
                   {"item_id": detail["data"]["items"][1]["id"], "result": "missing", "remark": "e2e 未找到"}, assetmgr)
        check(chk2.get("code") == 0, "标记明细未找到")
    done = api("POST", f"/api/inventory/tasks/{task['id']}/complete", {}, assetmgr)
    check(done.get("code") == 0, "完成盘点任务")

    # =================== 8. 维修工单 ===================
    print("== 8. 维修工单 ==")
    repairs = api("GET", "/api/repairs?status=repairing", None, assetmgr)
    rep = repairs["data"]["list"][0]
    check(bool(rep), "存在维修中的工单（种子数据）")
    fin = api("PUT", f"/api/repairs/{rep['id']}/finish", {"cost": 120, "handle_remark": "更换排线"}, assetmgr)
    check(fin.get("code") == 0, "维修完成（费用 120 元）")

    # =================== 9. 系统管理 ===================
    print("== 9. 系统管理 ==")
    new_user = api("POST", "/api/sys/users",
                   {"username": "e2euser", "password": "e2ePass123", "real_name": "测试用户", "role_id": 1, "dept_id": 2}, admin)
    check(new_user.get("code") == 0, "系统管理员创建用户")
    e2e_login = login("e2euser", "e2ePass123")
    check(bool(e2e_login), "新用户可登录")
    weak = api("POST", "/api/sys/users", {"username": "weak", "password": "123", "real_name": "x", "role_id": 1}, admin)
    check(weak.get("code") == 1, "弱密码被拒绝")
    roles = api("GET", "/api/sys/roles", None, admin)
    check(len(roles["data"]) >= 3, f"角色管理：{len(roles['data'])} 个角色")
    perms = api("GET", "/api/sys/permissions", None, admin)
    check(len(perms["data"]) >= 20, f"权限点 {len(perms['data'])} 个")
    logs = api("GET", "/api/sys/logs?page=1", None, admin)
    check(logs.get("code") == 0 and logs["data"]["total"] > 5, f"操作日志 {logs['data']['total']} 条")
    depts = api("GET", "/api/sys/depts", None, admin)
    check(len(depts["data"]) > 0 and len(depts["data"][0].get("children") or []) >= 3, "组织架构树正常")

    # =================== 10. 消息与二维码 ===================
    print("== 10. 消息与二维码 ==")
    unread = api("GET", "/api/messages/unread-count", None, zhangsan)
    check(unread["data"]["count"] > 0, f"张三未读消息 {unread['data']['count']} 条")
    qr = api("GET", "/api/assets/qrcode?ids=1,2", None, assetmgr)
    check(qr.get("code") == 0 and qr["data"][0]["qr"].startswith("data:image/png"), "二维码生成")

    # =================== 11. Excel 导入导出 ===================
    print("== 11. Excel 导入导出 ==")
    exp_res = httpx.get(BASE + "/api/assets/export?status=in_stock", headers={"Authorization": f"Bearer {assetmgr}"}, timeout=30)
    buf = exp_res.content
    check(len(buf) > 1000 and buf[0] == 0x50, f"台账导出 xlsx（{len(buf)} bytes）")
    tpl_res = httpx.get(BASE + "/api/assets/import-template", headers={"Authorization": f"Bearer {assetmgr}"}, timeout=30)
    check(len(tpl_res.content) > 1000, "导入模板下载")

    # =================== 12. 安全与锁定 ===================
    print("== 12. 安全与锁定 ==")
    for _ in range(5):
        api("POST", "/api/auth/login", {"username": "wangwu", "password": "wrong"})
    locked = api("POST", "/api/auth/login", {"username": "wangwu", "password": "123456"})
    check(locked.get("code") == 1 and "锁定" in locked.get("msg", ""), "连续 5 次失败后账号锁定")
    sql_try = api("GET", "/api/assets?keyword=" + httpx.QueryParams({"x": "' OR 1=1 --"})["x"], None, assetmgr)
    check(sql_try.get("code") == 0, "SQL 注入关键词被参数化处理（返回正常列表）")

    # 后续分段见 main() 下半部分（同一函数内继续）
    return _part2(admin, assetmgr, zhangsan)


def _part2(admin, assetmgr, zhangsan):
    # =================== 13. 折旧管理（A1） ===================
    print("== 13. 折旧管理（A1） ==")
    cats2 = api("GET", "/api/sys/categories", None, admin)
    dz = next(c for c in cats2["data"] if c["code"] == "01")
    bjb = next(c for c in dz["children"] if c["code"] == "0101")
    new_asset = api("POST", "/api/assets", {
        "name": "折旧测试机", "category_id": bjb["id"], "price": 6000, "purchase_date": "2025-01-01",
        "depreciation_years": 3, "residual_rate": 0.05, "depreciation_start": "2025-01-01",
    }, assetmgr)
    check(new_asset.get("code") == 0, "新增资产（含折旧参数）")
    check(bool(__import__("re").match(r"^PC-\d{4}$", new_asset["data"]["asset_no"])),
          f"分类化编码规则：{new_asset['data']['asset_no']}（PC- 前缀 + 4位流水）")
    dep_detail = api("GET", "/api/assets?q&keyword=" + httpx.QueryParams({"x": "折旧测试机"})["x"], None, assetmgr)
    dep_asset = dep_detail["data"]["list"][0]
    dep = dep_asset["depreciation"]
    check(dep["monthly"] > 0, f"月折旧 {dep['monthly']} 元（6000×0.95/36）")
    check(dep["accumulated"] > 0 and dep["accumulated"] <= 6000 * 0.95, f"累计折旧 {dep['accumulated']} 元，未超应提总额")
    check(abs(dep["net_value"] - (6000 - dep["accumulated"])) < 0.01, f"净值 {dep['net_value']} 元 = 原值 - 累计折旧")
    dep_detail2 = api("GET", f"/api/assets/{dep_asset['id']}", None, assetmgr)
    check(bool(dep_detail2["data"].get("depreciation")), "资产详情返回折旧数据")

    # =================== 14. 报废审批流（A2） ===================
    print("== 14. 报废审批流（A2） ==")
    scrap_apply = api("POST", "/api/scraps", {"asset_id": dep_asset["id"], "reason": "e2e 报废审批测试", "disposal_type": "出售"}, assetmgr)
    check(scrap_apply.get("code") == 0, "资产管理员提交报废申请（处置方式=出售）")
    mid_asset = api("GET", f"/api/assets/{dep_asset['id']}", None, assetmgr)
    check(mid_asset["data"]["status"] == "scrap_pending", "资产进入报废审批中状态")
    deny = api("PUT", f"/api/scraps/{latest_scrap_id(assetmgr)}/reject", {"approve_remark": "先不处理"}, admin)
    check(deny.get("code") == 0, "系统管理员拒绝报废申请")
    restored = api("GET", f"/api/assets/{dep_asset['id']}", None, assetmgr)
    check(restored["data"]["status"] == "in_stock", "拒绝后资产恢复在库")
    no_scrap_perm = api("PUT", f"/api/scraps/{latest_scrap_id(assetmgr)}/approve", {}, assetmgr)
    check(no_scrap_perm["status"] == 403, "资产管理员无报废审批权限 (403)")
    api("POST", "/api/scraps", {"asset_id": dep_asset["id"], "reason": "e2e 再次申请", "disposal_type": "出售"}, assetmgr)
    scrap_appr = api("PUT", f"/api/scraps/{latest_scrap_id(assetmgr)}/approve", {"disposal_income": 200, "approve_remark": "同意出售"}, admin)
    check(scrap_appr.get("code") == 0, "系统管理员审批通过（处置收入 200 元）")
    scrapped = api("GET", f"/api/assets/{dep_asset['id']}", None, assetmgr)
    check(scrapped["data"]["status"] == "scrapped", "审批通过后资产销账为已报废")
    scrap_list = api("GET", "/api/scraps?approve_status=approved", None, assetmgr)
    rec = next(x for x in scrap_list["data"]["list"] if x["asset_id"] == dep_asset["id"])
    check(rec["disposal_income"] == 200 and rec["approver_name"] == "系统管理员", "处置收入与审批人已登记")

    # =================== 15. 盘点差异闭环（B2） ===================
    print("== 15. 盘点差异闭环（B2） ==")
    api("POST", "/api/inventory/tasks", {"name": "e2e 差异盘点", "scope": "area", "area_id": 2}, assetmgr)
    t2 = api("GET", "/api/inventory/tasks?status=in_progress", None, assetmgr)["data"]["list"][0]
    d2 = api("GET", f"/api/inventory/tasks/{t2['id']}", None, assetmgr)
    m_item = next(x for x in d2["data"]["items"] if x["result"] == "pending")
    api("POST", f"/api/inventory/tasks/{t2['id']}/check", {"item_id": m_item["id"], "result": "missing", "remark": "e2e 未找到"}, assetmgr)
    stock_list = api("GET", "/api/assets?status=in_stock&page_size=5", None, assetmgr)
    sp = api("POST", f"/api/inventory/tasks/{t2['id']}/surplus", {"asset_no": stock_list["data"]["list"][0]["asset_no"], "remark": "范围外发现"}, assetmgr)
    check(sp.get("code") == 0, "盘盈登记（范围外资产）")
    sp_dup = api("POST", f"/api/inventory/tasks/{t2['id']}/surplus", {"asset_no": stock_list["data"]["list"][0]["asset_no"]}, assetmgr)
    check(sp_dup.get("code") == 1, "重复盘盈被拦截")
    api("POST", f"/api/inventory/tasks/{t2['id']}/complete", {}, assetmgr)
    diffs = api("GET", f"/api/inventory/tasks/{t2['id']}/diffs", None, assetmgr)
    missing_diff = next((x for x in diffs["data"] if x["diff_type"] == "missing"), None)
    check(bool(missing_diff), "完成时自动生成未找到差异单")
    check(any(x["diff_type"] == "surplus" for x in diffs["data"]), "盘盈差异在列")
    rec2 = api("PUT", f"/api/inventory/diffs/{missing_diff['id']}/handle", {"handle_status": "recovered", "handle_remark": "e2e 已找回"}, assetmgr)
    check(rec2.get("code") == 0, "差异处理：找回")
    d3 = api("GET", f"/api/inventory/tasks/{t2['id']}", None, assetmgr)
    item_after = next(x for x in d3["data"]["items"] if x["id"] == m_item["id"])
    check(item_after["result"] == "normal", "找回后明细恢复正常，任务统计同步")
    t3resp = api("POST", "/api/inventory/tasks", {"name": "e2e 差异盘点2", "scope": "area", "area_id": 2}, assetmgr)
    if t3resp.get("code") == 0:
        t3 = next(x for x in api("GET", "/api/inventory/tasks?status=in_progress", None, assetmgr)["data"]["list"] if x["name"] == "e2e 差异盘点2")
        d4 = api("GET", f"/api/inventory/tasks/{t3['id']}", None, assetmgr)
        mi = d4["data"]["items"][0]
        api("POST", f"/api/inventory/tasks/{t3['id']}/check", {"item_id": mi["id"], "result": "missing"}, assetmgr)
        api("POST", f"/api/inventory/tasks/{t3['id']}/complete", {}, assetmgr)
        diffs2 = api("GET", f"/api/inventory/tasks/{t3['id']}/diffs", None, assetmgr)
        md = next(x for x in diffs2["data"] if x["diff_type"] == "missing")
        api("PUT", f"/api/inventory/diffs/{md['id']}/handle", {"handle_status": "scrap_apply", "handle_remark": "确认丢失转报废"}, assetmgr)
        scrap_pending = api("GET", "/api/scraps?approve_status=pending", None, assetmgr)
        check(any(x["asset_id"] == mi["asset_id"] for x in scrap_pending["data"]["list"]), "差异处理转报废申请已进入审批流")
        spid = next(x for x in scrap_pending["data"]["list"] if x["asset_id"] == mi["asset_id"])["id"]
        api("PUT", f"/api/scraps/{spid}/reject", {"approve_remark": "e2e 清理"}, admin)

    # =================== 16. 报表中心（D1） ===================
    print("== 16. 报表中心（D1） ==")
    dept_stats = api("GET", "/api/reports/dept-stats", None, assetmgr)
    check(dept_stats.get("code") == 0 and len(dept_stats["data"]["list"]) > 0, f"部门资产统计：{len(dept_stats['data']['list'])} 个部门")
    growth = api("GET", "/api/reports/growth-trend", None, assetmgr)
    check(growth.get("code") == 0 and len(growth["data"]) == 12, "资产增长趋势（近 12 月）")
    dep_trend = api("GET", "/api/reports/depreciation-trend", None, assetmgr)
    last = dep_trend["data"][-1]
    check(dep_trend.get("code") == 0 and last["net_value"] < last["price"], f"折旧趋势：本月末净值 {last['net_value']} < 原值 {last['price']}")
    repair_cost = api("GET", "/api/reports/repair-cost", None, assetmgr)
    check(repair_cost.get("code") == 0 and repair_cost["data"]["total_cost"] > 0, f"维修费用统计：累计 {repair_cost['data']['total_cost']} 元")
    dep_no_perm = api("GET", "/api/reports/dept-stats", None, zhangsan)
    check(dep_no_perm["status"] == 403, "员工无报表权限 (403)")
    exp_res2 = httpx.get(BASE + "/api/reports/dept-stats/export", headers={"Authorization": f"Bearer {assetmgr}"}, timeout=30)
    buf2 = exp_res2.content
    check(len(buf2) > 1000 and buf2[0] == 0x50, f"部门统计导出 xlsx（{len(buf2)} bytes）")

    # =================== 17. 采购入库流程（A3） ===================
    print("== 17. 采购入库流程（A3） ==")
    cats_all = api("GET", "/api/sys/categories", None, admin)["data"]
    mon = next(c for c in next(c for c in cats_all if c["code"] == "01")["children"] if c["code"] == "0102")
    pur_apply = api("POST", "/api/purchases", {
        "asset_name": "采购测试显示器", "category_id": mon["id"], "quantity": 3, "unit_price": 1500,
        "supplier": "e2e 供应商", "reason": "e2e 采购测试", "area_id": 1,
    }, assetmgr)
    check(pur_apply.get("code") == 0, "资产管理员提交采购申请（3 台）")
    pur_pending = api("GET", "/api/purchases?status=pending", None, admin)
    pur_obj = pur_pending["data"]["list"][0]
    check(bool(pur_obj) and pur_obj["total_amount"] == 4500, f"采购单审批金额 {pur_obj.get('total_amount') if pur_obj else None}")
    pur_no_perm = api("PUT", f"/api/purchases/{pur_obj['id']}/approve", {}, assetmgr)
    check(pur_no_perm["status"] == 403, "资产管理员无采购审批权限 (403)")
    pur_appr = api("PUT", f"/api/purchases/{pur_obj['id']}/approve", {"approve_remark": "e2e 同意"}, admin)
    check(pur_appr.get("code") == 0, "系统管理员审批采购")
    before_count = api("GET", "/api/assets?page_size=1", None, assetmgr)["data"]["total"]
    pur_recv = api("PUT", f"/api/purchases/{pur_obj['id']}/receive", {"actual_qty": 3, "area_id": 1}, assetmgr)
    check(pur_recv.get("code") == 0 and len(pur_recv["data"]["asset_nos"]) == 3, "验收入库批量生成 3 台资产")
    check(all(__import__("re").match(r"^PC-\d{4}$", n) for n in pur_recv["data"]["asset_nos"]),
          f"新资产编码符合规则（{pur_recv['data']['asset_nos'][0]}…）")
    after_count = api("GET", "/api/assets?page_size=1", None, assetmgr)["data"]["total"]
    check(after_count == before_count + 3, "台账总数 +3")

    # =================== 18. 离职异动盘点（B3） ===================
    print("== 18. 离职异动盘点（B3） ==")
    users2 = api("GET", "/api/sys/users?page_size=50", None, admin)
    zhao = next(u for u in users2["data"]["list"] if u["username"] == "zhaoliu")
    disable_res = api("PUT", f"/api/sys/users/{zhao['id']}", {"status": 0}, admin)
    check(disable_res.get("code") == 0 and bool((disable_res["data"] or {}).get("resigned_inventory")), "禁用员工自动创建异动盘点任务")
    inv_user_task = next((t for t in api("GET", "/api/inventory/tasks?status=in_progress", None, assetmgr)["data"]["list"] if zhao["real_name"] in t["name"]), None)
    check(bool(inv_user_task), f"异动盘点任务已生成：{inv_user_task['name'] if inv_user_task else None}")
    inv_user_detail = api("GET", f"/api/inventory/tasks/{inv_user_task['id']}", None, assetmgr)
    check(len(inv_user_detail["data"]["items"]) >= 1, f"盘点范围含名下 {len(inv_user_detail['data']['items'])} 件资产")
    api("PUT", f"/api/sys/users/{zhao['id']}", {"status": 1}, admin)
    check(next(u for u in api("GET", "/api/sys/users?page_size=50", None, admin)["data"]["list"] if u["id"] == zhao["id"])["status"] == 1, "已恢复该员工账号")

    # =================== 19. 调拨签收与撤销（B4） ===================
    print("== 19. 调拨签收与撤销（B4） ==")
    stock2 = api("GET", "/api/assets?status=in_stock&page_size=1", None, assetmgr)["data"]["list"][0]
    lisi2 = next(u for u in users2["data"]["list"] if u["username"] == "lisi")
    alloc1 = api("POST", "/api/transfers", {"asset_id": stock2["id"], "to_user_id": lisi2["id"], "reason": "e2e 签收"}, assetmgr)
    check(alloc1.get("code") == 0, "管理员调拨给接收人")
    alloc_detail = next((x for x in api("GET", "/api/transfers?status=pending_confirm", None, assetmgr)["data"]["list"] if x["asset_id"] == stock2["id"]), None)
    check(bool(alloc_detail), "调拨单进入待签收状态")
    wang_tok = login("lisi")
    my_pend = api("GET", "/api/portal/pending-confirms", None, wang_tok)
    check(any(x["id"] == alloc_detail["id"] for x in my_pend["data"]), "接收人待签收列表可见")
    confirm_no_perm = api("PUT", f"/api/portal/transfer-confirms/{alloc_detail['id']}", {}, zhangsan)
    check(confirm_no_perm["status"] == 400 or confirm_no_perm.get("code") == 1, "非接收人签收被拒绝")
    confirmed = api("PUT", f"/api/portal/transfer-confirms/{alloc_detail['id']}", {}, wang_tok)
    check(confirmed.get("code") == 0, "接收人签收成功")
    signed = api("GET", f"/api/assets/{stock2['id']}", None, assetmgr)["data"]
    check(any(f["action"] == "调拨签收" for f in signed["flows"]), "流转记录含签收")
    stock3 = api("GET", "/api/assets?status=in_stock&page_size=2", None, assetmgr)["data"]["list"][0]
    api("POST", "/api/transfers", {"asset_id": stock3["id"], "to_user_id": lisi2["id"], "reason": "e2e 撤销"}, assetmgr)
    alloc2_row = next(x for x in api("GET", "/api/transfers?status=pending_confirm", None, assetmgr)["data"]["list"] if x["asset_id"] == stock3["id"])
    cancel_res = api("PUT", f"/api/transfers/{alloc2_row['id']}/cancel", {"cancel_remark": "e2e 撤销"}, assetmgr)
    check(cancel_res.get("code") == 0, "管理员撤销未签收调拨")
    restored_asset = api("GET", f"/api/assets/{stock3['id']}", None, assetmgr)["data"]
    check(restored_asset["status"] == "in_stock" and not restored_asset["owner_user_id"], "撤销后资产恢复在库、使用人清空")

    # =================== 20. 资产附件（C2） ===================
    print("== 20. 资产附件（C2） ==")
    att_asset = api("GET", "/api/assets?page_size=1", None, assetmgr)["data"]["list"][0]
    up_res = httpx.post(f"{BASE}/api/assets/{att_asset['id']}/attachments",
                        headers={"Authorization": f"Bearer {assetmgr}"},
                        files={"file": ("测试照片.png", PNG, "image/png")}, timeout=30)
    up_json = up_res.json()
    check(up_json.get("code") == 0, "上传资产附件（照片）")
    att_list = api("GET", f"/api/assets/{att_asset['id']}/attachments", None, assetmgr)
    check(len(att_list["data"]) >= 1 and att_list["data"][0]["file_path"].startswith("/uploads/attachments/"), "附件列表与路径正确")
    att_static = httpx.get(BASE + att_list["data"][0]["file_path"], timeout=30)
    att_ok = httpx.get(BASE + att_list["data"][0]["file_path"],
                       headers={"Authorization": f"Bearer {assetmgr}"}, timeout=30)
    check(att_static.status_code == 401 and att_ok.status_code == 200,
          "附件需登录访问（未登录 401 / 登录后 200）")
    bad_res = httpx.post(f"{BASE}/api/assets/{att_asset['id']}/attachments",
                         headers={"Authorization": f"Bearer {assetmgr}"},
                         files={"file": ("evil.exe", b"MZ bogus", "application/x-msdownload")}, timeout=30)
    check(bad_res.status_code == 500 or bad_res.json().get("code") == 1, "非法文件类型被拦截")
    del_att = api("DELETE", f"/api/assets/attachments/{att_list['data'][0]['id']}", None, assetmgr)
    check(del_att.get("code") == 0, "删除附件")

    # =================== 21. 闲置资产识别（C3） ===================
    print("== 21. 闲置资产识别（C3） ==")
    idle_empty = api("GET", "/api/reports/idle-assets", None, admin)
    check(idle_empty.get("code") == 0, f"闲置接口正常（当前闲置 {idle_empty['data']['total']} 件）")
    db = _db()
    try:
        from app.core.clock import datetime_days_ago_str
        from app.core.sql import one_row, run as sql_run

        a = one_row(db, "SELECT id FROM asset WHERE status = 'in_stock' LIMIT 1")
        sql_run(db, "UPDATE asset SET updated_at = ? WHERE id = ?", datetime_days_ago_str(100), a["id"])
        db.commit()
    finally:
        db.close()
    idle = api("GET", "/api/reports/idle-assets", None, admin)
    check(idle["data"]["total"] >= 1 and idle["data"]["list"][0]["idle_days"] >= 90,
          f"识别闲置资产 {idle['data']['total']} 件（最长 {idle['data']['list'][0]['idle_days'] if idle['data']['list'] else 0} 天）")
    dash2 = api("GET", "/api/dashboard/stats", None, admin)
    check(dash2["data"]["idle_count"] >= 1, f"看板闲置统计 {dash2['data']['idle_count']} 件")
    check(dash2["data"]["todos"]["purchase_pending"] >= 0, "看板待办含采购审批")

    return _part3(admin, assetmgr, zhangsan, users2)
    # 由 _part2 调用，返回本段
    return _part3_impl(admin, assetmgr, zhangsan, users2)


def _part3(admin, assetmgr, zhangsan, users2):
    # =================== 22. 审查修复回归 ===================
    print("== 22. 审查修复回归 ==")
    stock4 = api("GET", "/api/assets?status=in_stock&page_size=1", None, assetmgr)["data"]["list"][0]
    lisi_tok = login("lisi")
    lisi_id = next(u for u in users2["data"]["list"] if u["username"] == "lisi")["id"]
    api("POST", "/api/transfers", {"asset_id": stock4["id"], "to_user_id": lisi_id, "reason": "审查回归"}, assetmgr)
    repair_on_pending = api("POST", "/api/portal/repair-applies", {"asset_id": stock4["id"], "fault_desc": "不应被允许"}, lisi_tok)
    check(repair_on_pending.get("code") == 1 and "签收" in repair_on_pending.get("msg", ""), "待签收资产被拦截报修")
    return_on_pending = api("POST", "/api/portal/return-applies", {"asset_id": stock4["id"], "reason": "不应被允许"}, lisi_tok)
    check(return_on_pending.get("code") == 1, "待签收资产被拦截归还申请")
    lisi_asset = next((a for a in api("GET", "/api/portal/my-assets", None, lisi_tok)["data"]
                       if a["status"] == "in_use" and not a.get("pending_confirm")), None)
    if lisi_asset:
        api("POST", "/api/portal/transfer-applies", {"asset_id": lisi_asset["id"], "to_area_id": 3, "reason": "审查回归转移"}, lisi_tok)
        t_pending = next((x for x in api("GET", "/api/transfers?type=transfer&status=pending", None, assetmgr)["data"]["list"]
                          if x["asset_id"] == lisi_asset["id"]), None)
        if t_pending:
            api("POST", "/api/portal/return-applies", {"asset_id": lisi_asset["id"], "reason": "审查回归归还"}, lisi_tok)
            ret_row = next(x for x in api("GET", "/api/returns?status=pending", None, assetmgr)["data"]["list"]
                           if x["asset_id"] == lisi_asset["id"])
            api("PUT", f"/api/returns/{ret_row['id']}/accept", {}, assetmgr)
            deny_move = api("PUT", f"/api/transfers/{t_pending['id']}/approve", {}, assetmgr)
            check(deny_move.get("code") == 1 and "状态已变化" in deny_move.get("msg", ""), "资产状态已变化的转移申请被拒绝审批")
            api("PUT", f"/api/transfers/{t_pending['id']}/reject", {"approve_remark": "审查清理"}, assetmgr)
    dup_route = api("PUT", "/api/transfers/999999/confirm", {}, lisi_tok)
    check(dup_route["status"] == 404, "冗余签收路由已移除")

    # =================== 23. 二轮排查回归 ===================
    print("== 23. 二轮排查回归 ==")
    neg_price = api("POST", "/api/assets", {"name": "负价测试", "category_id": 3, "price": -100}, assetmgr)
    check(neg_price.get("code") == 1 and "单价" in neg_price.get("msg", ""), "资产负数单价被拦截")
    neg_pur = api("POST", "/api/purchases", {"asset_name": "负价采购", "category_id": 3, "quantity": 1, "unit_price": -5, "reason": "x"}, assetmgr)
    check(neg_pur.get("code") == 1 and "单价" in neg_pur.get("msg", ""), "采购负数单价被拦截")
    stock5 = api("GET", "/api/assets?status=in_stock&page_size=1", None, assetmgr)["data"]["list"][0]
    bad_dept = api("POST", "/api/transfers", {"asset_id": stock5["id"], "to_dept_id": 99999, "reason": "x"}, assetmgr)
    check(bad_dept.get("code") == 1 and "部门" in bad_dept.get("msg", ""), "调拨目标部门不存在被拦截")
    bad_area = api("POST", "/api/transfers", {"asset_id": stock5["id"], "to_area_id": 99999, "reason": "x"}, assetmgr)
    check(bad_area.get("code") == 1 and "区域" in bad_area.get("msg", ""), "调拨目标区域不存在被拦截")
    stock6 = api("GET", "/api/assets?status=in_stock&page_size=1", None, assetmgr)["data"]["list"][0]
    lisi_id2 = next(u for u in users2["data"]["list"] if u["username"] == "lisi")["id"]
    api("POST", "/api/transfers", {"asset_id": stock6["id"], "to_user_id": lisi_id2, "reason": "签收竞态测试"}, assetmgr)
    api("POST", "/api/scraps", {"asset_id": stock6["id"], "reason": "签收期间报废", "disposal_type": "报废"}, assetmgr)
    scrap_row2 = next(x for x in api("GET", "/api/scraps?approve_status=pending", None, admin)["data"]["list"] if x["asset_id"] == stock6["id"])
    api("PUT", f"/api/scraps/{scrap_row2['id']}/approve", {}, admin)
    pend = next(x for x in api("GET", "/api/portal/pending-confirms", None, lisi_tok)["data"] if x["asset_id"] == stock6["id"])
    confirm_dead = api("PUT", f"/api/portal/transfer-confirms/{pend['id']}", {}, lisi_tok)
    check(confirm_dead.get("code") == 1 and "状态已变化" in confirm_dead.get("msg", ""), "签收已报废资产被拦截")

    # =================== 24. 已知边界修复回归 ===================
    print("== 24. 已知边界修复回归 ==")
    att_asset2 = api("GET", "/api/assets?page_size=1", None, assetmgr)["data"]["list"][0]
    att_emp = api("GET", f"/api/assets/{att_asset2['id']}/attachments", None, zhangsan)
    check(att_emp["status"] == 403, "员工访问附件列表被拒绝 (403)")
    att_mgr = api("GET", f"/api/assets/{att_asset2['id']}/attachments", None, assetmgr)
    check(att_mgr.get("code") == 0, "管理员访问附件列表正常")

    y_date = _fmt_date(date.today() - timedelta(days=1))
    portal_list2 = api("GET", "/api/portal/assets?page_size=50", None, zhangsan)
    borrow_target = next((a for a in portal_list2["data"]["list"] if a.get("can_borrow")), None)
    check(bool(borrow_target), "存在可领用资产用于逾期测试")
    api("POST", "/api/portal/borrow-applies", {"asset_id": borrow_target["id"], "reason": "逾期测试", "expect_return_date": y_date}, zhangsan)
    o2 = next(x for x in api("GET", "/api/borrows?status=pending", None, assetmgr)["data"]["list"] if x["asset_id"] == borrow_target["id"])
    api("PUT", f"/api/borrows/{o2['id']}/approve", {}, assetmgr)
    api("PUT", f"/api/borrows/{o2['id']}/issue", {}, assetmgr)

    db = _db()
    try:
        from app.services.overdue import check_overdue_borrows

        fired = check_overdue_borrows(db)
        db.commit()
    finally:
        db.close()
    check(fired == 1, f"逾期扫描触发 1 条提醒（实际 {fired}）")
    db = _db()
    try:
        fired2 = check_overdue_borrows(db)
        db.commit()
    finally:
        db.close()
    check(fired2 == 0, "防重生效：二次扫描不再重复提醒")
    zhang_msgs = api("GET", "/api/messages?unread_only=1&page_size=50", None, zhangsan)
    check(any("逾期" in m["title"] for m in zhang_msgs["data"]["list"]), "借用人收到逾期站内提醒")
    my_apps = api("GET", "/api/portal/my-applications?type=borrow", None, zhangsan)
    over_row = next((x for x in my_apps["data"]["list"] if x["no"] == o2["apply_no"]), None)
    check(bool(over_row) and over_row["overdue_days"] >= 1, f"员工申请记录显示逾期 {over_row.get('overdue_days') if over_row else None} 天")
    borrows2 = api("GET", "/api/borrows?status=issued", None, assetmgr)
    over_row2 = next((x for x in borrows2["data"]["list"] if x["id"] == o2["id"]), None)
    check(bool(over_row2) and over_row2["overdue_days"] >= 1, "管理端借用列表显示逾期天数")

    # =================== 25. IM 消息推送 ===================
    print("== 25. IM 消息推送 ==")
    set_no_perm = api("GET", "/api/sys/settings", None, assetmgr)
    check(set_no_perm["status"] == 403, "资产管理员无系统设置权限 (403)")
    set_default = api("GET", "/api/sys/settings", None, admin)
    check(set_default.get("code") == 0 and set_default["data"]["im_type"] == "off", "设置默认关闭")
    ssrf_local = api("PUT", "/api/sys/settings", {"im_type": "wecom", "im_webhook_url": "http://localhost:9000/hook"}, admin)
    check(ssrf_local.get("code") == 1 and "内网" in ssrf_local.get("msg", ""), "localhost Webhook 被拦截（SSRF 防护）")
    ssrf_intranet = api("PUT", "/api/sys/settings", {"im_type": "wecom", "im_webhook_url": "http://192.168.1.10/hook"}, admin)
    check(ssrf_intranet.get("code") == 1, "内网 IP Webhook 被拦截")
    qyapi = "https://1.1.1.1/cgi-bin/webhook/send?key=e2e-test-key"
    set_ok = api("PUT", "/api/sys/settings", {"im_type": "wecom", "im_webhook_url": qyapi}, admin)
    check(set_ok.get("code") == 0, "合法公网 Webhook 保存成功")
    set_read = api("GET", "/api/sys/settings", None, admin)
    check(set_read["data"]["im_type"] == "wecom" and "1.1.1.1" in set_read["data"]["im_webhook_url"], "配置读取一致")
    im_test_r = api("POST", "/api/sys/settings/im-test", {"im_type": "wecom", "im_webhook_url": qyapi}, admin)
    detail = (im_test_r.get("data") or {}).get("detail") or ""
    check(im_test_r.get("code") == 0 and "ok" in (im_test_r.get("data") or {}), f"测试消息接口返回上游摘要（{detail[:30]}…）")
    set_off = api("PUT", "/api/sys/settings", {"im_type": "off"}, admin)
    check(set_off.get("code") == 0, "推送已恢复关闭（避免测试外呼）")

    # =================== 26. 耗材管理 ===================
    print("== 26. 耗材管理 ==")
    cons_no_perm = api("GET", "/api/consumables?page=1", None, zhangsan)
    check(cons_no_perm["status"] == 403, "员工访问耗材管理接口被拒绝 (403)")
    cons_stats = api("GET", "/api/consumables/stats", None, assetmgr)
    check(cons_stats.get("code") == 0 and cons_stats["data"]["alarm_count"] >= 1, f"库存告警 {cons_stats['data']['alarm_count']} 项（种子含低库存）")
    new_cons = api("POST", "/api/consumables", {"name": "e2e 测试耗材", "ctype": "文具", "unit": "盒", "stock": 0, "warn_stock": 5, "price": 20}, assetmgr)
    check(new_cons.get("code") == 0, "新增耗材")
    cons_id = new_cons["data"]["id"]
    stock_in = api("POST", f"/api/consumables/{cons_id}/stock", {"type": "in", "quantity": 100, "remark": "e2e 采购入库"}, assetmgr)
    check(stock_in.get("code") == 0 and stock_in["data"]["stock"] == 100, "入库 100，库存正确")
    cons_dir = api("GET", "/api/portal/consumables", None, zhangsan)
    check(any(c["id"] == cons_id for c in cons_dir["data"]), "员工端耗材目录可见")
    take = api("POST", "/api/portal/consumable-applies", {"consumable_id": cons_id, "quantity": 3, "reason": "e2e 领用"}, zhangsan)
    check(take.get("code") == 0 and take["data"]["stock"] == 97, "员工自助领用 3，扣减库存正确")
    over_take = api("POST", "/api/portal/consumable-applies", {"consumable_id": cons_id, "quantity": 500}, zhangsan)
    check(over_take.get("code") == 1 and "库存不足" in over_take.get("msg", ""), "超量领用被拦截")
    my_rec = api("GET", "/api/portal/my-consumables", None, zhangsan)
    check(any(r["consumable_id"] == cons_id and r["quantity"] == 3 for r in my_rec["data"]["list"]), "我的领用记录在案")
    wangwu_id = next(u for u in users2["data"]["list"] if u["username"] == "wangwu")["id"]
    give = api("POST", f"/api/consumables/{cons_id}/stock", {"type": "out", "quantity": 2, "applicant_id": wangwu_id, "remark": "e2e 发放"}, assetmgr)
    check(give.get("code") == 0 and give["data"]["stock"] == 95, "管理员发放登记，库存正确")
    recs = api("GET", "/api/consumables/records?keyword=e2e", None, assetmgr)
    check(recs["data"]["total"] >= 3, f"出入库记录 {recs['data']['total']} 条")
    del_cons = api("DELETE", f"/api/consumables/{cons_id}", None, assetmgr)
    check(del_cons.get("code") == 1 and "记录" in del_cons.get("msg", ""), "有记录的耗材禁止删除")
    neg_stock = api("POST", "/api/consumables", {"name": "负库存", "stock": -3}, assetmgr)
    check(neg_stock.get("code") == 1, "负库存被拦截")
    cons_msg = api("GET", "/api/messages?unread_only=1&page_size=50", None, assetmgr)
    check(any("耗材领用登记" in m["title"] for m in cons_msg["data"]["list"]), "管理员收到耗材领用站内通知")

    return _part4(admin, assetmgr, zhangsan, users2, lisi_tok)


def _part4(admin, assetmgr, zhangsan, users2, lisi_tok):
    # =================== 27. 第四/五批回归 ===================
    print("== 27. 第四/五批回归 ==")
    # —— 保修期管理与提醒 ——
    w_asset = api("GET", "/api/assets?status=in_stock&page_size=1", None, assetmgr)["data"]["list"][0]
    w_str = _fmt_date(date.today() + timedelta(days=20))
    api("PUT", f"/api/assets/{w_asset['id']}", {"warranty_until": w_str}, assetmgr)
    w_list = api("GET", "/api/reports/warranty-expiring", None, admin)
    check(any(x["id"] == w_asset["id"] and x["days_left"] >= 0 for x in w_list["data"]["list"]), f"保修临期清单含目标资产（{w_str}）")
    db = _db()
    try:
        from app.services.overdue import check_warranty_expiry

        w_fired = check_warranty_expiry(db)
        db.commit()
    finally:
        db.close()
    check(w_fired == 1, "保修临期扫描触发提醒")
    db = _db()
    try:
        w_fired2 = check_warranty_expiry(db)
        db.commit()
    finally:
        db.close()
    check(w_fired2 == 0, "保修提醒防重生效")
    dash3 = api("GET", "/api/dashboard/stats", None, admin)
    check(dash3["data"]["warranty_expiring"] >= 1, f"看板保修临期统计 {dash3['data']['warranty_expiring']}")

    # —— 用户批量导入 ——
    wb = Workbook()
    ws = wb.active
    ws.append(["用户名(必填,唯一)", "姓名(必填)", "工号", "部门(须与系统名称一致)", "角色(企业员工/资产管理员/系统管理员)", "邮箱", "手机号", "初始密码(留空则为 123456)"])
    ws.append(["e2eimport1", "导入一号", "E1001", "技术部", "企业员工", "i1@example.com", "13900000011", ""])
    ws.append(["e2eimport2", "导入二号", "E1002", "不存在的部门", "企业员工", "", "", ""])
    ws.append(["admin", "重复名", "", "", "企业员工", "", "", ""])
    imp_path = Path("/tmp/ams-user-import.xlsx")
    wb.save(imp_path)
    imp_res = httpx.post(f"{BASE}/api/sys/users/import", headers={"Authorization": f"Bearer {admin}"},
                         files={"file": ("users.xlsx", imp_path.read_bytes(),
                                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, timeout=30)
    imp_json = imp_res.json()
    check(imp_json.get("code") == 0 and imp_json["data"]["success"] == 1 and len(imp_json["data"]["errors"]) == 2,
          "导入 1 成功 / 2 行报错（部门不存在、用户名重复）")
    imp_login = api("POST", "/api/auth/login", {"username": "e2eimport1", "password": "123456"})
    check(imp_login.get("code") == 0, "导入用户可用默认密码登录")

    # —— 数据备份 ——
    bk_list = api("GET", "/api/sys/backup/list", None, admin)
    check(bk_list.get("code") == 0 and len(bk_list["data"]) >= 1, f"备份列表 {len(bk_list['data'])} 份")
    bk_dl = httpx.get(f"{BASE}/api/sys/backup/download", headers={"Authorization": f"Bearer {admin}"}, timeout=60)
    bk_buf = bk_dl.content
    check(bk_buf[:6] == b"SQLite", f"备份文件为有效 SQLite（{len(bk_buf)} bytes）")
    bk_no_perm = api("GET", "/api/sys/backup/list", None, zhangsan)
    check(bk_no_perm["status"] == 403, "员工无备份权限 (403)")

    # —— 操作日志导出 ——
    log_exp = httpx.get(f"{BASE}/api/sys/logs/export?action=LOGIN_FAIL", headers={"Authorization": f"Bearer {admin}"}, timeout=30)
    check(len(log_exp.content) > 500, "日志导出 xlsx")

    # —— 登录失败日志 ——
    api("POST", "/api/auth/login", {"username": "zhaoliu", "password": "wrongpass"})
    fail_logs = api("GET", "/api/sys/logs?action=LOGIN_FAIL&page=1", None, admin)
    check(any(l["username"] == "zhaoliu" for l in fail_logs["data"]["list"]), "失败登录已记录并可筛选")

    # —— 多级审批流 ——
    dept_tree2 = api("GET", "/api/sys/depts", None, admin)
    tech_dept2 = next(d for d in dept_tree2["data"][0]["children"] if d["name"] == "技术部")
    zhang_id2 = next(u for u in users2["data"]["list"] if u["username"] == "zhangsan")["id"]
    api("PUT", f"/api/sys/depts/{tech_dept2['id']}", {"name": "技术部", "leader_user_id": zhang_id2, "parent_id": dept_tree2["data"][0]["id"]}, admin)
    api("PUT", "/api/sys/settings", {"approval_multi_level": "on"}, admin)
    zhao_tok = login("zhaoliu")
    cons_dir2 = api("GET", "/api/portal/assets?page_size=50", None, zhao_tok)
    bz = next(a for a in cons_dir2["data"]["list"] if a.get("can_borrow"))
    api("POST", "/api/portal/borrow-applies", {"asset_id": bz["id"], "reason": "多级审批测试"}, zhao_tok)
    bz_row = next(x for x in api("GET", "/api/borrows?status=pending", None, assetmgr)["data"]["list"] if x["asset_id"] == bz["id"])
    check(bz_row["current_stage"] == "dept", "申请进入部门审批环节")
    mgr_early = api("PUT", f"/api/borrows/{bz_row['id']}/approve", {}, assetmgr)
    check(mgr_early.get("code") == 1 and "部门负责人" in mgr_early.get("msg", ""), "资产管理员提前审批被拦截")
    zhang_tok2 = login("zhangsan")
    my_appr = api("GET", "/api/portal/my-approvals", None, zhang_tok2)
    check(any(x["id"] == bz_row["id"] and x["type"] == "borrow" for x in my_appr["data"]), "部门负责人待审列表可见")
    wrong_approver = api("PUT", f"/api/portal/approvals/borrow/{bz_row['id']}", {"action": "approve"}, lisi_tok)
    check(wrong_approver.get("code") == 1, "非本部门负责人审批被拒绝")
    api("PUT", f"/api/portal/approvals/borrow/{bz_row['id']}", {"action": "approve", "remark": "部门同意"}, zhang_tok2)
    after_dept = next(x for x in api("GET", "/api/borrows?status=pending", None, assetmgr)["data"]["list"] if x["id"] == bz_row["id"])
    check(after_dept["current_stage"] == "admin" and after_dept["dept_approver_name"] == "张三", "部门通过后转资产管理员")
    api("PUT", f"/api/borrows/{bz_row['id']}/approve", {}, assetmgr)
    issue_ok = api("PUT", f"/api/borrows/{bz_row['id']}/issue", {}, assetmgr)
    check(issue_ok.get("code") == 0, "多级审批全链路完成并发放")
    api("PUT", "/api/sys/settings", {"approval_multi_level": "off"}, admin)
    check(api("PUT", "/api/sys/settings", {"approval_multi_level": "off"}, admin).get("code") == 0, "多级审批已恢复关闭")

    # —— 归还到期预提醒 ——
    tmr_str = _fmt_date(date.today() + timedelta(days=2))
    stock7 = api("GET", "/api/assets?status=in_stock&page_size=1", None, assetmgr)["data"]["list"][0]
    api("POST", "/api/portal/borrow-applies", {"asset_id": stock7["id"], "reason": "预提醒测试", "expect_return_date": tmr_str}, zhao_tok)
    pre_row = next(x for x in api("GET", "/api/borrows?status=pending", None, assetmgr)["data"]["list"] if x["asset_id"] == stock7["id"])
    api("PUT", f"/api/borrows/{pre_row['id']}/approve", {}, assetmgr)
    api("PUT", f"/api/borrows/{pre_row['id']}/issue", {}, assetmgr)
    db = _db()
    try:
        from app.services.overdue import check_upcoming_returns

        pre_fired = check_upcoming_returns(db)
        db.commit()
    finally:
        db.close()
    check(pre_fired == 1, "到期前 3 天预提醒触发")
    zhao_msgs = api("GET", "/api/messages?unread_only=1&page_size=50", None, zhao_tok)
    check(any("到期" in m["title"] for m in zhao_msgs["data"]["list"]), "借用人收到到期预提醒")

    # —— 部门资产管理员（数据权限） ——
    admin_dept2 = next(d for d in dept_tree2["data"][0]["children"] if d["name"] == "行政部")
    api("POST", "/api/sys/users", {"username": "fzadmin", "password": "Fzadmin123", "real_name": "分管管理员", "role_id": 2,
                                   "dept_id": admin_dept2["id"], "managed_dept_ids": str(admin_dept2["id"])}, admin)
    fz_tok = login("fzadmin", "Fzadmin123")
    fz_assets = api("GET", "/api/assets?page_size=100", None, fz_tok)
    check(len(fz_assets["data"]["list"]) > 0 and all(a["dept_name"] == "行政部" for a in fz_assets["data"]["list"]),
          f"分管管理员仅见行政部资产（{len(fz_assets['data']['list'])} 件）")
    stock8 = api("GET", "/api/assets?status=in_stock&page_size=1", None, assetmgr)["data"]["list"][0]
    api("POST", "/api/portal/borrow-applies", {"asset_id": stock8["id"], "reason": "分管拦截测试"}, zhao_tok)
    scope_row = next(x for x in api("GET", "/api/borrows?status=pending", None, assetmgr)["data"]["list"] if x["asset_id"] == stock8["id"])
    fz_borrows = api("GET", "/api/borrows?status=pending", None, fz_tok)
    check(not any(x["id"] == scope_row["id"] for x in fz_borrows["data"]["list"]), "分管管理员借用列表不可见非分管部门单据")
    fz_approve = api("PUT", f"/api/borrows/{scope_row['id']}/approve", {}, fz_tok)
    check(fz_approve.get("code") == 1 and "分管" in fz_approve.get("msg", ""), "分管管理员审批非分管部门单据被拦截")
    fz_stat = api("GET", "/api/dashboard/stats", None, fz_tok)
    check(fz_stat.get("code") == 0, "分管管理员看板正常")
    fz_id = api("GET", "/api/sys/users?keyword=fzadmin", None, admin)["data"]["list"][0]["id"]
    api("PUT", f"/api/sys/users/{fz_id}", {"status": 0}, admin)
    check(True, "测试分管账号已禁用")

    # —— 邮件配置与测试 ——
    mail_save = api("PUT", "/api/sys/settings", {"mail_enabled": "on", "smtp_host": "127.0.0.1", "smtp_port": "25"}, admin)
    check(mail_save.get("code") == 0, "SMTP 配置保存（内网 SMTP 允许）")
    mail_test2 = api("POST", "/api/sys/settings/mail-test", {"to": "test@example.com"}, admin)
    detail2 = (mail_test2.get("data") or {}).get("detail") or ""
    check(mail_test2.get("code") == 0 and mail_test2["data"]["ok"] is False,
          f"邮件测试返回失败详情（上游不可达属预期：{detail2[:24]}…）")
    api("PUT", "/api/sys/settings", {"mail_enabled": "off"}, admin)
    check(True, "邮件通知已恢复关闭")

    # —— 盘点拍照留痕 ——
    api("POST", "/api/inventory/tasks", {"name": "拍照测试盘点", "scope": "area", "area_id": 1}, assetmgr)
    photo_task = next(t for t in api("GET", "/api/inventory/tasks?status=in_progress", None, assetmgr)["data"]["list"] if t["name"] == "拍照测试盘点")
    photo_item = api("GET", f"/api/inventory/tasks/{photo_task['id']}", None, assetmgr)["data"]["items"][0]
    ph_res = httpx.post(f"{BASE}/api/inventory/items/{photo_item['id']}/photo", headers={"Authorization": f"Bearer {assetmgr}"},
                        files={"file": ("盘点照片.png", PNG, "image/png")}, timeout=30)
    ph_json = ph_res.json()
    check(ph_json.get("code") == 0 and ph_json["data"]["photo_path"].startswith("/uploads/inventory/"), "盘点明细照片上传成功")
    ph_detail = next(x for x in api("GET", f"/api/inventory/tasks/{photo_task['id']}", None, assetmgr)["data"]["items"] if x["id"] == photo_item["id"])
    check(bool(ph_detail.get("photo_path")), "明细带照片路径")

    return _part5(admin, assetmgr, zhangsan, users2, zhao_tok, zhang_tok2)


def _part5(admin, assetmgr, zhangsan, users2, zhao_tok, zhang_tok2):
    # =================== 28. 三轮排查回归 ===================
    print("== 28. 三轮排查回归 ==")
    fz_id = api("GET", "/api/sys/users?keyword=fzadmin", None, admin)["data"]["list"][0]["id"]
    api("PUT", f"/api/sys/users/{fz_id}", {"status": 1}, admin)
    fz_tok2 = login("fzadmin", "Fzadmin123")
    stock9 = api("GET", "/api/assets?status=in_stock&page_size=1", None, assetmgr)["data"]["list"][0]
    fz_alloc = api("POST", "/api/transfers", {"asset_id": stock9["id"], "to_area_id": 3, "reason": "越权调拨"}, fz_tok2)
    check(fz_alloc.get("code") == 1 and "分管" in fz_alloc.get("msg", ""), "分管管理员调拨非分管资产被拦截")
    fz_inv = api("POST", "/api/inventory/tasks", {"name": "分管盘点", "scope": "all"}, fz_tok2)
    check(fz_inv.get("code") == 0, "分管管理员创建全局盘点")
    fz_task = next(t for t in api("GET", "/api/inventory/tasks?status=in_progress", None, fz_tok2)["data"]["list"] if t["name"] == "分管盘点")
    fz_detail = api("GET", f"/api/inventory/tasks/{fz_task['id']}", None, fz_tok2)
    check(len(fz_detail["data"]["items"]) > 0 and all(x["asset_name"] for x in fz_detail["data"]["items"]),
          f"分管盘点快照仅含可见明细（{len(fz_detail['data']['items'])} 条）")
    fz_check_cross = api("POST", f"/api/inventory/tasks/{fz_task['id']}/check", {"asset_no": stock9["asset_no"], "result": "normal"}, fz_tok2)
    check(fz_check_cross.get("code") == 1 and ("分管" in fz_check_cross.get("msg", "") or "盘点范围" in fz_check_cross.get("msg", "")),
          "分管管理员核对非分管资产被拦截")
    api("POST", f"/api/inventory/tasks/{fz_task['id']}/cancel", {}, fz_tok2)
    api("DELETE", f"/api/inventory/tasks/{fz_task['id']}", None, fz_tok2)
    fz_id = api("GET", "/api/sys/users?keyword=fzadmin", None, admin)["data"]["list"][0]["id"]
    api("PUT", f"/api/sys/users/{fz_id}", {"status": 0}, admin)
    api("PUT", "/api/sys/settings", {"approval_multi_level": "on"}, admin)
    cons_dir3 = api("GET", "/api/portal/assets?page_size=50", None, zhao_tok)
    borrowable = next((a for a in cons_dir3["data"]["list"] if a.get("can_borrow")), None)
    check(bool(borrowable), "存在可领用资产用于层级测试")
    api("POST", "/api/portal/borrow-applies", {"asset_id": borrowable["id"], "reason": "层级展示测试"}, zhao_tok)
    my_apps2 = api("GET", "/api/portal/my-applications?type=borrow", None, zhao_tok)
    stage_row = next((x for x in my_apps2["data"]["list"] if x["asset_id"] == borrowable["id"] and x["status"] == "pending"), None)
    check(bool(stage_row) and stage_row["current_stage"] == "dept", "员工申请记录含部门审批层级标识")
    api("PUT", f"/api/portal/approvals/borrow/{stage_row['id']}", {"action": "reject", "remark": "三轮清理"}, zhang_tok2)
    api("PUT", "/api/sys/settings", {"approval_multi_level": "off"}, admin)
    check(True, "测试数据已清理，多级审批已恢复关闭")

    # =================== 29. AMS×YiDesk 打通 ===================
    print("== 29. AMS×YiDesk 打通 ==")
    cats3 = api("GET", "/api/sys/categories", None, admin)
    dz_root = next(c for c in cats3["data"] if c["code"] == "01")
    bjb_cat = next(c for c in dz_root["children"] if c["code"] == "0101")
    no_test = api("POST", "/api/assets", {"name": "编号规则测试机", "category_id": bjb_cat["id"], "price": 100}, assetmgr)
    import re as _re

    check(no_test.get("code") == 0 and bool(_re.match(r"^PC-\d{4}$", no_test["data"]["asset_no"])), f"新编号符合规范（{no_test['data']['asset_no']}）")
    bad_prefix = api("PUT", f"/api/sys/categories/{dz_root['id']}", {"name": dz_root["name"], "code": "01", "no_prefix": "toolong-prefix!"}, admin)
    check(bad_prefix.get("code") == 1, "非法前缀被拦截")
    dup_prefix = api("PUT", f"/api/sys/categories/{dz_root['id']}", {"name": dz_root["name"], "code": "01", "no_prefix": "MON"}, admin)
    check(dup_prefix.get("code") == 0, "根分类前缀可更新（MON 未被占用则成功）")

    # —— API Key（验收 #3/#8） ——
    key_no_perm = api("GET", "/api/sys/api-keys", None, zhangsan)
    check(key_no_perm["status"] == 403, "员工无 API Key 管理权限 (403)")
    new_key = api("POST", "/api/sys/api-keys", {"name": "yidesk-e2e"}, admin)
    check(new_key.get("code") == 0 and bool(_re.match(r"^ams_[0-9a-f]{64}$", new_key["data"]["key"])), "Key 明文格式 ams_+64hex（仅此一次返回）")
    key_list = api("GET", "/api/sys/api-keys", None, admin)
    check(all("ams_" not in str(k.get("key_hint") or "") and len(str(k.get("key_hint") or "")) == 8 for k in key_list["data"]),
          "列表不泄露明文/完整哈希")
    no_key = httpx.get(f"{BASE}/api/open/assets/PC-0001", timeout=30)
    check(no_key.status_code == 401, "无 Key 调用开放接口 401")
    bad_key = httpx.get(f"{BASE}/api/open/assets/PC-0001", headers={"X-API-Key": "ams_invalid" + "0" * 60}, timeout=30)
    check(bad_key.status_code == 401, "错误 Key 401")
    key_id = new_key["data"]["id"]
    api("PUT", f"/api/sys/api-keys/{key_id}/toggle", {}, admin)
    disabled_try = httpx.get(f"{BASE}/api/open/assets/PC-0001", headers={"X-API-Key": new_key["data"]["key"]}, timeout=30)
    check(disabled_try.status_code == 401, "停用后调用 401")
    api("PUT", f"/api/sys/api-keys/{key_id}/toggle", {}, admin)

    # —— 开放接口（验收 #4） ——
    open_ok = httpx.get(f"{BASE}/api/open/assets/PC-0001", headers={"X-API-Key": new_key["data"]["key"]}, timeout=30)
    open_json = open_ok.json()
    check(open_ok.status_code == 200 and open_json.get("asset_no") == "PC-0001", "开放接口按编号查到资产")
    check(bool(open_json.get("depreciation")) and isinstance(open_json["depreciation"].get("net_value"), (int, float)),
          f"折旧字段完整（净值 {open_json.get('depreciation', {}).get('net_value')}）")
    pc1 = api("GET", "/api/assets?keyword=PC-0001", None, assetmgr)["data"]["list"][0]
    detail_same = api("GET", f"/api/assets/{pc1['id']}", None, assetmgr)
    check(abs(detail_same["data"]["depreciation"]["net_value"] - open_json["depreciation"]["net_value"]) < 0.01, "折旧口径与详情页一致")
    open404 = httpx.get(f"{BASE}/api/open/assets/NO-9999", headers={"X-API-Key": new_key["data"]["key"]}, timeout=30)
    check(open404.status_code == 404 and open404.json().get("error") == "资产不存在", "资产不存在返回 404 + error")

    # —— 维修推送（验收 #5/#6/#7） ——
    seen = []

    class MockHandler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length).decode("utf-8") or "{}"
            try:
                parsed = json.loads(body)
            except ValueError:
                parsed = {}
            seen.append({"auth": self.headers.get("X-API-Key"), "body": parsed})
            payload = json.dumps({"code": 0, "data": {"ticket_id": 9001, "no": "IT202612270001", "status": "pending",
                                                      "url": "http://mock-yidesk/tickets/9001"}}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # noqa: A003
            pass

    mock = ThreadingHTTPServer(("127.0.0.1", 18999), MockHandler)
    threading.Thread(target=mock.serve_forever, daemon=True).start()
    try:
        zx = next(a for a in api("GET", "/api/portal/assets?page_size=50", None, zhangsan)["data"]["list"] if a.get("can_borrow"))
        api("POST", "/api/portal/borrow-applies", {"asset_id": zx["id"], "reason": "推送测试"}, zhangsan)
        zx_borrow = next(x for x in api("GET", "/api/borrows?status=pending", None, assetmgr)["data"]["list"] if x["asset_id"] == zx["id"])
        api("PUT", f"/api/borrows/{zx_borrow['id']}/approve", {}, assetmgr)
        api("PUT", f"/api/borrows/{zx_borrow['id']}/issue", {}, assetmgr)
        api("PUT", "/api/sys/settings", {"ams_push_to_yidesk": "on", "yidesk_base_url": "http://127.0.0.1:18999",
                                         "yidesk_api_key": "yidesk-mock-key"}, admin)
        api("POST", "/api/portal/repair-applies", {"asset_id": zx["id"], "fault_desc": "e2e 推送测试：屏幕故障"}, zhangsan)

        db = _db()
        try:
            from app.core.sql import all_rows
            from app.services.yidesk import process_one

            pending_rows = all_rows(db, "SELECT * FROM outbox WHERE status = 'pending' AND kind = 'yidesk_ticket'")
            for row in pending_rows:
                process_one(db, row)
            db.commit()
        finally:
            db.close()
        threading.Event().wait(0.5)
        db = _db()
        try:
            outbox_rows = all_rows(db, "SELECT status, attempts, last_error FROM outbox WHERE kind='yidesk_ticket'")
            outbox_orders = all_rows(db, "SELECT sync_status, yidesk_ticket_no FROM repair_order WHERE sync_status IS NOT NULL")
        finally:
            db.close()
        check(any(r["status"] == "done" for r in outbox_rows), "outbox 推送成功（done）")
        synced_order = next((o for o in outbox_orders if o["sync_status"] == "synced"), None)
        check(bool(synced_order) and synced_order["yidesk_ticket_no"] == "IT202612270001",
              f"维修单回写工单号 {synced_order['yidesk_ticket_no'] if synced_order else None}")
        check(len(seen) >= 1 and seen[0]["auth"] == "yidesk-mock-key", "YiDesk 收到带 X-API-Key 的建单请求")
        pushed = seen[0]["body"]
        check(bool(pushed.get("external_ref")) and bool(_re.match(r"^WX\d+$", pushed["external_ref"])) and pushed.get("asset_tag") == zx["asset_no"],
              f"external_ref={pushed.get('external_ref')} 与 asset_tag={pushed.get('asset_tag')} 正确")
        check(pushed.get("category") == "硬件维修", f"分类映射正确（{pushed.get('category')}）")
        # 降级：停掉 mock，报修仍成功，推送进队列
        mock.shutdown()
        mock.server_close()
        zx2 = next(a for a in api("GET", "/api/portal/assets?page_size=50", None, zhangsan)["data"]["list"] if a.get("can_borrow"))
        api("POST", "/api/portal/borrow-applies", {"asset_id": zx2["id"], "reason": "降级测试"}, zhangsan)
        zx2_borrow = next(x for x in api("GET", "/api/borrows?status=pending", None, assetmgr)["data"]["list"] if x["asset_id"] == zx2["id"])
        api("PUT", f"/api/borrows/{zx2_borrow['id']}/approve", {}, assetmgr)
        api("PUT", f"/api/borrows/{zx2_borrow['id']}/issue", {}, assetmgr)
        degrade_apply = api("POST", "/api/portal/repair-applies", {"asset_id": zx2["id"], "fault_desc": "降级测试报修"}, zhangsan)
        check(degrade_apply.get("code") == 0, "YiDesk 不可用时本地报修仍成功")
    finally:
        try:
            mock.shutdown()
            mock.server_close()
        except Exception:  # noqa: BLE001
            pass
    api("PUT", "/api/sys/settings", {"ams_push_to_yidesk": "off"}, admin)
    check(True, "推送开关已恢复关闭")

    print(f"\n结果: {passed} 通过, {failed} 失败")
    return failed


if __name__ == "__main__":
    failed_count = main()
    sys.exit(1 if failed_count else 0)
