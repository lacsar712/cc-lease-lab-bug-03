"""占坑指纹双写：正序进现行读轨，错序只进只读归档。

骨签：占坑指纹拼序必须池键在前（池键|租户|盐）。
- 现行轨（轨='现行'，可读=1）只收正序指纹，唯一索引兜底重复申领。
- 归档轨（轨='归档'，可读=0）收错序影子，供审计追溯，不参与占坑判定。
占坑回写当下引用面不得并轨：现行与归档各读各的，互不覆盖。
"""
from __future__ import annotations

import sqlite3

from app.services import 校验

现行轨 = "现行"
归档轨 = "归档"
正序标记 = "池键在前"
错序标记 = "拼序颠倒"


def 正序(池键: str, 租户: str) -> str:
    return 校验.拼指纹(池键, 租户, 校验.现行盐())


def 错序(池键: str, 租户: str) -> str:
    return 校验.错序拼指纹(池键, 租户, 校验.现行盐())


def 落坑(conn, 池键: str, 租户: str, 租约号: str = "") -> dict:
    """在给定事务内占坑：正序写现行轨，错序写只读归档轨。

    现行轨唯一索引冲突 => 同坑重复申领，抛 ValueError。
    """
    正 = 正序(池键, 租户)
    错 = 错序(池键, 租户)
    此刻 = 校验.此刻()
    try:
        conn.execute(
            """INSERT INTO 占坑(指纹,拼序,池键,租户,租约号,轨,可读,建立时,归档时)
               VALUES (?,?,?,?,?,?,1,?,'')""",
            (正, 正序标记, 池键, 租户, 租约号, 现行轨, 此刻),
        )
    except sqlite3.IntegrityError:
        raise ValueError("占坑指纹已存在，不可重复申领")
    # 双写校验：错序影子只进只读归档，不参与现行读。
    conn.execute(
        """INSERT INTO 占坑(指纹,拼序,池键,租户,租约号,轨,可读,建立时,归档时)
           VALUES (?,?,?,?,?,?,0,?,?)""",
        (错, 错序标记, 池键, 租户, 租约号, 归档轨, 此刻, 此刻),
    )
    return {"指纹": 正, "拼序": 正序标记, "轨": 现行轨, "影子": 错}


def 读现行(conn, 池键: str, 租户: str) -> dict | None:
    """当前占坑只读正序指纹的读真值。"""
    r = conn.execute(
        """SELECT * FROM 占坑
           WHERE 指纹=? AND 轨=? AND 可读=1""",
        (正序(池键, 租户), 现行轨),
    ).fetchone()
    return dict(r) if r else None


def 归档影子(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM 占坑 WHERE 轨=? ORDER BY 编号", (归档轨,)
    ).fetchall()
    return [dict(x) for x in rows]


def 对账(conn) -> list[str]:
    """检查现行轨：指纹必须是正序，且与 (池键,租户) 重算值一致。

    不要求每条租约都有占坑（历史租约可能早于占坑表），只看已有现行占坑是否正确。
    """
    差异: list[str] = []
    盐 = 校验.现行盐()
    rows = conn.execute(
        "SELECT 编号,指纹,拼序,池键,租户,租约号 FROM 占坑 WHERE 轨=? ORDER BY 编号",
        (现行轨,),
    ).fetchall()
    for r in rows:
        期望 = 校验.拼指纹(r["池键"], r["租户"], 盐)
        if r["指纹"] != 期望:
            差异.append(
                f"占坑拼序颠倒：{r['租约号'] or r['编号']} "
                f"现行指纹 {r['指纹']} 应为 {期望}"
            )
        elif r["拼序"] != 正序标记:
            差异.append(
                f"占坑拼序标记不符：{r['租约号'] or r['编号']} 标 {r['拼序']} 应为 {正序标记}"
            )
    return 差异
