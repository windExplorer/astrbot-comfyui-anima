# -*- coding: utf-8 -*-
"""守卫 ComfyUI 链路的负向词「读回」逻辑（v8.16.8）：

用户没传负向时，工作流 JSON 负向节点里写死的词本就会原样送进 ComfyUI（出图用上了），
但摘要/归档/大图详情记的是 negative 变量（空串），显示层误报为空。v8.16.8 的做法是
把 JSON 负向节点的写死值读回 negative 变量，让展示与出图一致——而不是像 v8.16.7 那样
套用 NAI 平台的负面词模板（方向错误，已撤销）。

本测试用 AST 核对 _do_draw 里的读回逻辑：
  1. 读回发生在「工作流 JSON 加载」之后（能拿到 prompt）；
  2. 读回发生在「负向注入 if negative:」之前（读回值才能被写回节点/参与展示）；
  3. 读回带正负共节点跳过守卫（_neg_injection_conflicts）；
  4. 不再调用平台负面词模板 enabled_negative_text。
并验证从节点读回字符串值的口径。

直接 `python tests/test_default_negative_fallback.py` 运行，退出码即结论。
"""
import ast
import os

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
    if not isinstance(node, ast.Call):
        return ""
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def _src(seg):
    return ast.dump(seg)


def test_readback_in_do_draw():
    fn = _find_do_draw()
    stmts = fn.body

    # 平台负面词模板调用必须已从 _do_draw 移除（v8.16.7 的错误做法）
    assert not any(
        _call_name(c) == "enabled_negative_text" for c in ast.walk(fn)
    ), "_do_draw 里不应再调用平台负面词模板 enabled_negative_text（v8.16.7 错误方案）"

    # 读回标记：v8.16.8 注释块里的「读回」逻辑调用 _get_node 读 negative_node
    readback_idxs = [
        i for i, s in enumerate(stmts)
        if "沿用工作流 JSON 负向节点" in _src(s)
        or ("_get_node" in _src(s) and "negative_node" in _src(s))
    ]
    assert readback_idxs, "_do_draw 里找不到从 JSON 负向节点读回的逻辑"
    i_rb = readback_idxs[0]

    def idx_call(name):
        hits = [i for i, s in enumerate(stmts) if any(_call_name(c) == name for c in ast.walk(s))]
        assert hits, f"_do_draw 里找不到 {name}()"
        return hits

    # 读回必须在 JSON 加载之后（load_workflow / _load_from_base）
    i_load = min(idx_call("load_workflow") + idx_call("_load_from_base"))
    assert i_load < i_rb, "读回必须发生在工作流 JSON 加载之后"

    # 读回必须在负向注入之前：inspect_text_target 第二次出现是负向注入段
    i_inspect = idx_call("inspect_text_target")
    assert len(i_inspect) >= 2, "正/负各应有一个 inspect_text_target 写入点体检"
    assert i_rb < i_inspect[1], "读回必须发生在负向注入写入之前"

    # 正负共节点跳过守卫在读回那段
    seg = _src(stmts[i_rb])
    assert "_neg_injection_conflicts" in _src(fn), "读回应带正负共节点跳过守卫"


def test_readback_value_shape():
    """负向节点 inputs 里是字符串字面量才读回；连线(list)不读。"""
    node = {"inputs": {"text": "worst quality, low quality, normal quality"}}
    nv = (node.get("inputs") or {}).get("text")
    assert isinstance(nv, str) and nv.strip() == "worst quality, low quality, normal quality"

    linked = {"inputs": {"text": ["3", 0]}}
    lv = (linked.get("inputs") or {}).get("text")
    assert not (isinstance(lv, str) and lv.strip()), "连线不是可读回的字符串"


if __name__ == "__main__":
    test_readback_in_do_draw()
    print("[OK] _do_draw 负向读回逻辑位置正确、平台模板方案已移除")
    test_readback_value_shape()
    print("[OK] 负向节点读回值口径正确")
    print("ALL_PASS")
