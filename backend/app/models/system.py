"""系统管理域：角色、权限、组织、用户、日志、设置、公告。"""

from sqlalchemy import Column, Integer, PrimaryKeyConstraint, String, Text

from app.models.database import Base

TS = String(19)


class SysRole(Base):
    __tablename__ = "sys_role"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(64), unique=True, nullable=False)
    name = Column(String(64), nullable=False)
    description = Column(String(255))
    is_builtin = Column(Integer, default=0, server_default="0")
    created_at = Column(TS)


class SysPermission(Base):
    __tablename__ = "sys_permission"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(64), unique=True, nullable=False)
    name = Column(String(64), nullable=False)
    module = Column(String(64), nullable=False)


class SysRolePermission(Base):
    __tablename__ = "sys_role_permission"
    __table_args__ = (PrimaryKeyConstraint("role_id", "permission_id"),)

    role_id = Column(Integer, nullable=False)
    permission_id = Column(Integer, nullable=False)


class SysDept(Base):
    __tablename__ = "sys_dept"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False)
    parent_id = Column(Integer)
    leader = Column(String(64))
    sort = Column(Integer, default=0, server_default="0")
    status = Column(Integer, default=1, server_default="1")
    created_at = Column(TS)
    leader_user_id = Column(Integer)


class SysUser(Base):
    __tablename__ = "sys_user"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(64), unique=True, nullable=False)
    password_hash = Column(String(100), nullable=False)
    real_name = Column(String(64), nullable=False)
    employee_no = Column(String(64))
    email = Column(String(128))
    phone = Column(String(32))
    dept_id = Column(Integer)
    role_id = Column(Integer, nullable=False)
    status = Column(Integer, default=1, server_default="1")
    failed_attempts = Column(Integer, default=0, server_default="0")
    locked_until = Column(TS)
    last_login_at = Column(TS)
    created_at = Column(TS)
    updated_at = Column(TS)
    managed_dept_ids = Column(String(255))
    token_epoch = Column(Integer, default=0, server_default="0")


class SysLog(Base):
    __tablename__ = "sys_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer)
    username = Column(String(64))
    module = Column(String(64))
    action = Column(String(32))
    method = Column(String(16))
    path = Column(String(255))
    detail = Column(Text)
    ip = Column(String(64))
    user_agent = Column(String(255))
    created_at = Column(TS)


class SysSetting(Base):
    __tablename__ = "sys_setting"

    key = Column(String(64), primary_key=True)
    value = Column(Text)


class Notice(Base):
    __tablename__ = "notice"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    publisher_id = Column(Integer)
    status = Column(String(20), default="published", server_default="published")
    is_top = Column(Integer, default=0, server_default="0")
    created_at = Column(TS)
