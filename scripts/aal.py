r"""AAL 统一入口（M5 工具化）。

用法：
    python aal.py <子命令> [参数...]
    python aal.py help
    python aal.py status [--dir outputs\M4验收]

子命令：
    preview   <页规格.json> <输出目录>              生成单页预览 HTML/PDF＋排布指标
    doc       <页规格.json> <目录大纲.md> <输出目录> [pagenum]
                                                   生成文档预览（目录/章隔页/正文）
    build-data <页规格.json> <目录大纲.md> <输出.json>
                                                   生成 InDesign 出件数据（仅 M4 链）
    build     <出件数据.json> <输出目录> <名称>
                                                   出件：生成运行脚本 → 调 InDesign → 回读
    verify    <出件数据.json> <回读.json> <目录大纲.md> <PDF> <报告.md>
                                                   回读校验
    backtest  <html> <输出json> [doc]               浏览器回测溢出
    intervention <页规格.json> <目录大纲.md> <干预.json> <输出目录>
                                                   三层干预写回
    audit     <页规格.json> <目录大纲.md> <输出目录> 版式一致性自检
    annotate  <预览.html> <批注.json> [--spec <页规格.json>] [--port N] [--open]
                                                   启动批注服务（点选定位、落盘）
    status    [--dir <目录>]                        查产物与运行日志

约定：
    - 子命令不重复实现逻辑，一律调用 scripts\ 下既有脚本；
    - 每次运行写 outputs\_运行日志\<时间戳>_<子命令>.log；
    - 任一子命令失败返回非零退出码，日志保留。
"""
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
OUTPUTS = os.path.join(ROOT, "outputs")
LOGDIR = os.path.join(OUTPUTS, "_运行日志")
PY = sys.executable

# 本机只有 Windows PowerShell 5.1，无 pwsh 7；必须用绝对路径调用，
# 且执行策略为 Restricted，需每次显式 -ExecutionPolicy Bypass。
PS_CANDIDATES = (
    os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32",
                 "WindowsPowerShell", "v1.0", "powershell.exe"),
    r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
    r"C:\Program Files\PowerShell\7\pwsh.exe",
)


def ps_exe():
    """返回可用的 PowerShell 绝对路径。"""
    for c in PS_CANDIDATES:
        if os.path.isfile(c):
            return c
    for name in ("powershell.exe", "pwsh.exe"):
        c = shutil.which(name)
        if c:
            return c
    return "powershell.exe"


def log_write(cmd, argv, code, out):
    os.makedirs(LOGDIR, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(LOGDIR, "%s_%s.log" % (ts, cmd))
    with open(path, "w", encoding="utf-8") as f:
        f.write("cmd: %s\n" % cmd)
        f.write("argv: %s\n" % json.dumps(argv, ensure_ascii=False))
        f.write("exit: %s\n" % code)
        f.write("time: %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
        f.write("---- output ----\n")
        f.write(out)
    return path


def run_script(script, args, cmd):
    """调 scripts 下的脚本，返回 (退出码, 输出)。"""
    path = os.path.join(SCRIPTS, script)
    if not os.path.exists(path):
        return 2, "缺脚本: %s" % path
    p = subprocess.run([PY, "-X", "utf8", path] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    return p.returncode, out


def dispatch(argv):
    if not argv or argv[0] in ("help", "-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]

    if cmd == "preview":
        if len(rest) < 2:
            print("用法: aal.py preview <页规格.json> <输出目录>")
            return 2
        code, out = run_script("生成预览.py", rest[:2], cmd)
    elif cmd == "doc":
        if len(rest) < 3:
            print("用法: aal.py doc <页规格.json> <目录大纲.md> <输出目录> [pagenum]")
            return 2
        code, out = run_script("生成文档预览.py", rest[:4], cmd)
    elif cmd == "build-data":
        if len(rest) < 3:
            print("用法: aal.py build-data <页规格.json> <目录大纲.md> <输出.json>")
            return 2
        if len(rest) > 3:
            print("build-data 不再支持 [single] 旧 M2 链；"
                  "请只传 <页规格> <目录大纲> <输出.json>")
            return 2
        code, out = run_script("生成M4出件数据.py", rest[:3], cmd)
    elif cmd == "build":
        if len(rest) < 3:
            print("用法: aal.py build <出件数据.json> <输出目录> <名称>")
            return 2
        code, out = do_build(rest[0], rest[1], rest[2])
    elif cmd == "verify":
        if len(rest) < 5:
            print("用法: aal.py verify <出件数据.json> <回读.json> <目录大纲.md> <PDF> <报告.md>")
            return 2
        code, out = run_script("校验M4.py", rest[:5], cmd)
    elif cmd == "backtest":
        if len(rest) < 2:
            print("用法: aal.py backtest <html> <输出json> [doc]")
            return 2
        script = "回测文档预览.py" if (len(rest) > 2 and rest[2] == "doc") else "回测预览.py"
        code, out = run_script(script, rest[:2], cmd)
    elif cmd == "migrate-section":
        if len(rest) < 3:
            print("用法: aal.py migrate-section <页规格.json> <目录大纲.json> <输出规格.json>")
            return 2
        code, out = run_script("迁移节引用.py", rest[:3], cmd)
    elif cmd == "intervention":
        if len(rest) < 4:
            print("用法: aal.py intervention <页规格.json> <目录大纲.md> <干预.json> <输出目录>")
            return 2
        code, out = run_script("干预写回.py", rest[:4], cmd)
    elif cmd == "audit":
        if len(rest) < 3:
            print("用法: aal.py audit <页规格.json> <目录大纲.md> <输出目录>")
            return 2
        code, out = run_script("校验版式系统.py", rest[:3], cmd)
    elif cmd == "annotate":
        if len(rest) < 2:
            print("用法: aal.py annotate <预览.html> <批注.json> [--spec <页规格.json>] [--port N] [--open]")
            return 2
        return do_annotate(rest)
    elif cmd == "status":
        return do_status(rest)
    else:
        print("未知子命令: %s" % cmd)
        print("用 aal.py help 看用法")
        return 2

    path = log_write(cmd, rest, code, out)
    print(out.rstrip())
    print("[%s] exit=%d 日志=%s" % (cmd, code, path))
    return code


def do_build(data_path, out_dir, name):
    """出件：生成运行脚本 → 启动/复用 InDesign → 运行 → 回读。"""
    # 一律转绝对路径：ExtendScript 的 new File() 不认相对路径，
    # 传相对路径会让 JSX 静默读不到数据（DoScript 无异常、无文档、无日志）。
    os.makedirs(out_dir, exist_ok=True)
    out_dir = os.path.abspath(out_dir)
    data_path = os.path.abspath(data_path)
    indd = os.path.join(out_dir, "%s.indd" % name)
    back = os.path.join(out_dir, "回读.json")
    log = os.path.join(out_dir, "build.log")
    pdf = os.path.join(out_dir, "%s.pdf" % name)
    runtime = os.path.join(out_dir, "出件_运行.jsx")

    code, out = run_script("生成出件脚本.py",
                           [os.path.join(SCRIPTS, "出件M4.jsx"), runtime,
                            data_path, indd, back, log, pdf], "build")
    if code != 0:
        return code, out

    if not is_indesign_running():
        out += "\n启动 InDesign…\n"
        start_indesign()
        if not is_indesign_running():
            return 3, out + "InDesign 未能启动"

    # 进程出现 ≠ COM 可用：InDesign 仍在初始化时 DoScript 会报
    # 「模态对话框或警告启用，无法处理请求」。必须等到 COM 能建对象。
    ok, info = wait_com_ready()
    out += "\n" + info + "\n"
    if not ok:
        return 3, out + "InDesign COM 未就绪"

    # 上次出件的 .indd 若仍开着，InDesign 会拒绝存到同一路径（@115 该文件已打开）。
    # 只关路径精确等于本次目标的文档；该文档有未保存改动则不关，交由人处理。
    code, msg = release_target_doc(indd)
    out += msg + "\n"
    if code != 0:
        return code, out

    ps = os.path.join(SCRIPTS, "运行出件.ps1")
    p = subprocess.run([ps_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", ps, "-Jsx", runtime,
                        "-Log", os.path.join(out_dir, "build.ps.log")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out += (p.stdout or "") + (p.stderr or "")
    if p.returncode != 0:
        return p.returncode, out
    body = read_text(log)
    out += "\n出件日志:\n" + body
    out += "\n回读: %s\n" % ("有" if os.path.exists(back) else "缺")
    # 出件脚本把错误写在日志里而不是抛出，退出码仍为 0；必须以 RESULT=OK 判定。
    # 目录里可能残留上一次的 回读.json，不能只看文件是否存在。
    if "RESULT=OK" not in body:
        return 6, out + "\n出件未成功（日志无 RESULT=OK）"
    if not os.path.exists(back):
        return 6, out
    return 0, out


def is_indesign_running():
    p = subprocess.run([ps_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                        "(Get-Process -Name InDesign -ErrorAction SilentlyContinue) -ne $null"],
                       capture_output=True, text=True)
    return "True" in (p.stdout or "")


def com_ready():
    """COM 能否建立 InDesign.Application 并读到版本号。"""
    p = subprocess.run([ps_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                        "$ErrorActionPreference='Stop'; "
                        "$a = New-Object -ComObject InDesign.Application; "
                        "Write-Output ('READY ' + $a.Version)"],
                       capture_output=True, text=True)
    return "READY" in (p.stdout or "")


def release_target_doc(indd):
    """释放上次出件仍占用的目标 .indd。

    只处理路径精确等于 indd 的文档；有未保存改动时不关闭。
    返回 (退出码, 说明)：0 可继续；7 目标有未保存改动；8 关闭失败。
    """
    script = os.path.join(SCRIPTS, "关闭目标文档.ps1")
    if not os.path.exists(script):
        return 0, "(未找到 关闭目标文档.ps1，跳过占用检查)"
    p = subprocess.run([ps_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", script, "-TargetPath", os.path.abspath(indd)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    txt = ((p.stdout or "") + (p.stderr or "")).strip()
    if p.returncode == 0:
        if "CLOSED_NO_SAVE" in txt:
            return 0, "已关闭上次出件仍打开的文档（未保存改动：无）"
        return 0, ""
    if p.returncode == 3:
        return 7, "目标 .indd 仍打开且有未保存改动，已停止以免丢弃改动：\n" + txt
    return 8, "关闭目标 .indd 失败：\n" + txt


def wait_com_ready(tries=40, sleep=3):
    """等 COM 就绪，最多 tries*sleep 秒；返回 (是否就绪, 说明)。"""
    t0 = time.time()
    for i in range(1, tries + 1):
        if com_ready():
            return True, "COM 就绪（第 %d 次探测，%.0f 秒）" % (i, time.time() - t0)
        time.sleep(sleep)
    return False, "COM 未就绪（已等 %d 秒）" % (tries * sleep)


def start_indesign():
    exe = r"D:\ID\ID2019\Adobe InDesign CC 2019\InDesign.exe"
    if not os.path.exists(exe):
        return False
    subprocess.Popen([exe], cwd=os.path.dirname(exe))
    for _ in range(24):
        time.sleep(5)
        if is_indesign_running():
            return True
    return False


def read_text(p, limit=4000):
    if not os.path.exists(p):
        return "(缺)"
    with open(p, encoding="utf-8", errors="replace") as f:
        s = f.read()
    return s[-limit:]


def do_annotate(rest):
    """启动批注本地服务（前台运行，Ctrl+C 结束）。"""
    html = rest[0]
    notes = rest[1]
    args = [os.path.abspath(html), "--notes", os.path.abspath(notes)]
    if "--spec" in rest:
        i = rest.index("--spec")
        if i + 1 < len(rest):
            args += ["--spec", os.path.abspath(rest[i + 1])]
    if "--port" in rest:
        i = rest.index("--port")
        if i + 1 < len(rest):
            args += ["--port", rest[i + 1]]
    if "--open" in rest:
        args.append("--open")
    script = os.path.join(SCRIPTS, "批注服务.py")
    if not os.path.exists(script):
        print("缺脚本: %s" % script)
        return 2
    print("启动批注服务（Ctrl+C 结束）…")
    return subprocess.call([PY, "-X", "utf8", script] + args)


def do_status(rest):
    target = OUTPUTS
    if "--dir" in rest:
        i = rest.index("--dir")
        if i + 1 < len(rest):
            target = rest[i + 1]
    print("产物目录: %s" % target)
    if not os.path.isdir(target):
        print("目录不存在")
        return 1
    rows = []
    for f in sorted(os.listdir(target)):
        p = os.path.join(target, f)
        if os.path.isfile(p):
            rows.append((f, os.path.getsize(p),
                         time.strftime("%m-%d %H:%M", time.localtime(os.path.getmtime(p)))))
    print("| 文件 | 字节 | 修改 |")
    print("| :-- | --: | :-- |")
    for n, s, t in rows:
        print("| %s | %d | %s |" % (n, s, t))
    if os.path.isdir(LOGDIR):
        logs = sorted(os.listdir(LOGDIR))[-5:]
        print("\n最近运行日志:")
        for l in logs:
            print("  %s" % l)
    return 0


def main():
    sys.exit(dispatch(sys.argv[1:]))


if __name__ == "__main__":
    main()
