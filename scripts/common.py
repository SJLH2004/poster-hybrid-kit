# -*- coding: utf-8 -*-
"""poster-hybrid-kit 公共工具：浏览器查找、渲染、spec 读取、字体解析。

设计要点（均为本机实测结论，详见 references/pitfalls.md）：
  - 分层渲染靠 CSS visibility 隐藏其余 data-layer，透明底靠 --default-background-color=00000000
  - 浏览器必须用 Windows 绝对路径的 file:// URI，/tmp 这类 MSYS 路径会 ERR_FILE_NOT_FOUND
  - 300dpi 文档里 px = pt * dpi / 72
"""
import json
import os
import pathlib
import re
import subprocess

BROWSER_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def find_browser():
    for p in BROWSER_CANDIDATES:
        if os.path.exists(p):
            return p
    raise RuntimeError("找不到 Edge/Chrome，请手动在 spec.json 里设置 browser 字段")


def load_spec(path):
    spec = json.load(open(path, encoding="utf-8"))
    spec["_spec_path"] = os.path.abspath(path)
    spec["_project_dir"] = os.path.abspath(spec.get("project_dir") or os.path.dirname(os.path.abspath(path)))
    return spec


def pdir(spec, *parts):
    return os.path.join(spec["_project_dir"], *parts)


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


def run_browser(exe, url, out_png=None, size=(1200, 800), dump_dom=False,
                transparent=True, timeout=180, extra=None):
    """跑一次无头浏览器。返回 stdout（dump_dom 时）或 None。"""
    args = [exe, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--force-device-scale-factor=1",
            "--window-size=%d,%d" % (size[0], size[1])]
    if transparent:
        args.append("--default-background-color=00000000")
    if out_png:
        args.append("--screenshot=%s" % out_png)
    if dump_dom:
        args.append("--dump-dom")
    if extra:
        args.extend(extra)
    args.append(url)
    r = subprocess.run(args, capture_output=True, timeout=timeout)
    if dump_dom:
        return r.stdout.decode("utf-8", "ignore")
    return None


def url_of(path):
    return pathlib.Path(os.path.abspath(path)).as_uri()


# ---------------------------------------------------------------- 字体解析
WEIGHT_SUFFIX = {
    "100": "Thin", "200": "ExtraLight", "300": "Light", "400": "Regular",
    "500": "Medium", "600": "SemiBold", "700": "Bold", "800": "ExtraBold", "900": "Black",
}

# CSS font-family -> PS 字体族前缀（本机 2026-12-15 实测以下名称全部可用）
FAMILY_ALIAS = {
    "noto serif sc": "NotoSerifSC",
    "noto sans sc": "NotoSansSC",
    "source han serif cn": "SourceHanSerifCN",
    "source han serif sc": "SourceHanSerifCN",
    "source han sans cn": "SourceHanSansCN",
    "microsoft yahei": "MicrosoftYaHei",
    "微软雅黑": "MicrosoftYaHei",
    "simsun": "SimSun",
    "宋体": "SimSun",
    "simhei": "SimHei",
    "黑体": "SimHei",
    "kaiti": "KaiTi",
    "楷体": "KaiTi",
    "fangsong": "FangSong",
    "仿宋": "FangSong",
    "stzhongsong": "STZhongsong",
    "华文中宋": "STZhongsong",
    "dengxian": "DengXian",
    "等线": "DengXian",
}

# 族内没有该字重时的降级顺序
WEIGHT_FALLBACK = {
    "Thin": ["Light", "Regular"],
    "ExtraLight": ["Light", "Regular"],
    "Light": ["Regular"],
    "Regular": ["Medium", "Regular"],
    "Medium": ["Regular", "SemiBold"],
    "SemiBold": ["Bold", "Medium"],
    "Bold": ["SemiBold", "Black"],
    "ExtraBold": ["Black", "Bold"],
    "Black": ["Bold", "Heavy"],
}

# 整个族都不可用时的兜底（按衬线/无衬线）
FAMILY_FALLBACK = {
    "serif": ["NotoSerifSC", "SourceHanSerifCN", "STZhongsong", "SimSun"],
    "sans": ["NotoSansSC", "SourceHanSansCN", "MicrosoftYaHei", "DengXian"],
}


def css_family_to_ps(family_css):
    """'\"Noto Serif SC\", serif' -> ('NotoSerifSC', 'serif')"""
    raw = (family_css or "").split(",")
    first = raw[0].strip().strip("'\"")
    key = first.lower()
    if key in FAMILY_ALIAS:
        return FAMILY_ALIAS[key], "serif" if "Serif" in FAMILY_ALIAS[key] or key in (
            "simsun", "宋体", "stzhongsong", "华文中宋", "kaiti", "楷体", "fangsong", "仿宋") else "sans"
    norm = re.sub(r"\s+", "", first)
    generic = "sans"
    for g in raw[1:]:
        g = g.strip().strip("'\"").lower()
        if g in ("serif", "sans-serif", "monospace"):
            generic = "serif" if g == "serif" else "sans"
            break
    return norm, generic


def resolve_ps_font(family_css, weight, font_map=None):
    """返回候选 PS 字体名列表（按优先级），调用方逐个试到 bounds 非空为止。"""
    fam, generic = css_family_to_ps(family_css)
    w = str(weight or "400").strip()
    suffix = WEIGHT_SUFFIX.get(w, "Regular")

    cands = []
    if font_map:
        for k in ("%s|%s" % (fam, w), "%s|%s" % (fam, suffix), fam):
            if k in font_map:
                cands.append(font_map[k])
    cands.append("%s-%s" % (fam, suffix))
    for alt in WEIGHT_FALLBACK.get(suffix, []):
        cands.append("%s-%s" % (fam, alt))
    cands.append(fam)
    for fb in FAMILY_FALLBACK.get(generic, []):
        cands.append("%s-%s" % (fb, suffix))
        cands.append("%s-Regular" % fb)
    out = []
    for c in cands:
        if c and c not in out:
            out.append(c)
    return out


def parse_rgb(css_color):
    """'rgb(58, 36, 24)' / 'rgba(...)' -> (58, 36, 24)"""
    nums = re.findall(r"[\d.]+", css_color or "")
    if len(nums) >= 3:
        return tuple(int(round(float(nums[i]))) for i in range(3))
    return (0, 0, 0)


def px_to_pt(px, dpi):
    return float(px) * 72.0 / float(dpi)


def pt_to_px(pt, dpi):
    return float(pt) * float(dpi) / 72.0


def letter_spacing_to_tracking(ls_px, font_px):
    """CSS letter-spacing(px) -> PS tracking(1/1000 em)。实测 100 == 0.1em。"""
    if not ls_px or font_px <= 0:
        return 0
    return int(round(float(ls_px) / float(font_px) * 1000.0))


def ink_bbox(rgba_arr, thresh=100, offset=(0, 0)):
    """从 RGBA 数组取 alpha 墨迹框，返回 (l, t, r, b) 文档坐标；空则 None。"""
    import numpy as np
    a = rgba_arr[..., 3]
    ys, xs = np.where(a > thresh)
    if ys.size == 0:
        return None
    ox, oy = offset
    return (int(xs.min()) + ox, int(ys.min()) + oy, int(xs.max()) + ox, int(ys.max()) + oy)
