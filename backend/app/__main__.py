"""python -m app：按 config.yaml 的 host / port 启动服务。"""

from __future__ import annotations

import uvicorn

from app.core.config import get_config

if __name__ == "__main__":
    cfg = get_config()
    uvicorn.run("app.main:app", host=cfg.host, port=cfg.port, log_level="info")
