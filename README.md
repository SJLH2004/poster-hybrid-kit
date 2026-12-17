# poster-hybrid-kit

[![CI](https://github.com/SJLH2004/poster-hybrid-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/SJLH2004/poster-hybrid-kit/actions/workflows/ci.yml)
![CI coverage](https://img.shields.io/badge/CI-Linux%20%2B%20Windows-informational)
![License](https://img.shields.io/badge/license-MIT-green)

**信息可视化海报混合工作流：HTML/CSS 精确排版 + 矢量图形 + Photoshop 原生可编辑文字层。**

**A hybrid pipeline for data-heavy posters: layout in HTML/CSS, vector graphics from Illustrator
(or pure CSS), and native editable Photoshop text — one command produces an A3 PSD where the
graphics are pixel layers and every word is a `T` layer you can double-click to edit.**

完整工作流、HTML 约定与验收标准见 [`SKILL.md`](SKILL.md)。

---

### English overview

Three tools, each doing what it is best at:

| Stage | Tool | Why |
|---|---|---|
| Layout & data | **HTML/CSS** | numbers can't drift, instant iteration, precise spacing |
| Main visuals | **Illustrator** (or pure CSS) | vector graphics, higher ceiling |
| Composition & text | **Photoshop** | native text layers, editable; graphics stay pixels |

The output is a PSD: graphics are pixel layers (movable, toggleable), text is native Photoshop
`T` layers. The pipeline runs in three steps:

```bash
python scripts/poster.py spec.json
# or step by step
python scripts/render_layers.py --specs spec.json   # 1. layer renders + text truth from DOM
python scripts/assemble_psd.py --specs spec.json    # 2. base PSD + native text via JSX
python scripts/verify_export.py --specs spec.json   # 3. flattened export + pixel diff
```

Key contracts: every graphic layer is a `data-layer` element; every text layer is `data-text`;
all text elements live in one layer; font sizes written in px; portrait text via
`writing-mode: vertical-rl`. The 30 pitfalls in `references/pitfalls.md` are mandatory reading —
the headline one is that COM's `ActiveDocument` / `ArtLayers.Add()` hits the front-most document,
so all document operations go through JSX with `app.documents[i]`.

## 它解决什么问题

「海报要可编辑」是常见交付要求：文字不能是截图，数字不能错，图形要能单独移动。
纯 PS 手排慢且像后台面板；纯 HTML 出图改不了字。这个 skill 把两者接起来：

- 版式与数据 → HTML/CSS 排、浏览器无头渲染
- 主视觉与装饰图形 → Illustrator 矢量（或 CSS 画）
- 合成与文字 → Photoshop 原生文字层 + 像素图形层
- 产物 → 一份可编辑 PSD + 一份展平成稿 + 量化验收报告

## 三步流水线

```bash
# 0. 准备 spec.json + HTML（照 assets/ 起手）
# 一步跑完
python scripts/poster.py spec.json
# 或分步跑
python scripts/render_layers.py --specs spec.json   # 1 分层渲染 + 取文字真值
python scripts/assemble_psd.py --specs spec.json    # 2 组装可编辑 PSD
python scripts/verify_export.py --specs spec.json   # 3 展平导出 + 像素比对验收
```

`poster.py` 还支持 `--check`（环境自检）、`--poster 01`（只跑一张）、`--steps 1`（只渲染，不碰 PS）。
**外部 AI（Claude Code / Cursor / 自建 Agent）要调用本 skill，见 `references/external-ai.md`。**

## HTML 约定（必须遵守）

1. 每个要独立成 PSD 图形层的容器：`data-layer="层名"`，层名与 spec 的 `graphic_layers` 对应
2. 每个要变成原生文字层的元素：`data-text="标签"`，元素文本即文字内容
3. **所有 `data-text` 必须放在同一个 `data-layer` 里**（默认层名 `text`）
4. **字号一律 px 写死**，不要 em/rem/vw
5. 画布尺寸写死 = spec 的 `canvas.width / height`
6. 竖排用 `writing-mode: vertical-rl`
7. HTML 注释里不要写 `data-layer="..."` 示例

`data-layer` 的顺序 = PSD 里自下而上的顺序。起手模板见 `assets/starter.html`。

## 验收标准（每次交付前逐条过）

1. **文字零位移**：assemble 报告里每条 `OK`，左上角误差 ≤ 3px
2. **像素差异可控**：`verify.json` 的 `pct_over_120` < 1%
3. **图层结构正确**：PS 打开无「需要转换文字图层」提示；图形像素层、文字 `T` 层
4. **无残留**：基底里没有文字像素层
5. **视觉目检**：看 `compare.png`，差值图除字形轮廓外无大块红区
6. **数据对得上**：海报上的每个数字都能在源数据里找到

## 环境前提与媒体 / 字体依赖

### 软件与 Python 依赖

| 类别 | 依赖 | 说明 |
|---|---|---|
| 软件 | Photoshop（实测 24.2 / 2023） | 需要**正在运行**（COM 通道） |
| 软件 | Edge 或 Chrome | 无头渲染 HTML → 分层 PNG |
| 可选 | Illustrator | 需要矢量图形时用 |
| Python | `psd-tools` `numpy` `Pillow` `pywin32` | 见 `requirements.txt` |

### 字体（需要单独安装 / 已随系统提供，**不随仓库分发**）

| 字体 | 来源 | 许可 | 用途 |
|---|---|---|---|
| **Noto Serif SC** | Google | SIL OFL 1.1 | 宋体排版（推荐；免授权） |
| **Source Han Serif CN**（思源宋体） | Adobe | SIL OFL 1.1 | 同上（免授权） |
| STZhongsong / SimSun / Microsoft YaHei / KaiTi / FangSong | Microsoft Windows | 随 Windows 授权，**不可再分发** | 系统字体 |

### 素材

- 仓库**不含**任何图片、图标、模型或音频素材
- `assets/starter.html` 纯 CSS，不引用外部 CDN、无外部字体链接
- 示例文字均为占位内容

## 资源索引

| 文件 | 用途 |
|---|---|
| `references/pitfalls.md` | **必读**：30 条实测坑（含 COM 多文档事故复盘） |
| `references/design-grammar.md` | 版式语法：如何避免「后台面板感」、图形元素清单、系列感做法 |
| `references/external-ai.md` | **外部 AI 调用契约**：一行命令、必读文件、三种接入方式、安全红线 |
| `scripts/poster.py` | 入口：一步跑完 / 分步 / 自检 |
| `scripts/common.py` | 浏览器查找、渲染、字体解析、单位换算、墨迹框 |
| `scripts/render_layers.py` | Step 1：分层透明渲染 + DOM 文字真值 |
| `scripts/assemble_psd.py` | Step 2：基底 PSD + JSX 建原生文字层 + 校正 |
| `scripts/verify_export.py` | Step 3：展平导出 + 像素比对 |
| `assets/spec_template.json` | 项目规格模板 |
| `assets/starter.html` | HTML 起手模板（含 data-layer / data-text 约定） |

## 相关仓库

- [illustrator-vector-kit](https://github.com/SJLH2004/illustrator-vector-kit) —— 矢量图形生成（上游）
- [psd-native-text-kit](https://github.com/SJLH2004/psd-native-text-kit) —— 已有分层 PSD 的像素文字转原生层（互补）

## 自测

```bash
python selftest.py
```

不需要 Photoshop：脚本编译、模板 schema、HTML 起手约定、30 条坑、字体/媒体说明、个人路径扫描。

## 许可

MIT — 见 [LICENSE](LICENSE)。
