"""NSFW 远程判定模式的默认值与降级自检（v7.12.1 / v8.14.8 改）。

核心契约：默认 local 模式必须等价原行为——_remote_nsfw_verdict 恒返回 None，
_detect_nsfw 走本地 open_nsfw；只有显式 auto 且有远程结论时才用远程。
v8.14.8 起：auto 远程不可用时归档按本地分自动裁决（review_status=1/2），
不再一律卡待人工复核；远程真的给出 review 结论仍卡人工。

    python tests/test_nsfw_remote_mode.py
"""
from __future__ import annotations

import ast
import json
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class _Log:
    def debug(self, *a, **k):
        pass
    info = warning = error = debug


def _load_verdict_fn() -> dict:
    src = (ROOT / "main.py").read_text(encoding="utf-8-sig")
    tree = ast.parse(src)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ComfyUIDrawPlugin")
    node = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
                and n.name == "_remote_nsfw_verdict")
    ns = {"logger": _Log()}
    exec(textwrap.dedent(ast.get_source_segment(src, node) or ""), ns)  # noqa: S102
    return ns


def _make_cls(cfg_fn):
    """用 type() 挂载抠出的函数，确保 self 自动绑定。"""
    return type("_H", (), {
        "_remote_nsfw_verdict": _load_verdict_fn()["_remote_nsfw_verdict"],
        "_cfg": cfg_fn,
    })


def _Harness(mode):
    def cfg(self, key, default):
        if key != "gallery.nsfw.remote_mode":
            return default
        return default if self._mode is None else self._mode  # None=模拟未设置→走 default
    obj = _make_cls(cfg)()
    obj._mode = mode
    return obj


def check(title, cond, detail=""):
    if cond:
        print(f"  [OK] {title}")
    else:
        raise AssertionError(f"{title} {detail}")


def test_schema_default_local():
    """配置 schema 的 remote_mode 默认必须是 local，且 options 第一项是 local。"""
    schema = json.loads((ROOT / "_conf_schema.json").read_text(encoding="utf-8-sig"))
    nsfw = schema["gallery"]["items"]["nsfw"]["items"]
    rm = nsfw["remote_mode"]
    check("schema 默认 local", rm["default"] == "local", rm)
    check("options 含 local/auto", set(rm["options"]) == {"local", "auto"}, rm)
    check("说明标注实验性", "实验性" in rm["description"])
    check("hint 标明远程不可用回退本地", "回退本地" in rm["hint"], rm["hint"])
    check("hint 不再写卡待人工", "待人工复核" not in rm["hint"] or "不再卡待人工复核" in rm["hint"], rm["hint"])


def test_verdict_default_local():
    """默认配置（不传 remote_mode）时，即使 history 有 nsfw 结论也返回 None。"""
    # mode=None 模拟用户从未设置该项 → _cfg 返回 default（应为 local）
    h = _Harness(None)
    hist = {"nsfw": {"available": True, "level": "nsfw", "action": "block", "score": 0.9}}
    check("默认 local 时忽略远程结论", h._remote_nsfw_verdict(hist) is None)
    check("非 dict history 返回 None", h._remote_nsfw_verdict(None) is None)


def test_verdict_modes():
    """显式 local/auto 的行为。"""
    hist = {"nsfw": {"available": True, "level": "nsfw", "action": "block", "score": 0.9}}
    h_local = _Harness("local")
    check("显式 local 忽略远程", h_local._remote_nsfw_verdict(hist) is None)
    h_auto = _Harness("auto")
    check("auto 且有结论时使用远程", h_auto._remote_nsfw_verdict(hist) == hist["nsfw"])
    hist_none = {"nsfw": {"available": False}}
    check("auto 但结论不可用时回退", h_auto._remote_nsfw_verdict(hist_none) is None)
    check("auto 但没有 nsfw 字段时回退", h_auto._remote_nsfw_verdict({}) is None)


def test_db_columns_default_null():
    """归档新增的 5 列默认 NULL：local 模式下不写远程字段也不影响现有查询。"""
    import sqlite3
    src = (ROOT / "image_store.py").read_text(encoding="utf-8-sig")
    check("有 ALTER TABLE 迁移循环", "ALTER TABLE images ADD COLUMN" in src)
    for col in ("nsfw_remote_level", "nsfw_remote_score", "diverge", "review_status", "review_auto"):
        check(f"{col} 列定义在迁移清单", f'("{col}"' in src, col)
    # INSERT 语句列数与占位符数一致（核心路径，写错就归档失败）
    check("INSERT 含 5 个远程列", "nsfw_remote_level, nsfw_remote_score, diverge, review_status, review_auto" in src)


def test_no_pending_branch():
    """源码守卫：auto 远程不可用不再走 elif remote_expected 卡待人工的分支。"""
    src = (ROOT / "image_store.py").read_text(encoding="utf-8-sig")
    check("不存在 auto 卡待人工分支", "elif remote_expected:" not in src)
    check("保留 remote_expected 参数兼容调用", "remote_expected: bool = False" in src)


def test_archive_auto_fallback_local():
    """归档层：auto 远程没结论时按本地分自动裁决；远程有 review 结论仍卡人工。"""
    import tempfile

    from image_store import SRC_GEN, ImageStore

    tmp = Path(tempfile.mkdtemp())
    st = ImageStore(tmp, cfg={"enabled": True, "nsfw": {"enabled": True, "threshold": 0.5}})

    def _png(name, color):
        # 归档只按内容寻址读字节，不解析图像；写固定头+色值即可，免依赖 Pillow
        p = tmp / name
        p.write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(color) * 64)
        return str(p)

    def _last():
        conn = st._conn_get()
        return conn.execute(
            "SELECT review_status, review_auto, review_level FROM images ORDER BY rowid DESC LIMIT 1"
        ).fetchone()

    st.archive_image(_png("auto_nsfw.png", (200, 30, 60)), source=SRC_GEN,
                     nsfw_pre=(True, 0.9, True), remote_expected=True)
    r = _last()
    check("auto 无远程：本地 NSFW → review_status=2", r and r[0] == 2, r)
    check("auto 无远程：review_auto=1", r and r[1] == 1, r)
    check("auto 无远程：review_level=explicit", r and r[2] == "explicit", r)

    st.archive_image(_png("auto_safe.png", (30, 200, 90)), source=SRC_GEN,
                     nsfw_pre=(False, 0.1, True), remote_expected=True)
    r = _last()
    check("auto 无远程：本地安全 → review_status=1", r and r[0] == 1, r)
    check("auto 无远程：review_level=safe", r and r[2] == "safe", r)

    st.archive_image(_png("remote_review.png", (30, 90, 200)), source=SRC_GEN,
                     nsfw_pre=(False, 0.1, True), remote_expected=True,
                     remote_nsfw={"available": True, "level": "review", "action": "review", "score": 0.5})
    r = _last()
    check("远程 review 仍待人工 review_status=0", r and r[0] == 0, r)
    check("远程 review 不自动裁决", r and r[1] == 0, r)


if __name__ == "__main__":
    test_schema_default_local()
    test_verdict_default_local()
    test_verdict_modes()
    test_no_pending_branch()
    test_archive_auto_fallback_local()
    test_db_columns_default_null()
    print("RESULT: nsfw_remote_mode OK")
