# -*- coding: utf-8 -*-
"""v7.0.0 基础工作流体系回归测试：解析器 / 存储 / 运行时节点手术。

直接 `python tests/test_workflow_v7.py` 运行，退出码即结论。
依赖 tests/ 同级的真实工作流样例（仓库 logs/ 下不属于测试资产，这里自带精简样例）。
"""
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)


def _load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


wb = _load_mod("wb_v7", os.path.join(REPO, "workflow_builder.py"))
from workflow_parser import PARSER_VERSION, parse_workflow  # noqa: E402
from workflow_store import WorkflowStore  # noqa: E402

# ------------------------------------------------------------------ #
# 精简样例（API 格式）
# ------------------------------------------------------------------ #
WF_STD = {  # 标准单阶段：CLIPTextEncode + 内置放大链 + 清理节点（结构同 mmh1.6_turbo）
    "9": {"class_type": "UNETLoader", "inputs": {"unet_name": "m.safetensors"}},
    "13": {"class_type": "LoraLoaderModelOnly",
           "inputs": {"lora_name": "Turbo-ANIMA-v2.9.safetensors", "strength_model": 1, "model": ["9", 0]}},
    "1": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen.safetensors", "type": "qwen_image"}},
    "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "pos", "clip": ["1", 0]}},
    "4": {"class_type": "CLIPTextEncode", "inputs": {"text": "neg", "clip": ["1", 0]}},
    "5": {"class_type": "EmptyLatentImage", "inputs": {"width": 816, "height": 1216, "batch_size": 1}},
    "6": {"class_type": "KSampler", "inputs": {
        "seed": 1, "steps": 10, "cfg": 1, "sampler_name": "euler", "scheduler": "simple",
        "denoise": 1, "model": ["13", 0], "positive": ["3", 0], "negative": ["4", 0],
        "latent_image": ["5", 0]}},
    "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["2", 0]}},
    "2": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_vae.safetensors"}},
    "11": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["12", 0], "image": ["7", 0]}},
    "12": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": "4x-ClearRealityV1.pth"}},
    "10": {"class_type": "easy cleanGpuUsed", "inputs": {"anything": ["11", 0]}},
    "8": {"class_type": "SaveImageExtended", "inputs": {
        "filename_prefix": "mmh", "images": ["10", 0], "output_ext": ".webp", "quality": 99}},
}

WF_MULTI_SAMPLER = {  # 双采样器 → 必须拒绝
    **WF_STD,
    "18": {"class_type": "KSampler", "inputs": {
        "seed": 2, "steps": 4, "cfg": 1, "sampler_name": "euler", "scheduler": "simple",
        "denoise": 1, "model": ["9", 0], "positive": ["3", 0], "negative": ["4", 0],
        "latent_image": ["5", 0]}},
}

WF_QWEN_SUBGRAPH = {  # 子图冒号 ID + 一体编码器（正/负同节点）
    "473": {"class_type": "SaveImageExtended", "inputs": {"filename_prefix": "q", "images": ["471:457", 0],
            "output_ext": ".webp", "quality": 99}},
    "471:451": {"class_type": "UNETLoader", "inputs": {"unet_name": "q.safetensors"}},
    "471:452": {"class_type": "TextEncodeQwenImage21",
                "inputs": {"prompt": "正", "negative_prompt": "", "resolution": 1024, "clip": ["471:453", 0]}},
    "471:453": {"class_type": "CLIPLoader", "inputs": {"clip_name": "q3.safetensors", "type": "qwen_image"}},
    "471:454": {"class_type": "VAELoader", "inputs": {"vae_name": "vae.safetensors"}},
    "471:456": {"class_type": "EmptyLatentImage", "inputs": {"width": 832, "height": 1216, "batch_size": 1}},
    "471:457": {"class_type": "VAEDecode", "inputs": {"samples": ["471:458", 0], "vae": ["471:454", 0]}},
    "471:458": {"class_type": "KSampler", "inputs": {
        "seed": 3, "steps": 25, "cfg": 1, "sampler_name": "euler", "scheduler": "simple", "denoise": 1,
        "model": ["471:451", 0], "positive": ["471:452", 0], "negative": ["471:452", 1],
        "latent_image": ["471:456", 0]}},
}

WF_NO_UPSCALE = {k: v for k, v in WF_QWEN_SUBGRAPH.items() if k != "473"} | {
    "473": {"class_type": "SaveImage", "inputs": {"filename_prefix": "q", "images": ["471:457", 0]}},
}

# v7.7.91：ComfyOrg Qwen-Image 2.1 Turbo 官方模板结构（CFGGuider + SamplerCustomAdvanced）
WF_CUSTOM_STACK = {
    "461": {"class_type": "SaveImageAdvanced",
            "inputs": {"filename_prefix": "q", "format": "png", "images": ["459:457", 0]}},
    "459:451": {"class_type": "UNETLoader",
                "inputs": {"unet_name": "qwen_image_2.1_turbo_int8.safetensors", "weight_dtype": "default"}},
    "459:452": {"class_type": "TextEncodeQwenImage21",
                "inputs": {"prompt": ["459:472", 0], "negative_prompt": "", "resolution": 1024,
                           "clip": ["459:453", 0]}},
    "459:453": {"class_type": "CLIPLoader",
                "inputs": {"clip_name": "qwen3vl_8b.safetensors", "type": "qwen_image"}},
    "459:454": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_vae.safetensors"}},
    "459:456": {"class_type": "EmptyLatentImage", "inputs": {"width": 704, "height": 1200, "batch_size": 1}},
    "459:457": {"class_type": "VAEDecode", "inputs": {"samples": ["459:486", 0], "vae": ["459:454", 0]}},
    "459:471": {"class_type": "TextGenerate",
                "inputs": {"prompt": "LLM 改写分支", "clip": ["459:473", 0],
                           "system_prompt": ["459:475", 0]}},
    "459:472": {"class_type": "PreviewAny", "inputs": {"source": ["459:474", 0]}},
    "459:473": {"class_type": "CLIPLoader", "inputs": {"clip_name": "pe.safetensors"}},
    "459:474": {"class_type": "ComfySwitchNode",
                "inputs": {"switch": False, "on_false": "静态提示词", "on_true": ["459:471", 0]}},
    "459:475": {"class_type": "PrimitiveStringMultiline", "inputs": {"value": "system"}},
    "459:484": {"class_type": "ManualSigmas", "inputs": {"sigmas": "1.0, 0.5, 0"}},
    "459:486": {"class_type": "SamplerCustomAdvanced",
                "inputs": {"noise": ["459:488", 0], "guider": ["459:489", 0], "sampler": ["459:487", 0],
                           "sigmas": ["459:484", 0], "latent_image": ["459:456", 0]}},
    "459:487": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
    "459:488": {"class_type": "RandomNoise", "inputs": {"noise_seed": 1076580714197350}},
    "459:489": {"class_type": "CFGGuider",
                "inputs": {"cfg": 1, "model": ["459:490", 0], "positive": ["459:452", 0],
                           "negative": ["459:452", 1]}},
    "459:490": {"class_type": "QwenImage21Cache", "inputs": {"model": ["459:451", 0]}},
}


def test_parse_std():
    roles, errs = parse_workflow(WF_STD)
    assert not errs, errs
    # v7.7.13：多了一个 default_text（工作流里的当前提示词，供「更多功能」表单预填）
    assert roles["positive"] == {"node": "3", "field": "text", "class_type": "CLIPTextEncode",
                                 "default_text": "pos"}
    assert roles["negative"]["node"] == "4" and roles["negative"]["field"] == "text"
    assert roles["negative"]["default_text"] == "neg"
    assert roles["latent"]["node"] == "5" and roles["latent"]["default_width"] == 816
    assert roles["save"]["node"] == "8" and roles["save"]["has_quality"] and roles["save"]["has_output_ext"]
    assert roles["upscale"]["loader"] == "12" and roles["upscale"]["apply"] == "11"
    assert roles["upscale"]["model_name"] == "4x-ClearRealityV1.pth"
    assert roles["cleanup_nodes"] == ["10"]
    assert roles["model_src"] == "9" and roles["lora_nodes"] == ["13"]
    assert roles["kind"] == "t2i"
    assert any(b["name"] == "Turbo-ANIMA-v2.9.safetensors" for b in roles["builtin_loras"])
    print("== 1. 标准工作流解析 OK")


def test_parse_reject_multi_sampler():
    roles, errs = parse_workflow(WF_MULTI_SAMPLER)
    assert errs and any("采样器" in e for e in errs), errs
    print("== 2. 双采样器拒绝 OK ->", errs[0][:40])


def test_parse_qwen_subgraph():
    roles, errs = parse_workflow(WF_QWEN_SUBGRAPH)
    assert not errs, errs
    assert roles["positive"] == {"node": "471:452", "field": "prompt",
                                 "class_type": "TextEncodeQwenImage21", "default_text": "正"}
    assert roles["negative"]["node"] == "471:452" and roles["negative"]["field"] == "negative_prompt"
    assert roles["model_src"] == "471:451" and roles["subgraph_ids"]
    print("== 3. 子图冒号 ID + 一体编码器解析 OK")


def test_import_same_name_different_file():
    """入库判定：同名同文件=覆盖更新；同名**不同文件**=新增去重（v7.7.15）。

    背景（线上反馈）：上传弹窗入库后不关闭、名称框还留着上一个文件的名字，
    于是第二次选另一个文件时被后端当成「同名」直接覆盖掉刚入库的那条。
    现在：① 换文件会刷新名称；② 后端只对「同名 + 同一文件」覆盖，撞名但不同文件就新增
    （名字去重成 `xxx (2)`），旧记录连同封面/底模关联都不会被冲掉。
    """
    tmp = Path(tempfile.mkdtemp())
    st = WorkflowStore(tmp)

    # ① 首次入库 A（文件 a.json）
    id_a, _, err = st.import_json("图生图", json.dumps(WF_QWEN_SUBGRAPH), "a.json")
    assert err is None and id_a and len(st.list_all()) == 1

    # ② 同名 + **同一文件名** → 覆盖更新（重复上传同一文件的新版本）
    id_a2, _, err, info = st.import_json_ex("图生图", json.dumps(WF_STD), "a.json")
    assert err is None and id_a2 == id_a and info["updated"] is True, info
    assert len(st.list_all()) == 1 and st.get(id_a)["file_name"] == "a.json"

    # ③ 同名但**另一个文件** → 新增（名字去重），旧记录不受影响
    id_b, _, err, info = st.import_json_ex("图生图", json.dumps(WF_QWEN_SUBGRAPH), "b.json")
    assert err is None and info["updated"] is False and info["renamed"] is True, info
    assert id_b != id_a and info["name"] == "图生图 (2)", info
    assert len(st.list_all()) == 2, st.list_all()
    assert st.get(id_a)["name"] == "图生图" and st.get(id_a)["file_name"] == "a.json"
    assert st.get(id_b)["file_name"] == "b.json" and st.get(id_b)["parse_ok"] is True

    # ④ 粘贴 JSON（没有文件名）+ 同名 → 仍按覆盖更新（保持原行为，否则粘贴没法更新已有条目）
    id_c, _, err, info = st.import_json_ex("图生图 (2)", json.dumps(WF_STD), "")
    assert err is None and id_c == id_b and info["updated"] is True, info
    assert len(st.list_all()) == 2

    # ⑤ 历史数据兼容：旧记录 file_name 为空 + 同名新上传 → 覆盖更新（不新增）
    id_d, _, err, _ = st.import_json_ex("老记录", json.dumps(WF_STD), "")
    assert err is None and id_d
    id_d2, _, err, info = st.import_json_ex("老记录", json.dumps(WF_QWEN_SUBGRAPH), "new.json")
    assert err is None and id_d2 == id_d and info["updated"] is True, info
    assert len(st.list_all()) == 3

    # ⑥ 兼容包装仍返回三元组（老调用方不破）
    _three = st.import_json("std2", json.dumps(WF_STD), "std2.json")
    assert isinstance(_three, tuple) and len(_three) == 3 and _three[2] is None, _three
    print("== 15. 入库判定（同名同文件=更新 / 同名不同文件=新增去重 / 粘贴·历史兼容） OK")


def test_store():
    tmp = Path(tempfile.mkdtemp())
    store = WorkflowStore(tmp)
    wf_id, roles, err = store.import_json("std", json.dumps(WF_STD), "std.json")
    assert err is None and wf_id and roles, err
    rec = store.get(wf_id)
    assert rec["parse_ok"] is True
    assert (tmp / "workflow_uploads" / rec["stored_file"]).exists()  # 文件关联
    # 同名覆盖
    wf_id2, _, err2 = store.import_json("std", json.dumps(WF_STD), "std.json")
    assert wf_id2 == wf_id and len(store.list_all()) == 1
    # 拒绝入库
    _, _, err3 = store.import_json("bad", json.dumps(WF_MULTI_SAMPLER), "bad.json")
    assert err3 and "采样器" in err3 and len(store.list_all()) == 1
    # 删除保护 + 删除
    assert "被以下出图工作流引用" in (store.delete(wf_id, referenced_names=["日常"]) or "")
    assert store.delete(wf_id) is None
    # 元数据更新
    wf_id3, _, _ = store.import_json("m", json.dumps(WF_QWEN_SUBGRAPH), "q.json")
    assert store.update_meta(wf_id3, {"civitai_url": "https://civitai.com/models/1", "image": "c.png"}) is None
    assert store.get(wf_id3)["civitai_url"] == "https://civitai.com/models/1"
    print("== 4. WorkflowStore 入库/文件关联/同名覆盖/拒绝/删除保护/元数据 OK")


def test_surgery():
    # 绕过内置放大链（标准链：保存←清理←放大←解码）
    p = json.loads(json.dumps(WF_STD))
    roles, _ = parse_workflow(p)
    up = roles["upscale"]
    assert wb.bypass_upscale(
        p, roles["save"]["node"], chain_nodes=up["chain_nodes"],
        image_source=up["image_source"], upscale_loader=up["loader"],
    )
    assert p["8"]["inputs"]["images"] == ["7", 0]
    assert "11" not in p and "12" not in p and "10" not in p
    # 注入放大链（无放大链工作流）
    p = json.loads(json.dumps(WF_NO_UPSCALE))
    roles, _ = parse_workflow(p)
    assert roles["upscale"] is None
    apply_id = wb.inject_upscale(p, roles["save"]["node"], "4x-UltraSharp.pth")
    assert apply_id and p[roles["save"]["node"]]["inputs"]["images"] == [apply_id, 0]
    loader_id = p[apply_id]["inputs"]["upscale_model"][0]
    assert p[loader_id]["inputs"]["model_name"] == "4x-UltraSharp.pth"
    # 注入清理显存
    cid = wb.inject_cleanup(p, roles["save"]["node"])
    assert cid and p[roles["save"]["node"]]["inputs"]["images"] == [cid, 0]
    # 保存节点替换
    p = json.loads(json.dumps(WF_QWEN_SUBGRAPH))
    roles, _ = parse_workflow(p)
    old = roles["save"]["node"]
    src = p[old]["inputs"]["images"]
    new_id = wb.replace_save_node(p, old, ".webp", 95)
    assert new_id and old not in p and p[new_id]["inputs"]["images"] == src
    assert p[new_id]["inputs"]["output_ext"] == ".webp" and p[new_id]["inputs"]["quality"] == 95
    # 采样器覆盖
    p = json.loads(json.dumps(WF_STD))
    roles, _ = parse_workflow(p)
    assert wb.set_sampler_node(p, roles["sampler"], "dpmpp_2m", "karras")
    assert p[roles["sampler"]]["inputs"]["sampler_name"] == "dpmpp_2m"
    print("== 5. 运行时手术（绕过/注入放大、清理、保存替换、采样器覆盖） OK")


def test_package_import():
    """包内加载（AstrBot 以 astrbot_plugin_comfyui_anima.xxx 加载）不得因绝对导入失败。

    v7.0.3 修复：workflow_store 里 `from workflow_parser import ...` 绝对导入在包内
    加载时报「No module named 'workflow_store'」（webui_api 兜底导入把内层错误盖住），
    基础工作流页面直接 500。
    """
    import importlib
    import types

    pkg_name = "astrbot_plugin_comfyui_anima"
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [REPO]
        sys.modules[pkg_name] = pkg
    m = importlib.import_module(f"{pkg_name}.workflow_store")
    assert m.WorkflowStore is not None
    assert importlib.import_module(f"{pkg_name}.workflow_parser").parse_workflow is not None
    assert importlib.import_module(f"{pkg_name}.basemodel_store").BaseModelStore is not None
    print("== 7. 包内加载（相对导入） OK")


def test_basemodel_match():
    """底模（模型族）按匹配关键字关联。"""
    from basemodel_store import BaseModelStore

    tmp = Path(tempfile.mkdtemp())
    bs = BaseModelStore(tmp)
    _, err = bs.save({"name": "Qwen Image 2.1", "keywords": "qwen、qwen_image", "prompt_style": "natural"})
    assert err is None, err
    _, err = bs.save({"name": "anima", "keywords": "anima"})
    assert err is None, err
    hit = bs.match_model("qwen_image_2.1_int8_convrot.safetensors", "UNETLoader")
    assert hit and hit["name"] == "Qwen Image 2.1", hit
    assert bs.match_model("miaomiaoHarem_anima16.safetensors")["name"] == "anima"
    # 未知模型名不关联（种子默认项会命中 flux/qwen 等已知族，改用未收录的名字验证）
    assert bs.match_model("someUnknownModel_v3.safetensors") is None
    # 最长关键字优先（同时含 qwen 与 qwen_image 时命中更具体的条目）
    bs.save({"name": "Qwen Image 2.1 详细", "keywords": "qwen_image_2.1"})
    hit2 = bs.match_model("qwen_image_2.1_int8_convrot.safetensors")
    assert hit2["name"] == "Qwen Image 2.1 详细", hit2
    # 同名保存去重
    n_before = len(bs.list_all())
    bs.save({"name": "anima", "keywords": "anima、anima16"})
    assert len(bs.list_all()) == n_before
    print("== 8. 底模关键字匹配 OK")


def test_basemodel_defaults():
    """默认底模播种 + 一键补齐（v7.0.5）。"""
    from basemodel_store import BaseModelStore, DEFAULT_BASEMODELS

    tmp = Path(tempfile.mkdtemp())
    bs = BaseModelStore(tmp)
    rows = bs.list_all()
    assert len(rows) == len(DEFAULT_BASEMODELS), (len(rows), len(DEFAULT_BASEMODELS))
    names = {r["name"] for r in rows}
    for must in ("anima", "Qwen Image 2.1", "boogu（编辑/加字）", "z-image-turbo", "Pony", "NoobAI",
                 "Moss-Image"):
        assert must in names, must
    # 关键默认项与解析出的模型文件名能自动关联
    assert bs.match_model("miaomiaoHarem_anima16.safetensors")["name"] == "anima"
    assert bs.match_model("qwen_image_2.1_int8_convrot.safetensors")["name"] == "Qwen Image 2.1"
    assert bs.match_model("boogu-edit-turbo-dit-Q4_0.gguf")["name"] == "boogu（编辑/加字）"
    assert bs.match_model("moss_image_sft_int8_convrot.safetensors")["name"] == "Moss-Image"
    # 删掉一条后：init 不重复播种（空库才播）；reseed 只补缺
    target = next(r for r in rows if r["name"] == "anima")
    assert bs.delete(target["id"]) is None
    bs2 = BaseModelStore(tmp)
    assert "anima" not in {r["name"] for r in bs2.list_all()}, "非空库不应重新播种"
    assert bs2.reseed_defaults() == 1
    assert "anima" in {r["name"] for r in bs2.list_all()}
    assert bs2.reseed_defaults() == 0

    # v7.7.95：升级新增的默认项自动补齐；用户删掉的不复活（手动 reseed 仍可找回）
    import basemodel_store as _bms
    _orig = _bms.DEFAULT_BASEMODELS
    try:
        _bms.DEFAULT_BASEMODELS = _orig + (
            {"name": "测试新底模", "keywords": "testnewbm", "prompt_style": "natural",
             "languages": ["英文"], "priority_lang": "英文", "danbooru_ready": False,
             "description": "升级新增的默认项（测试用）"},
        )
        bs3 = BaseModelStore(tmp)      # 非空库：新默认项应自动补上
        assert "测试新底模" in {r["name"] for r in bs3.list_all()}, "升级新增默认项应自动补齐"
        _t = next(r for r in bs3.list_all() if r["name"] == "测试新底模")
        assert bs3.delete(_t["id"]) is None
        bs4 = BaseModelStore(tmp)      # 删掉的不复活
        assert "测试新底模" not in {r["name"] for r in bs4.list_all()}, "用户删掉的默认项不应复活"
        assert bs4.reseed_defaults() == 1   # 手动「补充默认底模」仍可找回
        assert "测试新底模" in {r["name"] for r in bs4.list_all()}
    finally:
        _bms.DEFAULT_BASEMODELS = _orig
    print("== 9. 默认底模播种/补齐（含升级自动补齐/删除不复活） OK")


def test_list_nodes():
    """节点清单（详情表格数据源，v7.0.8）。"""
    from workflow_parser import list_nodes

    rows = list_nodes(WF_STD)
    assert len(rows) == len(WF_STD)
    by_id = {r["id"]: r for r in rows}
    assert by_id["6"]["class_type"] == "KSampler"
    assert "model → 13[0]" in by_id["6"]["values"]
    assert "positive → 3[0]" in by_id["6"]["values"]
    assert by_id["12"]["values"].startswith("model_name = 4x-ClearRealityV1.pth")
    assert list_nodes({}) == []
    print("== 10. 节点清单（详情表格） OK")


def test_option_store():
    """通用配置项：放大模型预设/增删改查/补齐（v7.0.9）。"""
    from option_store import OptionStore, DEFAULT_OPTIONS, KIND_UPSCALE_MODEL

    tmp = Path(tempfile.mkdtemp())
    st = OptionStore(tmp)
    rows = st.list_all(KIND_UPSCALE_MODEL)
    assert len(rows) == len(DEFAULT_OPTIONS[KIND_UPSCALE_MODEL])
    names = {r["name"] for r in rows}
    for must in ("4x-UltraSharp.pth", "RealESRGAN_x4plus_anime_6B.pth",
                 "2x-AnimeSharpV4_RCAN.safetensors", "4x-ClearRealityV1.pth"):
        assert must in names, must
    # 增 / 改（同名去重）/ 停用 / 删
    oid, err = st.save({"kind": KIND_UPSCALE_MODEL, "name": "MyCustom_4x.pth", "note": "自建"})
    assert err is None and oid
    oid2, err2 = st.save({"kind": KIND_UPSCALE_MODEL, "name": "MyCustom_4x.pth", "note": "自建2"})
    assert err2 is None and oid2 == oid and len(st.list_all(KIND_UPSCALE_MODEL)) == len(rows) + 1
    st.save({"id": oid, "kind": KIND_UPSCALE_MODEL, "name": "MyCustom_4x.pth", "enabled": False})
    assert len(st.list_all(KIND_UPSCALE_MODEL, only_enabled=True)) == len(rows)
    assert st.delete(oid) is None
    # 非空库不重复播种；reseed 只补缺
    st2 = OptionStore(tmp)
    assert len(st2.list_all(KIND_UPSCALE_MODEL)) == len(rows)
    assert st2.reseed_defaults(KIND_UPSCALE_MODEL) == 0
    st2.delete(st2.list_all(KIND_UPSCALE_MODEL)[0]["id"])
    assert st2.reseed_defaults(KIND_UPSCALE_MODEL) == 1
    assert st2.save({"kind": KIND_UPSCALE_MODEL, "name": ""})[1]
    print("== 11. 配置项（放大模型预设/CRUD/补齐） OK")


def test_bypass_alpha_chain():
    """alpha 工作流（Split→放大→Join→清理→保存）：绕过须整链删除并接回 VAEDecode。"""
    p = json.loads(json.dumps(WF_STD))
    # 改造成 alpha 链：7(VAEDecode) → 485 Split → 484 放大 → 486 Join → 10 清理 → 8 保存
    p["485"] = {"class_type": "SplitImageWithAlpha", "inputs": {"image": ["7", 0]}}
    p["11"]["inputs"]["image"] = ["485", 0]
    p["486"] = {"class_type": "JoinImageWithAlpha",
                "inputs": {"image": ["11", 0], "alpha": ["485", 1]}}
    p["10"]["inputs"]["anything"] = ["486", 0]
    roles, errs = parse_workflow(p)
    assert not errs, errs
    up = roles["upscale"]
    assert up["apply"] == "11" and up["loader"] == "12"
    assert up["image_source"] == "7"
    assert set(up["chain_nodes"]) == {"10", "486", "11", "485", "7"}
    assert wb.bypass_upscale(
        p, roles["save"]["node"], chain_nodes=up["chain_nodes"],
        image_source=up["image_source"], upscale_loader=up["loader"],
    )
    assert p["8"]["inputs"]["images"] == ["7", 0], "须改接回 VAEDecode（保留 alpha）"
    for gone in ("10", "486", "11", "485", "12"):
        assert gone not in p, f"{gone} 应被整链删除"
    print("== 6. alpha 工作流绕过（整链删除+接回 VAEDecode） OK")


def test_match_by_filename():
    """旧版工作流转新版：按「工作流文件名」匹配基础工作流（v7.4.0）。"""
    tmp = Path(tempfile.mkdtemp())
    st = WorkflowStore(tmp)
    _json = json.dumps(WF_STD)
    st.import_json("sd", _json, original_filename="sd.json")
    st.import_json("anima_v5", _json, original_filename="anima_v5.json")
    # 没有原始文件名（比如手工建的基础工作流）→ 只能靠显示名兜底
    st.import_json("仅显示名", _json, original_filename="")

    # 1) file_name 精确（大小写不敏感）
    assert (st.match_by_filename("sd.json") or {}).get("name") == "sd"
    assert (st.match_by_filename("SD.JSON") or {}).get("name") == "sd"
    # 2) 去扩展名 / 显示名
    assert (st.match_by_filename("sd") or {}).get("name") == "sd"
    assert (st.match_by_filename("anima_v5.json") or {}).get("name") == "anima_v5"
    assert (st.match_by_filename("anima_v5") or {}).get("name") == "anima_v5"
    # 3) file_name 缺失时用 name 兜底
    assert (st.match_by_filename("仅显示名.json") or {}).get("name") == "仅显示名"
    # 4) 匹配不到 → None（转换会被拒绝并给出原因）
    assert st.match_by_filename("不存在.json") is None
    assert st.match_by_filename("") is None
    assert st.match_by_filename("   ") is None
    print("== 12. 旧版转新版（文件名匹配基础工作流） OK")


def test_sampler_defaults_extract():
    """采样器默认参数提取：steps/cfg/denoise + sampler_name/scheduler（v7.4.8）。"""
    d = wb.get_sampler_defaults(WF_STD)
    assert d["steps"] == 10 and d["cfg"] == 1 and d["denoise"] == 1, d
    assert d["sampler_name"] == "euler", d
    assert d["scheduler"] == "simple", d
    # 没有采样器节点 → 全 None（卡片上对应胶囊不显示，不显示假值）
    d2 = wb.get_sampler_defaults({"1": {"class_type": "VAELoader", "inputs": {}}})
    assert all(v is None for v in d2.values()), d2
    # 空白字段不当成有值
    d3 = wb.get_sampler_defaults({"6": {"class_type": "KSampler", "inputs": {
        "sampler_name": "", "scheduler": "  ", "steps": 5, "cfg": 2}}})
    assert d3["sampler_name"] is None and d3["scheduler"] is None, d3
    assert d3["steps"] == 5 and d3["cfg"] == 2, d3
    print("== 13. 采样器默认参数提取（含 sampler_name/scheduler） OK")


def _load_main_static(name: str):
    """从 main.py 里摘一个（静态）方法出来单独执行——main.py 依赖 astrbot，本地装不了。"""
    import ast
    import textwrap

    src = Path(REPO, "main.py").read_text(encoding="utf-8-sig")   # main.py 带 BOM
    tree = ast.parse(src)
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    seg = ast.get_source_segment(src, fn) or ""
    body = "\n".join(ln for ln in seg.splitlines() if not ln.strip().startswith("@"))
    ns: dict = {}
    exec(textwrap.dedent(body), ns)  # noqa: S102
    return ns[name]


def test_negative_shared_with_positive():
    """负向与正向共用写点（ConditioningZeroOut 写法）：解析要标记，出图要跳过负向（v7.7.4）。

    Z-Image / Qwen 系工作流常用 `ConditioningZeroOut(正向编码)` 当负向 —— 这种工作流
    **没有独立的负向输入**。解析器会把负向上溯到同一个文本节点与字段；出图时若真把负向
    写进去，就会把刚写好的正向提示词覆盖掉（画面完全不理会用户描述，很难排查）。
    """
    wf = json.loads(json.dumps(WF_STD))
    wf["14"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["3", 0]}}
    wf["6"]["inputs"]["negative"] = ["14", 0]
    roles, errs = parse_workflow(wf)
    assert not errs, errs
    assert roles["positive"]["node"] == "3" and roles["negative"]["node"] == "3"
    assert roles["negative"]["field"] == roles["positive"]["field"] == "text"
    assert roles["negative"].get("shared_with_positive") is True, roles["negative"]

    # 正常的独立负向编码（WF_STD 原样）不该被标记
    roles2, _ = parse_workflow(WF_STD)
    assert not roles2["negative"].get("shared_with_positive"), roles2["negative"]

    # 出图侧判定（main.py 的静态方法）：与解析结果一致，且只认「节点+字段都相同」
    fn = _load_main_static("_neg_injection_conflicts")
    shared = {
        "positive_node": roles["positive"]["node"], "positive_field": roles["positive"]["field"],
        "negative_node": roles["negative"]["node"], "negative_field": roles["negative"]["field"],
    }
    assert fn(shared) is True, "同一写入点必须判为冲突（否则会覆盖正向）"
    assert fn({**shared, "negative_field": "negative_prompt"}) is False   # 字段不同 → 可注入
    assert fn({**shared, "negative_node": "4"}) is False                  # 节点不同 → 可注入
    assert fn({"positive_node": "3", "positive_field": "text"}) is False  # 没配负向 → 不管
    assert fn({}) is False
    print("== 14. 负向/正向共用写点（ConditioningZeroOut）标记 + 出图跳过 OK")


def test_parse_custom_stack():
    """自定义采样链（CFGGuider + SamplerCustomAdvanced，v7.7.91）：ComfyOrg
    Qwen-Image 2.1 Turbo 官方模板即此结构，经典判定下「0 个采样器」被拒。"""
    roles, errs = parse_workflow(WF_CUSTOM_STACK)
    assert not errs, errs
    cs = roles["custom_stack"]
    assert cs == {"guider": "459:489", "sampler": "459:486", "noise": "459:488",
                  "select": "459:487", "sigmas": "459:484"}, cs
    # roles["sampler"] 指向 KSamplerSelect（sampler_name 的唯一可写目标）
    assert roles["sampler"] == "459:487", roles["sampler"]
    # 正/负向：负向在一体编码器的 negative_prompt；正向沿 switch→PreviewAny→编码器
    # 上溯到**当前生效分支**（switch=false → on_false 字面量）
    assert roles["positive"] == {"node": "459:474", "field": "on_false",
                                 "class_type": "ComfySwitchNode", "default_text": "静态提示词"}
    assert roles["negative"]["node"] == "459:452" and roles["negative"]["field"] == "negative_prompt"
    assert not roles["negative"].get("shared_with_positive")
    # 宽高 / 保存 / 主模（穿透 QwenImage21Cache 回溯到 UNETLoader）
    assert roles["latent"]["node"] == "459:456" and roles["latent"]["default_width"] == 704
    assert roles["save"]["node"] == "461" and roles["save"]["class_type"] == "SaveImageAdvanced"
    assert roles["model_src"] == "459:451" and roles["model_file"] == "qwen_image_2.1_turbo_int8.safetensors"
    assert roles["model_patch_nodes"] == ["459:490"]
    assert roles["kind"] == "t2i"
    # 默认参数：cfg 取引导器、sampler_name 取选择器、种子取噪声节点；
    # steps/denoise/scheduler 无字段可写 → None（不写坏 ManualSigmas 调度表）
    sd = roles["sampler_defaults"]
    assert sd == {"steps": None, "cfg": 1.0, "denoise": None, "sampler_name": "euler",
                  "scheduler": None, "seed": 1076580714197350}, sd
    print("== 16. 自定义采样链解析（CFGGuider + SamplerCustomAdvanced） OK")


def test_custom_stack_runtime():
    """自定义采样链的运行时手术：种子/cfg/采样器名必须写到真正的节点上。"""
    roles, errs = parse_workflow(WF_CUSTOM_STACK)
    assert not errs, errs

    # 种子：RandomNoise.noise_seed（SamplerCustomAdvanced 本体没有 seed 字段）
    p = json.loads(json.dumps(WF_CUSTOM_STACK))
    seeds = wb.randomize_seed(p, 424242)
    assert seeds == [424242], seeds
    assert p["459:488"]["inputs"]["noise_seed"] == 424242

    # cfg：CFGGuider.cfg
    p2 = json.loads(json.dumps(WF_CUSTOM_STACK))
    assert wb.set_sampler_params(p2, cfg=2.5)
    assert p2["459:489"]["inputs"]["cfg"] == 2.5

    # 采样器名：KSamplerSelect.sampler_name
    p3 = json.loads(json.dumps(WF_CUSTOM_STACK))
    assert wb.set_sampler_node(p3, roles["sampler"], "dpmpp_2m", "")
    assert p3["459:487"]["inputs"]["sampler_name"] == "dpmpp_2m"

    # 卡片参数：cfg / sampler_name 都要能取到
    d = wb.get_sampler_defaults(WF_CUSTOM_STACK)
    assert d["cfg"] == 1 and d["sampler_name"] == "euler", d

    # 正/负向/宽高注入（通用节点手术，与经典工作流同一条路径）
    p4 = json.loads(json.dumps(WF_CUSTOM_STACK))
    pos, neg, lat = roles["positive"], roles["negative"], roles["latent"]
    wb.set_text_node(p4, pos["node"], pos["field"], "1girl")
    wb.set_text_node(p4, neg["node"], neg["field"], "worst quality")
    assert p4[pos["node"]]["inputs"][pos["field"]] == "1girl"
    assert p4[neg["node"]]["inputs"][neg["field"]] == "worst quality"
    p4[lat["node"]]["inputs"]["width"] = 768
    assert p4[lat["node"]]["inputs"]["width"] == 768
    print("== 17. 自定义采样链运行时手术（种子/cfg/采样器名/提示词/宽高） OK")


def test_custom_stack_switch_branch():
    """切换节点分支：switch=true 时正向写入点必须是 TextGenerate.prompt（生效分支）。"""
    wf = json.loads(json.dumps(WF_CUSTOM_STACK))
    wf["459:474"]["inputs"]["switch"] = True
    roles, errs = parse_workflow(wf)
    assert not errs, errs
    assert roles["positive"]["node"] == "459:471" and roles["positive"]["field"] == "prompt"
    assert roles["positive"]["default_text"] == "LLM 改写分支"
    print("== 18. 切换节点按生效分支定位写入点 OK")


def test_custom_stack_rejects():
    """自定义采样链的结构异常也要明确拒绝，不静默带病入库。"""
    # 引导器没连到采样器上
    wf = json.loads(json.dumps(WF_CUSTOM_STACK))
    wf["459:486"]["inputs"]["guider"] = ["459:999", 0]
    roles, errs = parse_workflow(wf)
    assert roles is None and any("guider" in e for e in errs), errs
    # 两个引导器 → 多阶段拒绝
    wf2 = json.loads(json.dumps(WF_CUSTOM_STACK))
    wf2["459:491"] = {"class_type": "CFGGuider",
                      "inputs": {"cfg": 1, "model": ["459:490", 0],
                                 "positive": ["459:452", 0], "negative": ["459:452", 1]}}
    roles2, errs2 = parse_workflow(wf2)
    assert roles2 is None and any("多阶段" in e for e in errs2), errs2
    # 经典工作流不受影响（双采样器照旧拒绝）
    roles3, errs3 = parse_workflow(WF_MULTI_SAMPLER)
    assert roles3 is None and errs3
    print("== 19. 自定义采样链异常拒绝（连线断/多引导器） OK")


# v7.7.93：ComfyOrg Qwen-Image 2.1 Turbo **图生图** 模板（自定义链 + 参考图 +
# latent 走切换节点：on_false=编码器 latent（跟随参考图）/ on_true=EmptyLatentImage）
WF_CUSTOM_STACK_I2I = {
    "461": {"class_type": "SaveImageAdvanced",
            "inputs": {"filename_prefix": "q", "format": "png", "images": ["459:457", 0]}},
    "470": {"class_type": "LoadImage", "inputs": {"image": "ref.png"}},
    "459:451": {"class_type": "UNETLoader",
                "inputs": {"unet_name": "qwen_image_2.1_turbo_int8.safetensors"}},
    "459:453": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_8b.safetensors"}},
    "459:454": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_vae.safetensors"}},
    "459:456": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1024}},
    "459:457": {"class_type": "VAEDecode", "inputs": {"samples": ["459:505", 0], "vae": ["459:454", 0]}},
    "459:468": {"class_type": "ComfySwitchNode",
                "inputs": {"switch": False, "on_false": ["459:474", 2], "on_true": ["459:456", 0]}},
    "459:469": {"class_type": "QwenImage21Cache", "inputs": {"model": ["459:451", 0]}},
    "459:474": {"class_type": "TextEncodeQwenImage21",
                "inputs": {"prompt": ["459:480", 0], "negative_prompt": "", "resolution": 0,
                           "clip": ["459:453", 0], "images.image_1": ["470", 0],
                           "vae": ["459:454", 0]}},
    "459:477": {"class_type": "CLIPLoader", "inputs": {"clip_name": "pe.safetensors"}},
    "459:479": {"class_type": "PrimitiveStringMultiline", "inputs": {"value": "system"}},
    "459:480": {"class_type": "PreviewAny", "inputs": {"source": ["459:484", 0]}},
    "459:484": {"class_type": "ComfySwitchNode",
                "inputs": {"switch": False, "on_false": "转成动漫风格", "on_true": ["459:500", 0]}},
    "459:485": {"class_type": "BatchImagesNode", "inputs": {"images.image0": ["470", 0]}},
    "459:500": {"class_type": "TextGenerate",
                "inputs": {"prompt": "转成动漫风格", "clip": ["459:477", 0],
                           "system_prompt": ["459:479", 0], "image": ["459:485", 0]}},
    "459:502": {"class_type": "ManualSigmas", "inputs": {"sigmas": "1.0, 0.5, 0"}},
    "459:503": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
    "459:504": {"class_type": "RandomNoise", "inputs": {"noise_seed": 891836227295375}},
    "459:505": {"class_type": "SamplerCustomAdvanced",
                "inputs": {"noise": ["459:504", 0], "guider": ["459:507", 0],
                           "sampler": ["459:503", 0], "sigmas": ["459:502", 0],
                           "latent_image": ["459:468", 0]}},
    "459:507": {"class_type": "CFGGuider",
                "inputs": {"cfg": 1, "model": ["459:469", 0], "positive": ["459:474", 0],
                           "negative": ["459:474", 1]}},
}


def test_parse_custom_stack_i2i():
    """自定义采样链图生图：kind/image_node/multi_image/latent 开关解析（v7.7.93）。"""
    roles, errs = parse_workflow(WF_CUSTOM_STACK_I2I)
    assert not errs, errs
    assert roles["kind"] == "img2img" and roles["image_node"] == "470"
    assert roles["multi_image"]["node"] == "459:474" and roles["multi_image"]["count"] == 1
    # latent 走切换节点 → 必须解析到 EmptyLatentImage 侧（自定义尺寸的写入点）
    lat = roles["latent"]
    assert lat["node"] == "459:456" and lat["default_width"] == 1024, lat
    # 正/负向与 t2i 同口径
    assert roles["positive"]["node"] == "459:484" and roles["positive"]["field"] == "on_false"
    assert roles["negative"]["node"] == "459:474" and roles["negative"]["field"] == "negative_prompt"
    assert roles["model_src"] == "459:451" and roles["save"]["node"] == "461"
    print("== 20. 自定义采样链图生图解析（latent 开关 → EmptyLatentImage） OK")


def test_custom_stack_i2i_runtime():
    """自定义采样图生图运行时：参考图注入 / 尺寸开关 / 多参图 / 种子 / LoRA / 放大。"""
    roles, errs = parse_workflow(WF_CUSTOM_STACK_I2I)
    assert not errs, errs

    # 参考图注入 LoadImage（编码器 images.image_1 与 BatchImagesNode 都挂在它下游）
    p = json.loads(json.dumps(WF_CUSTOM_STACK_I2I))
    wb.set_image_node(p, roles["image_node"], "up_abc.png")
    assert p["470"]["inputs"]["image"] == "up_abc.png"
    assert p["459:474"]["inputs"]["images.image_1"] == ["470", 0]

    # 尺寸来源开关：识别 + 拨到自定义尺寸 + 宽高写进 EmptyLatentImage
    sw = wb.find_size_switch(p)
    assert sw and sw["node"] == "459:468" and sw["empty_side"] == "on_true", sw
    wb.set_size_switch(p, sw, True)
    lat = roles["latent"]
    wb.set_number_node(p, lat["node"], "width", 768)
    wb.set_number_node(p, lat["node"], "height", 1344)
    assert p["459:468"]["inputs"]["switch"] is True
    assert p["459:456"]["inputs"]["width"] == 768 and p["459:456"]["inputs"]["height"] == 1344

    # 多参考图：2 张 → 复制 LoadImage 新路接 images.image_2
    p2 = json.loads(json.dumps(WF_CUSTOM_STACK_I2I))
    ids = wb.prepare_multi_image_refs(p2, roles, ["a.png", "b.png"])
    assert ids and len(ids) == 2 and ids[0] == "470", ids
    assert "images.image_2" in p2["459:474"]["inputs"]

    # 种子 / LoRA / 放大 / 提示词（与 t2i 同口径）
    p3 = json.loads(json.dumps(WF_CUSTOM_STACK_I2I))
    assert wb.randomize_seed(p3, 777)
    assert p3["459:504"]["inputs"]["noise_seed"] == 777
    en = wb.apply_loras(p3, [{"name": "L", "enabled": True, "weight": 0.7,
                              "model_name": "x.safetensors"}],
                        active_map={"L": None}, anchor=roles["model_src"], model_only=True)
    assert en == ["L"], en
    assert p3["459:469"]["inputs"]["model"][0] not in ("459:451",)
    new_apply = wb.inject_upscale(p3, roles["save"]["node"], "4x.pth")
    assert new_apply and p3["461"]["inputs"]["images"] == [new_apply, 0]
    pos, neg = roles["positive"], roles["negative"]
    wb.set_text_node(p3, pos["node"], pos["field"], "把背景换成雪地")
    wb.set_text_node(p3, neg["node"], neg["field"], "worst quality")
    assert p3[pos["node"]]["inputs"][pos["field"]] == "把背景换成雪地"
    assert p3[neg["node"]]["inputs"][neg["field"]] == "worst quality"
    print("== 21. 自定义采样链图生图运行时（参考图/尺寸开关/多参/种子/LoRA/放大） OK")


# v7.7.94：MOSS-Image 8 步加速模板（正向提示词走 StringConcatenate 拼接）
WF_MOSS_CONCAT = {
    "1": {"class_type": "UNETLoader",
          "inputs": {"unet_name": "moss_image_sft_int8_convrot.safetensors"}},
    "2": {"class_type": "CLIPTextEncode", "inputs": {"text": ["20", 0], "clip": ["17", 0]}},
    "3": {"class_type": "CLIPTextEncode",
          "inputs": {"text": "worst quality, bad anatomy", "clip": ["17", 0]}},
    "4": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": 816, "height": 1216}},
    "6": {"class_type": "ModelSamplingAuraFlow",
          "inputs": {"shift": 5, "sampling": "flow", "model": ["1", 0]}},
    "7": {"class_type": "KSampler", "inputs": {
        "seed": 517401598123470, "steps": 8, "cfg": 1, "sampler_name": "euler",
        "scheduler": "sgm_uniform", "denoise": 1, "model": ["21", 0],
        "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0]}},
    "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["22", 0]}},
    "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "moss", "images": ["8", 0]}},
    "17": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3.5_9b.safetensors"}},
    "18": {"class_type": "PrimitiveStringMultiline", "inputs": {"value": "best quality, highres"}},
    "19": {"class_type": "PrimitiveStringMultiline",
           "inputs": {"value": "masterpiece, 1girl, solo, cat ears"}},
    "20": {"class_type": "StringConcatenate",
           "inputs": {"string_a": ["18", 0], "string_b": ["19", 0], "delimiter": ", "}},
    "21": {"class_type": "LoraLoaderModelOnly",
           "inputs": {"lora_name": "MOSS-Image-SFT-8-steps-dmd.safetensors",
                      "strength_model": 0.7, "model": ["6", 0]}},
    "22": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae_small.safetensors"}},
}


def test_parse_moss_concatenate():
    """MOSS-Image 模板：正向走 StringConcatenate，写入点必须落到主体提示词源
    节点（PrimitiveStringMultiline.value），绝不能是 delimiter（v7.7.94）。"""
    roles, errs = parse_workflow(WF_MOSS_CONCAT)
    assert not errs, errs
    pos = roles["positive"]
    assert pos["node"] == "19" and pos["field"] == "value", pos
    assert pos["class_type"] == "PrimitiveStringMultiline"
    assert "1girl" in pos["default_text"]
    assert roles["negative"]["node"] == "3" and roles["negative"]["field"] == "text"
    assert roles["latent"]["node"] == "4" and roles["latent"]["default_width"] == 816
    assert roles["model_src"] == "1" and roles["model_file"] == "moss_image_sft_int8_convrot.safetensors"
    assert roles["lora_nodes"] == ["21"] and roles["model_patch_nodes"] == ["6"]
    assert roles["builtin_loras"][0]["name"] == "MOSS-Image-SFT-8-steps-dmd.safetensors"
    assert roles["clip_src"] == "17"
    sd = roles["sampler_defaults"]
    assert sd["steps"] == 8 and sd["cfg"] == 1 and sd["sampler_name"] == "euler", sd
    # 注入后：固定质量词原样保留，只换主体（拼接结构不被破坏）
    p = json.loads(json.dumps(WF_MOSS_CONCAT))
    wb.set_text_node(p, pos["node"], pos["field"], "1boy, standing in rain")
    assert p["19"]["inputs"]["value"] == "1boy, standing in rain"
    assert p["20"]["inputs"]["delimiter"] == ", "
    assert p["20"]["inputs"]["string_b"] == ["19", 0]
    print("== 22. MOSS-Image 拼接提示词写入点（StringConcatenate → 主体词源） OK")


# v7.7.98：仓库里的真实 Qwen-Image 2.1 Turbo **Edit** 模板
# （workflow/qwen2.1-turbo-edit-api.json，含 LLM 提示词增强分支 + 尺寸来源开关）
QWEN21_EDIT_FILE = os.path.join(REPO, "workflow", "qwen2.1-turbo-edit-api.json")


def test_parse_qwen21_edit_sample():
    """真实 Qwen2.1 Edit 模板：尺寸开关（文件里是关）/ CLIP 源 / 各写入点（v7.7.98）。"""
    if not os.path.isfile(QWEN21_EDIT_FILE):
        print("== 23. 真实 Qwen2.1 Edit 模板（样例文件缺失，跳过） SKIP")
        return
    with open(QWEN21_EDIT_FILE, encoding="utf-8") as f:
        wf = json.load(f)
    roles, errs = parse_workflow(wf)
    assert not errs, errs
    assert roles["kind"] == "img2img" and roles["image_node"] == "470"
    # 正向：开关的 on_false 字面量（switch=false 时的生效分支，LLM 增强分支在 on_true）
    pos = roles["positive"]
    assert pos["node"] == "459:484" and pos["field"] == "on_false", pos
    assert roles["negative"]["node"] == "459:474" and roles["negative"]["field"] == "negative_prompt"
    # 宽高注入点 = 开关的自定义尺寸侧
    assert roles["latent"]["node"] == "459:456" and roles["latent"]["default_width"] == 832
    # 尺寸来源开关：默认关（跟随参考图），自定义侧是 EmptyLatentImage
    ss = roles["size_switch"]
    assert ss["node"] == "459:468" and ss["field"] == "switch" and ss["default"] is False, ss
    assert ss["empty_side"] == "on_true" and ss["custom_node"] == "459:456", ss
    assert ss["custom_class"] == "EmptyLatentImage" and ss["ref_node"] == "459:474", ss
    # clip_src 兜底：TextEncodeQwenImage21 类名不含 clip/text/encode，仍要定位到 CLIPLoader
    assert roles["clip_src"] == "459:453", roles.get("clip_src")
    assert roles["model_src"] == "459:451"
    assert roles["model_file"] == "qwen_image_2.1_turbo_int8_convrot.safetensors"
    assert roles["save"]["class_type"] == "SaveImageAdvanced"
    assert roles["sampler"] == "459:503" and roles["custom_stack"]["guider"] == "459:507"
    assert roles["sampler_defaults"]["cfg"] == 1 and roles["sampler_defaults"]["steps"] is None

    # 运行时：开关关 → 不写 EmptyLatentImage；开 → 拨开关并写入宽高
    # 多参节点选中条件节点而非聚合节点（BatchImagesNode 也带 images.image0）：
    # 交换顺序后仍然必须选编码器，不能靠 JSON 键顺序
    mi = wb.find_multi_image_node({"459:485": wf["459:485"], "459:474": wf["459:474"]})
    assert mi["node"] == "459:474" and mi["count"] == 1, mi
    assert wb.find_multi_image_node({"459:485": wf["459:485"]})["node"] == "459:485"
    p = json.loads(json.dumps(wf))
    sw = wb.find_size_switch(p)
    assert sw and sw["node"] == "459:468" and sw["empty_side"] == "on_true", sw
    wb.set_size_switch(p, sw, False)
    wb.set_text_node(p, pos["node"], pos["field"], "PROMPT_A")
    wb.set_text_node(p, roles["negative"]["node"], roles["negative"]["field"], "NEG_A")
    assert p["459:484"]["inputs"]["switch"] is False
    assert p["459:484"]["inputs"]["on_false"] == "PROMPT_A"
    assert p["459:474"]["inputs"]["negative_prompt"] == "NEG_A"
    wb.set_size_switch(p, sw, True)
    wb.set_number_node(p, roles["latent"]["node"], "width", 1024)
    wb.set_number_node(p, roles["latent"]["node"], "height", 1024)
    assert p["459:468"]["inputs"]["switch"] is True
    assert p["459:456"]["inputs"]["width"] == 1024 and p["459:456"]["inputs"]["height"] == 1024
    print("== 23. 真实 Qwen2.1 Edit 模板（尺寸开关默认关 / CLIP 源 / 写入点/运行时） OK")


def test_parser_version_autoreparse():
    """解析规则升级后存量记录自动重算 + 写入点体检（v7.7.99）。

    背景：基础工作流库把 roles 存进 DB，出图（含第三方插件调用）直接读那份注记。
    规则升级后老注记仍指向旧节点（历史事故：提示词写到连线/未生效分支上），
    表现为「画面完全不理提示词、日志却正常」。这里验证两道防线：
      ① 注记版本落后 → 读记录时自动重算；
      ② 兜底：写入点是连线/节点不存在 → 运行时告警（不再静默）。
    """
    tmp = Path(tempfile.mkdtemp())
    st = WorkflowStore(tmp)
    wf_id, roles, err = st.import_json("q", json.dumps(WF_CUSTOM_STACK_I2I), "q.json")
    assert err is None and roles and int(st.get(wf_id)["parser_ver"]) == PARSER_VERSION

    # 模拟旧解析器留下的**错误注记**：正向指向编码器 prompt（那是连线，不是文本框）
    conn = st._conn_get()
    bad = {"positive": {"node": "459:474", "field": "prompt"},
           "negative": {"node": "459:474", "field": "negative_prompt"}}
    conn.execute(
        "UPDATE base_workflows SET roles_json=?, parser_ver=0 WHERE id=?",
        (json.dumps(bad), wf_id),
    )
    conn.commit()
    rec = st.get(wf_id, with_json=True)
    assert rec["roles"]["positive"]["node"] == "459:484", rec["roles"]["positive"]
    assert rec["roles"]["positive"]["field"] == "on_false", rec["roles"]["positive"]
    assert int(rec["parser_ver"]) == PARSER_VERSION

    # 写入点体检：连线 / 节点不存在都要报出来，正常字面量框要通过
    p = json.loads(json.dumps(WF_CUSTOM_STACK_I2I))
    ok, why = wb.inspect_text_target(p, "459:474", "prompt")
    assert not ok and "连线" in why, why
    assert not wb.inspect_text_target(p, "459:999", "text")[0]
    ok2, why2 = wb.inspect_text_target(p, "459:484", "on_false")
    assert ok2, why2

    # 启动迁移：落后记录在 store 重新打开时被补齐
    conn.execute("UPDATE base_workflows SET parser_ver=0 WHERE id=?", (wf_id,))
    conn.commit()
    st2 = WorkflowStore(tmp)
    assert int(st2.get(wf_id)["parser_ver"]) == PARSER_VERSION
    print("== 24. 解析器版本自动重解析 + 写入点体检（防提示词写错节点） OK")


def test_dynamic_size_switch_and_limits():
    """v7.7.100：尺寸开关「三态决策」+ 全局尺寸硬上限（纯函数）。"""
    d = wb.decide_custom_size

    # 没有尺寸来源开关 / 不是图生图 → 一律不自定义（无可拨之物）
    assert d(True, True, False, True, True) == (False, "")
    assert d(True, True, True, False, True) == (False, "")

    # ① 调用方传参最优先：可临时打开，也可临时关闭
    assert d(False, True, True, True, False) == (True, "调用方传参")
    assert d(True, False, True, True, True) == (False, "调用方传参")

    # ② 其次工作流配置（默认值）
    assert d(True, None, True, True, False)[0] is True
    assert d(False, None, True, True, True)[0] is False
    assert d(True, None, True, True, False)[1] == "工作流配置（默认值）"

    # ③ 旧条目（缺该键）→ 显式传尺寸才拨（v7.7.39 行为不变）
    assert d(None, None, True, True, False)[0] is False
    assert d(None, None, True, True, True)[0] is True

    c = wb.clamp_size
    # 未设置上限 / 未超限 → 原样返回（不改用户给的精确尺寸）
    assert c(1024, 1024) == (1024, 1024, "")
    assert c(1000, 1000, max_side=4000, max_mp=8)[0:2] == (1000, 1000)
    # 最长边超限 → 等比收缩并对齐 16
    w, h, why = c(4096, 2048, max_side=2048)
    assert (w, h) == (2048, 1024) and why, (w, h, why)
    # 总像素超限 → 按平方根收缩，且结果真的在预算内、仍对齐 16
    w2, h2, why2 = c(2048, 2048, max_mp=2.0)
    assert w2 == h2 and w2 % 16 == 0 and w2 * h2 <= 2_000_000 and "MP" in why2, (w2, h2, why2)
    assert c(2048, 2048, max_mp=2.0, align=8)[0] % 8 == 0
    print("== 25. 尺寸开关三态决策 + 全局尺寸硬上限 OK")


def test_llm_workflow_img2img_tag():
    """comfyui_workflows 的 [支持图生图] 必须认 v7 基础工作流的 img2img 注记（v8.16.6）。

    线上反馈：名为「qw21t图生图」的 v7 工作流在 WebUI 卡片上显示「图生图/多参」，
    但 LLM 工具只看配置里的 image_node（v7 条目没这个字段），把它标成 [仅文生图]，
    于是 bot 拒绝用它做图生图并回退到默认工作流。
    """
    import ast
    import textwrap

    src = Path(REPO, "main.py").read_text(encoding="utf-8-sig")  # main.py 带 BOM
    tree = ast.parse(src)
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
              and n.name == "_wf_supports_img2img")
    seg = ast.get_source_segment(src, fn) or ""
    ns = {"logger": type("L", (), {"debug": staticmethod(lambda *a, **k: None)})()}
    exec(textwrap.dedent(seg), ns)  # noqa: S102
    check = ns["_wf_supports_img2img"]

    class FakeStore:
        def __init__(self, recs):
            self.recs = recs

        def get(self, base_id):
            if base_id == 999:
                raise RuntimeError("db gone")
            return self.recs.get(base_id)

    class FakePlugin:
        workflow_store = FakeStore({
            1: {"roles": {"kind": "img2img", "image_node": "11"}},
            2: {"roles": {"kind": "t2i", "image_node": None}},
            3: None,
        })

    p = FakePlugin()
    assert check(p, {"image_node": "7"}) is True                 # 旧版：配置里写了节点
    assert check(p, {"base_id": "1"}) is True                    # v7：基础工作流解析为 img2img
    assert check(p, {"base_id": "1", "image_node": "  "}) is True
    assert check(p, {"base_id": "2"}) is False                   # v7：基础工作流是文生图
    assert check(p, {"base_id": "3"}) is False                   # 记录不存在 → 降级
    assert check(p, {"base_id": "999"}) is False                 # 读库异常 → 降级
    assert check(p, {"name": "无来源"}) is False
    assert check(p, None) is False
    # 新助手必须真的接进三个调用点，防止以后有人改回只看 image_node
    assert src.count("_wf_supports_img2img(") >= 4, src.count("_wf_supports_img2img(")
    llm_wfs = next(n for n in ast.walk(tree)
                   if isinstance(n, ast.AsyncFunctionDef) and n.name == "llm_workflows")
    llm_src = ast.get_source_segment(src, llm_wfs) or ""
    assert "self._wf_supports_img2img(w)" in llm_src
    assert 'w.get("image_node")' not in llm_src
    print("== 26. 新版图生图工作流在 LLM 工具里的 [支持图生图] 标记 OK")


if __name__ == "__main__":
    test_parse_std()
    test_parse_reject_multi_sampler()
    test_parse_qwen_subgraph()
    test_store()
    test_surgery()
    test_package_import()
    test_basemodel_match()
    test_basemodel_defaults()
    test_list_nodes()
    test_option_store()
    test_bypass_alpha_chain()
    test_match_by_filename()
    test_sampler_defaults_extract()
    test_negative_shared_with_positive()
    test_import_same_name_different_file()
    test_parse_custom_stack()
    test_custom_stack_runtime()
    test_custom_stack_switch_branch()
    test_custom_stack_rejects()
    test_parse_custom_stack_i2i()
    test_custom_stack_i2i_runtime()
    test_parse_moss_concatenate()
    test_parse_qwen21_edit_sample()
    test_parser_version_autoreparse()
    test_dynamic_size_switch_and_limits()
    test_llm_workflow_img2img_tag()
    print("\n基础工作流体系测试全部通过（26 组）")
