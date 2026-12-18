#target "InDesign"
// M2 探测：在新建 InDesign 文档里试建段落样式、文本框与回读。
// 只新建文档，不打开任何已有文件；不保存；结束关闭不保存。
(function () {
    var out = [];
    function log(k, v) { out.push(k + "=" + v); $.writeln(k + "=" + v); }
    try {
        var a = (typeof app !== "undefined") ? app : Application;
        log("resolved", a.name ? a.name : "?");
        log("docs_at_start", a.documents.length);
        var doc = a.documents.add(false);
        doc.viewPreferences.horizontalMeasurementUnits = MeasurementUnits.MILLIMETERS;
        doc.viewPreferences.verticalMeasurementUnits = MeasurementUnits.MILLIMETERS;
        doc.documentPreferences.pageWidth = 420;
        doc.documentPreferences.pageHeight = 297;
        doc.documentPreferences.facingPages = false;
        doc.marginPreferences.top = 15;
        doc.marginPreferences.bottom = 15;
        doc.marginPreferences.left = 20;
        doc.marginPreferences.right = 15;

        // 建一个段落样式
        var st = doc.paragraphStyles.add({ name: "AAL正文" });
        log("style.created", st.name);
        try {
            st.appliedFont = a.fonts.itemByName("思源黑体 CN\tLight");
            log("style.font", st.appliedFont.name);
        } catch (e1) { log("style.font_err", e1.message); }
        st.pointSize = 18;
        st.leading = 18 * 1.7;
        st.fillColor = doc.swatches.itemByName("Black");
        log("style.size", st.pointSize);
        log("style.leading", st.leading);

        // 建文本框（Y,X 顺序：bounds 是 [y1,x1,y2,x2]）
        var pg = doc.pages[0];
        var tf = pg.textFrames.add({
            geometricBounds: [83, 20, 214, 145],
            contents: "国标 GB/T 44710-2024《化工园区中试基地建设导则》已实施，选址与环保配套有了统一依据。\r浙江出台中试平台与项目管理办法，明确认定、备案与监管口径。\r政策鼓励化工与生物医药中试平台建设，支持园区补齐公共能力。"
        });
        tf.paragraphs.everyItem().appliedParagraphStyle = st;
        log("tf.bounds", tf.geometricBounds.join(","));
        log("tf.overflows", tf.overflows);
        log("tf.paragraphs", tf.paragraphs.length);
        log("tf.firstFont", tf.paragraphs[0].appliedFont.name);
        log("tf.firstSize", tf.paragraphs[0].pointSize);

        // 图形框
        var r = pg.rectangles.add({ geometricBounds: [219, 20, 259, 405], fillColor: doc.swatches.itemByName("Black"), strokeWeight: 0 });
        log("rect.bounds", r.geometricBounds.join(","));

        // 命名色板
        var sw = doc.colors.add({ name: "AAL朱砂红", model: ColorModel.PROCESS, space: ColorSpace.CMYK, colorValue: [0, 85, 80, 5] });
        log("color.name", sw.name);

        // 回读
        var stories = [];
        for (var i = 0; i < doc.stories.length; i++) {
            stories.push(doc.stories[i].contents.length);
        }
        log("stories_chars", stories.join(","));
        log("doc.saved", doc.saved);
        doc.close(SaveOptions.NO);
        out.push("RESULT=OK");
    } catch (e) {
        log("ERROR", e.message + " @" + e.line);
        out.push("RESULT=FAIL");
    }
    var f = new File("D:/ZHULEIYANG/AAL/outputs/M2实测/indesign_m2_probe.txt");
    f.encoding = "UTF-8";
    f.open("w");
    f.write(out.join("\n"));
    f.close();
})();
