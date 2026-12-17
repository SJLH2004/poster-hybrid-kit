# Changelog

## v1.0.0 — 2026-12-17

首次公开。

- **三步流水线**：`poster.py` 一键入口；`render_layers.py`（HTML 分层渲染 + DOM 文字真值）、
  `assemble_psd.py`（基底 PSD + JSX 建原生文字层 + 校正）、`verify_export.py`（展平导出 + 像素比对）。
- **HTML 约定**：`data-layer` 定图形层、`data-text` 定文字层、字号 px 写死、竖排
  `writing-mode: vertical-rl`。
- **30 条实测坑**：COM 多文档事故复盘、px/pt 换算、JSX 枚举、psd-tools 编码、`ti.position`
  基线语义、`displayDialogs` 等。
- **外部 AI 调用契约**：一行命令、必读文件、接入方式、安全红线。
- **媒体/字体依赖说明**：字体清单与许可（Noto Serif SC / Source Han Serif CN 为 SIL OFL 1.1；
  Windows 系统字体随系统授权），仓库不含媒体资产、不引用外部 CDN。
