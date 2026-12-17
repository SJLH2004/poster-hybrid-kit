#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Self-test —— 不需要 Photoshop 的公开前检查。

检查：
  1. scripts/*.py 全部可编译
  2. SKILL.md frontmatter 完整
  3. spec 模板结构完整，且 project_dir 是相对路径（不是本机绝对路径）
  4. assets/starter.html 含 data-layer / data-text 约定
  5. references 三份文档齐全、坑清单 ≥ 25 条
  6. README 有媒体/字体依赖说明
  7. 仓库里没有个人路径 / 身份信息
  8. requirements.txt 列出运行依赖
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(ROOT, "scripts")
REFS = os.path.join(ROOT, "references")

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

FORBIDDEN = ["时间轮回", "许志源", "湖南软件", "C:/Users/", "C:\\Users\\", "E:/ai", "F:/.dsh"]
failures = []


def check(name, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        failures.append(name)
        print("  FAIL  %s" % name)
        print("        %s" % exc)
    else:
        print("  PASS  %s" % name)


def require(cond, msg):
    if not cond:
        raise AssertionError(msg)


def main():
    print("poster-hybrid-kit self-test")
    print()
    suite()
    print()
    if failures:
        print("FAILED %d check(s): %s" % (len(failures), ", ".join(failures)))
        return 1
    print("all checks passed")
    return 0


def suite():
    def t_compile():
        n = 0
        for name in sorted(os.listdir(SCRIPTS)):
            if name.endswith(".py"):
                with open(os.path.join(SCRIPTS, name), encoding="utf-8") as fh:
                    compile(fh.read(), name, "exec")
                n += 1
        require(n >= 5, "脚本数量异常: %d" % n)
        print("        %d 个脚本编译通过" % n)

    def t_frontmatter():
        text = open(os.path.join(ROOT, "SKILL.md"), encoding="utf-8").read()
        require(text.startswith("---"), "SKILL.md 没有 frontmatter")
        head = text.split("---")[1]
        require("name: poster-hybrid-kit" in head, "name 不匹配")
        require("description:" in head, "缺 description")

    def t_spec():
        spec = json.load(open(os.path.join(ROOT, "assets", "spec_template.json"), encoding="utf-8"))
        for key in ("project_dir", "canvas", "posters"):
            require(key in spec, "spec 模板缺 %s" % key)
        require(spec["project_dir"] == "./project", "project_dir 应为 ./project，实际: %r" % spec["project_dir"])
        require("width" in spec["canvas"] and "height" in spec["canvas"], "canvas 缺 width/height")
        for p in spec["posters"]:
            for key in ("id", "name", "html", "graphic_layers"):
                require(key in p, "poster 缺 %s" % key)
        print("        模板含 %d 张海报" % len(spec["posters"]))

    def t_starter():
        path = os.path.join(ROOT, "assets", "starter.html")
        require(os.path.isfile(path), "缺 assets/starter.html")
        html = open(path, encoding="utf-8").read()
        require("data-layer" in html, "starter.html 缺 data-layer")
        require("data-text" in html, "starter.html 缺 data-text")
        require("vertical-rl" in html, "starter.html 缺竖排约定")

    def t_refs():
        for name in ("pitfalls.md", "design-grammar.md", "external-ai.md"):
            require(os.path.isfile(os.path.join(REFS, name)), "缺 references/%s" % name)
        text = open(os.path.join(REFS, "pitfalls.md"), encoding="utf-8").read()
        numbered = [ln for ln in text.splitlines() if re.match(r"^\*\*\d+[\.、]", ln.strip())]
        require(len(numbered) >= 25, "坑清单条数不足: %d" % len(numbered))
        print("        %d 条坑" % len(numbered))

    def t_readme_media():
        body = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
        for kw in ("字体", "Noto Serif SC", "SIL OFL", "素材"):
            require(kw in body, "README 缺媒体/字体说明: %s" % kw)
        require("SKILL.md" in body, "README 未链接 SKILL.md")

    def t_requirements():
        text = open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8").read().lower()
        for dep in ("psd-tools", "numpy", "pillow", "pywin32"):
            require(dep in text, "requirements.txt 缺 %s" % dep)

    def t_no_personal():
        hits = []
        for dirpath, _dirs, files in os.walk(ROOT):
            if ".git" in dirpath:
                continue
            for name in files:
                if name == "selftest.py":
                    continue
                if not name.lower().endswith((".md", ".py", ".json", ".html", ".txt", ".yml")):
                    continue
                for bad in FORBIDDEN:
                    if bad in name:
                        hits.append("%s in filename" % name)
                try:
                    text = open(os.path.join(dirpath, name), encoding="utf-8").read()
                except OSError:
                    continue
                for bad in FORBIDDEN:
                    if bad in text:
                        hits.append("%s: %s" % (name, bad))
        require(not hits, "发现个人路径/身份信息: %s" % hits[:3])

    check("脚本编译", t_compile)
    check("frontmatter", t_frontmatter)
    check("spec 模板", t_spec)
    check("starter.html 约定", t_starter)
    check("references 齐全 + 坑清单", t_refs)
    check("README 媒体/字体说明", t_readme_media)
    check("requirements.txt", t_requirements)
    check("无个人路径 / 身份信息", t_no_personal)


if __name__ == "__main__":
    sys.exit(main())
