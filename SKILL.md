---
name: poster-hybrid-kit
description: 信息可视化海报：HTML/CSS 排版 + Illustrator 矢量 + Photoshop 原生可编辑文字层，一条命令产出 A3 分层 PSD（文字双击可改、图形像素层、数据零错）。触发词：信息可视化海报、A3 海报、海报要可编辑、PSD 文字像素、HTML 海报转 PSD、海报数据要准、系列海报。
agent_created: true
---

# poster-hybrid-kit

让每种工具只干最擅长的事：**HTML 排版（数字零错）→ 矢量图形 → Photoshop 合成原生文字层**。产物是一份 PSD：图形是像素层、文字是 PS 原生 `T` 层。

## 先判定

- ✅ 海报/展板/信息图、有明确数据、要交可编辑工程文件、文字量大或数据必须准
- ❌ 纯插画/纯摄影（直接用 ImageGen 或 PS）；只要 1 张且不要工程文件（HTML + 截图更快）；印刷级 CMYK（本链路产 RGB）

## 三步流水线

```bash
# 0. 准备 spec.json + HTML（照 assets/ 起手）
python scripts/poster.py spec.json          # 一步跑完
# 或分步：
python scripts/render_layers.py --specs spec.json   # 1 分层渲染 + DOM 文字真值
python scripts/assemble_psd.py --specs spec.json    # 2 基底 PSD + JSX 原生文字层
python scripts/verify_export.py --specs spec.json   # 3 展平导出 + 像素比对
```

参数：`--check` 环境自检、`--poster 01` 单张、`--steps 1` 只渲染（不碰 PS）、`--steps 2,3`、`--no-export`。退出码 0/1/2/3 对应成功/失败/环境/参数。

## HTML 约定（必须遵守）

1. 图形层容器：`data-layer="层名"`（与 spec 的 `graphic_layers` 对应，顺序=PSD 自下而上）
2. 文字层：`data-text="标签"`，元素文本即内容；**所有 `data-text` 必须放在同一个 `data-layer` 里**（默认 `text`）
3. 字号一律 px 写死（不要 em/rem/vw）；画布尺寸写死 = spec 的 `canvas.width/height`
4. 竖排用 `writing-mode: vertical-rl`；HTML 注释里不要写 `data-layer="..."` 示例

## 验收标准

1. 文字零位移：assemble 报告每条 `OK`，左上角误差 ≤3px
2. `verify.json` 的 `pct_over_120` < 1%
3. PS 打开无「需要转换文字图层」；图形像素层、文字 `T` 层
4. 基底无文字像素层；`compare.png` 除字形轮廓外无大块红区
5. 海报上的每个数字都能在源数据里找到

## 读什么（按需）

| 文件 | 什么时候读 |
|---|---|
| `references/pitfalls.md` | **动手前必读**：30 条实测坑（含 COM 多文档事故复盘：所有 PS 文档操作走 JSX + `app.documents[i]`） |
| `references/design-grammar.md` | 版式语法（避免「后台面板感」、图形元素清单、系列感） |
| `references/external-ai.md` | 外部 AI 调用契约（一行命令 / 必读文件 / 接入方式 / 安全红线） |
| `assets/spec_template.json` · `assets/starter.html` | 规格模板 / HTML 起手模板 |

## 环境与依赖

Windows + **正在运行**的 Photoshop（实测 24.2 / 2023）；Edge 或 Chrome（无头渲染）；Python：psd-tools、numpy、Pillow、pywin32。
字体：Noto Serif SC / Source Han Serif CN（SIL OFL 1.1）；STZhongsong / SimSun / Microsoft YaHei / KaiTi / FangSong（Windows 系统字体）。
