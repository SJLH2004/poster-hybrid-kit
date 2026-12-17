# -*- coding: utf-8 -*-
"""
poster-hybrid-kit 统一入口 —— 供任何能执行命令的 AI / 脚本调用。

用法：
    python poster.py <spec.json>                     # 跑完整三步
    python poster.py <spec.json> --poster 01         # 只跑某一张
    python poster.py <spec.json> --steps 1           # 只跑分层渲染（不碰 Photoshop）
    python poster.py <spec.json> --steps 2,3         # 只组装 + 验收
    python poster.py <spec.json> --check             # 只做环境自检，不产出任何文件

退出码：0 成功；1 某步失败；2 环境不满足；3 参数错误。
任何 AI 只要拿到本文件路径 + spec.json 路径，就能一条命令跑完。
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)

STEPS = {
    "1": ("render_layers.py", "分层渲染 + 取文字真值"),
    "2": ("assemble_psd.py", "组装可编辑 PSD（图形层 + 原生文字层）"),
    "3": ("verify_export.py", "展平导出 + 像素比对验收"),
}

DEPS = [
    ("numpy", "numpy"),
    ("PIL", "Pillow"),
    ("psd_tools", "psd-tools"),
    ("win32com.client", "pywin32"),
]


def check_env():
    """环境自检：Python 依赖 + 浏览器 + Photoshop。返回 (ok, messages)。"""
    msgs = []
    ok = True

    for mod, pip_name in DEPS:
        try:
            __import__(mod)
            msgs.append("  [OK] 依赖 %s" % pip_name)
        except Exception as e:
            ok = False
            msgs.append("  [缺失] 依赖 %s —— pip install %s（%s）" % (pip_name, pip_name, e))

    try:
        sys.path.insert(0, HERE)
        from common import find_browser
        exe = find_browser()
        if exe:
            msgs.append("  [OK] 浏览器 %s" % exe)
        else:
            ok = False
            msgs.append("  [缺失] 未找到 Edge / Chrome（无头渲染要用）")
    except Exception as e:
        ok = False
        msgs.append("  [缺失] 无法加载 common.py：%s" % e)

    try:
        import win32com.client
        app = win32com.client.Dispatch("Photoshop.Application")
        msgs.append("  [OK] Photoshop %s，已打开文档 %d 个（脚本不会改动它们）"
                    % (app.Version, app.Documents.Count))
    except Exception as e:
        ok = False
        msgs.append("  [缺失] Photoshop 未运行或 COM 不可用：%s" % e)

    return ok, msgs


def run_step(num, specs, poster, extra):
    script = os.path.join(HERE, STEPS[num][0])
    cmd = [sys.executable, "-u", script, "--specs", specs]
    if poster:
        cmd += ["--poster", poster]
    cmd += extra.get(num, [])
    print("\n=== Step %s：%s ===" % (num, STEPS[num][1]), flush=True)
    print("$ " + " ".join('"%s"' % c if " " in c else c for c in cmd), flush=True)
    r = subprocess.run(cmd)
    return r.returncode


def main():
    ap = argparse.ArgumentParser(description="poster-hybrid-kit 统一入口")
    ap.add_argument("specs", nargs="?", help="spec.json 路径")
    ap.add_argument("--poster", help="只处理某一张（id）")
    ap.add_argument("--steps", default="1,2,3", help="要跑的步骤，逗号分隔，默认 1,2,3")
    ap.add_argument("--check", action="store_true", help="只做环境自检")
    ap.add_argument("--no-export", action="store_true", help="Step 3 只比对已有成稿，不重新导出")
    a = ap.parse_args()

    if a.check:
        ok, msgs = check_env()
        print("环境自检：")
        for m in msgs:
            print(m)
        print("\n结论：%s" % ("可以跑" if ok else "不满足，先补齐上面标 [缺失] 的项"))
        return 0 if ok else 2

    if not a.specs:
        ap.error("需要 spec.json 路径，或用 --check 做环境自检")
    if not os.path.isfile(a.specs):
        print("找不到 spec.json：%s" % a.specs, file=sys.stderr)
        return 3

    extra = {}
    if a.no_export:
        extra["3"] = ["--no-export"]

    for num in [s.strip() for s in a.steps.split(",") if s.strip()]:
        if num not in STEPS:
            print("未知步骤：%s（只支持 1/2/3）" % num, file=sys.stderr)
            return 3
        if run_step(num, a.specs, a.poster, extra) != 0:
            print("\n[失败] Step %s 出错，已停止。修完可只重跑该步："
                  "\n  python poster.py %s --steps %s" % (num, a.specs, num), file=sys.stderr)
            return 1

    print("\n[完成] 产物在 spec.json 的 project_dir 下：")
    print("  out/<name>_<id>.psd   分层可编辑（图形层 + 原生文字层）")
    print("  out/<name>_<id>.png   展平成稿（已写 dpi 元数据）")
    print("  build/<id>/compare.png  左 HTML / 中 PS / 右差值热图")
    print("  build/<id>/verify.json  量化验收指标")
    return 0


if __name__ == "__main__":
    sys.exit(main())
