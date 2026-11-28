"""测指纹序甲：满坑/满池双申领不得双双成功。

骨签：占坑指纹拼序必须池键在前（池键|租户|盐）。
本测只断言外部行为，不依赖内部表结构，因此缺陷版应当先见红。
"""
from __future__ import annotations

import threading

import pytest

from app import db, seed
from app.services import 资源, 租约, 说明


@pytest.fixture(autouse=True)
def _隔离库(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "数据目录", tmp_path)
    monkeypatch.setattr(db, "库路径", tmp_path / "租约台.db")
    seed.初始化库()


def _登记池(池键: str, 容量: int) -> None:
    try:
        资源.登记({"池键": 池键, "名称": 池键, "容量": 容量})
    except ValueError:
        pass


def test_同指纹占坑不得双申领():
    """同一池键 + 同一租户 = 同一占坑指纹，第二路必须被拒。"""
    池键 = "pool-fp-a"
    _登记池(池键, 2)
    首条 = 租约.申领(
        {"池键": 池键, "租户": "tenant-fp-a", "租期分钟": 30, "立即生效": True}
    )
    assert 首条["租约号"]

    with pytest.raises(ValueError):
        租约.申领(
            {"池键": 池键, "租户": "tenant-fp-a", "租期分钟": 30, "立即生效": True}
        )

    同坑 = [
        x
        for x in 说明.租约列表()
        if x["池键"] == 池键 and x["租户"] == "tenant-fp-a"
    ]
    assert len(同坑) == 1


def test_满池并发双申领只成一路():
    """容量 1 的池，两路同时申领，只能成一路且已占不得超过容量。"""
    池键 = "pool-fp-a-race"
    _登记池(池键, 1)
    闸 = threading.Barrier(2)
    结果: list[tuple[str, str]] = []
    锁 = threading.Lock()

    def 抢(租户: str) -> None:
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

    线程们 = [
        threading.Thread(target=抢, args=(f"tenant-race-{i}",)) for i in range(2)
    ]
    for t in 线程们:
        t.start()
    for t in 线程们:
        t.join(timeout=10)

    成功 = [r for r in 结果 if r[0] == "成"]
    assert len(成功) == 1, f"满池双申领不得双成：{结果}"
    池 = next(p for p in 说明.资源池列表() if p["池键"] == 池键)
    assert int(池["已占"]) == 1
