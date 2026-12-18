# -*- coding: utf-8 -*-
"""IDML 解析公共层：命名空间、几何、故事读取。

为什么集中一处：解析IDML、提取版面、提取页面清单、统计实况、导出逐页文本
五个脚本各自复制过 local／children／first／iter_name／body 与仿射变换，
且 mm() 的取整位一度不一致（1 位与 2 位并存）。此处只保留一份实现，
取整位由调用方显式传 digits，避免「同名函数两套行为」。

单位：IDML 内部为 pt；对外统一 mm，1 pt = 25.4/72 mm。
坐标：ItemTransform 为 2×3 仿射（a b c d e f），逐级左乘后减去本页平移量，
      得「页左上角为原点、x 向右、y 向下」的页内坐标。
"""
import os
import re
import xml.etree.ElementTree as ET

PT2MM = 25.4 / 72.0
IDENTITY = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]


def local(tag):
    """去命名空间前缀，返回本地标签名。"""
    return re.sub(r"^\{.*\}", "", tag)


def read_tree(path):
    """读一个 IDML XML 文件，返回根元素。"""
    return ET.parse(path).getroot()


def children(el, name):
    return [c for c in el if local(c.tag) == name]


def first(el, name):
    """按本地名找第一个直接子元素。"""
    for c in el:
        if local(c.tag) == name:
            return c
    return None


# 别名：部分脚本按「child」命名读起来更顺，指向同一实现，避免再复制一份。
child = first


def iter_name(el, name):
    """递归遍历所有同名后代（跳过注释等非元素节点）。"""
    for c in el.iter():
        if isinstance(c.tag, str) and local(c.tag) == name:
            yield c


def body(root):
    """命名空间根（idPkg:Spread）里包着的业务根（Spread）；无包裹则原样返回。"""
    kids = list(root)
    if len(kids) == 1 and isinstance(kids[0].tag, str):
        return kids[0]
    return root


# 别名：解析IDML 里按「root_of」命名（取命名空间包裹内的业务根），实现同 body。
root_of = body


def parse_transform(txt):
    """'a b c d e f' → [a,b,c,d,e,f]；缺省为单位矩阵。"""
    return [float(x) for x in (txt or "1 0 0 1 0 0").split()]


def mul(parent, child_m):
    """2×3 仿射左乘：先应用 child_m 再应用 parent。"""
    a1, b1, c1, d1, e1, f1 = parent
    a2, b2, c2, d2, e2, f2 = child_m
    return [a1 * a2 + c1 * b2, b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1]


def apply(m, x, y):
    """把点 (x,y) 经仿射 m 变换。"""
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def mm(v, digits=2):
    """pt → mm，按需取整；非数值返回 None。"""
    try:
        return round(float(v) * PT2MM, digits)
    except (TypeError, ValueError):
        return None


def own_points(el):
    """只取本对象自身 PathGeometry 的锚点，不递归进子对象。"""
    pts = []
    props = first(el, "Properties")
    if props is None:
        return pts
    g = first(props, "PathGeometry")
    if g is None:
        return pts
    for gp in children(g, "GeometryPathType"):
        for pa in children(gp, "PathPointArray"):
            for q in children(pa, "PathPointType"):
                a = q.get("Anchor", "").split()
                if len(a) == 2:
                    pts.append((float(a[0]), float(a[1])))
        for q in children(gp, "PathPointType"):
            a = q.get("Anchor", "").split()
            if len(a) == 2:
                pts.append((float(a[0]), float(a[1])))
    return pts


def bounds_of(el, matrix=None):
    """对象在跨页坐标系下的包围盒 (x0,y0,x1,y1)，单位 pt；无几何返回 None。"""
    t = matrix if matrix is not None else parse_transform(el.get("ItemTransform"))
    pts = own_points(el)
    if not pts:
        return None
    xs = [apply(t, x, y)[0] for x, y in pts]
    ys = [apply(t, x, y)[1] for x, y in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def bounds_all_points(el, matrix=None):
    """包围盒的另一种口径：取该元素下所有 PathPointType（含子对象）。

    与 bounds_of 的区别是会把组内子对象的锚点一并算进来；
    提取页面清单历来按这个口径取包围盒，两者不可互换，故分开保留。
    """
    t = matrix if matrix is not None else parse_transform(el.get("ItemTransform"))
    pts = []
    for pt in iter_name(el, "PathPointType"):
        a = pt.get("Anchor", "").split()
        if len(a) == 2:
            pts.append((float(a[0]), float(a[1])))
    if not pts:
        return None
    xs = [apply(t, x, y)[0] for x, y in pts]
    ys = [apply(t, x, y)[1] for x, y in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def story_key(filename):
    """Stories 文件名 → 故事 id：去 .xml，再去 Story_ 前缀。"""
    key = os.path.basename(filename)
    if key.endswith(".xml"):
        key = key[:-4]
    if key.startswith("Story_"):
        key = key[len("Story_"):]
    return key


def load_stories(idml_dir):
    """读全部故事 XML，返回 {故事id: 业务根}。"""
    out = {}
    d = os.path.join(idml_dir, "Stories")
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".xml"):
            continue
        root = ET.parse(os.path.join(d, fn)).getroot()
        out[story_key(fn)] = body(root)
    return out


def spread_order(idml_dir):
    """designmap.xml 里的版面顺序（Spread 的 src 列表）。"""
    root = ET.parse(os.path.join(idml_dir, "designmap.xml")).getroot()
    return [s.get("src") for s in iter_name(root, "Spread")]


def load_spread(idml_dir, src):
    """读单个版面文件，返回 (业务根, 页内坐标原点 ox, oy)。"""
    root = ET.parse(os.path.join(idml_dir, src.replace("/", os.sep))).getroot()
    sp = body(root)
    pg = first(sp, "Page")
    if pg is None:
        return sp, 0.0, 0.0
    t = parse_transform(pg.get("ItemTransform"))
    return sp, t[4], t[5]


def text_with_breaks(el):
    """把 Content 与 Br/Tab 还原成带 \\n 与 \\t 的纯文本片段列表。"""
    parts = []
    for c in el:
        t = local(c.tag)
        if t == "Content":
            parts.append(c.text or "")
        elif t == "Br":
            parts.append("\n")
        elif t == "Tab":
            parts.append("\t")
        else:
            parts.extend(text_with_breaks(c))
    return parts
