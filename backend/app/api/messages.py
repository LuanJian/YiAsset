"""站内消息。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.core.respond import ok, page_of, page_resp, path_id
from app.core.sql import all_rows, one_row, run

router = APIRouter()


@router.get("")
def list_messages(
    request: Request,
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    unread_only = request.query_params.get("unread_only")
    _page, size, offset = page_of(request, 20)
    conds = ["user_id = ?"]
    params: list = [user["id"]]
    if unread_only == "1":
        conds.append("is_read = 0")
    where = "WHERE " + " AND ".join(conds)
    total = one_row(db, f"SELECT COUNT(*) AS c FROM message {where}", *params)["c"]
    rows = all_rows(db, f"SELECT * FROM message {where} ORDER BY id DESC LIMIT ? OFFSET ?", *params, size, offset)
    return page_resp(rows, total)


@router.get("/unread-count")
def unread_count(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    row = one_row(db, "SELECT COUNT(*) AS c FROM message WHERE user_id = ? AND is_read = 0", user["id"])
    return ok({"count": row["c"]})


@router.put("/read-all")
def read_all(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    run(db, "UPDATE message SET is_read = 1 WHERE user_id = ?", user["id"])
    return ok()


@router.put("/{msg_id}/read")
def read_one(msg_id: str, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    run(db, "UPDATE message SET is_read = 1 WHERE id = ? AND user_id = ?", path_id(msg_id), user["id"])
    return ok()
