---
name: poster-hybrid-kit
description: 信息可视化海报混合工作流——HTML/CSS 精确排版 + Illustrator 矢量图形 + Photoshop 原生可编辑文字层，一条链路产出「图形是像素层、文字双击可改、数据零错」的 A3 交付稿。遇到「做海报」「信息可视化海报」「A3 海报」「系列海报」「海报要可编辑」「海报文字改不了」「海报排版丑像后台面板」「海报缺图形元素」「PSD 文字是像素」「把 HTML 海报转成 PSD」「海报数据要准」「海报要有系列感」「交付可编辑 PSD」时触发。适用于需要精确数据排版 + 可编辑工程文件 + 高美学的海报/展板/信息图任务。
agent_created: true
---

# poster-hybrid-kit

**核心思路**：让每种工具只干它最擅长的事。

| 环节 | 用什么 | 为什么 |
|---|---|---|
| 版式与数据 | **HTML/CSS** | 数字零错、改稿秒级、字距行距精确可控 |
| 主视觉与装饰图形 | **Illustrator**（或 HTML 画） | 矢量图形元素，美学上限 |
| 合成与文字 | **Photoshop** | 原生文字层，双击可改；图形层保留像素 |

产物是一份 **PSD**：图形层是像素（可单独移动/显隐），文字层是 PS 原生 `T` 层（双击改字）。老师要过程稿、要能改，这套链路直接满足。

## 一、先判定：这个任务适合本 skill 吗

| 场景 | 适合 | 说明 |
|---|---|---|
| 海报/展板/信息图，有明确数据 | ✅ | 本 skill 的主场 |
| 需要交可编辑工程文件 | ✅ | 产出就是分层 PSD |
| 文字量大、数据必须准确 | ✅ | HTML 排版，数字不会错 |
| 纯插画/纯摄影 | ❌ | 直接用 ImageGen 或 PS |
| 只有 1 张且不要工程文件 | ⚠️ | HTML + 截图更快，不必走完三步 |
| 要印刷级 CMYK | ⚠️ | 本链路产 RGB，印前需另转 |

## 二、三步流水线

```bash
# 0. 准备 spec.json + HTML（照 assets/ 起手）
# 一步跑完（推荐，也供外部 AI 调用）
python scripts/poster.py spec.json
# 或分步跑
python scripts/render_layers.py --specs spec.json   # 1 分层渲染 + 取文字真值
python scripts/assemble_psd.py --specs spec.json    # 2 组装可编辑 PSD
python scripts/verify_export.py --specs spec.json   # 3 展平导出 + 像素比对验收
```

`poster.py` 还支持 `--check`（环境自检）、`--poster 01`（只跑一张）、`--steps 1`（只渲染，不碰 PS）。
**外部 AI（Claude Code / Cursor / 自建 Agent）要调用本 skill，见 `references/external-ai.md`。**

三步都可加 `--poster 01` 只跑一张。每步产出都在 `build/<id>/`，可单独重跑。

### 第 1 步产出
- `layer_<层名>.png` —— 每个 `data-layer` 一张透明底 PNG
- `full.png` —— 整页合成，**验收基准**
- `text_truth.json` —— 每条文字的精确几何、字体、颜色、竖排标记、**墨迹框**、PS 字号候选

### 第 2 步产出
- `out/<name>_<id>.psd` —— 成品：图形层（中文名）+ 原生文字层
- `build/<id>/assemble_report.txt` —— 每条文字的校正结果与误差

### 第 3 步产出
- `out/<name>_<id>.png` —— 展平成稿，已写 300dpi 元数据
- `build/<id>/compare.png` —— 左 HTML / 中 PS / 右差值热图
- `build/<id>/verify.json` —— 量化指标

## 三、HTML 约定（**必须遵守，否则取不到真值**）

1. 每个要独立成 PSD 图形层的容器：`data-layer="层名"`，层名与 spec 的 `graphic_layers` 对应
2. 每个要变成原生文字层的元素：`data-text="标签"`，元素文本即文字内容
3. **所有 `data-text` 必须放在同一个 `data-layer` 里**（默认层名 `text`）
4. **字号一律 px 写死**，不要 em/rem/vw（换算会漂）
5. 画布尺寸写死 = spec 的 `canvas.width / height`
6. 竖排用 `writing-mode: vertical-rl`，工具自动识别
7. HTML 注释里不要写 `data-layer="..."` 示例（工具会剥注释，但别赌）

`data-layer` 的顺序 = PSD 里自下而上的顺序。起手模板见 `assets/starter.html`。

## 四、验收标准（每次交付前逐条过）

1. **文字零位移**：assemble 报告里每条 `OK`，左上角误差 ≤3px
2. **像素差异可控**：`verify.json` 的 `pct_over_120` < 1%（正常字形渲染差异在 2-3%，超过说明有元素没对上）
3. **图层结构正确**：PS 打开无「需要转换文字图层」提示；图形层是像素层、文字层是 `T` 层
4. **无残留**：基底里没有文字像素层，文字全在原生层里
5. **视觉目检**：看 `compare.png`，差值图除了字形轮廓不应有大块红区
6. **数据对得上**：海报上的每个数字都能在源数据里找到

## 五、必须知道的坑（详见 `references/pitfalls.md`）

**最要命的一条**：COM 的 `app.ActiveDocument` 和 `doc.ArtLayers.Add()` 在多文档下会落到 **PS 窗口最前的文档**，而不是你打开的那个。曾因此把测试图层建进用户自己开着的文件、并误关了它。**所有 PS 文档操作必须走 JSX，用 `app.documents[i]`（0 起始数组）按名定位。** 本 skill 的脚本已内建护栏，不要绕过它写自己的 COM 代码。

其余高频坑：
- `px = pt × dpi / 72`（300dpi 下 24pt = 100px）
- 改 dpi 必须用 JSX `resizeImage(undefined, undefined, 300, ResampleMethod.NONE)`；COM 版会重采样（1200px → 5000px）
- `app.documents.item(N)` 报 1302，用 `app.documents[N]`
- `ti.direction = 2` 在 JSX 里要用 `Direction.VERTICAL`
- `app.displayDialogs = 3` 在 JSX 里要用 `DialogModes.NO`
- `doc.close(2)` 在 JSX 里要用 `SaveOptions.DONOTSAVECHANGES`
- psd-tools 写中文图层名会崩（macroman 编码），基底用 ASCII 名，进 PS 后再改中文
- `ti.position` 是基线不是墨迹左上，必须读 `bounds` 反算
- 报告别靠 `DoJavaScript` 返回值，写文件回传

## 六、图形元素从哪来（美学关键）

用户反复否掉的版本都是「卡片堆叠像后台面板、缺图形元素」。本 skill 的分工：

- **HTML 画的图形**（渐变、圆环、网格、条形、时间轴）→ 直接成像素层，最快
- **需要矢量/笔触质感的**（印章、角花、纹样、图标、主插画）→ 用 `illustrator-vector-kit` 生成 `.ai`，导出 PNG 贴进 HTML 的 `data-layer` 里
- **现成位图素材**（已有的插画）→ 用 `illustrator-vector-kit` 引擎 A 转矢量，或直接当图片用

硬要求：**图形占版面 40%—50%，每页有原创图形化主视觉，数据全部图形化编码**（环形图/时间刻度带/节点流程/季节年轮），禁止纯文字段落堆砌和等宽卡片矩阵。详细版式语法见 `references/design-grammar.md`。

## 七、和已装 skill 的关系

| skill | 关系 |
|---|---|
| `psd-native-text-kit` | **互补**。它把「已有分层 PSD 里的像素文字」转原生层；本 skill 是「从 HTML 从零生成」。已有 PSD 要改字用它 |
| `illustrator-vector-kit` | **上游**。本 skill 需要矢量图形时调它生成 `.ai` |
| `infographic-html-poster`（市场） | 可选。只做 HTML 出图时用它更快；要可编辑 PSD 用本 skill |

## 八、环境前提

- Windows + **正在运行**的 Photoshop（实测 24.2.0 / 2023）
- Edge 或 Chrome（无头渲染）
- Python 依赖：`psd-tools`、`numpy`、`Pillow`、`pywin32`
- 字体：Noto Serif SC / Source Han Serif CN / STZhongsong / SimSun / Microsoft YaHei / KaiTi / FangSong 均已实测可用

## 九、资源索引

| 文件 | 用途 |
|---|---|
| `references/pitfalls.md` | **必读**：本链路全部实测坑（含 COM 多文档事故复盘） |
| `references/design-grammar.md` | 版式语法：如何避免「后台面板感」、图形元素清单、系列感做法 |
| `references/external-ai.md` | **外部 AI 调用契约**：一行命令、必读文件、三种接入方式、安全红线 |
| `scripts/common.py` | 浏览器查找、渲染、字体解析、单位换算、墨迹框 |
| `scripts/render_layers.py` | Step 1：分层透明渲染 + DOM 文字真值 |
| `scripts/assemble_psd.py` | Step 2：基底 PSD + JSX 建原生文字层 + 校正 |
| `scripts/verify_export.py` | Step 3：展平导出 + 像素比对 |
| `assets/spec_template.json` | 项目规格模板 |
| `assets/starter.html` | HTML 起手模板（含 data-layer / data-text 约定） |
