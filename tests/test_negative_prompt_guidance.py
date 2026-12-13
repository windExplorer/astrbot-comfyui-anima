# -*- coding: utf-8 -*-
"""守卫 LLM 提示词里「负面提示词必须主动写」的口径（v8.16.9）：

历史上 comfyui_draw / comfyui_img2img 的 docstring 把 negative_prompt 说成
「可选，不填则留空」，正文还写「插件会照常套用默认负面词，你不用管」——
LLM 照抄后每次都不写负向词。v8.16.9 改为「默认要写、按底模风格给负向词」，
并清掉所有「插件代劳」暗示。本测试用 AST 抽取两个工具 docstring + 直接读
SKILL.md，防止误改回旧口径。

直接 `python tests/test_negative_prompt_guidance.py` 运行，退出码即结论。
"""
import ast
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
MAIN_PY = os.path.join(REPO, "main.py")
SKILL_MD = os.path.join(REPO, "skills", "comfyui-draw", "SKILL.md")

# 这些「负面词插件代劳」的旧口径不应再出现在工具 docstring / SKILL 里。
# 注意：「你不用管」「插件已做兜底」在别处有合法用途（参考图路径 / 多人畸形词自动并入），
# 故不放进全局黑名单，只针对负面词专属的误导说法。
BAD_PHRASES = [
    "插件会照常套用",
    "负向未传时 NAI 会自动套用",
    "negative_prompt，可选",
]
# 必须出现的正面要求
GOOD_PHRASES = [
    "负面提示词必须主动写",
    "默认要写",
]


def _tool_docstrings():
    with open(MAIN_PY, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=MAIN_PY)
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node) or ""
            if node.name in ("llm_draw", "llm_img2img"):
                out[node.name] = doc
    return out


def _check_text(label, text):
    low = text
    for bad in BAD_PHRASES:
        assert bad not in low, f"{label} 仍含旧口径「{bad}」"
    assert "负面提示词必须主动写" in low, f"{label} 缺「负面提示词必须主动写」要求"


def test_tool_docstrings():
    docs = _tool_docstrings()
    assert "llm_draw" in docs, "找不到 comfyui_draw 实现（llm_draw）"
    assert "llm_img2img" in docs, "找不到 comfyui_img2img 实现（llm_img2img）"
    _check_text("comfyui_draw docstring", docs["llm_draw"])
    _check_text("comfyui_img2img docstring", docs["llm_img2img"])
    # 参数行不再说「可选，不填则留空」
    for name, doc in docs.items():
        for line in doc.splitlines():
            if "negative_prompt(string):" in line:
                assert "可选" not in line, f"{name} 的 negative_prompt 参数行仍写「可选」: {line.strip()}"


def test_skill_md():
    with open(SKILL_MD, encoding="utf-8") as f:
        text = f.read()
    assert "负面提示词必须主动写" in text, "SKILL.md 缺「负面提示词必须主动写」要求"
    for bad in BAD_PHRASES:
        assert bad not in text, f"SKILL.md 仍含旧口径「{bad}」"


if __name__ == "__main__":
    test_tool_docstrings()
    print("[OK] comfyui_draw / comfyui_img2img docstring 口径正确")
    test_skill_md()
    print("[OK] SKILL.md 口径正确")
    print("ALL_PASS")
