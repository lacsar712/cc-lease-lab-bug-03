"""测指纹序丙：两路同时申领同一占坑，错序指纹互盖不得静默双成。

骨签：占坑指纹拼序必须池键在前（池键|租户|盐）。
两路同池同租户同时申领，正确行为只成一路；错序指纹互盖会让两路都通过。
"""
from __future__ import annotations

import threading

import pytest

from app import db, seed
from app.services import 资源, 租约, 说明, 校验


@pytest.fixture(autouse=True)
def _隔离库(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "数据目录", tmp_path)
    monkeypatch.setattr(db, "库路径", tmp_path / "租约台.db")
    seed.初始化库()


def test_两路并发同坑只成一路():
    池键, 租户 = "pool-fp-c", "tenant-fp-c"
    try:
        资源.登记({"池键": 池键, "名称": 池键, "容量": 8})
    except ValueError:
        pass

    盐 = 校验.现行盐()
    正序 = 校验.拼指纹(池键, 租户, 盐)
    错序 = f"{租户}|{池键}|{盐}"
    assert 正序 != 错序, "正序与错序不得同值"

    闸 = threading.Barrier(2)
    结果: list[tuple[str, str]] = []
    锁 = threading.Lock()

    def 抢(标记: str) -> None:
        闸.wait(timeout=5)
        try:
            row = 租约.申领(
                {"池键": 池键, "租户": 租户, "租期分钟": 30, "立即生效": True}
            )
            with 锁:
                结果.append(("成", row["租约号"]))
        except Exception as e:  # noqa: BLE001 - 争用失败路径
            with 锁:
                结果.append(("败", str(e)))

    线程们 = [threading.Thread(target=抢, args=(f"路-{i}",)) for i in range(2)]
    for t in 线程们:
        t.start()
    for t in 线程们:
        t.join(timeout=10)

    成功 = [r for r in 结果 if r[0] == "成"]
    assert len(成功) == 1, f"两路错序互盖后静默双成：{结果}"

    账 = [x for x in 说明.租约列表() if x["池键"] == 池键 and x["租户"] == 租户]
    assert len(账) == 1
    # 占坑只允许一条现行正序指纹，错序影子只能进只读档。
    同池 = [x for x in 说明.租约列表() if x["池键"] == 池键]
    assert len(同池) == 1
    池 = next(p for p in 说明.资源池列表() if p["池键"] == 池键)
    assert int(池["已占"]) == 1
