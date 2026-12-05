# -*- coding: utf-8 -*-
"""LoRA 全局停用开关（v8.16.0）的纯函数与接线守卫。

场景：库条目 enabled=False 时，工作流 loras_text 关联、内置 LoraLoader 节点、
原话命中、指令/LLM 传参都不能加载它。四个纯函数在 main.py 顶层，本地 import 不了
astrbot 运行时，沿用本仓库做法：用 AST 抠出定义单独 exec。

跑法：python tests/test_lora_global_enabled.py
"""
import ast
import json
import re
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN_SRC = (ROOT / "main.py").read_text(encoding="utf-8-sig")
TREE = ast.parse(MAIN_SRC)

WANT = {
    "_lora_name_key", "_lora_is_enabled",
    "_disabled_lora_names", "_disabled_builtin_lora_nodes",
}
NS: dict = {"re": re}
for _node in TREE.body:
    if isinstance(_node, ast.Assign) and any(
        isinstance(t, ast.Name) and t.id == "_LORA_FILE_SUFFIX_RE" for t in _node.targets
    ):
        exec(textwrap.dedent(ast.get_source_segment(MAIN_SRC, _node) or ""), NS)  # noqa: S102
for _node in TREE.body:
    if isinstance(_node, ast.FunctionDef) and _node.name in WANT:
        exec(textwrap.dedent(ast.get_source_segment(MAIN_SRC, _node) or ""), NS)  # noqa: S102
assert not (WANT - set(NS)), f"没摘到这些函数: {WANT - set(NS)}"

_lora_name_key = NS["_lora_name_key"]
_lora_is_enabled = NS["_lora_is_enabled"]
_disabled_lora_names = NS["_disabled_lora_names"]
_disabled_builtin_lora_nodes = NS["_disabled_builtin_lora_nodes"]


def test_enable_flag_semantics():
    """旧配置缺字段 = 启用；显式 0/false/关 = 停用。"""
    assert _lora_is_enabled({}) is True
    assert _lora_is_enabled({"enabled": None}) is True
    assert _lora_is_enabled({"enabled": True}) is True
    for off in (False, 0, "0", "false", "FALSE", "off", "关", "禁用"):
        assert _lora_is_enabled({"enabled": off}) is False, off
    assert _lora_is_enabled(None) is True
    print("PASS 旧配置缺字段默认启用，显式关闭值统一识别")


def test_name_key_and_disabled_names():
    assert _lora_name_key(" Detail_v2.SAFETENSORS ") == "detail_v2"
    assert _lora_name_key("清宵") == "清宵"
    assert _lora_name_key(None) == ""

    lib = [
        # _lora_library() 的归一形态（本测试直接模拟它的输出）
        {"name": "细节增强", "model_name": "detail_v2.safetensors",
         "enabled": False, "keywords_list": ["detail", "高清"],
         "aliases": ["细节增强", "detail", "高清"]},
        {"name": "清宵", "model_name": "qingxiao.safetensors",
         "enabled": True, "keywords_list": ["qx"], "aliases": ["清宵", "qx"]},
    ]
    off = _disabled_lora_names(lib)
    for token in ("细节增强", "detail_v2.safetensors", "detail_v2", "detail", "高清"):
        assert token in off, token
    for token in ("清宵", "qingxiao.safetensors", "qx"):
        assert token not in off, token
    assert _disabled_lora_names([]) == set()
    print("PASS 停用名单含名称/文件名/别名，且不误伤启用项")


def test_builtin_node_matching():
    off = _disabled_lora_names([
        {"name": "细节增强", "model_name": "detail_v2.safetensors", "enabled": False,
         "keywords_list": [], "aliases": ["细节增强"]},
    ])
    builtin = [
        {"node": "10", "name": "detail_v2.safetensors"},   # 工作流节点写文件名
        {"node": "11", "name": "细节增强"},                  # 写库名
        {"node": "12", "name": "qingxiao.safetensors"},    # 启用项，不能删
    ]
    assert _disabled_builtin_lora_nodes(builtin, off) == ["10", "11"]
    assert _disabled_builtin_lora_nodes(builtin, set()) == []
    assert _disabled_builtin_lora_nodes([None, {"node": "", "name": "细节增强"}], off) == []
    print("PASS 内置 LoRA 只删停用项，空名单/脏数据不误删")


def test_draw_path_wiring():
    """静态守卫：停用名单必须在合并/触发词/内置节点三处都接线。"""
    src = MAIN_SRC
    assert "v8.16.0" in src, "缺少版本标记"
    assert "_off_all = _disabled_lora_names(self._lora_library())" in src
    assert "disabled_loras = sorted(_off_all)" in src
    assert "enabled\": bool(l.get(\"enabled\", True)) and _lora_is_enabled(lib_l)" in src
    assert "if not _lora_is_enabled(l):\n                continue" in src, "原话匹配未滤停用项"
    assert "_off_builtin = _disabled_builtin_lora_nodes(" in src
    assert "workflow_builder._bypass_and_delete(prompt, _off_builtin)" in src
    assert "if not _lora_is_enabled(l):\n                return False" in src, "LLM 查库未滤停用项"
    # 停用名单要在角色触发词链路之前构造（_do_draw 开头），否则日志说停用了、提示词还在
    draw_at = src.index("    async def _do_draw(")
    stop_at = src.index("disabled_loras = sorted(_off_all)", draw_at)
    merge_at = src.index("active_map = _merge_active_loras(", draw_at)
    assert stop_at < merge_at, "停用名单构造晚于启用合并"
    print("PASS 出图链路：名单构造 → 合并排除 → 触发词 → 内置节点真删")


def test_schema_and_frontend():
    schema = json.loads((ROOT / "_conf_schema.json").read_text(encoding="utf-8-sig"))
    fld = schema["loras"]["templates"]["default"]["items"]["enabled"]
    assert fld["type"] == "bool" and fld["default"] is True, fld

    view = (ROOT / "webui-src/src/views/LorasView.vue").read_text(encoding="utf-8")
    for needle in (
        "批量管理", "全选当前筛选", "批量启用", "批量停用",
        "async function batchSetEnabled(", "await apiPost(\"config\", { config: { loras: loras.value } })",
        "enabled: l.enabled !== false,", ">已停用<",
    ):
        assert needle in view, f"LoRA 页缺少批量开关元素: {needle}"
    picker = (ROOT / "webui-src/src/components/studio/LoraPicker.vue").read_text(encoding="utf-8")
    assert "if (l.enabled === false) return false;" in picker, "工作台仍列出停用的 LoRA"
    studio = (ROOT / "studio_api.py").read_text(encoding="utf-8-sig")
    assert "and bool(l.get(\"enabled\", True))" in studio, "工作台可用名单未滤停用项"
    print("PASS schema + LoRA 页批量 UI + 工作台过滤")


if __name__ == "__main__":
    test_enable_flag_semantics()
    test_name_key_and_disabled_names()
    test_builtin_node_matching()
    test_draw_path_wiring()
    test_schema_and_frontend()
    print("LoRA 全局停用全部通过")
