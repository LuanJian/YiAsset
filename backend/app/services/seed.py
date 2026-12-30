"""首次启动种子数据：3 个角色、26 个权限点、6 个演示账号、31 件资产及示例单据。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.clock import now_str
from app.core.security import hash_password
from app.core.sql import insert, one_row
from app.services.helpers import add_flow, notify_user

PERMS = [
    ("dashboard:view", "数据看板", "看板"),
    ("asset:view", "资产查看", "资产台账"),
    ("asset:create", "资产新增", "资产台账"),
    ("asset:update", "资产编辑", "资产台账"),
    ("asset:delete", "资产删除", "资产台账"),
    ("asset:io", "导入导出", "资产台账"),
    ("asset:tag", "二维码标签", "资产台账"),
    ("borrow:approve", "领用审批", "领用管理"),
    ("borrow:issue", "资产发放", "领用管理"),
    ("transfer:manage", "转移调拨", "转移调拨"),
    ("repair:manage", "维修工单", "维修工单"),
    ("return:accept", "归还验收", "归还验收"),
    ("scrap:manage", "报废管理", "报废管理"),
    ("scrap:approve", "报废审批", "报废管理"),
    ("purchase:manage", "采购申请与验收", "采购管理"),
    ("purchase:approve", "采购审批", "采购管理"),
    ("consumable:manage", "耗材管理", "耗材管理"),
    ("setting:manage", "系统设置管理", "系统管理"),
    ("inventory:manage", "资产盘点", "资产盘点"),
    ("dept:manage", "组织架构管理", "系统管理"),
    ("user:manage", "用户管理", "系统管理"),
    ("role:manage", "角色权限管理", "系统管理"),
    ("category:manage", "资产分类管理", "系统管理"),
    ("area:manage", "存放区域管理", "系统管理"),
    ("notice:manage", "通知公告管理", "系统管理"),
    ("log:view", "操作日志查看", "系统管理"),
]

PERM_MAP = {
    "sys_admin": [p[0] for p in PERMS],
    "asset_admin": [
        "dashboard:view", "asset:view", "asset:create", "asset:update", "asset:delete", "asset:io", "asset:tag",
        "borrow:approve", "borrow:issue", "transfer:manage", "repair:manage", "return:accept", "scrap:manage",
        "inventory:manage", "purchase:manage", "consumable:manage",
    ],
    "employee": [],
}

ASSETS = [
    ("ThinkPad T14 笔记本", "笔记本电脑", "联想", "T14 Gen3", 6999, "仓库", "in_stock", None, None),
    ("ThinkPad T14 笔记本", "笔记本电脑", "联想", "T14 Gen3", 6999, "仓库", "in_stock", None, None),
    ("ThinkPad T14 笔记本", "笔记本电脑", "联想", "T14 Gen3", 6999, "仓库", "in_stock", None, None),
    ("MacBook Pro 14", "笔记本电脑", "苹果", "M3 Pro", 15999, "仓库", "in_stock", None, None),
    ("戴尔 OptiPlex 台式机", "笔记本电脑", "戴尔", "OptiPlex 7010", 4599, "仓库", "in_stock", None, None),
    ("戴尔 U2723 显示器", "显示器", "戴尔", "U2723QE", 3299, "仓库", "in_stock", None, None),
    ("戴尔 U2723 显示器", "显示器", "戴尔", "U2723QE", 3299, "仓库", "in_stock", None, None),
    ("戴尔 U2723 显示器", "显示器", "戴尔", "U2723QE", 3299, "仓库", "in_stock", None, None),
    ("惠普 LaserJet 打印机", "打印机", "惠普", "M405dn", 2499, "仓库", "in_stock", None, None),
    ("惠普 LaserJet 打印机", "打印机", "惠普", "M405dn", 2499, "仓库", "in_stock", None, None),
    ("爱普生 投影仪", "笔记本电脑", "爱普生", "CB-FH52", 5999, "仓库", "in_stock", None, None),
    ("Steelcase 办公椅", "办公椅", "世楷", "Leap", 2800, "仓库", "in_stock", None, None),
    ("Steelcase 办公椅", "办公椅", "世楷", "Leap", 2800, "仓库", "in_stock", None, None),
    ("Steelcase 办公椅", "办公椅", "世楷", "Leap", 2800, "仓库", "in_stock", None, None),
    ("全友 文件柜", "文件柜", "全友", "GY88", 899, "仓库", "in_stock", None, None),
    ("罗技 MK 键鼠套装", "笔记本电脑", "罗技", "MK540", 299, "仓库", "in_stock", None, None),
    ("罗技 MK 键鼠套装", "笔记本电脑", "罗技", "MK540", 299, "仓库", "in_stock", None, None),
    ("ThinkPad X1 笔记本", "笔记本电脑", "联想", "X1 Carbon", 9999, "A栋3F办公区", "in_use", "zhangsan", "技术部"),
    ("ThinkPad X1 笔记本", "笔记本电脑", "联想", "X1 Carbon", 9999, "A栋3F办公区", "in_use", "lisi", "技术部"),
    ("戴尔 U2422 显示器", "显示器", "戴尔", "U2422H", 1899, "A栋3F办公区", "in_use", "zhangsan", "技术部"),
    ("戴尔 U2422 显示器", "显示器", "戴尔", "U2422H", 1899, "A栋3F办公区", "in_use", "wangwu", "财务部"),
    ("惠普 LaserJet 打印机", "打印机", "惠普", "M405dn", 2499, "A栋3F办公区", "in_use", None, "技术部"),
    ("Steelcase 办公椅", "办公椅", "世楷", "Leap", 2800, "A栋3F办公区", "in_use", "zhangsan", "技术部"),
    ("全友 文件柜", "文件柜", "全友", "GY88", 899, "B栋1F机房", "in_use", None, "技术部"),
    ("华为 S5735 交换机", "笔记本电脑", "华为", "S5735-L24T4S", 3999, "B栋1F机房", "in_use", None, "技术部"),
    ("ThinkPad E14 笔记本", "笔记本电脑", "联想", "E14", 4999, "A栋3F办公区", "repair", "lisi", "行政部"),
    ("戴尔 P2422 显示器", "显示器", "戴尔", "P2422H", 1399, "A栋3F办公区", "repair", "zhaoliu", "技术部"),
    ("联想 ThinkVision 显示器", "显示器", "联想", "T27h", 2299, "A栋3F办公区", "return_pending", "wangwu", "财务部"),
    ("金百泽 办公桌", "办公桌", "金百泽", "JBZ-160", 1200, "A栋3F办公区", "in_use", "zhaoliu", "技术部"),
    ("旧电脑（已淘汰）", "笔记本电脑", "戴尔", "OptiPlex 390", 300, "仓库", "scrapped", None, None),
    ("旧显示器（已淘汰）", "显示器", "三星", "S22B300", 200, "仓库", "scrapped", None, None),
]


def _dep_years(cat_name: str) -> int:
    if cat_name == "笔记本电脑":
        return 3
    if "办公" in cat_name or cat_name == "文件柜":
        return 5
    return 4


def seed_if_empty(db: Session) -> bool:
    if one_row(db, "SELECT id FROM sys_user LIMIT 1"):
        return False
    t = now_str()

    # 1. 权限点
    perm_id: dict[str, int] = {}
    for code, name, mod in PERMS:
        perm_id[code] = insert(db, "INSERT INTO sys_permission (code, name, module) VALUES (?,?,?)", code, name, mod)

    # 2. 角色与权限映射
    role_id: dict[str, int] = {}
    for code, name, desc in [
        ("employee", "企业员工", "普通员工，使用员工端"),
        ("asset_admin", "资产管理员", "资产全流程管理"),
        ("sys_admin", "系统管理员", "组织、账号、权限与基础数据管理"),
    ]:
        role_id[code] = insert(
            db,
            "INSERT INTO sys_role (code, name, description, is_builtin, created_at) VALUES (?,?,?,1,?)",
            code, name, desc, t,
        )
    for role_code, codes in PERM_MAP.items():
        for c in codes:
            insert(db, "INSERT INTO sys_role_permission (role_id, permission_id) VALUES (?,?)", role_id[role_code], perm_id[c])

    # 3. 组织架构
    root_dept = insert(db, "INSERT INTO sys_dept (name, parent_id, sort, created_at) VALUES (?,?,?,?)", "总公司", None, 0, t)
    tech_dept = insert(db, "INSERT INTO sys_dept (name, parent_id, sort, created_at) VALUES (?,?,?,?)", "技术部", root_dept, 1, t)
    admin_dept = insert(db, "INSERT INTO sys_dept (name, parent_id, sort, created_at) VALUES (?,?,?,?)", "行政部", root_dept, 2, t)
    fin_dept = insert(db, "INSERT INTO sys_dept (name, parent_id, sort, created_at) VALUES (?,?,?,?)", "财务部", root_dept, 3, t)

    # 4. 用户（默认密码 123456）
    pwd_hash = hash_password("123456")
    uid: dict[str, int] = {}
    for username, real_name, emp_no, email, phone, dept, role_code in [
        ("admin", "系统管理员", "A0001", "admin@example.com", "13800000001", root_dept, "sys_admin"),
        ("assetmgr", "王资产管理", "A0002", "asset@example.com", "13800000002", root_dept, "asset_admin"),
        ("zhangsan", "张三", "E0001", "zhangsan@example.com", "13800000003", tech_dept, "employee"),
        ("lisi", "李四", "E0002", "lisi@example.com", "13800000004", admin_dept, "employee"),
        ("wangwu", "王五", "E0003", "wangwu@example.com", "13800000005", fin_dept, "employee"),
        ("zhaoliu", "赵六", "E0004", "zhaoliu@example.com", "13800000006", tech_dept, "employee"),
    ]:
        uid[username] = insert(
            db,
            """INSERT INTO sys_user (username, password_hash, real_name, employee_no, email, phone, dept_id, role_id, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,1,?,?)""",
            username, pwd_hash, real_name, emp_no, email, phone, dept, role_id[role_code], t, t,
        )

    # 5. 资产分类（大类 2 位 + 中类 2 位；no_prefix 为打通规范 §2.3 的编号前缀）
    dz = insert(db, "INSERT INTO asset_category (name, code, parent_id, sort, no_prefix, created_at) VALUES (?,?,?,?,?,?)",
                "电子设备", "01", None, 1, "PC", t)
    jj = insert(db, "INSERT INTO asset_category (name, code, parent_id, sort, no_prefix, created_at) VALUES (?,?,?,?,?,?)",
                "办公家具", "02", None, 2, "PER", t)
    cat: dict[str, int] = {}
    for name, code, parent in [
        ("笔记本电脑", "0101", dz), ("显示器", "0102", dz), ("打印机", "0103", dz),
        ("办公桌", "0201", jj), ("办公椅", "0202", jj), ("文件柜", "0203", jj),
    ]:
        cat[name] = insert(db, "INSERT INTO asset_category (name, code, parent_id, created_at) VALUES (?,?,?,?)",
                           name, code, parent, t)

    # 6. 存放区域
    area: dict[str, int] = {}
    area["仓库"] = insert(db, "INSERT INTO storage_area (name, code, type, location, created_at) VALUES (?,?,?,?,?)",
                        "中心仓库", "CK", "仓库", "后勤中心1层", t)
    area["A栋3F办公区"] = insert(db, "INSERT INTO storage_area (name, code, type, location, created_at) VALUES (?,?,?,?,?)",
                              "A栋3F办公区", "A-3F", "办公区", "A栋3层", t)
    area["B栋1F机房"] = insert(db, "INSERT INTO storage_area (name, code, type, location, created_at) VALUES (?,?,?,?,?)",
                             "B栋1F机房", "B-JF", "机房", "B栋1层", t)

    # 7. 资产台账（覆盖各状态）
    admin_op = {"id": uid["assetmgr"], "real_name": "王资产管理"}
    dept_ids = {"技术部": tech_dept, "行政部": admin_dept, "财务部": fin_dept}
    prefix_by_cat = {"笔记本电脑": "PC", "显示器": "MON", "打印机": "PRN", "办公桌": "PER", "办公椅": "PER", "文件柜": "PER"}
    prefix_seq: dict[str, int] = {}
    sn_seq = 1
    for name, cat_name, brand, model, price, area_name, status, owner_name, dept_name in ASSETS:
        prefix = prefix_by_cat.get(cat_name, "OTH")
        prefix_seq[prefix] = prefix_seq.get(prefix, 0) + 1
        asset_no = f"{prefix}-{str(prefix_seq[prefix]).zfill(4)}"
        aid = insert(
            db,
            """INSERT INTO asset (asset_no, name, category_id, brand, model_spec, sn, purchase_date, price, supplier, status,
               owner_user_id, dept_id, area_id, depreciation_years, residual_rate, depreciation_start, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            asset_no, name, cat[cat_name], brand, model, "SN2025" + str(sn_seq).zfill(5),
            "2025-06-15", price, "晨光办公采购", status,
            uid[owner_name] if owner_name else None,
            dept_ids[dept_name] if dept_name else None,
            area[area_name],
            _dep_years(cat_name), 0.05, "2025-06-15", t, t,
        )
        sn_seq += 1
        add_flow(db, aid, "入库", "采购入库（初始化数据）", admin_op)
        if status == "in_use" and owner_name:
            add_flow(db, aid, "领用发放", "发放给 " + owner_name, admin_op)
        if status == "scrapped":
            insert(
                db,
                """INSERT INTO scrap_record (asset_id, reason, remark, operator_id, scrap_date, disposal_type, approve_status,
                   approver_id, approve_time, from_status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                aid, "设备老化淘汰", "初始化历史数据", uid["assetmgr"], "2026-06-30", "报废", "approved",
                uid["admin"], "2026-06-30", "in_stock", t,
            )
            add_flow(db, aid, "报废", "设备老化淘汰（历史处置）", admin_op)

    # 8. 示例单据：待审批领用 / 两张维修工单 / 待验收归还
    stock1 = one_row(db, "SELECT id FROM asset WHERE status = 'in_stock' ORDER BY id LIMIT 1")["id"]
    insert(
        db,
        """INSERT INTO asset_borrow (apply_no, asset_id, applicant_id, dept_id, reason, expect_return_date, status, created_at)
           VALUES (?,?,?,?,?,?,?,?)""",
        "LY20261110001", stock1, uid["zhangsan"], tech_dept, "新员工入职需要电脑", "2027-11-10", "pending", t,
    )
    add_flow(db, stock1, "领用申请", "张三提交领用申请：新员工入职需要电脑", {"id": uid["zhangsan"], "real_name": "张三"})

    repair_asset1 = one_row(db, "SELECT id FROM asset WHERE status = ? AND owner_user_id = ?", "repair", uid["lisi"])["id"]
    insert(
        db,
        "INSERT INTO repair_order (order_no, asset_id, reporter_id, fault_desc, status, created_at) VALUES (?,?,?,?,?,?)",
        "WX20261110001", repair_asset1, uid["lisi"], "开机后屏幕闪烁，疑似排线故障", "pending", t,
    )
    add_flow(db, repair_asset1, "报修", "李四报修：开机后屏幕闪烁，疑似排线故障", {"id": uid["lisi"], "real_name": "李四"})

    repair_asset2 = one_row(db, "SELECT id FROM asset WHERE status = ? AND owner_user_id = ?", "repair", uid["zhaoliu"])["id"]
    insert(
        db,
        """INSERT INTO repair_order (order_no, asset_id, reporter_id, fault_desc, status, handler_id, accept_time, created_at)
           VALUES (?,?,?,?,?,?,?,?)""",
        "WX20261110002", repair_asset2, uid["zhaoliu"], "键盘部分按键失灵", "repairing", uid["assetmgr"], t, t,
    )
    add_flow(db, repair_asset2, "受理", "资产管理员受理维修", admin_op)

    return_asset = one_row(db, "SELECT id FROM asset WHERE status = 'return_pending' ORDER BY id LIMIT 1")["id"]
    insert(
        db,
        "INSERT INTO return_request (return_no, asset_id, applicant_id, reason, status, created_at) VALUES (?,?,?,?,?,?)",
        "GH20261110001", return_asset, uid["wangwu"], "项目结束，设备归还", "pending", t,
    )
    add_flow(db, return_asset, "归还申请", "王五提交归还申请：项目结束，设备归还", {"id": uid["wangwu"], "real_name": "王五"})

    # 9. 耗材种子
    for name, ctype, unit, stock, warn, price, supplier in [
        ("A4 复印纸", "纸品", "箱", 24, 10, 120, "晨光办公采购"),
        ("签字笔（黑）", "文具", "盒", 15, 5, 25, "晨光办公采购"),
        ("5 号电池", "电子耗材", "盒", 8, 10, 30, "晨光办公采购"),
        ("超五类网线（3米）", "网络耗材", "根", 40, 15, 8, "晨光办公采购"),
        ("无线鼠标", "电子耗材", "个", 12, 5, 65, "晨光办公采购"),
    ]:
        insert(
            db,
            """INSERT INTO consumable (name, ctype, unit, stock, warn_stock, price, supplier, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,1,?,?)""",
            name, ctype, unit, stock, warn, price, supplier, t, t,
        )

    # 10. 公告
    for title, content, top in [
        ("2026年Q4固定资产盘点工作安排",
         "各位同事：\nQ4 资产盘点将于 11 月中旬开展，请各位核对本人名下资产信息。盘点期间如需资产转移或归还，请提前在系统提交申请。", 1),
        ("资产领用流程更新通知",
         "自本月起，资产领用申请全部通过系统提交，资产管理员将在 1 个工作日内完成审批与发放，无需线下填单。", 0),
        ("机房设备迁移公告",
         "B栋机房网络设备将于本周末进行迁移调整，期间网络可能短暂中断，请提前保存工作内容。", 0),
    ]:
        insert(
            db,
            "INSERT INTO notice (title, content, publisher_id, status, is_top, created_at) VALUES (?,?,?,?,?,?)",
            title, content, uid["admin"], "published", top, t,
        )

    notify_user(db, uid["admin"], "欢迎使用 YiAsset 企业资产管理系统", "系统已完成初始化，演示账号默认密码为 123456，请及时修改。", "system")
    return True
