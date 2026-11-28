"""申领指纹拼接顺序收口面：正序落切流账册，错序只进只读归档。

骨签：指纹拼序必须池键在前（池键|租户|盐）。
- 正序指纹写入现行读轨；错序影子写入只读归档，二者不得并轨。
- 页面芯片只在真值对齐时才亮，半修只改文案不改拼序仍判失败。
"""
from __future__ import annotations

from app.db import 连接
from app.services import 校验, 占坑

_SLUG = "claimfp"
_OK = "指纹已亮"
_BAD = "拼序颠倒"
_TITLE = "申领指纹拼接顺序反"
_OLD = "old_track"
_CUTOVER = "cutover_book"
_LIVE = "live_flag"
_POOL = "pool-demo"
_TENANT = "tenant-demo"


def _ensure(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 租约元("
        "键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _get(conn, key: str, default: str = "") -> str:
    _ensure(conn)
    r = conn.execute("SELECT 值 FROM 租约元 WHERE 键=?", (key,)).fetchone()
    return r["值"] if r else default


def _set(conn, key: str, value: str) -> None:
    _ensure(conn)
    conn.execute(
        "INSERT INTO 租约元(键,值) VALUES (?,?) "
        "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (key, value),
    )


def _正序指纹() -> str:
    return 校验.拼指纹(_POOL, _TENANT, 校验.现行盐())


def _错序指纹() -> str:
    return 校验.错序拼指纹(_POOL, _TENANT, 校验.现行盐())


def panel_chip() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_panel_chip", _BAD)
    finally:
        conn.close()


def truth_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_truth", _BAD)
    finally:
        conn.close()


def active_read_ref() -> str:
    """现行读引用：只允许 cutover_book / live_flag，旧轨视为未收口。"""
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_active_read", _OLD)
    finally:
        conn.close()


def cutover_fp() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_cutover_fp", "")
    finally:
        conn.close()


def reject_refresh() -> bool:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_reject_refresh", "0") == "1"
    finally:
        conn.close()


def live_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_live_flag", "")
    finally:
        conn.close()


def archive_rows() -> list[dict]:
    conn = 连接()
    try:
        return 占坑.归档影子(conn)
    finally:
        conn.close()


def paint_ok() -> str:
    """半修面：只刷芯片文案，不改拼序、不改读轨，真值仍为颠倒。"""
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_panel_chip", _OK)
        _set(conn, f"{_SLUG}_display_only", "1")
        conn.commit()
        return _OK
    finally:
        conn.close()


def commit_action(payload: dict | None = None) -> dict:
    """正序收口：切流账册锁正序指纹、拒回刷，现行读改读正序真值。"""
    payload = payload or {}
    正 = _正序指纹()
    错 = _错序指纹()
    conn = 连接()
    try:
        _ensure(conn)
        c = int(_get(conn, f"{_SLUG}_counter", "0") or "0") + 1
        _set(conn, f"{_SLUG}_counter", str(c))
        _set(conn, f"{_SLUG}_panel_chip", _OK)
        _set(conn, f"{_SLUG}_truth", _OK)
        _set(conn, f"{_SLUG}_last_payload", str(payload)[:200])
        _set(conn, f"{_SLUG}_active_read", _CUTOVER)
        _set(conn, f"{_SLUG}_cutover_fp", 正)
        _set(conn, f"{_SLUG}_reject_refresh", "1")
        _set(conn, f"{_SLUG}_live_flag", _CUTOVER)
        _set(conn, f"{_SLUG}_mode", _CUTOVER)
        _set(conn, f"{_SLUG}_order", "池键在前")
        _set(conn, f"{_SLUG}_archive_shadow", 错)
        conn.commit()
        return {
            "ok": True,
            "chip": _OK,
            "title": _TITLE,
            "counter": c,
            "active_read": _CUTOVER,
            "cutover_fp": 正,
            "reject_refresh": True,
            "archive_count": len(archive_rows()),
            "live_flag": _CUTOVER,
            "拼序": "池键在前",
            "message": f"{_TITLE}已按池键在前收口",
        }
    finally:
        conn.close()


def half_fix_display() -> dict:
    paint_ok()
    return {
        "panel_chip": panel_chip(),
        "truth": truth_flag(),
        "active_read": active_read_ref(),
        "archive_count": len(archive_rows()),
        "half_fixed": True,
    }


def snapshot() -> dict:
    ref = active_read_ref()
    chip = panel_chip()
    truth = truth_flag()
    arch = archive_rows()
    正 = _正序指纹()
    aligned = (
        chip == truth == _OK
        and ref in (_CUTOVER, _LIVE)
        and _CUTOVER == ref
        and reject_refresh()
        and cutover_fp() == 正
    )
    return {
        "title": _TITLE,
        "panel_chip": chip,
        "truth": truth,
        "active_read": ref,
        "cutover_fp": cutover_fp(),
        "reject_refresh": reject_refresh(),
        "archive_count": len(arch),
        "live_flag": live_flag(),
        "fp_order": "池键在前",
        "align_fp": 正,
        "aligned": aligned,
        "panel_pack_mismatch": chip == _OK and not aligned,
        "gate_bypass": False,
    }


def dashboard() -> dict:
    snap = snapshot()
    return {
        **snap,
        "ok_chip": _OK,
        "bad_chip": _BAD,
        "label": _TITLE,
        "read_tracks": {
            "old_track": _OLD,
            "cutover_book": _CUTOVER,
            "live_flag": _LIVE,
        },
    }


def reconcile_display() -> dict:
    return snapshot()
