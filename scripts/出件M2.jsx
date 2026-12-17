// M2 出件：读「出件数据.json」→ 新建 InDesign 文档 → 原生色板/段落样式/文本框/矩形
// → 保存 .indd → 回读 JSON。只新建文档；不打开任何已有文件。
// 本文件为模板：由 scripts\生成出件脚本.py 替换 __DATA__ / __INDD__ / __BACK__ / __LOG__ 后执行。
(function () {
    var DATA = new File("__DATA__");
    var INDD = new File("__INDD__");
    var BACK = new File("__BACK__");
    var LOG  = new File("__LOG__");
    var out = [];
    function log(k, v) { out.push(k + "=" + v); }
    function flush() {
        try { LOG.encoding = "UTF-8"; LOG.open("w"); LOG.write(out.join("\n")); LOG.close(); } catch (e) {}
    }
    function toJson(o) {                     // ExtendScript 无 JSON 对象
        if (o === null || o === undefined) return "null";
        var t = typeof o;
        if (t === "string") {
            return '"' + o.replace(/\\/g, "\\\\").replace(/"/g, '\\"')
                           .replace(/\r/g, "\\r").replace(/\n/g, "\\n")
                           .replace(/\t/g, "\\t") + '"';
        }
        if (t === "number") return isFinite(o) ? String(o) : "null";
        if (t === "boolean") return o ? "true" : "false";
        var parts = [], k;
        if (o instanceof Array) {
            for (var i = 0; i < o.length; i++) parts.push(toJson(o[i]));
            return "[" + parts.join(",") + "]";
        }
        for (k in o) if (o.hasOwnProperty(k)) parts.push(toJson(k) + ":" + toJson(o[k]));
        return "{" + parts.join(",") + "}";
    }
    try {
        var a = (typeof app !== "undefined") ? app : Application;
        DATA.encoding = "UTF-8"; DATA.open("r");
        var raw = DATA.read(); DATA.close();
        var D = eval("(" + raw + ")");
        log("data_version", D.version);
        log("docs_at_start", a.documents.length);

        var doc = a.documents.add(false);
        doc.viewPreferences.horizontalMeasurementUnits = MeasurementUnits.MILLIMETERS;
        doc.viewPreferences.verticalMeasurementUnits = MeasurementUnits.MILLIMETERS;
        doc.documentPreferences.pageWidth = D.page.w_mm;
        doc.documentPreferences.pageHeight = D.page.h_mm;
        doc.documentPreferences.facingPages = false;
        doc.marginPreferences.top = D.page.margin_mm.top;
        doc.marginPreferences.bottom = D.page.margin_mm.bottom;
        doc.marginPreferences.left = D.page.margin_mm.left;
        doc.marginPreferences.right = D.page.margin_mm.right;
        log("doc_created", doc.saved);

        // 样式键 → 样式名映射
        var styleName = {};
        for (var k = 0; k < D.styles.length; k++) styleName[D.styles[k].key] = D.styles[k].name;

        // 色板
        for (var i = 0; i < D.swatches.length; i++) {
            var s = D.swatches[i];
            try {
                doc.colors.add({ name: s.name, model: ColorModel.PROCESS,
                                 space: ColorSpace.CMYK, colorValue: s.cmyk });
            } catch (e1) { log("swatch_err:" + s.name, e1.message); }
        }
        log("swatches_added", doc.colors.length);

        // 段落样式
        for (var j = 0; j < D.styles.length; j++) {
            var st = D.styles[j];
            var ps = doc.paragraphStyles.add({ name: st.name });
            try { ps.appliedFont = a.fonts.itemByName(st.font); } catch (e2) { log("style_font_err:" + st.key, e2.message); }
            ps.pointSize = st.size;
            ps.leading = st.leading;
            try { ps.fillColor = doc.colors.itemByName(st.color); } catch (e3) { log("style_color_err:" + st.key, e3.message); }
            log("style:" + st.key, ps.name + "|" + ps.pointSize + "|" + ps.leading + "|" + ps.appliedFont.name + "|" + ps.fillColor.name);
        }

        // 页与对象：文档第 1、2 页对应 spec 的 A-01、A-02（新建文档默认 1 页，多页用 add）
        for (var p = 0; p < D.pages.length; p++) {
            var P = D.pages[p];
            var pg = (p === 0) ? doc.pages[0] : doc.pages.add();
            log("page:" + P.sheet, (p + 1));

            for (var r = 0; r < P.rects.length; r++) {
                var R = P.rects[r];
                var rect = pg.rectangles.add({
                    geometricBounds: R.box,
                    fillColor: doc.colors.itemByName(R.color),
                    strokeWeight: R.stroke || 0
                });
                rect.label = "AAL|" + P.sheet + "|" + R.kind;
            }
            for (var t = 0; t < P.items.length; t++) {
                var T = P.items[t];
                var tf = pg.textFrames.add({ geometricBounds: T.box, contents: T.text });
                tf.label = "AAL|" + P.sheet + "|" + T.role + "|" + t;
                try {
                    tf.parentStory.paragraphs.everyItem().appliedParagraphStyle =
                        doc.paragraphStyles.itemByName(styleName[T.style] || "AAL/正文");
                } catch (e4) { log("tf_style_err:" + P.sheet + "|" + T.role, e4.message); }
                if (T.align === "center") {
                    try { tf.parentStory.paragraphs.everyItem().justification = Justification.CENTER_ALIGN; } catch (e5) {}
                }
            }
            // 母版族（M1.5）：正文页角标（节号/节名/章名）——本阶段画在页内，标签 corner|；
            // 后续 M4 改由母版承载（角标位置与页规格无关，来自版式系统）
            var corner = P.corner || [];
            for (var ci2 = 0; ci2 < corner.length; ci2++) {
                var C = corner[ci2];
                var cf = pg.textFrames.add({ geometricBounds: C.box, contents: C.text });
                cf.label = "AAL|" + P.sheet + "|" + C.role + "|" + ci2;
                try {
                    cf.parentStory.paragraphs.everyItem().appliedParagraphStyle =
                        doc.paragraphStyles.itemByName(styleName[C.style] || "AAL/注释");
                } catch (e7) { log("corner_style_err:" + P.sheet + "|" + C.role, e7.message); }
            }
        }

        try { if (INDD.exists) INDD.remove(); } catch (e6) {}
        doc.save(INDD);
        log("saved_path", INDD.fsName);
        log("saved", doc.saved);

        // 回读
        var back = { version: D.version, pages: [], styles: [], colors: [], errors: [] };
        for (var si = 0; si < doc.allParagraphStyles.length; si++) {
            var stx = doc.allParagraphStyles[si];
            back.styles.push({ name: stx.name, size: stx.pointSize, leading: stx.leading,
                               font: stx.appliedFont.name, color: stx.fillColor.name });
        }
        for (var ci = 0; ci < doc.colors.length; ci++) back.colors.push({ name: doc.colors[ci].name });
        for (var pi = 0; pi < doc.pages.length; pi++) {
            var pp = doc.pages[pi];
            var rec = { index: pi, texts: [], rects: [] };
            var tfs = pp.textFrames;
            for (var ti = 0; ti < tfs.length; ti++) {
                var x = tfs[ti];
                rec.texts.push({
                    label: x.label, bounds: x.geometricBounds, contents: x.contents,
                    overflows: x.overflows,
                    style: x.parentStory.paragraphs[0].appliedParagraphStyle.name,
                    font: x.parentStory.paragraphs[0].appliedFont.name,
                    size: x.parentStory.paragraphs[0].pointSize,
                    paragraphs: x.parentStory.paragraphs.length
                });
            }
            var rcs = pp.rectangles;
            for (var ri = 0; ri < rcs.length; ri++) {
                var rr = rcs[ri];
                rec.rects.push({ label: rr.label, bounds: rr.geometricBounds,
                                 fill: rr.fillColor.name, stroke: rr.strokeWeight });
            }
            back.pages.push(rec);
        }
        back.pageCount = doc.pages.length;
        back.storyCount = doc.stories.length;
        BACK.encoding = "UTF-8"; BACK.open("w"); BACK.write(toJson(back)); BACK.close();
        log("readback_pages", back.pages.length);
        log("overflows", (function () {
            var n = 0;
            for (var q = 0; q < back.pages.length; q++)
                for (var w = 0; w < back.pages[q].texts.length; w++)
                    if (back.pages[q].texts[w].overflows) n++;
            return n;
        })());
        out.push("RESULT=OK");
    } catch (e) {
        log("ERROR", e.message + " @" + e.line);
        out.push("RESULT=FAIL");
    }
    flush();
})();
