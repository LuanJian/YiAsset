"""资产域：分类、区域、台账、流转记录、附件、报废记录。"""

from sqlalchemy import Column, Float, Index, Integer, String, Text

from app.models.database import Base

TS = String(19)
DATE = String(10)


class AssetCategory(Base):
    __tablename__ = "asset_category"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False)
    code = Column(String(32))
    parent_id = Column(Integer)
    sort = Column(Integer, default=0, server_default="0")
    status = Column(Integer, default=1, server_default="1")
    created_at = Column(TS)
    no_prefix = Column(String(16))


class StorageArea(Base):
    __tablename__ = "storage_area"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False)
    code = Column(String(64), unique=True)
    type = Column(String(32))
    location = Column(String(200))
    remark = Column(String(500))
    status = Column(Integer, default=1, server_default="1")
    created_at = Column(TS)


class Asset(Base):
    __tablename__ = "asset"
    __table_args__ = (Index("idx_asset_status", "status"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    asset_no = Column(String(64), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    category_id = Column(Integer, nullable=False)
    brand = Column(String(100))
    model_spec = Column(String(200))
    sn = Column(String(128))
    purchase_date = Column(DATE)
    price = Column(Float)
    supplier = Column(String(200))
    status = Column(String(32), default="in_stock", server_default="in_stock")
    owner_user_id = Column(Integer)
    dept_id = Column(Integer)
    area_id = Column(Integer)
    remark = Column(Text)
    created_at = Column(TS)
    updated_at = Column(TS)
    warranty_until = Column(DATE)
    warranty_notified = Column(Integer, default=0, server_default="0")
    depreciation_years = Column(Float)
    residual_rate = Column(Float)
    depreciation_start = Column(DATE)


class AssetFlow(Base):
    __tablename__ = "asset_flow"
    __table_args__ = (Index("idx_flow_asset", "asset_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    asset_id = Column(Integer, nullable=False)
    action = Column(String(64), nullable=False)
    detail = Column(Text)
    operator_id = Column(Integer)
    operator_name = Column(String(64))
    created_at = Column(TS)


class AssetAttachment(Base):
    __tablename__ = "asset_attachment"
    __table_args__ = (Index("idx_attach_asset", "asset_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    asset_id = Column(Integer, nullable=False)
    file_name = Column(String(255), nullable=False)
    file_path = Column(String(255), nullable=False)
    file_size = Column(Integer)
    mime = Column(String(128))
    uploader_id = Column(Integer)
    created_at = Column(TS)


class ScrapRecord(Base):
    __tablename__ = "scrap_record"

    id = Column(Integer, primary_key=True, autoincrement=True)
    asset_id = Column(Integer, nullable=False)
    reason = Column(Text)
    remark = Column(Text)
    operator_id = Column(Integer)
    scrap_date = Column(TS)
    created_at = Column(TS)
    disposal_type = Column(String(32))
    disposal_income = Column(Float)
    approve_status = Column(String(20), default="approved", server_default="approved")
    approver_id = Column(Integer)
    approve_time = Column(TS)
    approve_remark = Column(String(500))
    from_status = Column(String(32))
