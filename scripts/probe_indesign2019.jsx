#target "InDesign"
// 探针 v2：先判定 DoScript 上下文里可用的全局对象，再逐步取属性。
// 只新建文档、读数、关闭不保存；不打开任何已有文件。
(function () {
    var out = [];
    function log(k, v) { out.push(k + "=" + v); $.writeln(k + "=" + v); }
    var a = null;
    try {
        log("typeof_Application", typeof Application);
        log("typeof_app", typeof app);
        a = (typeof app !== "undefined") ? app : Application;
        log("typeof_resolved", typeof a);
        log("resolved_name", a.name);
        log("resolved_version", a.version);
    } catch (e0) {
        log("GLOBAL_ERROR", e0.message + " @" + e0.line);
        throw e0;
    }
    try {
        log("docs", a.documents.length);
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
        log("pages", doc.pages.length);
        log("pageW_mm", doc.documentPreferences.pageWidth);
        log("pageH_mm", doc.documentPreferences.pageHeight);
        log("marginTop_mm", doc.marginPreferences.top);

        var tf = doc.pages[0].textFrames.add({
            geometricBounds: [38, 20, 282, 405],
            contents: "中试基地 最小实测 ABC 123"
        });
        log("frame_bounds", tf.geometricBounds.join(","));
        log("frame_overflows", tf.overflows);
        log("font_applied", tf.paragraphs[0].appliedFont.name);
        log("font_style", tf.paragraphs[0].fontStyle);
        log("stories", doc.stories.length);

        var names = ["微软雅黑", "Source Han Sans CN", "Adobe 黑体 Std", "Times New Roman"];
        for (var i = 0; i < names.length; i++) {
            var res = "no";
            try {
                var f = a.fonts.itemByName(names[i]);
                if (f !== null && f.isValid) { res = "yes"; }
            } catch (e2) { res = "err:" + e2.message; }
            log("font:" + names[i], res);
        }
        log("paragraph_styles", doc.paragraphStyles.length);
        log("color_swatches", doc.swatches.length);

        doc.close(SaveOptions.NO);
        out.push("RESULT=OK");
        $.writeln("RESULT=OK");
    } catch (e) {
        log("ERROR", e.message + " @" + e.line);
        out.push("RESULT=FAIL");
        $.writeln("RESULT=FAIL");
    }
    try {
        var f2 = new File("D:/ZHULEIYANG/AAL/outputs/实测/indesign_probe.txt");
        f2.encoding = "UTF-8";
        f2.open("w");
        f2.write(out.join("\n"));
        f2.close();
    } catch (e3) { $.writeln("WRITE_FAIL " + e3.message); }
})();
