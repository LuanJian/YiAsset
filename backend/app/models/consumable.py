"""耗材域：耗材台账与出入库记录。"""

from sqlalchemy import Column, Float, Index, Integer, String, Text

from app.models.database import Base

TS = String(19)


class Consumable(Base):
    __tablename__ = "consumable"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    ctype = Column(String(64))
    unit = Column(String(32), default="个", server_default="个")
    stock = Column(Integer, default=0, server_default="0")
    warn_stock = Column(Integer, default=10, server_default="10")
    price = Column(Float)
    supplier = Column(String(200))
    status = Column(Integer, default=1, server_default="1")
    created_at = Column(TS)
    updated_at = Column(TS)


class ConsumableRecord(Base):
    __tablename__ = "consumable_record"
    __table_args__ = (Index("idx_crecord_c", "consumable_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    consumable_id = Column(Integer, nullable=False)
    type = Column(String(8), nullable=False)
    quantity = Column(Integer, nullable=False)
    applicant_id = Column(Integer)
    dept_id = Column(Integer)
    operator_id = Column(Integer)
    remark = Column(Text)
    created_at = Column(TS)
