# 外部 AI 如何调用 poster-hybrid-kit

本 skill 不依赖特定平台，**任何能读文件 + 执行命令的 AI 都能调用**。
本文件就是给「别的 AI」看的调用契约。

---

## 一、一句话调用（推荐）

```bash
python "<skill-dir>\scripts\poster.py" <spec.json 绝对路径>
```

跑完得到：
- `<project_dir>/out/<name>_<id>.psd` —— 分层可编辑（图形层是像素，文字层是 PS 原生 `T` 层）
- `<project_dir>/out/<name>_<id>.png` —— 展平成稿（已写 dpi 元数据）
- `<project_dir>/build/<id>/compare.png` —— 左 HTML / 中 PS / 右差值热图
- `<project_dir>/build/<id>/verify.json` —— 量化验收指标

可选参数：

| 参数 | 作用 |
|---|---|
| `--check` | 只做环境自检（依赖 / 浏览器 / Photoshop），不产出文件 |
| `--poster 01` | 只处理某一张 |
| `--steps 1` | 只跑分层渲染（**不碰 Photoshop**，最安全） |
| `--steps 2,3` | 跳过渲染，只组装 + 验收 |
| `--no-export` | Step 3 只比对已有成稿 |

退出码：`0` 成功 / `1` 某步失败 / `2` 环境不满足 / `3` 参数错误。
某步失败时修完只重跑该步：`python poster.py <spec.json> --steps 2`。

---

## 二、调用前必须让 AI 读的三份文件

| 文件 | 为什么必须读 |
|---|---|
| `SKILL.md` | 整体流程、HTML 三条硬约定、验收标准 |
| `references/pitfalls.md` | 30 条实测坑。**不读会踩「误改用户已开文档」的致命坑** |
| `references/design-grammar.md` | 版式语法。**不读会做出「后台面板感」废稿** |

建议直接把这段话作为 system prompt / 首条消息喂给外部 AI：

```
你要调用一个本地的海报生成工具包 poster-hybrid-kit。
1. 先完整读这三个文件（路径见下），不要跳过 pitfalls.md。
2. 照 assets/starter.html 和 assets/spec_template.json 写出 HTML 与 spec.json。
3. 执行：python "<kit>/scripts/poster.py" "<spec.json 绝对路径>"
4. 看 build/<id>/compare.png 和 verify.json 自检，不合格就改 HTML 重跑 --steps 1。
5. 严禁自己写 Photoshop COM 代码去操作文档，只能通过本工具包的脚本。
```

---

## 三、接入方式（按外部 AI 的能力选）

### 方式 A：能执行 Shell 命令的 AI（Claude Code / Cursor / Cline / Codex / 自建 Agent）

最简单。把上面的「一句话调用」+ 三份必读文件路径告诉它即可。

Claude Code 可直接把整个目录当 skill 挂上（它读 `SKILL.md` 的 frontmatter）：

```bash
# 建一个软链接或直接复制到 Claude 的 skills 目录
mklink /J "%USERPROFILE%\.claude\skills\poster-hybrid-kit" "<skill-dir>"
```

挂上后 Claude Code 里说「做一张 A3 信息可视化海报」就会自动命中。

### 方式 B：只能读文件、不能执行命令的 AI（纯聊天式 / 网页版）

它做不了渲染，但可以做**上半段**：让它照 `assets/starter.html` 的约定产出 HTML 和 spec.json，你再自己跑一句命令。

告诉它三条硬约定即可：
1. 要独立成 PSD 图形层的容器 → `data-layer="层名"`（层名写进 spec 的 `graphic_layers`）
2. 要变成原生文字层的元素 → `data-text="标签"`（元素文本即内容）
3. 所有 `data-text` 必须放在**同一个** `data-layer` 里（默认 `text`）；字号一律 px 写死，不要 em/rem/vw

### 方式 C：想走 MCP（让 AI 以工具形式调用）

本工具包没做 MCP server。折中做法：在你的 MCP 客户端里配一个通用命令执行器（多数客户端自带），再把第一节的命令当成该工具的标准用法即可。**不需要为本 skill 专门写 MCP。**

---

## 四、spec.json 最小示例

```json
{
  "project_dir": "./project",
  "canvas": { "width": 3508, "height": 4961, "dpi": 300 },
  "text_layer": "text",
  "font_map": {
    "NotoSerifSC|900": "NotoSerifSC-Black",
    "NotoSerifSC|700": "NotoSerifSC-Bold",
    "NotoSerifSC|400": "NotoSerifSC-Regular"
  },
  "posters": [
    {
      "id": "01",
      "name": "示例海报_开篇总览_A3",
      "html": "html/01.html",
      "text_layer": "text",
      "graphic_layers": ["bg", "frame", "art", "seal"],
      "layer_names": {
        "bg": "底_宣纸",
        "frame": "框_回纹边",
        "art": "主视觉_酱缸",
        "seal": "印_朱砂章"
      }
    }
  ]
}
```

`html` 路径相对 `project_dir`；`graphic_layers` 顺序 = PSD 自下而上。

---

## 五、环境前提（外部 AI 必须知道，否则会失败）

- **Windows**，且 **Photoshop 必须正在运行**（实测 24.2.0 / 2023）
- Edge 或 Chrome（无头渲染）
- Python 依赖：`numpy`、`Pillow`、`psd-tools`、`pywin32`
- 字体：Noto Serif SC / Source Han Serif CN / STZhongsong / SimSun / Microsoft YaHei / KaiTi / FangSong 已实测可用

不确定就跑 `python scripts/poster.py --check`。

---

## 六、安全红线（必须传达给外部 AI）

1. **不要自己写 Photoshop COM 代码操作文档。** COM 的 `app.ActiveDocument` 在多文档下会落到 PS 窗口最前的文档——曾因此把测试图层建进用户自己开着的文件，并误关了它。所有文档操作必须走本工具包脚本（已内建 `is_own_file()` 护栏，只碰项目 `build/`、`out/` 下的文件）。
2. **不要用 COM 改 dpi。** `doc.ResizeImage(None,None,300)` 会重采样（1200px → 5000px）。脚本内部走 JSX `resizeImage(undefined,undefined,300,ResampleMethod.NONE)`。
3. **PS 里开着你自己的文档时照样能跑**，脚本会打印「本脚本不会改动它们」并跳过。
