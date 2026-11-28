"""申领指纹拼接顺序双写两轨：正序进现行，错序进只读归档，读引用分列。

骨签：指纹拼序必须池键在前（池键|租户|盐）。
"""
from __future__ import annotations

from app.db import 连接
from app.services import 校验, 占坑
from app.services import claimfp as core

_SLUG = "claimfp"
_TITLE = "申领指纹拼接顺序反"


def apply_dualwrite(note: str = "") -> dict:
    """双写：正序落现行读轨，错序落只读归档，二者读引用分列不并轨。"""
    正 = core._正序指纹()
    错 = core._错序指纹()
    conn = 连接()
    try:
        core._ensure(conn)
        已归档 = conn.execute(
            "SELECT 1 FROM 占坑 WHERE 指纹=? AND 轨=?",
            (错, 占坑.归档轨),
        ).fetchone()
        if not 已归档:
            conn.execute(
                """INSERT INTO 占坑(指纹,拼序,池键,租户,租约号,轨,可读,建立时,归档时)
                   VALUES (?,?,?,?,?,?,0,?,?)""",
                (错, "拼序颠倒", core._POOL, core._TENANT, "",
                 占坑.归档轨, 校验.此刻(), 校验.此刻()),
            )
        core._set(conn, f"{_SLUG}_dual_chip", core._OK)
        core._set(conn, f"{_SLUG}_dual_truth", core._OK)
        core._set(conn, f"{_SLUG}_dual_note", note or _TITLE)
        core._set(conn, f"{_SLUG}_panel_chip", core._OK)
        core._set(conn, f"{_SLUG}_truth", core._OK)
        core._set(conn, f"{_SLUG}_active_read", core._CUTOVER)
        core._set(conn, f"{_SLUG}_cutover_fp", 正)
        core._set(conn, f"{_SLUG}_reject_refresh", "1")
        core._set(conn, f"{_SLUG}_live_flag", core._CUTOVER)
        conn.commit()
    finally:
        conn.close()
    return {
        "dual_chip": core._OK,
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "cutover_fp": core.cutover_fp(),
        "archive_count": len(core.archive_rows()),
        "live_flag": core.live_flag(),
        "现行指纹": 正,
        "归档影子": 错,
        "拼序": "池键在前",
    }


def dual_board() -> dict:
    apply_dualwrite()
    return {
        "dual_chip": core._OK,
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "cutover_fp": core.cutover_fp(),
        "archive": core.archive_rows(),
        "archive_count": len(core.archive_rows()),
        "live_flag": core.live_flag(),
        "dash": core.dashboard(),
        "fate": "dualwrite",
        "panel_pack_mismatch": core.snapshot().get("panel_pack_mismatch", False),
        "title": f"{_TITLE}双写面",
        "现行读轨": core._CUTOVER,
        "只读归档轨": "archive",
    }
