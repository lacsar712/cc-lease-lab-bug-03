"""测指纹序乙：互证不得把错序影子标成占坑有效。

骨签：占坑指纹拼序必须池键在前（池键|租户|盐）。
错序指纹只能落在只读归档轨；互证要按正序重算并指出错序影子。
"""
from __future__ import annotations

import pytest

from app import db, seed
from app.db import 连接
from app.services import 互证, 资源, 租约, 校验

占坑表 = """
CREATE TABLE IF NOT EXISTS 占坑 (
  编号 INTEGER PRIMARY KEY AUTOINCREMENT,
  指纹 TEXT NOT NULL,
  拼序 TEXT NOT NULL DEFAULT '池键在前',
  池键 TEXT NOT NULL,
  租户 TEXT NOT NULL,
  租约号 TEXT NOT NULL DEFAULT '',
  轨 TEXT NOT NULL DEFAULT '现行',
  可读 INTEGER NOT NULL DEFAULT 1,
  建立时 TEXT NOT NULL,
  归档时 TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS 占坑现行唯一 ON 占坑(指纹) WHERE 轨='现行';
"""


@pytest.fixture(autouse=True)
def _隔离库(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "数据目录", tmp_path)
    monkeypatch.setattr(db, "库路径", tmp_path / "租约台.db")
    seed.初始化库()
    conn = 连接()
    try:
        conn.executescript(占坑表)
        # 清掉播种样例，只保留本测自建的账。
        for 表 in ("心跳", "回收匣", "占坑", "租约", "资源池", "互证报告"):
            conn.execute(f"DELETE FROM {表}")
        conn.commit()
    finally:
        conn.close()


def _建池并申领(池键: str, 租户: str) -> dict:
    try:
        资源.登记({"池键": 池键, "名称": 池键, "容量": 4})
    except ValueError:
        pass
    return 租约.申领(
        {"池键": 池键, "租户": 租户, "租期分钟": 30, "立即生效": True}
    )


def test_互证识别错序影子不得标成有效():
    池键, 租户 = "pool-fp-b", "tenant-fp-b"
    条 = _建池并申领(池键, 租户)
    盐 = 校验.现行盐()
    正序 = 校验.拼指纹(池键, 租户, 盐)
    错序 = f"{租户}|{池键}|{盐}"  # 池键与租户拼反

    基线 = 互证.跑一次()
    assert 基线["是否全部对齐"] is True, 基线["差异摘要"]

    # 把错序影子硬塞进现行读轨，冒充有效占坑。
    conn = 连接()
    try:
        conn.execute(
            """INSERT INTO 占坑(指纹,拼序,池键,租户,租约号,轨,可读,建立时,归档时)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (错序, "拼序颠倒", 池键, 租户, 条["租约号"], "现行", 1, 校验.此刻(), ""),
        )
        conn.commit()
    finally:
        conn.close()

    报 = 互证.跑一次()
    assert 报["是否全部对齐"] is False, "错序影子被互证误标成占坑有效"
    摘要 = str(报["差异摘要"])
    assert "拼序" in 摘要 or "错序" in 摘要, 摘要
    assert 正序 != 错序
    assert 正序.split("|", 1)[0] == 池键, "骨签：占坑指纹拼序必须池键在前"
