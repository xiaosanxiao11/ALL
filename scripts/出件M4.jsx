// M4 出件：目录页＋章隔页＋8 页正文一次出件。
// 模板：由 scripts\生成出件脚本.py 替换 __DATA__ / __INDD__ / __PDF__ / __BACK__ / __LOG__ 后执行。
// 只新建文档；不打开任何已有文件；输出与日志都写在工作区 outputs\M4验收 内。
(function () {
    var DATA = new File("__DATA__");
    var INDD = new File("__INDD__");
    var PDF  = new File("__PDF__");
    var BACK = new File("__BACK__");
    var LOG  = new File("__LOG__");
    var out = [];
    function log(k, v) { out.push(k + "=" + v); }
    function flush() {
        try { LOG.encoding = "UTF-8"; LOG.open("w"); LOG.write(out.join("\n")); LOG.close(); } catch (e) {}
    }
    function toJson(o) {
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

        var styleName = {};
        for (var k = 0; k < D.styles.length; k++) styleName[D.styles[k].key] = D.styles[k].name;

        for (var i = 0; i < D.swatches.length; i++) {
            var s = D.swatches[i];
            try {
                doc.colors.add({ name: s.name, model: ColorModel.PROCESS,
                                 space: ColorSpace.CMYK, colorValue: s.cmyk });
            } catch (e1) { log("swatch_err:" + s.name, e1.message); }
        }
        log("swatches_added", doc.colors.length);

        for (var j = 0; j < D.styles.length; j++) {
            var st = D.styles[j];
            var ps = doc.paragraphStyles.add({ name: st.name });
            try { ps.appliedFont = a.fonts.itemByName(st.font); } catch (e2) { log("style_font_err:" + st.key, e2.message); }
            ps.pointSize = st.size;
            ps.leading = st.leading;
            try { ps.fillColor = doc.colors.itemByName(st.color); } catch (e3) { log("style_color_err:" + st.key, e3.message); }
            log("style:" + st.key, ps.name + "|" + ps.pointSize + "|" + ps.leading + "|" + ps.appliedFont.name + "|" + ps.fillColor.name);
        }

        for (var p = 0; p < D.pages.length; p++) {
            var P = D.pages[p];
            var pg = (p === 0) ? doc.pages[0] : doc.pages.add();
            log("page:" + P.id, (p + 1));

            for (var r = 0; r < P.rects.length; r++) {
                var R = P.rects[r];
                var isFig = (R.kind === "figure-frame");
                var rect = pg.rectangles.add({
                    geometricBounds: R.box,
                    strokeWeight: R.stroke || 0
                });
                if (isFig) {
                    // 图框：有 src 且 place=true 则真实置图（B 档），否则保持占位。
                    try { rect.fillColor = doc.swatches.itemByName("None"); }
                    catch (eF1) { log("fig_fill_err:" + P.id, eF1.message); }
                    try { rect.strokeColor = doc.colors.itemByName(R.color); }
                    catch (eF2) { log("fig_stroke_err:" + P.id, eF2.message); }
                    try { rect.strokeWeight = R.stroke || 0.3; } catch (eF3) {}
                    if (R.place && R.src) {
                        try {
                            rect.place(new File(R.src));
                            var fitMode = R.fit || "cover";
                            if (fitMode === "fill") {
                                rect.fit(FitOptions.FILL_PROPORTIONALLY);
                            } else if (fitMode === "contain") {
                                rect.fit(FitOptions.FIT_CONTENT);
                            } else {
                                rect.fit(FitOptions.FILL_PROPORTIONALLY);
                                rect.fit(FitOptions.CENTER_CONTENT);
                            }
                            log("fig_placed:" + P.id, rect.label + "|" + rect.images.length);
                        } catch (eP) {
                            log("fig_place_err:" + P.id, eP.message);
                        }
                    } else {
                        log("fig_placeholder:" + P.id, R.place_reason || "no-src");
                    }
                } else {
                    try { rect.fillColor = doc.colors.itemByName(R.color); }
                    catch (eF4) { log("rect_fill_err:" + P.id, eF4.message); }
                }
                rect.label = "AAL|" + P.id + "|" + R.kind;
            }
            for (var l = 0; l < P.lines.length; l++) {
                var L = P.lines[l];
                var ln = pg.graphicLines.add({
                    geometricBounds: L.box,
                    strokeColor: doc.colors.itemByName(L.color),
                    strokeWeight: L.pt || 0.5
                });
                ln.label = "AAL|" + P.id + "|" + L.kind;
            }
            for (var t = 0; t < P.items.length; t++) {
                var T = P.items[t];
                // 空文本（如未填页码的目录项）不能传 contents:""，
                // 否则 InDesign 生成的文本框对象失效，回读时报 Object is invalid。
                var tf = (T.text === undefined || T.text === null || T.text === "")
                    ? pg.textFrames.add({ geometricBounds: T.box })
                    : pg.textFrames.add({ geometricBounds: T.box, contents: T.text });
                tf.label = "AAL|" + P.id + "|" + T.role + "|" + t;
                try {
                    tf.parentStory.paragraphs.everyItem().appliedParagraphStyle =
                        doc.paragraphStyles.itemByName(styleName[T.style] || "AAL/正文");
                } catch (e4) { log("tf_style_err:" + P.id + "|" + T.role, e4.message); }
                if (T.align === "center") {
                    try { tf.parentStory.paragraphs.everyItem().justification = Justification.CENTER_ALIGN; } catch (e5) {}
                } else if (T.align === "right") {
                    try { tf.parentStory.paragraphs.everyItem().justification = Justification.RIGHT_ALIGN; } catch (e6) {}
                }
            }
        }

        try { if (INDD.exists) INDD.remove(); } catch (e7) {}
        doc.save(INDD);
        log("saved_path", INDD.fsName);
        log("saved", doc.saved);

        // PDF 导出（默认预设；若有异常记日志，不中断回读）
        try {
            try { if (PDF.exists) PDF.remove(); } catch (e8) {}
            doc.exportFile(ExportFormat.PDF_TYPE, PDF, false);
            log("pdf_exported", PDF.exists);
        } catch (e9) { log("pdf_err", e9.message); }

        var back = { version: D.version, pages: [], styles: [], colors: [], errors: [] };
        for (var si = 0; si < doc.allParagraphStyles.length; si++) {
            var stx = doc.allParagraphStyles[si];
            back.styles.push({ name: stx.name, size: stx.pointSize, leading: stx.leading,
                               font: stx.appliedFont.name, color: stx.fillColor.name });
        }
        for (var ci = 0; ci < doc.colors.length; ci++) back.colors.push({ name: doc.colors[ci].name });
        for (var pi = 0; pi < doc.pages.length; pi++) {
            var pp = doc.pages[pi];
            var rec = { index: pi, texts: [], rects: [], lines: [] };
            var tfs = pp.textFrames;
            for (var ti = 0; ti < tfs.length; ti++) {
                var x = tfs[ti];
                // 空文本框（无 contents）的若干属性会抛 Object is invalid：
                // parentStory、contents、overflows 均可能失效。逐个取值并保护，
                // 避免单个空框让整轮回读中断（目录页码未填时必现）。
                var fLabel = null, fBounds = null, fContents = null, fOver = null;
                var t0 = null, nPara = null;
                try { fLabel = x.label; } catch (eA) {}
                try { fBounds = x.geometricBounds; } catch (eB) {}
                try { fContents = x.contents; } catch (eC) {}
                try { fOver = x.overflows; } catch (eD) {}
                try { t0 = x.parentStory.paragraphs[0]; } catch (eT0) { t0 = null; }
                try { nPara = x.parentStory.paragraphs.length; } catch (eT1) { nPara = null; }
                var sStyle = null, sFont = null, sSize = null;
                if (t0) {
                    try { sStyle = t0.appliedParagraphStyle.name; } catch (eE) {}
                    try { sFont = t0.appliedFont.name; } catch (eF) {}
                    try { sSize = t0.pointSize; } catch (eG) {}
                }
                rec.texts.push({
                    label: fLabel, bounds: fBounds, contents: fContents,
                    overflows: fOver,
                    style: sStyle, font: sFont, size: sSize,
                    paragraphs: nPara
                });
            }
            var rcs = pp.rectangles;
            for (var ri = 0; ri < rcs.length; ri++) {
                var rr = rcs[ri];
                var imgN = 0, imgW = 0, imgH = 0;
                try {
                    imgN = rr.images.length;
                    if (imgN > 0) {
                        imgW = rr.images[0].effectivePpi[0];
                        imgH = rr.images[0].effectivePpi[1];
                    }
                } catch (eI) { imgN = -1; }
                rec.rects.push({ label: rr.label, bounds: rr.geometricBounds,
                                 fill: rr.fillColor.name, stroke: rr.strokeWeight,
                                 images: imgN, ppi: [imgW, imgH] });
            }
            var lns = pp.graphicLines;
            for (var li = 0; li < lns.length; li++) {
                var ll = lns[li];
                rec.lines.push({ label: ll.label, bounds: ll.geometricBounds,
                                 stroke: ll.strokeColor.name, weight: ll.strokeWeight });
            }
            back.pages.push(rec);
        }
        back.pageCount = doc.pages.length;
        back.storyCount = doc.stories.length;
        back.linkCount = doc.links.length;
        back.links = [];
        for (var lki = 0; lki < doc.links.length; lki++) {
            try { back.links.push({ name: doc.links[lki].name, status: doc.links[lki].status }); }
            catch (e10) { back.links.push({ name: "?", status: "unknown" }); }
        }
        BACK.encoding = "UTF-8"; BACK.open("w"); BACK.write(toJson(back)); BACK.close();
        log("readback_pages", back.pages.length);
        log("overflows", (function () {
            var n = 0;
            for (var q = 0; q < back.pages.length; q++)
                for (var w = 0; w < back.pages[q].texts.length; w++)
                    if (back.pages[q].texts[w].overflows) n++;
            return n;
        })());
        log("links", back.linkCount);
        out.push("RESULT=OK");
    } catch (e) {
        log("ERROR", e.message + " @" + e.line);
        out.push("RESULT=FAIL");
    }
    flush();
})();
