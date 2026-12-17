# -*- coding: utf-8 -*-
"""Step 3：PS 展平导出 300dpi 成稿 + 与 HTML 基准逐像素比对。

用法：
    python verify_export.py --specs spec.json [--poster 01] [--no-export]

产出（out/）：
    <name>_<id>.png          展平后的成稿（写入 dpi 元数据）
    build/<id>/compare.png   左 HTML 基准 / 右 PS 成稿 / 差值热图
    build/<id>/verify.json   量化指标

验收只认 PS 实际渲染图。psd-tools 对含原生文字层的 PSD 做 composite() 不可信，
所以这里让 PS 自己 Duplicate -> Flatten -> SaveAs，再读回来比对。
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image
from psd_tools import PSDImage
import win32com.client

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_spec, pdir, ensure_dir


# ============================================================
# 安全护栏：只操作自己生成的 PSD，绝不碰用户已开文档
# ============================================================
def snapshot_user_docs(app):
    out = set()
    for i in range(1, app.Documents.Count + 1):
        try:
            out.add(app.Documents.Item(i).FullName)
        except Exception:
            pass
    return out


def is_own_file(path, project_dir):
    """判断文档是否属于本项目自己生成的产物（build/ 或 out/ 下）。
    只拒绝项目目录之外的文档 —— 那一定是用户自己开的文件。"""
    if not path:
        return False
    p = path.replace("\\", "/").lower()
    root = project_dir.replace("\\", "/").lower().rstrip("/")
    return p.startswith(root + "/build/") or p.startswith(root + "/out/")


def activate(app, doc):
    """用 JSX 按名定位并激活（COM 的 ActiveDocument 在多文档下会落到别的文档）。"""
    name = doc.Name
    jsx = ("var t=%s, d=null;"
           "for(var i=0;i<app.documents.length;i++){if(app.documents[i].name===t){d=app.documents[i];break;}}"
           "if(d===null){throw new Error('找不到 '+t);}"
           "app.activeDocument=d; app.bringToFront(); app.activeDocument.name;") % json.dumps(name)
    got = app.DoJavaScript(jsx)
    if str(got).strip() != name:
        raise RuntimeError("激活失败：期望 %s 实得 %s" % (name, got))
    return name


FLATTEN_JSX = """
app.displayDialogs = DialogModes.NO;
app.preferences.rulerUnits = Units.PIXELS;
var t = %s, doc = null;
for (var i = 0; i < app.documents.length; i++) {
  if (app.documents[i].name === t) { doc = app.documents[i]; break; }
}
if (doc === null) { throw new Error('找不到 ' + t); }
app.activeDocument = doc;
var d2 = doc.duplicate();
d2.flatten();
var f = new File(%s);
d2.saveAs(f, new PNGSaveOptions(), true, Extension.LOWERCASE);
d2.close(SaveOptions.DONOTSAVECHANGES);
"""


def export_flat(app, psd_path, png_path, user_docs, project_dir):
    doc = app.Open(psd_path)
    full = (doc.FullName or "")
    if not is_own_file(full, project_dir):
        raise RuntimeError("拒绝操作项目外文档（可能是你自己开的文件）: %s" % full)
    name = activate(app, doc)
    jsx = FLATTEN_JSX % (json.dumps(name), json.dumps(png_path.replace("\\", "/")))
    app.DoJavaScript(jsx)
    # 只关本项目自己的文档（未存储的文档读 FullName 会抛错，要兜住）
    for i in range(app.Documents.Count, 0, -1):
        try:
            d = app.Documents.Item(i)
            full = d.FullName or ""
        except Exception:
            continue
        if is_own_file(full, project_dir):
            try:
                d.Close(2)
            except Exception:
                pass


def compare(ref_png, out_png, cmp_png, dpi):
    ref = Image.open(ref_png).convert("RGB")
    got = Image.open(out_png).convert("RGB")
    if ref.size != got.size:
        print("     ⚠ 尺寸不一致 %s vs %s，按基准重采样后比对" % (ref.size, got.size))
        got = got.resize(ref.size, Image.LANCZOS)
    A = np.asarray(ref).astype(np.int16)
    B = np.asarray(got).astype(np.int16)
    diff = np.abs(A - B).max(axis=2)
    stat = dict(size=list(ref.size),
                mean_abs=round(float(diff.mean()), 3),
                pct_over_40=round(float((diff > 40).mean() * 100), 4),
                pct_over_120=round(float((diff > 120).mean() * 100), 4),
                max_diff=int(diff.max()))
    # 差值热图（放大 4 倍亮度便于目视）
    heat = np.clip(diff.astype(np.float32) * 4, 0, 255).astype(np.uint8)
    heat_rgb = np.stack([heat, heat // 3, heat // 3], axis=2)
    W, H = ref.size
    s = 900.0 / max(W, H)
    tw, th = int(W * s), int(H * s)
    canvas = Image.new("RGB", (tw * 3 + 40, th + 20), (30, 30, 30))
    for i, im in enumerate([ref, got, Image.fromarray(heat_rgb)]):
        canvas.paste(im.resize((tw, th), Image.LANCZOS), (i * (tw + 20), 10))
    canvas.save(cmp_png)
    return stat


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--specs", required=True)
    ap.add_argument("--poster")
    ap.add_argument("--no-export", action="store_true", help="跳过导出，只比对已有成稿")
    a = ap.parse_args()

    spec = load_spec(a.specs)
    dpi = spec["canvas"]["dpi"]
    app = None
    user_docs = set()
    if not a.no_export:
        app = win32com.client.Dispatch("Photoshop.Application")
        app.DisplayDialogs = 3
        user_docs = snapshot_user_docs(app)
        if user_docs:
            print("PS 里已有 %d 个文档，本脚本不会改动它们" % len(user_docs))

    all_stat = {}
    for poster in spec["posters"]:
        pid = poster["id"]
        if a.poster and pid != a.poster:
            continue
        outdir = pdir(spec, "build", pid)
        rep = json.load(open(os.path.join(outdir, "assemble_report.json"), encoding="utf-8"))
        final_psd = rep["final"]
        name = poster.get("name", pid)
        out_png = pdir(spec, "out", "%s_%s.png" % (name, pid))
        ensure_dir(os.path.dirname(out_png))

        print("[%s] 展平导出" % pid)
        if not a.no_export:
            export_flat(app, final_psd, out_png, user_docs, spec["_project_dir"])
        # 写 dpi 元数据（PS 存的 PNG 有时是 72，交付要求 300）
        im = Image.open(out_png)
        im.save(out_png, dpi=(dpi, dpi))
        print("     -> %s  %s  %ddpi" % (out_png, im.size, dpi))

        stat = compare(os.path.join(outdir, "full.png"), out_png,
                       os.path.join(outdir, "compare.png"), dpi)
        stat["texts_ok"] = sum(1 for r in rep["report"] if r["ok"])
        stat["texts_total"] = len(rep["report"])
        stat["texts_failed"] = len(rep["failed"])
        all_stat[pid] = stat
        print("     平均差 %.2f | 差>40 %.3f%% | 差>120 %.3f%% | 文字 %d/%d 合格" % (
            stat["mean_abs"], stat["pct_over_40"], stat["pct_over_120"],
            stat["texts_ok"], stat["texts_total"]))
        json.dump(stat, open(os.path.join(outdir, "verify.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

    print("\n=== 汇总 ===")
    for pid, s in all_stat.items():
        flag = "OK" if s["mean_abs"] < 6 and s["pct_over_120"] < 0.5 else "待查"
        print("  %s  %-6s 平均差 %.2f  差>120 %.3f%%  文字 %d/%d" % (
            pid, flag, s["mean_abs"], s["pct_over_120"], s["texts_ok"], s["texts_total"]))
    print("verify_export 完成")


if __name__ == "__main__":
    main()
