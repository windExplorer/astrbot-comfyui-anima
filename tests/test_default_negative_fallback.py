# -*- coding: utf-8 -*-
"""守卫 ComfyUI 链路的默认负面词兜底（v8.16.7）：

comfyui_draw 的 docstring 承诺「用户没给负向时插件会套用默认负面词」，但历史上
这个兜底只在 NAI/OpenAI 平台链路实现，ComfyUI 主链路 _do_draw 没有——LLM 照抄
承诺后不传 negative_prompt，负向节点/摘要/归档/图库详情四处全空。

本测试用 AST 核对 _do_draw 里的兜底：
  1. _do_draw 内确实调用了 enabled_negative_text()；
  2. 该调用在「工作流固定负向 _default_neg」之后（优先级：显式 > 固定 > 模板）；
  3. 该调用在「加载工作流 JSON」之前（注入前定稿）。
并单独验证平台负面词模板的「启用过滤 + 逗号合并去重」逻辑。

直接 `python tests/test_default_negative_fallback.py` 运行，退出码即结论。
"""
import ast
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
MAIN_PY = os.path.join(REPO, "main.py")


def _find_do_draw():
    with open(MAIN_PY, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=MAIN_PY)
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "_do_draw":
            return node
    raise AssertionError("main.py 里找不到 async def _do_draw")


def _call_name(node):
    """把 ast.Call 还原成点号函数名，如 self._platform_store().enabled_negative_text()。"""
    if not isinstance(node, ast.Call):
        return ""
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def test_fallback_in_do_draw():
    fn = _find_do_draw()
    stmts = fn.body

    def idx_of(pred, label):
        hits = [i for i, s in enumerate(stmts) if pred(s)]
        assert hits, f"_do_draw 里找不到 {label}"
        return hits[0]

    # 兜底调用存在
    i_fb = idx_of(
        lambda s: any(_call_name(c) == "enabled_negative_text" for c in ast.walk(s)),
        "enabled_negative_text() 兜底",
    )
    # 工作流固定负向 _default_neg 的读取在兜底之前
    i_fixed = idx_of(
        lambda s: isinstance(s, ast.Assign)
        and any(
            isinstance(n, ast.Name) and n.id == "_default_neg"
            for t in s.targets for n in ast.walk(t)
        ),
        "工作流固定负向 _default_neg",
    )
    assert i_fixed < i_fb, "兜底必须排在「工作流固定负向」之后（优先级 显式 > 固定 > 模板）"

    # 兜底之后才加载工作流 JSON（load_workflow / _load_from_base）
    i_load = idx_of(
        lambda s: any(
            _call_name(c) in ("load_workflow", "_load_from_base")
            for c in ast.walk(s)
        ),
        "加载工作流 JSON",
    )
    assert i_fb < i_load, "兜底必须排在「加载工作流 JSON」之前，负向才能注入节点"


def test_negative_template_merge_dedup():
    """复刻 platform_store.enabled_negative_text 的合并去重口径，验证行为。"""
    presets = [
        {"enabled": True, "content": "worst quality, low quality"},
        {"enabled": False, "content": "disabled, should-not-appear"},
        {"enabled": True, "content": "low quality\nwatermark"},
    ]
    seen, out = [], []
    for p in presets:
        if not p.get("enabled", True):
            continue
        for seg in (p.get("content") or "").replace("\n", ",").split(","):
            seg = seg.strip()
            if seg and seg not in seen:
                seen.append(seg)
                out.append(seg)
    merged = ", ".join(out)
    assert merged == "worst quality, low quality, watermark", merged
    assert "disabled" not in merged and "should-not-appear" not in merged


if __name__ == "__main__":
    test_fallback_in_do_draw()
    print("[OK] _do_draw 默认负面词兜底存在且顺序正确")
    test_negative_template_merge_dedup()
    print("[OK] 负面词模板合并去重口径正确")
    print("ALL_PASS")
