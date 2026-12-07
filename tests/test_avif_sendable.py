"""AVIF 发图兼容自检（v8.14.9 / v8.16.1 / v8.16.2 / v8.16.5）。

QQ（NapCat highway / QQ 官方机器人）只接受 jpg/png/gif/webp/bmp，avif 会被
服务端拒收并报 `highway upload error_code=921`。这里用 ast 从 main.py 摘出
纯函数单独执行，本地无需 astrbot 运行时即可验证：
  · _sniff_image_ext        —— 按魔数定后缀（防止 avif 字节被存成 .png）
  · _sendable_image_path    —— 发送前 avif 按配置转 png/webp、webp 按开关，并登记副本
  · _release_generated_images —— 发送后只删消息链里用到的转码副本，原图不动
  · _is_studio_draw         —— Studio 只取图不发图，必须拿归档原图路径算 sha

跑法：python tests/test_avif_sendable.py
"""
import ast
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class _Log:
    def debug(self, *a, **k):
        pass

    info = warning = error = debug


SAVES = []


class _FakeIm:
    """只记录 convert/save 调用，不依赖本机装了 avif 解码器。"""

    def __init__(self):
        self.info = {}
        self.mode = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def getbands(self):
        return ("R", "G", "B")

    def convert(self, mode):
        self.mode = mode
        return self

    def save(self, p, fmt, **kwargs):
        SAVES.append((fmt, kwargs))
        Path(p).write_bytes(b"\x89PNG\r\n\x1a\nFAKE")


class _FakePIL:
    @staticmethod
    def open(p):
        return _FakeIm()


class Image:
    """模拟 AstrBot Image 组件：同时带 path 与 file:// URI。"""

    def __init__(self, path):
        self.path = str(path)
        self.file = Path(path).as_uri()


def _load_helpers() -> dict:
    src = (ROOT / "main.py").read_text(encoding="utf-8-sig")
    tree = ast.parse(src)
    want = {"_sniff_image_ext", "_sendable_image_path", "_release_generated_images",
            "_is_studio_draw"}
    nodes = [
        n for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name in want
    ]
    assert {n.name for n in nodes} == want, f"缺少函数: {want - {n.name for n in nodes}}"
    ns = {"os": __import__("os"), "Path": Path, "uuid": __import__("uuid"),
          "logger": _Log(), "_PILImage": _FakePIL,
          "SOURCE_WEBUI_STUDIO": "webui_studio"}
    for node in nodes:
        exec(textwrap.dedent(ast.get_source_segment(src, node)), ns)  # noqa: S102
    return ns


def _load_convert_options():
    """摘出插件实例的 _avif_convert_options，用假 _cfg 验证默认值与归一化。"""
    src = (ROOT / "main.py").read_text(encoding="utf-8-sig")
    cls = next(n for n in ast.parse(src).body
               if isinstance(n, ast.ClassDef) and n.name == "ComfyUIDrawPlugin")
    node = next(n for n in cls.body
                if isinstance(n, ast.FunctionDef) and n.name == "_avif_convert_options")
    ns = {}
    exec(textwrap.dedent(ast.get_source_segment(src, node)), ns)  # noqa: S102

    class _P:
        def __init__(self, cfg):
            self.cfg = cfg

        def _cfg(self, key, default=None):
            return self.cfg.get(key, default)

    _P._avif_convert_options = ns["_avif_convert_options"]
    return _P


def main():
    ns = _load_helpers()
    sniff = ns["_sniff_image_ext"]
    sendable = ns["_sendable_image_path"]
    release = ns["_release_generated_images"]
    is_studio = ns["_is_studio_draw"]
    SAVES.clear()

    # ── Studio 只取图不发图：必须回传归档原图，避免按临时 PNG 算错 sha ──
    assert is_studio("webui_studio") is True
    assert is_studio("  webui_studio  ") is True
    assert is_studio("other_plugin") is False
    assert is_studio("") is False
    src_text = (ROOT / "main.py").read_text(encoding="utf-8-sig")
    guard = "img_path if _is_studio_draw(source) else self._sendable_path(img_path)"
    assert src_text.count(guard) == 3, "ComfyUI 与平台链路的三处产出点都必须走 Studio 守卫"

    # ── 配置读取：默认 png/99，非法目标回退，质量越界夹紧 ──────────
    _P = _load_convert_options()
    assert _P({})._avif_convert_options() == ("png", 99)
    assert _P({"avif_convert_format": "WEBP", "avif_webp_quality": 88})._avif_convert_options() == ("webp", 88)
    assert _P({"avif_convert_format": "gif", "avif_webp_quality": 0})._avif_convert_options() == ("png", 1)

    # ── 魔数识别：avif 的 ftyp brand 必须在 8:12 ──────────────────
    assert sniff(b"\x00\x00\x00\x18ftypavif\x00\x00\x00\x00mif1avif") == ".avif"
    assert sniff(b"\x89PNG\r\n\x1a\n" + b"x" * 20) == ".png"
    assert sniff(b"\xff\xd8\xff\xe0" + b"x" * 20) == ".jpg"
    assert sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == ".webp"
    assert sniff(b"GIF89a" + b"x" * 20) == ".gif"
    assert sniff(b"BM" + b"x" * 20) == ".bmp"
    assert sniff(b"nonsense-bytes", ".foo") == ".foo", "识别不出必须回退调用方后缀"

    # ── 发送前转换：avif 恒定转，webp 看开关，其它原样 ────────────
    with tempfile.TemporaryDirectory() as td:
        avif = Path(td) / "x.avif"
        avif.write_bytes(b"\x00\x00\x00\x18ftypavif")
        created = []
        out = sendable(str(avif), td, on_created=created.append)
        assert out.endswith(".png") and out != str(avif), "avif 必须转 png 副本"
        assert created == [out], "生成的副本必须登记，供发送后删除"
        assert Path(out).read_bytes().startswith(b"\x89PNG"), "副本必须是真 PNG 字节"
        assert SAVES[-1] == ("PNG", {}), "默认目标必须是 png 且不带质量参数"
        assert avif.read_bytes().startswith(b"\x00\x00\x00\x18ftypavif"), "归档原图不能被动"

        # ── 发送后清理：只删消息链里用到的副本，原图与其它临时文件不动 ──
        tracked = {out}
        assert release([Image(avif)], tracked) == [], "原图组件不得触发删除"
        assert tracked == {out} and Path(out).exists(), "未发送的副本要保留"
        assert release([Image(out)], tracked) == [out], "链里的临时 png 必须删除"
        assert not Path(out).exists() and tracked == set(), "删完要从登记表移除"
        assert avif.read_bytes().startswith(b"\x00\x00\x00\x18ftypavif"), "原图始终不能被改动"

        # ── 转换方案：avif 可转 webp，质量透传给 Pillow；非法目标回退 png ──
        out_webp = sendable(str(avif), td, target_format="webp", webp_quality=88)
        assert out_webp.endswith(".webp"), "目标 webp 时后缀必须是 .webp"
        assert SAVES[-1] == ("WEBP", {"quality": 88}), SAVES[-1]
        sendable(str(avif), td, target_format="webp")
        assert SAVES[-1] == ("WEBP", {"quality": 99}), "webp 质量默认 99"
        assert sendable(str(avif), td, target_format="gif").endswith(".png")
        assert SAVES[-1] == ("PNG", {}), "未知目标必须回退 png"

        webp = Path(td) / "x.webp"
        webp.write_bytes(b"RIFF\x00\x00\x00\x00WEBP")
        assert sendable(str(webp), td) == str(webp), "webp 默认不转（沿用旧开关）"
        assert sendable(str(webp), td, convert_webp=True, target_format="webp").endswith(".png")
        assert SAVES[-1] == ("PNG", {}), "旧 webp→png 开关不受新目标格式影响"

        png = Path(td) / "x.png"
        png.write_bytes(b"\x89PNG\r\n\x1a\n")
        assert sendable(str(png), td) == str(png), "png 必须原样发送"

    print("OK: AVIF 魔数识别 / png+webp 转码方案 / 质量 99 / 登记 / 发后清理 / 归档原图保护 / Studio sha 守卫 全部通过")


if __name__ == "__main__":
    main()
