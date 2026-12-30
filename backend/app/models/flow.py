"""业务流转域：领用、调拨、维修、归还、盘点、采购、消息。"""

from sqlalchemy import Column, Float, Index, Integer, String, Text

from app.models.database import Base

TS = String(19)
DATE = String(10)


class AssetBorrow(Base):
    __tablename__ = "asset_borrow"

    id = Column(Integer, primary_key=True, autoincrement=True)
    apply_no = Column(String(64), unique=True, nullable=False)
    asset_id = Column(Integer, nullable=False)
    applicant_id = Column(Integer, nullable=False)
    dept_id = Column(Integer)
    reason = Column(Text)
    expect_return_date = Column(DATE)
    status = Column(String(32), default="pending", server_default="pending")
    approver_id = Column(Integer)
    approve_time = Column(TS)
    approve_remark = Column(String(500))
    issuer_id = Column(Integer)
    issue_time = Column(TS)
    created_at = Column(TS)
    overdue_notified = Column(Integer, default=0, server_default="0")
    current_stage = Column(String(16), default="admin", server_default="admin")
    dept_approver_id = Column(Integer)
    dept_approve_time = Column(TS)
    dept_approve_remark = Column(String(500))
    pre_notified = Column(Integer, default=0, server_default="0")


class AssetTransfer(Base):
    __tablename__ = "asset_transfer"

    id = Column(Integer, primary_key=True, autoincrement=True)
    transfer_no = Column(String(64), unique=True, nullable=False)
    asset_id = Column(Integer, nullable=False)
    type = Column(String(32), nullable=False)
    applicant_id = Column(Integer, nullable=False)
    from_user_id = Column(Integer)
    to_user_id = Column(Integer)
    from_area_id = Column(Integer)
    to_area_id = Column(Integer)
    reason = Column(Text)
    status = Column(String(32), default="pending", server_default="pending")
    approver_id = Column(Integer)
    approve_time = Column(TS)
    approve_remark = Column(String(500))
    completed_time = Column(TS)
    created_at = Column(TS)
    current_stage = Column(String(16), default="admin", server_default="admin")
    dept_approver_id = Column(Integer)
    dept_approve_time = Column(TS)
    dept_approve_remark = Column(String(500))


class RepairOrder(Base):
    __tablename__ = "repair_order"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_no = Column(String(64), unique=True, nullable=False)
    asset_id = Column(Integer, nullable=False)
    reporter_id = Column(Integer, nullable=False)
    fault_desc = Column(Text)
    status = Column(String(32), default="pending", server_default="pending")
    handler_id = Column(Integer)
    handle_remark = Column(Text)
    cost = Column(Float, default=0, server_default="0")
    accept_time = Column(TS)
    created_at = Column(TS)
    finish_time = Column(TS)
    yidesk_ticket_id = Column(Integer)
    yidesk_ticket_no = Column(String(64))
    yidesk_ticket_url = Column(String(255))
    sync_status = Column(String(20))


class ReturnRequest(Base):
    __tablename__ = "return_request"

    id = Column(Integer, primary_key=True, autoincrement=True)
    return_no = Column(String(64), unique=True, nullable=False)
    asset_id = Column(Integer, nullable=False)
    applicant_id = Column(Integer, nullable=False)
    borrow_id = Column(Integer)
    reason = Column(Text)
    status = Column(String(32), default="pending", server_default="pending")
    acceptor_id = Column(Integer)
    accept_time = Column(TS)
    accept_remark = Column(String(500))
    created_at = Column(TS)


class InventoryTask(Base):
    __tablename__ = "inventory_task"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_no = Column(String(64), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    scope = Column(String(20), default="all", server_default="all")
    category_id = Column(Integer)
    area_id = Column(Integer)
    status = Column(String(20), default="in_progress", server_default="in_progress")
    creator_id = Column(Integer)
    start_time = Column(TS)
    end_time = Column(TS)
    total_count = Column(Integer, default=0, server_default="0")
    normal_count = Column(Integer, default=0, server_default="0")
    abnormal_count = Column(Integer, default=0, server_default="0")
    pending_count = Column(Integer, default=0, server_default="0")
    remark = Column(Text)
    created_at = Column(TS)
    target_user_id = Column(Integer)


class InventoryItem(Base):
    __tablename__ = "inventory_item"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, nullable=False)
    asset_id = Column(Integer, nullable=False)
    expected_area_id = Column(Integer)
    result = Column(String(20), default="pending", server_default="pending")
    actual_area_id = Column(Integer)
    checker_id = Column(Integer)
    checked_at = Column(TS)
    remark = Column(Text)
    photo_path = Column(String(255))


class InventoryDiff(Base):
    __tablename__ = "inventory_diff"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, nullable=False)
    asset_id = Column(Integer)
    diff_type = Column(String(20), nullable=False)
    handle_status = Column(String(20), default="pending", server_default="pending")
    handle_remark = Column(Text)
    handler_id = Column(Integer)
    handle_time = Column(TS)
    created_at = Column(TS)


class PurchaseOrder(Base):
    __tablename__ = "purchase_order"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_no = Column(String(64), unique=True, nullable=False)
    asset_name = Column(String(200), nullable=False)
    category_id = Column(Integer, nullable=False)
    quantity = Column(Integer, default=1, server_default="1")
    unit_price = Column(Float)
    total_amount = Column(Float)
    supplier = Column(String(200))
    reason = Column(Text)
    expect_date = Column(DATE)
    status = Column(String(20), default="pending", server_default="pending")
    applicant_id = Column(Integer, nullable=False)
    dept_id = Column(Integer)
    approver_id = Column(Integer)
    approve_time = Column(TS)
    approve_remark = Column(String(500))
    receiver_id = Column(Integer)
    receive_time = Column(TS)
    receive_remark = Column(String(500))
    actual_qty = Column(Integer)
    area_id = Column(Integer)
    created_at = Column(TS)


class Message(Base):
    __tablename__ = "message"
    __table_args__ = (Index("idx_msg_user", "user_id", "is_read"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    content = Column(Text)
    type = Column(String(32), default="system", server_default="system")
    ref_type = Column(String(32))
    ref_id = Column(Integer)
    is_read = Column(Integer, default=0, server_default="0")
    created_at = Column(TS)
