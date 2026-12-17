# 铁律清单（全部为本机实测，动手前必读）

## A. 文档安全（最要命，务必先读）

**1. COM 的 ActiveDocument / ArtLayers.Add 在多文档下会落到错误文档。**
`app.ActiveDocument`、`doc.ArtLayers.Add()`、`doc.ArtLayers.Item(i)` 操作的是 **PS 窗口最前面的文档**，
而不是 Python 变量 `doc` 指向的那个。实测：打开自己的 base.psd 后调 `doc.ArtLayers.Add()`，
图层实际建进了用户自己开着的 `s1_clean_a3.png`；随后 `app.ActiveDocument.Close(2)` 把用户文档关掉且未保存。

**正确做法**：所有 PS 文档操作走 JSX，用 `app.documents[i]`（0 起始数组）按名定位：

```javascript
var TARGET = "base.psd", doc = null;
for (var i = 0; i < app.documents.length; i++) {
  if (app.documents[i].name === TARGET) { doc = app.documents[i]; break; }
}
if (doc === null) { throw new Error("找不到目标文档 " + TARGET); }
app.activeDocument = doc;
```

COM 侧只保留两个入口：`app.Open(path)`（打开）和 `app.DoJavaScript(jsx)`（执行）。
本 skill 脚本已内建护栏（`is_own_file()`：只操作项目 `build/`、`out/` 下的文件）。
**不要绕过脚本自己写 COM 建层代码。**

**2. `app.documents.item(N)` 报 1302「没有这种元素」。**
JSX 里 `app.documents.item(0)` / `item(1)` 都失败，必须用数组下标 `app.documents[0]`。

**3. 收尾遍历要兜住未存储文档。**
读未存储文档的 `FullName` 会抛「尚未存储该文档」。遍历 `app.Documents` 时必须 try/except。

## B. 单位与分辨率

**4. `px = pt × dpi / 72`。**
实测：72dpi 下 `ti.size=100` 的 bounds 宽 394px；300dpi 下 `ti.size=24` 的 bounds 宽 394px —— 完全一致。
即 300dpi 文档里 24pt == 100px。所以 CSS 字号 100px → JSX `ti.size = 100 * 72 / 300 = 24`。

**5. 改 dpi 必须用 JSX，且必须带 `ResampleMethod.NONE`。**
- ✅ `doc.resizeImage(undefined, undefined, 300, ResampleMethod.NONE)` → 像素尺寸不变，只改 dpi
- ❌ COM `doc.ResizeImage(None, None, 300.0)` → **重采样**，实测 1200×800 变成 5000×3333
- ❌ JSX `resizeImage(d.width, d.height, 300, ResampleMethod.NONE)` → 报 8108「不重采样时只能指定宽高分辨率之一」

**6. JSX 开头必须设 `app.preferences.rulerUnits = Units.PIXELS`。**
不设则 `ti.position` 按当前标尺单位（常为点/英寸）解释，坐标整体缩放。

## C. JSX 语法（枚举不能写数字）

**7. 以下属性在 JSX 里必须用枚举，写数字报 1226「应为枚举值」：**

| 写法 | 正确 |
|---|---|
| `app.displayDialogs = 3` | `app.displayDialogs = DialogModes.NO` |
| `ti.direction = 2` | `ti.direction = Direction.VERTICAL` |
| `doc.close(2)` | `doc.close(SaveOptions.DONOTSAVECHANGES)` |

COM 侧可以用数字（`ti.direction = 2` 在 COM 里可用），但既然全走 JSX，就统一用枚举。

**8. JSX 必须 UTF-8 BOM + CRLF。**
否则中文变乱码。用 `open(path, "w", encoding="utf-8-sig", newline="\r\n")`。

**9. 字符串转义顺序固定**：`\\` → `\"` → `\r` → `\n`。顺序错会把 `\r` 变成真换行。

**10. `lay.kind = LayerKind.TEXT` 必须在 `artLayers.add()` 之后。**
先设 kind 再 add 会报 8177。

## D. psd-tools

**11. 写中文图层名会崩。**
`PixelLayer.frompil(..., name="图形_测试块")` 抛 `UnicodeEncodeError: 'charmap' codec can't encode`（macroman）。
**做法**：基底用 ASCII 层名（`L01_bg`），进 PS 后用 JSX 改成中文名。

**12. psd-tools 的 append 顺序 = 自下而上。**
`psd.append(layer)` 依次追加，第一个在**最底层**。PS 里 `doc.ArtLayers.Item(1)` 是最上层。
实测：append L1/L2/L3 → PS ArtLayers 顺序为 L3/L2/L1。

**13. psd-tools 建出的文档是 72dpi。**
`PSDImage.new("RGB", (W,H), depth=8)` 出来的文档分辨率是 72，需在 PS 里用 JSX 改（见铁律 5）。

**14. psd-tools 对含原生文字层的 PSD 做 `composite()` 不可信。**
验收必须让 PS 自己 `duplicate()` → `flatten()` → `saveAs()`，再读回来比对。

## E. 文字层校正

**15. `ti.position` 不是墨迹框左上角，而是基线附近。**
72dpi 实测：`bounds.top ≈ position.y − 0.8 × size`，`bounds.left ≈ position.x + 1`。
**必须读真实 `bounds` 反算 delta**，不能套公式硬算。

**16. 改字号后必须重读 `bounds` 再定位。**
字号变了 bounds 就变，用旧 bounds 算的 delta 会错。

**17. 字号按「目标墨迹尺寸」反推，不按高度、也不要设固定上限。**
横排看宽度、竖排看高度：`scale = 目标宽 / 实际宽`，超出 0.89–1.12 区间才调整。

**18. 竖排规则完全不同。**
竖排（`Direction.VERTICAL`）按**高度**对齐和缩放，横排按宽度。实测竖排「日晒夜露」24pt bounds 为 24×94。

**19. 目标墨迹框要从「纯文字层 PNG」量，不能用 DOM 框。**
DOM 的 `getBoundingClientRect()` 是行框（含行高留白），不是墨迹框。
做法：渲染一张只显示文字层的透明 PNG，按每条文字的 DOM 框裁出来量 alpha>100 的范围；
量之前先把**其它**文字的 DOM 框区域 alpha 清零，避免相邻文字串扰。

**20. tracking 换算：`tracking = letter_spacing_px / font_size_px × 1000`。**
实测 24pt 下 tracking 100 → 宽 96→103px（每字约 +1.75px），即 0.1em。

## F. 字体

**21. PS 字体名用 PostScript 名，不是 CSS 名。**
CSS `"Noto Serif SC"` → PS `NotoSerifSC-Black` / `NotoSerifSC-Bold` / `NotoSerifSC-Medium` 等。
本机 2026-12-15 实测可用：NotoSerifSC 全字重、SourceHanSerifCN 全字重、STZhongsong、SimSun、
MicrosoftYaHei(-Bold)、DengXian、KaiTi、FangSong。

**22. 字体不可用时 bounds 为 0，不会报错。**
必须试字体候选时检查 `(b[2]-b[0]) > 1 && (b[3]-b[1]) > 1`，为 0 就换下一个候选。

**23. `app.textFonts` 在本机 PS 24.2 上不可用。**
`for (var i=0; i<app.textFonts.length; i++)` 报「undefined 不是对象」。要枚举字体就逐个试名。

## G. 渲染

**24. Edge 无头透明底：`--default-background-color=00000000`。**
实测输出 RGBA，角落像素 alpha=0。不加这个参数是 RGB 不透明底。

**25. 浏览器路径必须是 Windows 绝对路径的 `file://` URI。**
MSYS/Git Bash 的 `/tmp/xxx.html` 会 `ERR_FILE_NOT_FOUND`。用 `pathlib.Path(p).as_uri()`。

**26. 分层渲染靠 CSS `visibility`，不是 `display`。**
`display:none` 会改变布局；`visibility:hidden` 保留占位，只是不画。
注入的 CSS 要同时命中 `[data-layer="X"]` 和它的后代 `[data-layer="X"] *`。

**27. 注入 CSS 里的花括号不能用 `str.format()`。**
CSS 满篇 `{}`，`HIDE_TPL.format(n=ly)` 会 `KeyError: 'background'`。用 `.replace("{n}", ly)`。

**28. HTML 注释里的 `data-layer="示例"` 会被当成真图层。**
`list_layers()` 用正则扫全文，必须先剥掉 `<!-- -->`。

## H. 报告回传

**29. `DoJavaScript` 的返回值在长脚本下不可靠。**
实测：建层存盘都成功，但返回的报告字符串解析出 0 条。
**做法**：JSX 里把报告 `new File(path).open('w')` 写文件，Python 侧读文件。

**30. 报告文件用 UTF-8 读。**
JSX 写文件时设 `rf.encoding = 'UTF-8'`，Python 侧用 `encoding="utf-8-sig"` 读。
