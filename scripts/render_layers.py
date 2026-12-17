# -*- coding: utf-8 -*-
"""Step 1：HTML -> 分层透明 PNG + 文字真值 JSON（含逐条墨迹框）。

用法：
    python render_layers.py --specs spec.json [--poster 01]

每张海报产出（build/<id>/）：
    layer_<层名>.png     每个 data-layer 一张透明底 PNG
    full.png             整页合成（验收基准）
    text_truth.json      每条 data-text 的几何 / 字体 / 颜色 / 竖排 / 墨迹框 / PS 字号候选

HTML 约定（必须遵守，否则取不到真值）：
    - 每个要独立成层的容器加 data-layer="层名"
    - 每个要变成 PS 原生文字层的元素加 data-text="标签"，元素文本即文字内容
    - 文字元素统一放在一个 data-layer 里（默认层名 text，可用 spec 的 text_layer 改）
    - 竖排用 CSS writing-mode:vertical-rl，工具自动识别
    - 字号用 px 写死，不要用 em/rem（换算会漂）
"""
import argparse
import html as _html
import json
import os
import re
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (find_browser, load_spec, pdir, ensure_dir, run_browser, url_of,
                    parse_rgb, resolve_ps_font, letter_spacing_to_tracking)

HIDE_TPL = """<style id="__hide">
html,body{background:transparent !important}
[data-layer]{visibility:hidden !important}
[data-layer="{n}"],[data-layer="{n}"] *{visibility:visible !important}
</style>"""

# 只显示文字层：隐藏所有图形层，只留文字层
TEXT_ONLY_TPL = """<style id="__textonly">
html,body{background:transparent !important}
[data-layer]:not([data-layer="{n}"]):not([data-layer="{n}"] *),
[data-layer]:not([data-layer="{n}"]):not([data-layer="{n}"] *) *{{visibility:hidden !important}}
[data-layer="{n}"],[data-layer="{n}"] *{visibility:visible !important}
</style>"""

PROBE_JS = """<script>
window.addEventListener('load', function(){
  var out=[];
  document.querySelectorAll('[data-text]').forEach(function(e, i){
    var r=e.getBoundingClientRect();
    var cs=getComputedStyle(e);
    var rng=document.createRange();
    rng.selectNodeContents(e);
    var rects=Array.prototype.slice.call(rng.getClientRects());
    var lines=[];
    if(rects.length<=1){ lines=[e.textContent]; }
    else {
      var buf='', curTop=null;
      var walk=document.createTreeWalker(e, NodeFilter.SHOW_TEXT, null);
      var n;
      while(n=walk.nextNode()){
        for(var k=0;k<n.length;k++){
          var rr=document.createRange(); rr.setStart(n,k); rr.setEnd(n,k+1);
          var b=rr.getBoundingClientRect();
          if(b.height===0 && b.width===0){ buf+=n.data[k]; continue; }
          if(curTop===null) curTop=b.top;
          if(Math.abs(b.top-curTop)>2){ lines.push(buf); buf=''; curTop=b.top; }
          buf+=n.data[k];
        }
      }
      if(buf) lines.push(buf);
    }
    var wm=cs.writingMode||'horizontal-tb';
    var vert=(wm.indexOf('vertical')===0);
    var fs=parseFloat(cs.fontSize)||16;
    var ls=cs.letterSpacing;
    ls=(ls==='normal'||!ls)?0:parseFloat(ls);
    out.push({
      i:i, tag:e.getAttribute('data-text')||('t'+i),
      id:e.id||'', text:e.textContent, lines:lines, vertical:vert,
      x:r.left, y:r.top, w:r.width, h:r.height,
      rects:rects.map(function(q){return {x:q.left,y:q.top,w:q.width,h:q.height};}),
      font_family:cs.fontFamily, font_size:fs, font_weight:cs.fontWeight,
      color:cs.color, letter_spacing:ls, line_height:cs.lineHeight,
      text_align:cs.textAlign, opacity:cs.opacity
    });
  });
  document.title='PROBE'+JSON.stringify(out);
});
</script>"""


def strip_comments(html_text):
    """去掉 <!-- --> 注释，否则注释里的示例 data-layer 会被当成真图层。"""
    return re.sub(r"<!--.*?-->", "", html_text, flags=re.S)


def list_layers(html_text):
    return list(dict.fromkeys(re.findall(r'data-layer="([^"]+)"', strip_comments(html_text))))


def detect_text_layer(html_text, layers, configured):
    """文字层 = 含 data-text 的那个 data-layer；找不到就用配置的。"""
    clean = strip_comments(html_text)
    for ly in layers:
        m = re.search(r'data-layer="%s"[^>]*>(.*?)(?=<div data-layer=|</body>)' % re.escape(ly),
                      clean, re.S)
        if m and 'data-text=' in m.group(1):
            return ly
    return configured


def measure_ink(text_png, items, pad=2):
    """在纯文字层 PNG 上逐条量墨迹框；先屏蔽其它文字元素的 DOM 框，避免串扰。"""
    arr = np.asarray(Image.open(text_png).convert("RGBA")).copy()
    H, W = arr.shape[:2]
    boxes = []
    for it in items:
        x0 = max(0, int(it["x"]) - pad); y0 = max(0, int(it["y"]) - pad)
        x1 = min(W, int(it["x"] + it["w"]) + pad); y1 = min(H, int(it["y"] + it["h"]) + pad)
        boxes.append((x0, y0, x1, y1))

    # 重叠检测：两条文字 DOM 框相交则无法分离，标记出来
    overlaps = set()
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            if not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]):
                overlaps.add(i); overlaps.add(j)

    for i, it in enumerate(items):
        x0, y0, x1, y1 = boxes[i]
        if x1 <= x0 or y1 <= y0:
            it["ink_bbox"] = None
            it["ink_overlap"] = False
            continue
        masked = arr.copy()
        for j, (bx0, by0, bx1, by1) in enumerate(boxes):
            if j == i:
                continue
            masked[by0:by1, bx0:bx1, 3] = 0
        sub = masked[y0:y1, x0:x1, 3]
        ys, xs = np.where(sub > 100)
        if ys.size == 0:
            it["ink_bbox"] = None
        else:
            it["ink_bbox"] = [int(xs.min()) + x0, int(ys.min()) + y0,
                              int(xs.max()) + x0, int(ys.max()) + y0]
        it["ink_overlap"] = i in overlaps
    return items


def render_poster(spec, poster, browser):
    pid = poster["id"]
    src = pdir(spec, poster["html"])
    outdir = ensure_dir(pdir(spec, "build", pid))
    html_text = open(src, encoding="utf-8").read()
    W, H = spec["canvas"]["width"], spec["canvas"]["height"]
    size = (W, H)

    layers = list_layers(html_text)
    if not layers:
        raise RuntimeError("%s 里没有 data-layer，无法分层" % src)
    text_layer = detect_text_layer(html_text, layers,
                                   poster.get("text_layer") or spec.get("text_layer") or "text")
    graphic_layers = poster.get("graphic_layers") or [l for l in layers if l != text_layer]
    print("[%s] 画布 %dx%d @%ddpi" % (pid, W, H, spec["canvas"]["dpi"]))
    print("     图形层 %s" % graphic_layers)
    print("     文字层 %s" % text_layer)

    # ---- 1) 逐层透明渲染 ----
    for ly in layers:
        page = os.path.join(outdir, "_only_%s.html" % ly)
        open(page, "w", encoding="utf-8").write(
            html_text.replace("</head>", HIDE_TPL.replace("{n}", ly) + "</head>"))
        png = os.path.join(outdir, "layer_%s.png" % ly)
        run_browser(browser, url_of(page), out_png=png, size=size, transparent=True)
        im = Image.open(png).convert("RGBA")
        a = np.asarray(im)[..., 3]
        ys, xs = np.where(a > 8)
        bbox = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())) if xs.size else None
        print("     layer %-14s bbox=%s" % (ly, bbox))
        os.remove(page)

    # ---- 2) 整页合成（验收基准）----
    full = os.path.join(outdir, "full.png")
    run_browser(browser, url_of(src), out_png=full, size=size, transparent=False)
    print("     full -> full.png")

    # ---- 3) 文字真值 ----
    page = os.path.join(outdir, "_probe.html")
    open(page, "w", encoding="utf-8").write(html_text.replace("</body>", PROBE_JS + "</body>"))
    dom = run_browser(browser, url_of(page), size=size, dump_dom=True, transparent=False)
    os.remove(page)
    m = re.search(r"<title>PROBE(.*?)</title>", dom, re.S)
    if not m:
        raise RuntimeError("[%s] DOM 探针失败：没取到 PROBE 标题" % pid)
    items = json.loads(_html.unescape(m.group(1)))
    if not items:
        raise RuntimeError("[%s] 页面里没有 data-text 元素" % pid)

    # ---- 4) 纯文字层渲染 -> 逐条墨迹框 ----
    tpage = os.path.join(outdir, "_textonly.html")
    open(tpage, "w", encoding="utf-8").write(
        html_text.replace("</head>", TEXT_ONLY_TPL.replace("{n}", text_layer) + "</head>"))
    tpng = os.path.join(outdir, "text_only.png")
    run_browser(browser, url_of(tpage), out_png=tpng, size=size, transparent=True)
    os.remove(tpage)
    items = measure_ink(tpng, items)

    dpi = spec["canvas"]["dpi"]
    font_map = spec.get("font_map") or {}
    bad = 0
    for it in items:
        it["rgb"] = list(parse_rgb(it["color"]))
        it["ps_font_candidates"] = resolve_ps_font(it["font_family"], it["font_weight"], font_map)
        it["ps_tracking"] = letter_spacing_to_tracking(it["letter_spacing"], it["font_size"])
        it["pt_size"] = round(it["font_size"] * 72.0 / dpi, 3)
        if it["ink_bbox"] is None:
            bad += 1
        if it["ink_overlap"]:
            print("     ⚠ 文字 %d(%s) 与其它文字框重叠，墨迹框可能不准" % (it["i"], it["tag"]))
    if bad:
        print("     ⚠ %d 条文字量不到墨迹框（元素可能是空的或被裁掉）" % bad)

    truth = dict(poster=pid, canvas=spec["canvas"], text_layer=text_layer,
                 graphic_layers=graphic_layers, items=items)
    tj = os.path.join(outdir, "text_truth.json")
    json.dump(truth, open(tj, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("     文字 %d 条 -> text_truth.json" % len(items))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--specs", required=True)
    ap.add_argument("--poster", help="只处理某一张（id）")
    a = ap.parse_args()

    spec = load_spec(a.specs)
    browser = spec.get("browser") or find_browser()
    for poster in spec["posters"]:
        if a.poster and poster["id"] != a.poster:
            continue
        render_poster(spec, poster, browser)
    print("render_layers 完成")


if __name__ == "__main__":
    main()
