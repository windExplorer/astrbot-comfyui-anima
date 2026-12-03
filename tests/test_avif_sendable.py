"""AVIF 发图兼容自检（v8.14.9）。

QQ（NapCat highway / QQ 官方机器人）只接受 jpg/png/gif/webp/bmp，avif 会被
服务端拒收并报 `highway upload error_code=921`。这里用 ast 从 main.py 摘出
两个纯函数单独执行，本地无需 astrbot 运行时即可验证：
  · _sniff_image_ext      —— 按魔数定后缀（防止 avif 字节被存成 .png）
  · _sendable_image_path  —— 发送前 avif 恒定转 png、webp 按开关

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

    def save(self, p, fmt):
        Path(p).write_bytes(b"\x89PNG\r\n\x1a\nFAKE")


class _FakePIL:
    @staticmethod
    def open(p):
        return _FakeIm()


def _load_helpers() -> dict:
    src = (ROOT / "main.py").read_text(encoding="utf-8-sig")
    tree = ast.parse(src)
    want = {"_sniff_image_ext", "_sendable_image_path"}
    nodes = [
        n for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name in want
    ]
    assert {n.name for n in nodes} == want, f"缺少函数: {want - {n.name for n in nodes}}"
    ns = {"os": __import__("os"), "Path": Path, "uuid": __import__("uuid"),
          "logger": _Log(), "_PILImage": _FakePIL}
    for node in nodes:
        exec(textwrap.dedent(ast.get_source_segment(src, node)), ns)  # noqa: S102
    return ns


def main():
    ns = _load_helpers()
    sniff = ns["_sniff_image_ext"]
    sendable = ns["_sendable_image_path"]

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
        out = sendable(str(avif), td)
        assert out.endswith(".png") and out != str(avif), "avif 必须转 png 副本"
        assert Path(out).read_bytes().startswith(b"\x89PNG"), "副本必须是真 PNG 字节"
        assert avif.read_bytes().startswith(b"\x00\x00\x00\x18ftypavif"), "归档原图不能被动"

        webp = Path(td) / "x.webp"
        webp.write_bytes(b"RIFF\x00\x00\x00\x00WEBP")
        assert sendable(str(webp), td) == str(webp), "webp 默认不转（沿用旧开关）"
        assert sendable(str(webp), td, convert_webp=True).endswith(".png")

        png = Path(td) / "x.png"
        png.write_bytes(b"\x89PNG\r\n\x1a\n")
        assert sendable(str(png), td) == str(png), "png 必须原样发送"

    print("OK: AVIF 魔数识别 / 发图转码 / 归档原图保护 全部通过")


if __name__ == "__main__":
    main()
