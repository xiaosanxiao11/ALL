# -*- coding: utf-8 -*-
"""把出件 JSX 模板的路径占位符替换成实际路径，生成可执行脚本。

用法：
    python 生成出件脚本.py <模板.jsx> <输出.jsx> <数据.json> <indd> <回读.json> <log> [pdf]

为什么：InDesign 的 COM DoScript 在同一脚本内不支持跨语句的 global 注入；
模板 + 占位替换使脚本自包含。
"""
import os
import sys


def main():
    tpl, out, data, indd, back, log = sys.argv[1:7]
    pdf = sys.argv[7] if len(sys.argv) > 7 else os.path.join(
        os.path.dirname(indd), "out.pdf")

    def fwd(p):
        # ExtendScript 的 new File() 只认绝对路径；相对路径会静默失败。
        return os.path.abspath(p).replace("\\", "/")

    with open(tpl, encoding="utf-8") as f:
        s = f.read()
    s = (s.replace("__DATA__", fwd(data))
           .replace("__INDD__", fwd(indd))
           .replace("__PDF__", fwd(pdf))
           .replace("__BACK__", fwd(back))
           .replace("__LOG__", fwd(log)))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(s)
    print("wrote", out, len(s), "chars")


if __name__ == "__main__":
    main()
