"""应用入口：初始化数据库与种子数据、挂载 API、启动定时任务、托管前端静态文件。

单进程部署：uvicorn app.main:app --host 0.0.0.0 --port 3000（务必单 worker，调度器挂在进程内）。
"""

from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import api_router
from app.core.clock import now_str
from app.core.config import UPLOADS_DIR, get_config
from app.core.security import decode_token, is_token_revoked
from app.core.respond import BizError
from app.core.sql import insert
from app.models.database import create_session, init_engine
from app.models.migrations import init_schema, run_data_migrations
from app.services.seed import seed_if_empty

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("main")

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "web" / "dist"

_AUDIT_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="audit")

MODULE_MAP = [
    ("/api/auth", "认证"),
    ("/api/portal", "员工端"),
    ("/api/assets", "资产台账"),
    ("/api/borrows", "领用管理"),
    ("/api/transfers", "转移调拨"),
    ("/api/repairs", "维修工单"),
    ("/api/returns", "归还验收"),
    ("/api/scraps", "报废管理"),
    ("/api/inventory", "资产盘点"),
    ("/api/purchases", "采购管理"),
    ("/api/reports", "数据看板"),
    ("/api/dashboard", "数据看板"),
    ("/api/messages", "消息通知"),
    ("/api/sys", "系统管理"),
]

_SENSITIVE = re.compile(
    r'("[^"]*(?:password|passwd|pass|secret|token|api_?key|private_key|access_key|credential)[^"]*")\s*:\s*"[^"]*"',
    re.I,
)


def _audit_log(method: str, path: str, raw: bytes, content_type: str, status_code: int,
               ip: str | None, ua: str, user: dict | None) -> None:
    if status_code >= 500 or not path.startswith("/api/"):
        return
    is_login = path == "/api/auth/login" and status_code == 200
    if method == "GET" and not is_login:
        return
    body_obj: dict = {}
    detail = ""
    if raw and "application/json" in content_type:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                body_obj = parsed
                if parsed:
                    detail = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
                    detail = _SENSITIVE.sub(lambda m: f'{m.group(1)}:"***"', detail)
                    if len(detail) > 2000:
                        detail = detail[:2000] + "…"
        except ValueError:
            pass
    module = next((m for prefix, m in MODULE_MAP if path.startswith(prefix)), "其他")
    db = create_session()
    try:
        insert(
            db,
            """INSERT INTO sys_log (user_id, username, module, action, method, path, detail, ip, user_agent, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (user or {}).get("id"), (user or {}).get("username") or body_obj.get("username") or "",
            module, "LOGIN" if is_login else method, method, path, detail, ip, ua[:200], now_str(),
        )
        db.commit()
    finally:
        db.close()


def _safe_audit_log(*args) -> None:
    try:
        _audit_log(*args)
    except Exception:  # noqa: BLE001  日志失败不影响主流程
        logger.exception("审计日志写入失败")


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = get_config()
    if len(cfg.jwt_secret) < 32:
        raise RuntimeError(
            "jwt_secret 过弱（需至少 32 字符）。请在 config.yaml 配置或设置环境变量 AMS_JWT_SECRET。"
        )
    init_engine(cfg.resolved_database_url())
    init_schema()
    db = create_session()
    try:
        if seed_if_empty(db):
            logger.info("种子数据初始化完成（演示账号默认密码 123456）")
        run_data_migrations(db)
        db.commit()
    finally:
        db.close()
    for sub in ("attachments", "inventory"):
        (UPLOADS_DIR / sub).mkdir(parents=True, exist_ok=True)
    from app.jobs import scheduler as jobs

    jobs.start()
    logger.info("%s 启动完成", cfg.app_name)
    yield
    jobs.shutdown()


def create_app() -> FastAPI:
    cfg = get_config()
    app = FastAPI(
        title=cfg.app_name,
        lifespan=lifespan,
        docs_url="/docs" if cfg.enable_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if cfg.enable_docs else None,
    )

    origins = [o.strip() for o in (cfg.cors_origins or "").split(",") if o.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=False,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(self)")
        return response

    @app.middleware("http")
    async def audit_middleware(request: Request, call_next):
        """审计日志：记录所有写操作与登录行为（请求入口读取请求体，响应后落库）。"""
        method = request.method
        path = request.url.path
        content_type = (request.headers.get("content-type") or "").lower()
        # 请求体上限：JSON 2MB（业务请求都很小）；其余（上传/Excel）25MB；超限直接 413，避免读入内存
        cl = request.headers.get("content-length")
        if cl and cl.isdigit():
            limit = 2 * 1024 * 1024 if "application/json" in content_type else 25 * 1024 * 1024
            if int(cl) > limit:
                return JSONResponse({"code": 1, "msg": "请求体过大"}, status_code=413)
        raw = b""
        if method not in ("GET", "HEAD", "OPTIONS") and "application/json" in content_type:
            raw = await request.body()
        response = await call_next(request)
        # 审计落库丢给后台线程池（不阻塞响应）：请求会话要等响应发完才提交，
        # 这里不能等待写库，否则会与请求自身事务抢 SQLite 写锁而死锁
        _AUDIT_EXECUTOR.submit(
            _safe_audit_log,
            method, path, raw, content_type, response.status_code,
            request.client.host if request.client else None,
            request.headers.get("user-agent") or "",
            getattr(request.state, "user", None),
        )
        return response

    @app.exception_handler(BizError)
    async def _biz_error(_request: Request, exc: BizError):
        return JSONResponse({"code": 1, "msg": exc.msg}, status_code=400)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_request: Request, exc: StarletteHTTPException):
        detail = exc.detail if isinstance(exc.detail, str) else "请求失败"
        return JSONResponse({"code": 1, "msg": detail}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, _exc: RequestValidationError):
        return JSONResponse({"code": 1, "msg": "请求体格式错误"}, status_code=400)

    @app.exception_handler(IntegrityError)
    async def _integrity_error(_request: Request, _exc: IntegrityError):
        return JSONResponse({"code": 1, "msg": "数据冲突（编号或名称重复），请重试"}, status_code=400)

    @app.exception_handler(Exception)
    async def _unhandled_error(request: Request, exc: Exception):
        logger.exception("未处理异常：%s %s", request.method, request.url.path)
        return JSONResponse({"code": 1, "msg": "服务器内部错误"}, status_code=500)

    app.include_router(api_router, prefix="/api")

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

    def _upload_viewer(request: Request) -> bool:
        """上传文件访问鉴权：仅登录且具备资产查看 / 盘点权限的用户可读取（Cookie 或 Bearer 均可）。"""
        token = request.cookies.get("ams_token") or ""
        if not token:
            auth = request.headers.get("authorization", "") or ""
            if auth.lower().startswith("bearer "):
                token = auth[7:].strip()
        if not token:
            return False
        payload = decode_token(token)
        if not payload or "id" not in payload or is_token_revoked(payload.get("jti")):
            return False
        from app.core.deps import get_user_permissions, load_user

        db = create_session()
        try:
            user = load_user(db, payload.get("id"))
            if not user or not user["status"]:
                return False
            if int(payload.get("epoch") or 0) != int(user.get("token_epoch") or 0):
                return False
            if user["role_code"] == "sys_admin":
                return True
            perms = set(get_user_permissions(db, user))
            return bool(perms & {"asset:view", "inventory:manage"})
        finally:
            db.close()

    @app.get("/uploads/{file_path:path}", include_in_schema=False)
    async def serve_upload(file_path: str, request: Request):
        if not _upload_viewer(request):
            return JSONResponse({"code": 1, "msg": "未登录或无权访问"}, status_code=401)
        base = UPLOADS_DIR.resolve()
        target = (base / file_path).resolve()
        if not target.is_relative_to(base) or not target.is_file():
            return JSONResponse({"code": 1, "msg": "文件不存在"}, status_code=404)
        return FileResponse(target, headers={"Cache-Control": "private, max-age=3600"})

    if (FRONTEND_DIST / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")
        dist_root = FRONTEND_DIST.resolve()

        @app.get("/{full_path:path}", include_in_schema=False)
        async def spa(full_path: str):  # noqa: ANN202
            if full_path.startswith(("api/", "uploads/")) or full_path in ("api", "uploads"):
                return JSONResponse({"code": 1, "msg": "Not Found"}, status_code=404)
            candidate = (dist_root / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(dist_root):
                return FileResponse(candidate)
            return FileResponse(dist_root / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
