"""群聊出图：图片消息 @ 触发者 + 抑制重复的 AI 收尾回复（v7.7.47）。

覆盖：
  ① `_maybe_at_prefix`：群聊加 `At`（链首）、私聊不加、配置关不加、已有 At 不重复、
     取不到用户 id 不加、At 组件不可用（旧版 AstrBot）原样返回；
  ② `_mark_draw_sent`：只按 session 打标；
  ③ `_suppress_draw_reply`：三个条件（画图 run + **本轮图已发出** + 本次无工具调用）同时成立才
     清空收尾文本（含流式 result_chain）；配置关、非画图 run、图未发出、带工具调用都放行；
  ④ `_fallback_caption`：AI 没填 caption 时的默认配文（内置默认 / 多句随机 / 留空不加）。

跑法：python tests/test_at_and_suppress.py
"""

import ast
import asyncio
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class _Log:
    def info(self, *a, **k):
        pass

    def warning(self, *a, **k):
        pass

    def debug(self, *a, **k):
        pass

    def exception(self, *a, **k):
        pass


class _FakeAt:
    def __init__(self, qq="", name=""):
        self.qq = str(qq)
        self.name = name


class _FakeFilter:
    """假 filter：on_llm_response 装饰器原样返回函数。"""

    def on_llm_response(self):
        return lambda fn: fn


def _source() -> str:
    return (ROOT / "main.py").read_text(encoding="utf-8-sig")


def _load_methods(names: tuple[str, ...], ns_extra: dict | None = None) -> dict:
    src = _source()
    tree = ast.parse(src)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ComfyUIDrawPlugin")
    ns = {"logger": _Log(), "At": _FakeAt, "filter": _FakeFilter(),
          "time": __import__("time"), "random": __import__("random"),
          "AstrMessageEvent": object}
    if ns_extra:
        ns.update(ns_extra)
    out: dict = {}
    for node in cls.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            exec(compile(ast.get_source_segment(src, node), "<x>", "exec"), ns)  # noqa: S102
            out[node.name] = ns[node.name]
    return out


class _Ev:
    def __init__(self, group: str = "", uid: str = "12345", sid: str = "s1"):
        self.group = group
        self.uid = uid
        self.session_id = sid

    def get_sender_id(self):
        return self.uid


# ------------------------------------------------- ① 图片消息 @ 触发者
def test_at_prefix():
    members = _load_methods(("_maybe_at_prefix",))

    class S:
        group = True          # 群聊
        cfg = {"at_user": True}

        def _cfg_image_caption(self):
            return self.cfg

        def _is_private_event(self, event):
            return not self.group

        def _maybe_at_prefix(self, event, comps):
            return members["_maybe_at_prefix"](self, event, comps)

    s = S()
    ev = _Ev(group="g1")

    got = s._maybe_at_prefix(ev, ["img"])
    assert len(got) == 2 and isinstance(got[0], _FakeAt) and got[0].qq == "12345", got
    assert got[1] == "img"

    # 已有 At 不重复加
    got = s._maybe_at_prefix(ev, [_FakeAt(qq="1"), "img"])
    assert sum(isinstance(c, _FakeAt) for c in got) == 1, got

    # 私聊不加
    s.group = False
    got = s._maybe_at_prefix(_Ev(group=""), ["img"])
    assert got == ["img"], got
    s.group = True

    # 配置关闭不加
    s.cfg = {"at_user": False}
    assert s._maybe_at_prefix(ev, ["img"]) == ["img"]
    s.cfg = {"at_user": True}

    # 取不到用户 id 不加
    assert s._maybe_at_prefix(_Ev(group="g1", uid=""), ["img"]) == ["img"]

    # 旧版 AstrBot（At 不可用）原样返回
    members2 = _load_methods(("_maybe_at_prefix",), {"At": None})
    got = members2["_maybe_at_prefix"](s, ev, ["img"])
    assert got == ["img"], got
    print("== 图片消息 @（群聊加/私聊不加/配置关/不重复/无 uid/组件不可用） OK")


# ------------------------------------- ②③ 打标 + 抑制重复收尾回复
def _load_suppress():
    g_sessions: dict = {}
    g_sent: dict = {}
    # v7.7.57 起 `_suppress_draw_reply` 还要校验标记新鲜度，用到模块级常量
    # `_DRAW_SENT_FRESH_SEC`。此前测试没把它放进命名空间 → 方法内抛 NameError，
    # 被自身的 except 吞掉后静默「放行原文」，断言失效（看起来像功能坏了）。
    # 从 main.py 原样取值，避免测试再写死第二份。
    import re as _re
    _m = _re.search(r"^_DRAW_SENT_FRESH_SEC\s*=\s*([0-9.]+)", _source(), _re.M)
    members = _load_methods(
        ("_suppress_draw_reply", "_mark_draw_sent"),
        {"g_draw_agent_sessions": g_sessions, "g_draw_sent": g_sent,
         "_DRAW_SENT_FRESH_SEC": float(_m.group(1)) if _m else 300.0},
    )
    return members, g_sessions, g_sent


class _Resp:
    def __init__(self, text="给你画好啦～", tools=None):
        self.completion_text = text
        self.tools_call_name = list(tools or [])


def test_suppress_reply():
    members, g_sessions, g_sent = _load_suppress()

    class S:
        cfg = {"suppress_reply": True}

        def _cfg_image_caption(self):
            return self.cfg

        def _mark_draw_sent(self, event):
            return members["_mark_draw_sent"](self, event)

        async def _suppress_draw_reply(self, event, response=None):
            return await members["_suppress_draw_reply"](self, event, response)

    s = S()
    ev = _Ev(sid="s1")

    async def run():
        # 图已发出 + 画图 run + 无工具调用 → 清空（v7.7.48 起不再要求"有配文"）
        g_sessions.clear()
        g_sent.clear()
        g_sessions["s1"] = "model"
        s._mark_draw_sent(ev)
        assert "s1" in g_sent
        r = _Resp("给你画好啦～")
        await s._suppress_draw_reply(ev, r)
        assert r.completion_text == "", "图已发出 + 画图 run + 无工具调用 → 应清空收尾文本"

        # 流式：result_chain 也要清（否则照样发得出去）
        r = _Resp("画好啦")
        r.result_chain = ["x"]
        await s._suppress_draw_reply(ev, r)
        assert r.completion_text == "" and r.result_chain is None

        # 带工具调用（画图请求本身）→ 不动
        r = _Resp("正在画", tools=["comfyui_draw"])
        await s._suppress_draw_reply(ev, r)
        assert r.completion_text == "正在画"

        # 本轮图没发出去（被 NSFW 拦 / 失败）→ 保留 AI 回复
        g_sent.clear()
        r = _Resp("说明一下")
        await s._suppress_draw_reply(ev, r)
        assert r.completion_text == "说明一下"

        # 不是画图 run（普通对话）→ 不动
        g_sent["s1"] = 1.0
        g_sessions.clear()
        r = _Resp("普通回复")
        await s._suppress_draw_reply(ev, r)
        assert r.completion_text == "普通回复"

        # 配置关闭 → 不动
        g_sessions["s1"] = "model"
        s.cfg = {"suppress_reply": False}
        r = _Resp("关了就照说")
        await s._suppress_draw_reply(ev, r)
        assert r.completion_text == "关了就照说"
        s.cfg = {"suppress_reply": True}

        # 空文本 / response 缺失 → 不炸
        await s._suppress_draw_reply(ev, None)
        r = _Resp("")
        await s._suppress_draw_reply(ev, r)
        assert r.completion_text == ""

    asyncio.run(run())
    print("== 抑制重复收尾回复（图已发/流式清理/带工具/图未发/非画图run/配置关闭） OK")


def test_fallback_caption():
    """AI 没填 caption 时的默认配文（v7.7.48）。"""
    fn = _load_methods(("_fallback_caption",),
                       {"_DEFAULT_FALLBACK_CAPTION": "给你画好啦～"})["_fallback_caption"]

    class S:
        cfg = {}

        def _cfg_image_caption(self):
            return self.cfg

    s = S()

    # 配置缺项 → 用内置默认
    text, src = fn(s)
    assert text == "给你画好啦～" and src == "默认配文", (text, src)

    # 多句随机挑一
    s.cfg = {"fallback_caption": "画好啦～|出图咯～|看看喜不喜欢"}
    got = set()
    for _ in range(30):
        t, _s = fn(s)
        assert t in ("画好啦～", "出图咯～", "看看喜不喜欢")
        got.add(t)
    assert got, "至少取到一句"
    s.cfg = {"fallback_caption": "只有一句"}
    assert fn(s) == ("只有一句", "默认配文")

    # 留空 → 不加配文
    s.cfg = {"fallback_caption": ""}
    assert fn(s) == ("", "")
    print("== 默认配文兜底（内置默认/多句随机/留空不加） OK")


def test_draw_report_plan():
    """v8.16.3：文件信息开关打开后必须真的输出（并入图片或单独一条）。"""
    fn = _load_methods(("_draw_report_plan",))["_draw_report_plan"]

    class S:
        def __init__(self, show, cap):
            self.show = show
            self.cap = cap

        def _cfg(self, key, default=None):
            return self.show if key == "show_draw_report" else default

        def _cfg_image_caption(self):
            return self.cap

        def _draw_report_text(self, *a):
            return "文件信息文本"

    def plan(show, cap):
        return fn(S(show, cap), "x", 1, 1, 0)

    assert plan(False, {"enabled": True, "merge_draw_report": True}) == ("", "")
    assert plan(True, {"enabled": True, "merge_draw_report": True}) == ("文件信息文本", "")
    assert plan(True, {"enabled": True, "merge_draw_report": False}) == ("", "文件信息文本")
    assert plan(True, {"enabled": False, "merge_draw_report": True}) == ("", "文件信息文本")

    src = _source()
    assert src.count("_draw_report_plan(") >= 3, "ComfyUI 与平台链路都要接线"
    assert "not _standalone_rpt" in src, "结果卡必须给已输出的文件信息让位"
    print("== 出图文件信息开关（开必输出 / 并入或单独 / 卡片让位） OK")


def test_draw_report_text_fields():
    """v8.16.4：报告补上格式与放大倍率，去掉「已保存/落盘」措辞。"""
    class _FakeIm:
        def __init__(self, w, h):
            self.width, self.height = w, h

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class _FakePIL:
        out = (3328, 4864)

        @staticmethod
        def open(p):
            return _FakeIm(*_FakePIL.out)

    class _Random:
        @staticmethod
        def choice(seq):
            return seq[0]

    hint = ["出图完成：{wh}、{fmt}、{size}，放大 {scale}，耗时 {cost} 秒，时间 {ftime}"]
    fn = _load_methods(("_draw_report_text",), {
        "os": os, "_PILImage": _FakePIL,
        "_DRAW_DONE_HINTS": hint, "random": _Random,
    })["_draw_report_text"]

    class S:
        def _file_format_note(self, p):
            return Path(p).suffix.lstrip(".")

    s = S()
    now = __import__("time").time()
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "x.webp"
        p.write_bytes(b"fake")
        text = fn(s, str(p), 1664, 2432, now - 43.2)
        assert "3328×4864" in text and "WEBP" in text, text
        assert "放大 2.0×" in text, text
        assert "已保存" not in text and "落盘" not in text, text

        _FakePIL.out = (1664, 2432)
        text2 = fn(s, str(p), 1664, 2432, now)
        assert "放大 1.0×" in text2, text2

    src = _source()
    m = re.search(r"_DRAW_DONE_HINTS = \[(.*?)\]", src, re.S)
    assert m, "找不到 _DRAW_DONE_HINTS"
    for bad in ("已保存", "落盘于", "保存于"):
        assert bad not in m.group(1), f"报告文案不应再出现 {bad}"
    print("== 文件信息文案（格式 / 放大倍率 / 中性措辞） OK")


if __name__ == "__main__":
    test_at_prefix()
    test_suppress_reply()
    test_fallback_caption()
    test_draw_report_plan()
    test_draw_report_text_fields()
    print("群聊出图：@ 触发者 + 抑制重复回复 + 默认配文 + 文件信息 全部通过")
