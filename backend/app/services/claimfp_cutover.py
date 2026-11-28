"""申领指纹拼接顺序切流账册：锁正序指纹、拒回刷。

骨签：指纹拼序必须池键在前（池键|租户|盐）。
"""
from __future__ import annotations

from app.db import 连接
from app.services import claimfp as core

_SLUG = "claimfp"
_TITLE = "申领指纹拼接顺序反"


def append_cutover(ref_id: int, note: str = "") -> dict:
    正 = core._正序指纹()
    conn = 连接()
    try:
        core._ensure(conn)
        core._set(conn, f"{_SLUG}_cutover_note_{ref_id}", note or _TITLE)
        core._set(conn, f"{_SLUG}_panel_chip", core._OK)
        core._set(conn, f"{_SLUG}_truth", core._OK)
        core._set(conn, f"{_SLUG}_cutover_fp", 正)
        core._set(conn, f"{_SLUG}_reject_refresh", "1")
        core._set(conn, f"{_SLUG}_active_read", core._CUTOVER)
        core._set(conn, f"{_SLUG}_live_flag", core._CUTOVER)
        conn.commit()
    finally:
        conn.close()
    return {
        "ref_id": ref_id,
        "note": note,
        "panel": core.panel_chip(),
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "cutover_fp": core.cutover_fp(),
        "reject_refresh": core.reject_refresh(),
        "拼序": "池键在前",
    }


def board() -> dict:
    dash = core.dashboard()
    dash["fate"] = "cutover_book"
    dash["panel_pack_mismatch"] = dash.get("panel_pack_mismatch", False)
    return dash
