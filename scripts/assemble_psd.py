# -*- coding: utf-8 -*-
"""Step 2：分层 PNG + 文字真值 -> 可编辑 PSD（图形像素层 + PS 原生文字层）。

用法：
    python assemble_psd.py --specs spec.json [--poster 01]

架构（重要）：
  psd-tools 建基底 PSD -> 生成一个「自包含 JSX」-> 用 JSX 一次性在 PS 里完成
  「改 dpi + 建全部文字层 + 逐层读 bounds 校正 + 存盘」。

为什么全部走 JSX、不用 COM 建层：
  COM 的 app.ActiveDocument / doc.ArtLayers.Add 在多文档下会落到 PS 窗口最前的文档，
  而不是我们打开的那个 —— 实测会把图层建到用户自己开着的文件里。
  JSX 侧用 app.documents[i]（0 起始数组）精确定位，且 app.documents.item(N) 会报 1302。
  故：本脚本只在 JSX 里操作文档，COM 仅用于 DoJavaScript 这一个入口。

安全护栏：
  - 启动时快照 PS 里已打开的文档；目标文档若在其中则拒绝执行
  - JSX 开头按名定位文档，找不到立即抛错
  - 收尾只关自己打开的文档
"""
import argparse
import json
import os
import sys

from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer
import win32com.client

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_spec, pdir, ensure_dir


def snapshot_user_docs(app):
    out = set()
    for i in range(1, app.Documents.Count + 1):
        try:
            out.add(app.Documents.Item(i).FullName)
        except Exception:
            pass
    return out


def is_own_file(path, project_dir):
    """文档是否属于本项目自己生成的产物（build/ 或 out/ 下）。
    项目目录之外的一律视为用户自己的文件，绝不改动。"""
    if not path:
        return False
    p = path.replace("\\", "/").lower()
    root = project_dir.replace("\\", "/").lower().rstrip("/")
    return p.startswith(root + "/build/") or p.startswith(root + "/out/")


def ascii_name(idx, key):
    safe = "".join(c if (c.isascii() and (c.isalnum() or c in "_-")) else "_" for c in key)
    return "L%02d_%s" % (idx, safe[:40])


def build_base(spec, poster, truth, outdir):
    W = spec["canvas"]["width"]; H = spec["canvas"]["height"]
    psd = PSDImage.new("RGB", (W, H), depth=8)
    name_map = []
    for i, ly in enumerate(truth["graphic_layers"]):
        png = os.path.join(outdir, "layer_%s.png" % ly)
        if not os.path.exists(png):
            print("     ⚠ 缺图层 %s，跳过" % ly)
            continue
        im = Image.open(png).convert("RGBA")
        if im.size != (W, H):
            print("     ⚠ 图层 %s 尺寸 %s != 画布 %s，重采样" % (ly, im.size, (W, H)))
            im = im.resize((W, H), Image.LANCZOS)
        an = ascii_name(i, ly)
        psd.append(PixelLayer.frompil(im, psd, name=an, top=0, left=0))
        name_map.append(dict(ascii=an, key=ly,
                             cn=poster.get("layer_names", {}).get(ly, "图形_%s" % ly)))
    base = os.path.join(outdir, "base.psd")
    psd.save(base)
    return base, name_map


def js_escape(s):
    return (s.replace("\\", "\\\\").replace('"', '\\"')
             .replace("\r", "\\r").replace("\n", "\\n"))


def jsq(s):
    return '"' + js_escape(s) + '"'


def build_jsx(doc_name, dpi, name_map, items, final_path, report_path):
    L = []
    L.append("// poster-hybrid-kit assemble (auto-generated)")
    L.append("#target photoshop")
    L.append("app.displayDialogs = DialogModes.NO;")
    L.append("app.preferences.rulerUnits = Units.PIXELS;")
    L.append("app.preferences.typeUnits = TypeUnits.PIXELS;")
    L.append("")
    L.append("// ---- 精确定位目标文档（0 起始数组；item(N) 会报 1302）----")
    L.append("var TARGET = %s;" % jsq(doc_name))
    L.append("var doc = null;")
    L.append("for (var i = 0; i < app.documents.length; i++) {")
    L.append("  if (app.documents[i].name === TARGET) { doc = app.documents[i]; break; }")
    L.append("}")
    L.append("if (doc === null) { throw new Error('找不到目标文档 ' + TARGET); }")
    L.append("app.activeDocument = doc;")
    L.append("app.bringToFront();")
    L.append("")
    L.append("// ---- 只改分辨率，不重采样（像素尺寸必须不变）----")
    L.append("doc.resizeImage(undefined, undefined, %s, ResampleMethod.NONE);" % float(dpi))
    L.append("")
    L.append("// ---- 图形层改中文名 ----")
    L.append("var REN = [")
    for nm in name_map:
        L.append("  {a:%s, c:%s}," % (jsq(nm["ascii"]), jsq(nm["cn"])))
    L.append("];")
    L.append("for (var i = 0; i < REN.length; i++) {")
    L.append("  for (var k = 0; k < doc.artLayers.length; k++) {")
    L.append("    if (doc.artLayers[k].name === REN[i].a) { doc.artLayers[k].name = REN[i].c; break; }")
    L.append("  }")
    L.append("}")
    L.append("")
    L.append("// ---- 清掉可能残留的文字层（防重复运行叠加）----")
    L.append("for (var k = doc.artLayers.length - 1; k >= 0; k--) {")
    L.append("  if (doc.artLayers[k].kind === LayerKind.TEXT) { doc.artLayers[k].remove(); }")
    L.append("}")
    L.append("")
    L.append("// ---- 文字层规格 ----")
    L.append("var SPECS = [")
    for it in items:
        text = "\r".join(it["lines"]) if it.get("lines") else it["text"]
        if not text.strip() or not it.get("ink_bbox"):
            continue
        L.append("  {i:%d, tag:%s, t:%s, cands:[%s], pt:%s, trk:%d, vert:%s, rgb:[%d,%d,%d], tgt:[%d,%d,%d,%d]}," % (
            it["i"], jsq(it["tag"]), jsq(text),
            ",".join(jsq(c) for c in it["ps_font_candidates"]),
            it["pt_size"], int(it.get("ps_tracking") or 0),
            "true" if it.get("vertical") else "false",
            it["rgb"][0], it["rgb"][1], it["rgb"][2],
            it["ink_bbox"][0], it["ink_bbox"][1], it["ink_bbox"][2], it["ink_bbox"][3]))
    L.append("];")
    L.append("")
    L.append("var REPORT = [];")
    L.append("for (var n = 0; n < SPECS.length; n++) {")
    L.append("  var s = SPECS[n];")
    L.append("  var lay = null, usedFont = '';")
    L.append("  for (var f = 0; f < s.cands.length; f++) {")
    L.append("    var l = doc.artLayers.add();")
    L.append("    l.kind = LayerKind.TEXT;")
    L.append("    var ti = l.textItem;")
    L.append("    ti.contents = s.t;")
    L.append("    var ok = true;")
    L.append("    try { ti.font = s.cands[f]; } catch (e) { ok = false; }")
    L.append("    if (ok) {")
    L.append("      ti.size = s.pt;")
    L.append("      ti.position = [s.tgt[0], s.tgt[3]];")
    L.append("      var b0 = l.bounds;")
    L.append("      if ((b0[2] - b0[0]) > 1 && (b0[3] - b0[1]) > 1) { lay = l; usedFont = s.cands[f]; break; }")
    L.append("    }")
    L.append("    l.remove();")
    L.append("  }")
    L.append("  if (lay === null) {")
    L.append("    REPORT.push({tag:s.tag, ok:false, why:'字体全部不可用'});")
    L.append("    continue;")
    L.append("  }")
    L.append("  lay.name = '文本_' + (s.i < 10 ? '0' : '') + s.i + '_' + s.tag;")
    L.append("  var ti2 = lay.textItem;")
    L.append("  if (s.vert) { ti2.direction = Direction.VERTICAL; }")
    L.append("  if (s.trk) { try { ti2.tracking = s.trk; } catch (e) {} }")
    L.append("  var col = new SolidColor();")
    L.append("  col.rgb.red = s.rgb[0]; col.rgb.green = s.rgb[1]; col.rgb.blue = s.rgb[2];")
    L.append("  ti2.color = col;")
    L.append("")
    L.append("  var tw = s.tgt[2] - s.tgt[0] + 1, th = s.tgt[3] - s.tgt[1] + 1;")
    L.append("  var b = lay.bounds;")
    L.append("  var bw = b[2] - b[0], bh = b[3] - b[1];")
    L.append("  var scale = s.vert ? (th / Math.max(bh, 1)) : (tw / Math.max(bw, 1));")
    L.append("  if (scale > 1.12 || scale < 0.89) {")
    L.append("    ti2.size = Math.max(1, Math.min(2000, Math.round(ti2.size * scale * 1000) / 1000));")
    L.append("    b = lay.bounds;")
    L.append("  }")
    L.append("  var p = ti2.position;")
    L.append("  ti2.position = [p[0] + s.tgt[0] - b[0], p[1] + s.tgt[1] - b[1]];")
    L.append("  var b2 = lay.bounds;")
    L.append("  REPORT.push({")
    L.append("    tag:s.tag, ok:(Math.abs(b2[0]-s.tgt[0])<=3 && Math.abs(b2[1]-s.tgt[1])<=3),")
    L.append("    font:usedFont, pt:Math.round(ti2.size*100)/100,")
    L.append("    tgt:s.tgt, got:[Math.round(b2[0]),Math.round(b2[1]),Math.round(b2[2]),Math.round(b2[3])],")
    L.append("    err:[Math.round(Math.abs(b2[0]-s.tgt[0])), Math.round(Math.abs(b2[1]-s.tgt[1])),")
    L.append("         Math.round(Math.abs((b2[2]-b2[0])-tw)), Math.round(Math.abs((b2[3]-b2[1])-th))]")
    L.append("  });")
    L.append("}")
    L.append("")
    L.append("// ---- 存盘 ----")
    L.append("var outFile = new File(%s);" % jsq(final_path.replace("\\", "/")))
    L.append("doc.saveAs(outFile, new PhotoshopSaveOptions(), true, Extension.LOWERCASE);")
    L.append("")
    L.append("// ---- 报告写文件（DoJavaScript 的返回值在长脚本下不可靠）----")
    L.append("var s2 = '';")
    L.append("for (var r = 0; r < REPORT.length; r++) {")
    L.append("  var q = REPORT[r];")
    L.append("  if (q.why) { s2 += q.tag + '|FAIL|' + q.why + '\\n'; continue; }")
    L.append("  s2 += q.tag + '|' + (q.ok ? 'OK' : 'BAD') + '|' + q.font + '|' + q.pt + '|' +")
    L.append("        q.err.join(',') + '|' + q.tgt.join(',') + '|' + q.got.join(',') + '\\n';")
    L.append("}")
    L.append("var rf = new File(%s);" % jsq(report_path.replace("\\", "/")))
    L.append("rf.encoding = 'UTF-8';")
    L.append("rf.open('w'); rf.write(s2); rf.close();")
    L.append("'done';")
    return "\n".join(L)


def parse_report(raw):
    report, failed = [], []
    for line in str(raw).splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("|")
        if len(parts) >= 3 and parts[1] == "FAIL":
            failed.append((parts[0], parts[2]))
            continue
        if len(parts) < 7:
            continue
        tag, status, font, pt, err, tgt, got = parts[:7]
        try:
            report.append(dict(tag=tag, ok=(status == "OK"), font=font, pt=float(pt),
                               err=[int(x) for x in err.split(",")],
                               target=[int(x) for x in tgt.split(",")],
                               got=[int(x) for x in got.split(",")]))
        except ValueError:
            continue
    return report, failed


def assemble(spec, poster, app, user_docs, project_dir):
    pid = poster["id"]
    outdir = pdir(spec, "build", pid)
    truth = json.load(open(os.path.join(outdir, "text_truth.json"), encoding="utf-8"))
    dpi = spec["canvas"]["dpi"]

    print("[%s] 建基底 PSD" % pid)
    base, name_map = build_base(spec, poster, truth, outdir)

    doc = app.Open(base)
    full = (doc.FullName or "")
    if not is_own_file(full, project_dir):
        raise RuntimeError("拒绝操作项目外文档（可能是你自己开的文件）: %s" % full)
    doc_name = doc.Name
    print("     已打开 %s（PS 内共 %d 个文档）" % (doc_name, app.Documents.Count))

    final = pdir(spec, "out", "%s_%s.psd" % (poster.get("name", pid), pid))
    ensure_dir(os.path.dirname(final))
    report_path = os.path.join(outdir, "assemble_report.txt")
    if os.path.exists(report_path):
        os.remove(report_path)
    jsx = build_jsx(doc_name, dpi, name_map, truth["items"], final, report_path)
    jsx_path = os.path.join(outdir, "assemble.jsx")
    with open(jsx_path, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(jsx)

    print("     执行 JSX（建层 + 校正 + 存盘）...")
    app.DoJavaScript(jsx)
    raw = ""
    if os.path.exists(report_path):
        raw = open(report_path, encoding="utf-8-sig").read()
    report, failed = parse_report(raw)
    if not report and not failed:
        print("     ⚠ 报告为空，检查 %s" % report_path)

    for r in report:
        print("     %s %-16s %-22s pt=%-8s 误差 L%d T%d W%d H%d" % (
            "✓" if r["ok"] else "✗", r["tag"][:16], r["font"][:22], r["pt"],
            r["err"][0], r["err"][1], r["err"][2], r["err"][3]))
    for t, why in failed:
        print("     ✗ %-16s %s" % (t[:16], why))

    rj = os.path.join(outdir, "assemble_report.json")
    json.dump(dict(poster=pid, final=final, report=report, failed=failed),
              open(rj, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    bad = [r for r in report if not r["ok"]]
    print("     -> %s" % final)
    print("     文字 %d 条：合格 %d / 待查 %d / 失败 %d" % (
        len(report), len(report) - len(bad), len(bad), len(failed)))
    return final


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--specs", required=True)
    ap.add_argument("--poster")
    a = ap.parse_args()

    spec = load_spec(a.specs)
    app = win32com.client.Dispatch("Photoshop.Application")
    app.DisplayDialogs = 3
    user_docs = snapshot_user_docs(app)
    print("PS %s" % app.Version)
    if user_docs:
        print("PS 里已有 %d 个文档，本脚本不会改动它们：" % len(user_docs))
        for u in sorted(user_docs):
            print("   %s" % u)
    try:
        for poster in spec["posters"]:
            if a.poster and poster["id"] != a.poster:
                continue
            assemble(spec, poster, app, user_docs, spec["_project_dir"])
    finally:
        for i in range(app.Documents.Count, 0, -1):
            try:
                d = app.Documents.Item(i)
            except Exception:
                continue
            if is_own_file(d.FullName or "", spec["_project_dir"]):
                try:
                    d.Close(2)
                except Exception:
                    pass
    print("assemble_psd 完成")


if __name__ == "__main__":
    main()
