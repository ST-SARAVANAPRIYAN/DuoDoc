/**
 * OneScript ONLYOFFICE Bridge Plugin
 * Connects ONLYOFFICE Document Builder API with React Application and FastAPI AI Engine
 */
(function(window, undefined) {
    const PLUGIN_GUID = "asc.{9FDA57E0-71DF-4658-92DB-30387D3DAC70}";

    function announceReady(targetWindow) {
        var targets = [targetWindow, window.top, window.parent];
        targets.forEach(function(win) {
            if (win) {
                try {
                    win.postMessage({
                        type: "ONESCRIPT_PLUGIN_READY",
                        guid: PLUGIN_GUID
                    }, "*");
                } catch (e) {}
            }
        });
    }

    // Proactive ready announcement
    announceReady();
    setTimeout(announceReady, 300);
    setTimeout(announceReady, 1000);

    window.Asc.plugin.init = function() {
        console.log("[OneScript Bridge] Plugin initialized and ready.");
        announceReady();
    };

    window.Asc.plugin.button = function(id) {
        // Fallback button handler
    };

    // Listen for selection changes inside the document
    window.Asc.plugin.event_onTargetPositionChanged = function() {
        this.callCommand(function() {
            var oDocument = Api.GetDocument();
            var oRange = oDocument.GetRangeBySelect();
            if (!oRange) {
                return { text: "", isEmpty: true, paraIndex: null };
            }

            var selText = oRange.GetText();
            var oPara = oRange.GetParagraph(0);
            var paraIndex = null;
            var paraText = "";

            if (oPara) {
                paraText = oPara.GetText();
                var allParas = oDocument.GetAllParagraphs ? oDocument.GetAllParagraphs() : [];
                for (var i = 0; i < allParas.length; i++) {
                    if (allParas[i].GetText() === paraText) {
                        paraIndex = i;
                        break;
                    }
                }
            }

            return {
                text: selText,
                paraText: paraText,
                paraIndex: paraIndex,
                isEmpty: oRange.IsEmpty()
            };
        }, false, true, function(selectionData) {
            if (window.top && selectionData) {
                window.top.postMessage({
                    type: "ONESCRIPT_SELECTION_CHANGED",
                    data: selectionData
                }, "*");
            }
        });
    };

    // Color parser supporting Hex, Named colors, and RGB
    function parseColor(colStr) {
        if (!colStr) return [15, 23, 42];
        var col = String(colStr).trim().toLowerCase();
        if (col.startsWith("#")) {
            if (col.length === 7) {
                return [
                    parseInt(col.slice(1, 3), 16),
                    parseInt(col.slice(3, 5), 16),
                    parseInt(col.slice(5, 7), 16)
                ];
            } else if (col.length === 4) {
                return [
                    parseInt(col[1] + col[1], 16),
                    parseInt(col[2] + col[2], 16),
                    parseInt(col[3] + col[3], 16)
                ];
            }
        }
        var named = {
            blue: [37, 99, 235],
            red: [220, 38, 38],
            green: [5, 150, 105],
            yellow: [234, 179, 8],
            orange: [234, 88, 12],
            purple: [124, 58, 237],
            violet: [124, 58, 237],
            indigo: [79, 70, 229],
            pink: [236, 72, 153],
            fuchsia: [192, 38, 211],
            rose: [225, 29, 72],
            cyan: [6, 182, 212],
            sky: [2, 132, 199],
            teal: [13, 148, 136],
            emerald: [5, 150, 105],
            amber: [217, 119, 6],
            gold: [202, 138, 4],
            slate: [71, 85, 105],
            zinc: [113, 113, 122],
            stone: [120, 113, 108],
            gray: [100, 116, 139],
            grey: [100, 116, 139],
            black: [15, 23, 42],
            white: [255, 255, 255],
            navy: [30, 58, 138],
            maroon: [136, 19, 55]
        };
        return named[col] || [15, 23, 42];
    }

    function applyToRuns(para, fn) {
        if (!para || !para.GetElementsCount) return;
        try {
            var count = para.GetElementsCount();
            for (var r = 0; r < count; r++) {
                var el = para.GetElement(r);
                if (el) fn(el);
            }
        } catch(e) {}
    }

    // Extensible Declarative Formatter Registry
    var FORMATTERS = {
        // Character & Typography Properties
        bold: function(ctx, val) {
            var bVal = (val === true || String(val).toLowerCase() === "true" || val === 1 || String(val) === "1");
            if (ctx.paragraph && ctx.paragraph.SetBold) {
                try { ctx.paragraph.SetBold(bVal); } catch(e) {}
            }
            if (ctx.range && ctx.range.SetBold) {
                try { ctx.range.SetBold(bVal); } catch(e) {}
            }
            applyToRuns(ctx.paragraph, function(r) {
                if (r && r.SetBold) {
                    try { r.SetBold(bVal); } catch(e) {}
                }
                if (!bVal && r && r.GetFontName && r.SetFontName) {
                    try {
                        var fn = r.GetFontName();
                        if (fn && /[-_ ]?bold/i.test(fn)) {
                            r.SetFontName(fn.replace(/[-_ ]?bold(mt)?/ig, "").trim() || "Times New Roman");
                        }
                    } catch(e) {}
                }
            });
            if (!bVal && ctx.paragraph && ctx.paragraph.GetFontName && ctx.paragraph.SetFontName) {
                try {
                    var pfn = ctx.paragraph.GetFontName();
                    if (pfn && /[-_ ]?bold/i.test(pfn)) {
                        ctx.paragraph.SetFontName(pfn.replace(/[-_ ]?bold(mt)?/ig, "").trim() || "Times New Roman");
                    }
                } catch(e) {}
            }
        },
        italic: function(ctx, val) {
            var iVal = (val === true || String(val).toLowerCase() === "true" || val === 1 || String(val) === "1");
            if (ctx.paragraph && ctx.paragraph.SetItalic) {
                try { ctx.paragraph.SetItalic(iVal); } catch(e) {}
            }
            if (ctx.range && ctx.range.SetItalic) {
                try { ctx.range.SetItalic(iVal); } catch(e) {}
            }
            applyToRuns(ctx.paragraph, function(r) {
                if (r && r.SetItalic) {
                    try { r.SetItalic(iVal); } catch(e) {}
                }
                if (!iVal && r && r.GetFontName && r.SetFontName) {
                    try {
                        var fn = r.GetFontName();
                        if (fn && /[-_ ]?italic/i.test(fn)) {
                            r.SetFontName(fn.replace(/[-_ ]?italic(mt)?/ig, "").trim() || "Times New Roman");
                        }
                    } catch(e) {}
                }
            });
        },
        underline: function(ctx, val) {
            var uVal = (val === true || String(val).toLowerCase() === "true" || val === 1 || String(val) === "1");
            if (ctx.paragraph && ctx.paragraph.SetUnderline) {
                try { ctx.paragraph.SetUnderline(uVal); } catch(e) {}
            }
            if (ctx.range && ctx.range.SetUnderline) {
                try { ctx.range.SetUnderline(uVal); } catch(e) {}
            }
            applyToRuns(ctx.paragraph, function(r) {
                if (r && r.SetUnderline) {
                    try { r.SetUnderline(uVal); } catch(e) {}
                }
            });
        },
        strikethrough: function(ctx, val) {
            var sVal = (val === true || String(val).toLowerCase() === "true" || val === 1 || String(val) === "1");
            if (ctx.paragraph && ctx.paragraph.SetStrikeout) {
                try { ctx.paragraph.SetStrikeout(sVal); } catch(e) {}
            }
            if (ctx.range && ctx.range.SetStrikeout) {
                try { ctx.range.SetStrikeout(sVal); } catch(e) {}
            }
            applyToRuns(ctx.paragraph, function(r) {
                if (r && r.SetStrikeout) {
                    try { r.SetStrikeout(sVal); } catch(e) {}
                }
            });
        },
        strike: function(ctx, val) {
            FORMATTERS.strikethrough(ctx, val);
        },
        font_size: function(ctx, val) {
            var sz = parseInt(val, 10);
            if (!isNaN(sz)) {
                // In ONLYOFFICE Document Builder API, 1 pt = 2 half-points (hps)
                if (sz < 50) sz = sz * 2;
                if (ctx.range && ctx.range.SetFontSize) {
                    try { ctx.range.SetFontSize(sz); } catch(e) {}
                }
                if (ctx.paragraph && ctx.paragraph.SetFontSize) {
                    try { ctx.paragraph.SetFontSize(sz); } catch(e) {}
                }
                applyToRuns(ctx.paragraph, function(r) {
                    if (r && r.SetFontSize) {
                        try { r.SetFontSize(sz); } catch(e) {}
                    }
                });
            }
        },
        fontsize: function(ctx, val) { FORMATTERS.font_size(ctx, val); },
        size: function(ctx, val) { FORMATTERS.font_size(ctx, val); },
        font_family: function(ctx, val) {
            if (val) {
                var cleanFam = String(val).replace(/[-_ ]?(?:bold|italic|oblique|ps|mt)+/ig, "").trim() || String(val);
                if (ctx.range && ctx.range.SetFontFamily) {
                    try { ctx.range.SetFontFamily(cleanFam); } catch(e) {}
                }
                if (ctx.paragraph && ctx.paragraph.SetFontFamily) {
                    try { ctx.paragraph.SetFontFamily(cleanFam); } catch(e) {}
                }
                applyToRuns(ctx.paragraph, function(r) {
                    if (r && r.SetFontFamily) {
                        try { r.SetFontFamily(cleanFam); } catch(e) {}
                    }
                });
            }
        },
        fontfamily: function(ctx, val) { FORMATTERS.font_family(ctx, val); },
        font: function(ctx, val) { FORMATTERS.font_family(ctx, val); },
        color: function(ctx, val) {
            var rgb = parseColor(val);
            var oColor = null;
            try {
                if (typeof Api !== "undefined" && Api.CreateColorFromRGB) {
                    oColor = Api.CreateColorFromRGB(rgb[0], rgb[1], rgb[2]);
                }
            } catch(e) {}
            if (ctx.paragraph && ctx.paragraph.SetColor) {
                try {
                    if (oColor) ctx.paragraph.SetColor(oColor);
                    else ctx.paragraph.SetColor(rgb[0], rgb[1], rgb[2]);
                } catch(e) {}
            }
            if (ctx.range && ctx.range.SetColor) {
                try {
                    if (oColor) ctx.range.SetColor(oColor);
                    else ctx.range.SetColor(rgb[0], rgb[1], rgb[2]);
                } catch(e) {}
            }
            applyToRuns(ctx.paragraph, function(r) {
                if (r && r.SetColor) {
                    try {
                        if (oColor) r.SetColor(oColor);
                        else r.SetColor(rgb[0], rgb[1], rgb[2]);
                    } catch(e) {}
                }
            });
        },
        text_color: function(ctx, val) { FORMATTERS.color(ctx, val); },
        font_color: function(ctx, val) { FORMATTERS.color(ctx, val); },
        highlight: function(ctx, val) {
            var h = val ? (typeof val === "string" ? val.toLowerCase() : "yellow") : "none";
            if (ctx.paragraph && ctx.paragraph.SetHighlight) {
                try { ctx.paragraph.SetHighlight(h); } catch(e) {}
            }
            if (ctx.range && ctx.range.SetHighlight) {
                try { ctx.range.SetHighlight(h); } catch(e) {}
            }
            applyToRuns(ctx.paragraph, function(r) {
                if (r && r.SetHighlight) {
                    try { r.SetHighlight(h); } catch(e) {}
                }
            });
        },
        subscript: function(ctx, val) {
            var bVal = (val === true || String(val).toLowerCase() === "true");
            var align = bVal ? "subscript" : "baseline";
            if (ctx.range && ctx.range.SetVertAlign) {
                try { ctx.range.SetVertAlign(align); } catch(e) {}
            }
            applyToRuns(ctx.paragraph, function(r) {
                if (r && r.SetVertAlign) {
                    try { r.SetVertAlign(align); } catch(e) {}
                }
            });
        },
        superscript: function(ctx, val) {
            var bVal = (val === true || String(val).toLowerCase() === "true");
            var align = bVal ? "superscript" : "baseline";
            if (ctx.range && ctx.range.SetVertAlign) {
                try { ctx.range.SetVertAlign(align); } catch(e) {}
            }
            applyToRuns(ctx.paragraph, function(r) {
                if (r && r.SetVertAlign) {
                    try { r.SetVertAlign(align); } catch(e) {}
                }
            });
        },
        letter_spacing: function(ctx, val) {
            var sp = parseFloat(val);
            if (!isNaN(sp)) {
                var twips = Math.round(sp * 20); // 1 pt = 20 twips
                if (ctx.range && ctx.range.SetSpacing) {
                    try { ctx.range.SetSpacing(twips); } catch(e) {}
                }
                applyToRuns(ctx.paragraph, function(r) {
                    if (r && r.SetSpacing) {
                        try { r.SetSpacing(twips); } catch(e) {}
                    }
                });
            }
        },
        tracking: function(ctx, val) { FORMATTERS.letter_spacing(ctx, val); },
        text_case: function(ctx, val) {
            var tc = String(val).toLowerCase();
            if (tc === "uppercase") {
                if (ctx.paragraph && ctx.paragraph.SetCaps) {
                    try { ctx.paragraph.SetCaps(true); } catch(e) {}
                }
                if (ctx.range && ctx.range.SetCaps) {
                    try { ctx.range.SetCaps(true); } catch(e) {}
                }
                applyToRuns(ctx.paragraph, function(r) {
                    if (r && r.SetCaps) {
                        try { r.SetCaps(true); } catch(e) {}
                    }
                });
                return;
            }
            if (tc === "small-caps" || tc === "smallcaps") {
                if (ctx.range && ctx.range.SetSmallCaps) {
                    try { ctx.range.SetSmallCaps(true); } catch(e) {}
                }
                applyToRuns(ctx.paragraph, function(r) {
                    if (r && r.SetSmallCaps) {
                        try { r.SetSmallCaps(true); } catch(e) {}
                    }
                });
                return;
            }
            var targetRange = ctx.range || getSafeRange(ctx.paragraph);
            if (!targetRange) return;
            try {
                var curText = targetRange.GetText();
                var transformed = curText;
                if (tc === "lowercase") {
                    transformed = curText.toLowerCase();
                } else if (tc === "capitalize" || tc === "titlecase") {
                    transformed = curText.replace(/\b\w/g, function(l) { return l.toUpperCase(); });
                } else if (tc === "sentence-case" || tc === "sentencecase") {
                    transformed = curText.toLowerCase().replace(/(^\s*\w|[.!?]\s*\w)/g, function(l) { return l.toUpperCase(); });
                }
                targetRange.Delete();
                targetRange.AddText(transformed);
            } catch(e) {}
        },
        case: function(ctx, val) { FORMATTERS.text_case(ctx, val); },

        // Paragraph & Layout Properties
        alignment: function(ctx, val) {
            var oPara = ctx.paragraph || (ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
            if (oPara && oPara.SetJc) {
                var alignStr = String(val).toLowerCase();
                var jc = "left";
                if (alignStr === "center") jc = "center";
                else if (alignStr === "right") jc = "right";
                else if (alignStr === "justify" || alignStr === "both") jc = "both";
                oPara.SetJc(jc);
            }
        },
        align: function(ctx, val) { FORMATTERS.alignment(ctx, val); },
        line_spacing: function(ctx, val) {
            var oPara = ctx.paragraph || (ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
            if (oPara && oPara.SetSpacingLine) {
                var mult = parseFloat(val);
                if (!isNaN(mult)) {
                    oPara.SetSpacingLine(mult * 240, "multiple");
                }
            }
        },
        linespacing: function(ctx, val) { FORMATTERS.line_spacing(ctx, val); },
        indent: function(ctx, val) {
            var oPara = ctx.paragraph || (ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
            if (oPara && oPara.SetIndLeft) {
                var ind = parseFloat(val);
                if (!isNaN(ind)) oPara.SetIndLeft(ind * 20); // 1pt = 20 twips
            }
        },
        indent_left: function(ctx, val) { FORMATTERS.indent(ctx, val); },
        indent_first_line: function(ctx, val) {
            var oPara = ctx.paragraph || (ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
            if (oPara && oPara.SetIndFirstLine) {
                var ind = parseFloat(val);
                if (!isNaN(ind)) oPara.SetIndFirstLine(ind * 20);
            }
        },
        spacing_before: function(ctx, val) {
            var oPara = ctx.paragraph || (ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
            if (oPara && oPara.SetSpacingBefore) {
                var sp = parseFloat(val);
                if (!isNaN(sp)) oPara.SetSpacingBefore(sp * 20);
            }
        },
        spacing_after: function(ctx, val) {
            var oPara = ctx.paragraph || (ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
            if (oPara && oPara.SetSpacingAfter) {
                var sp = parseFloat(val);
                if (!isNaN(sp)) oPara.SetSpacingAfter(sp * 20);
            }
        }
    };

    // Deduplication & Debounce State
    var _executedActionIds = {};
    var _lastActionSig = null;
    var _lastActionTimestamp = 0;

    // Core Document Action Execution Engine
    function executeAction(payload) {
        if (!payload) return;
        var p = (payload && payload.data) ? payload.data : payload;

        // 1. ActionId deduplication gate (strict uniqueness per frontend dispatch)
        if (p.actionId) {
            if (_executedActionIds[p.actionId]) {
                console.log("[OneScript Bridge] Deduplicating actionId:", p.actionId);
                return;
            }
            _executedActionIds[p.actionId] = Date.now();
        }

        // 2. Debounce rapid identical actions within 350ms
        var sig = [p.action, p.targetId, p.targetText, p.value, p.newText, JSON.stringify(p.updates || {})].join("|");
        var now = Date.now();
        if (_lastActionSig === sig && (now - _lastActionTimestamp) < 350) {
            console.log("[OneScript Bridge] Debouncing rapid repeated action:", sig);
            return;
        }
        _lastActionSig = sig;
        _lastActionTimestamp = now;

        Asc.scope.payload = p;

        window.Asc.plugin.callCommand(function() {
            var oDocument = Api.GetDocument();
            var p = Asc.scope.payload;
            var action = p.action || "SET_STYLE";

            // Inlined Color Parser
            function parseColor(colStr) {
                if (!colStr) return [15, 23, 42];
                var col = String(colStr).trim().toLowerCase();
                if (col.startsWith("#")) {
                    if (col.length === 7) {
                        return [
                            parseInt(col.slice(1, 3), 16),
                            parseInt(col.slice(3, 5), 16),
                            parseInt(col.slice(5, 7), 16)
                        ];
                    } else if (col.length === 4) {
                        return [
                            parseInt(col[1] + col[1], 16),
                            parseInt(col[2] + col[2], 16),
                            parseInt(col[3] + col[3], 16)
                        ];
                    }
                }
                var named = {
                    blue: [37, 99, 235],
                    red: [220, 38, 38],
                    green: [5, 150, 105],
                    yellow: [234, 179, 8],
                    orange: [234, 88, 12],
                    purple: [124, 58, 237],
                    violet: [124, 58, 237],
                    indigo: [79, 70, 229],
                    pink: [236, 72, 153],
                    fuchsia: [192, 38, 211],
                    rose: [225, 29, 72],
                    cyan: [6, 182, 212],
                    sky: [2, 132, 199],
                    teal: [13, 148, 136],
                    emerald: [5, 150, 105],
                    amber: [217, 119, 6],
                    gold: [202, 138, 4],
                    slate: [71, 85, 105],
                    zinc: [113, 113, 122],
                    stone: [120, 113, 108],
                    gray: [100, 116, 139],
                    grey: [100, 116, 139],
                    black: [15, 23, 42],
                    white: [255, 255, 255],
                    navy: [30, 58, 138],
                    maroon: [136, 19, 55]
                };
                return named[col] || [15, 23, 42];
            }

            // Safe Range Extractor for ONLYOFFICE ApiParagraph
            function getSafeRange(para) {
                if (!para) return null;
                try {
                    var txt = para.GetText ? (para.GetText() || "") : "";
                    var len = txt.length;
                    if (len > 0 && para.GetRange) {
                        return para.GetRange(0, len - 1);
                    }
                } catch(e) {}
                return null;
            }

            // Helper to iterate and apply formatting directly to all runs of a paragraph
            function applyToRuns(para, fn) {
                if (!para || !para.GetElementsCount) return;
                try {
                    var count = para.GetElementsCount();
                    for (var r = 0; r < count; r++) {
                        var el = para.GetElement(r);
                        if (el) fn(el);
                    }
                } catch(e) {}
            }

            // Inlined Formatter Registry
            var FORMATTERS = {
                bold: function(ctx, val) {
                    var bVal = (val === true || String(val).toLowerCase() === "true" || val === 1 || String(val) === "1");
                    if (ctx.paragraph && ctx.paragraph.SetBold) {
                        try { ctx.paragraph.SetBold(bVal); } catch(e) {}
                    }
                    if (ctx.range && ctx.range.SetBold) {
                        try { ctx.range.SetBold(bVal); } catch(e) {}
                    }
                    applyToRuns(ctx.paragraph, function(r) {
                        if (r && r.SetBold) {
                            try { r.SetBold(bVal); } catch(e) {}
                        }
                    });
                },
                italic: function(ctx, val) {
                    var iVal = (val === true || String(val).toLowerCase() === "true" || val === 1 || String(val) === "1");
                    if (ctx.paragraph && ctx.paragraph.SetItalic) {
                        try { ctx.paragraph.SetItalic(iVal); } catch(e) {}
                    }
                    if (ctx.range && ctx.range.SetItalic) {
                        try { ctx.range.SetItalic(iVal); } catch(e) {}
                    }
                    applyToRuns(ctx.paragraph, function(r) {
                        if (r && r.SetItalic) {
                            try { r.SetItalic(iVal); } catch(e) {}
                        }
                    });
                },
                underline: function(ctx, val) {
                    var uVal = (val === true || String(val).toLowerCase() === "true" || val === 1 || String(val) === "1");
                    if (ctx.paragraph && ctx.paragraph.SetUnderline) {
                        try { ctx.paragraph.SetUnderline(uVal); } catch(e) {}
                    }
                    if (ctx.range && ctx.range.SetUnderline) {
                        try { ctx.range.SetUnderline(uVal); } catch(e) {}
                    }
                    applyToRuns(ctx.paragraph, function(r) {
                        if (r && r.SetUnderline) {
                            try { r.SetUnderline(uVal); } catch(e) {}
                        }
                    });
                },
                strikethrough: function(ctx, val) {
                    var sVal = (val === true || String(val).toLowerCase() === "true" || val === 1 || String(val) === "1");
                    if (ctx.paragraph && ctx.paragraph.SetStrikeout) {
                        try { ctx.paragraph.SetStrikeout(sVal); } catch(e) {}
                    }
                    if (ctx.range && ctx.range.SetStrikeout) {
                        try { ctx.range.SetStrikeout(sVal); } catch(e) {}
                    }
                    applyToRuns(ctx.paragraph, function(r) {
                        if (r && r.SetStrikeout) {
                            try { r.SetStrikeout(sVal); } catch(e) {}
                        }
                    });
                },
                strike: function(ctx, val) { FORMATTERS.strikethrough(ctx, val); },
                font_size: function(ctx, val) {
                    var sz = parseInt(val, 10);
                    if (!isNaN(sz)) {
                        if (sz < 50) sz = sz * 2; // 1pt = 2 half-points
                        if (ctx.paragraph && ctx.paragraph.SetFontSize) {
                            try { ctx.paragraph.SetFontSize(sz); } catch(e) {}
                        }
                        if (ctx.range && ctx.range.SetFontSize) {
                            try { ctx.range.SetFontSize(sz); } catch(e) {}
                        }
                        applyToRuns(ctx.paragraph, function(r) {
                            if (r && r.SetFontSize) {
                                try { r.SetFontSize(sz); } catch(e) {}
                            }
                        });
                    }
                },
                fontsize: function(ctx, val) { FORMATTERS.font_size(ctx, val); },
                size: function(ctx, val) { FORMATTERS.font_size(ctx, val); },
                font_family: function(ctx, val) {
                    if (val) {
                        if (ctx.paragraph && ctx.paragraph.SetFontFamily) {
                            try { ctx.paragraph.SetFontFamily(String(val)); } catch(e) {}
                        }
                        if (ctx.range && ctx.range.SetFontFamily) {
                            try { ctx.range.SetFontFamily(String(val)); } catch(e) {}
                        }
                        applyToRuns(ctx.paragraph, function(r) {
                            if (r && r.SetFontFamily) {
                                try { r.SetFontFamily(String(val)); } catch(e) {}
                            }
                        });
                    }
                },
                fontfamily: function(ctx, val) { FORMATTERS.font_family(ctx, val); },
                font: function(ctx, val) { FORMATTERS.font_family(ctx, val); },
                color: function(ctx, val) {
                    var rgb = parseColor(val);
                    var oColor = null;
                    try {
                        if (typeof Api !== "undefined" && Api.CreateColorFromRGB) {
                            oColor = Api.CreateColorFromRGB(rgb[0], rgb[1], rgb[2]);
                        }
                    } catch(e) {}
                    if (ctx.paragraph && ctx.paragraph.SetColor) {
                        try {
                            if (oColor) ctx.paragraph.SetColor(oColor);
                            else ctx.paragraph.SetColor(rgb[0], rgb[1], rgb[2]);
                        } catch(e) {}
                    }
                    if (ctx.range && ctx.range.SetColor) {
                        try {
                            if (oColor) ctx.range.SetColor(oColor);
                            else ctx.range.SetColor(rgb[0], rgb[1], rgb[2]);
                        } catch(e) {}
                    }
                    applyToRuns(ctx.paragraph, function(r) {
                        if (r && r.SetColor) {
                            try {
                                if (oColor) r.SetColor(oColor);
                                else r.SetColor(rgb[0], rgb[1], rgb[2]);
                            } catch(e) {}
                        }
                    });
                },
                text_color: function(ctx, val) { FORMATTERS.color(ctx, val); },
                font_color: function(ctx, val) { FORMATTERS.color(ctx, val); },
                highlight: function(ctx, val) {
                    var h = val ? (typeof val === "string" ? val.toLowerCase() : "yellow") : "none";
                    if (ctx.paragraph && ctx.paragraph.SetHighlight) {
                        try { ctx.paragraph.SetHighlight(h); } catch(e) {}
                    }
                    if (ctx.range && ctx.range.SetHighlight) {
                        try { ctx.range.SetHighlight(h); } catch(e) {}
                    }
                    applyToRuns(ctx.paragraph, function(r) {
                        if (r && r.SetHighlight) {
                            try { r.SetHighlight(h); } catch(e) {}
                        }
                    });
                },
                subscript: function(ctx, val) {
                    var bVal = (val === true || String(val).toLowerCase() === "true");
                    var align = bVal ? "subscript" : "baseline";
                    if (ctx.range && ctx.range.SetVertAlign) {
                        try { ctx.range.SetVertAlign(align); } catch(e) {}
                    }
                    applyToRuns(ctx.paragraph, function(r) {
                        if (r && r.SetVertAlign) {
                            try { r.SetVertAlign(align); } catch(e) {}
                        }
                    });
                },
                superscript: function(ctx, val) {
                    var bVal = (val === true || String(val).toLowerCase() === "true");
                    var align = bVal ? "superscript" : "baseline";
                    if (ctx.range && ctx.range.SetVertAlign) {
                        try { ctx.range.SetVertAlign(align); } catch(e) {}
                    }
                    applyToRuns(ctx.paragraph, function(r) {
                        if (r && r.SetVertAlign) {
                            try { r.SetVertAlign(align); } catch(e) {}
                        }
                    });
                },
                letter_spacing: function(ctx, val) {
                    var sp = parseFloat(val);
                    if (!isNaN(sp)) {
                        var twips = Math.round(sp * 20); // 1 pt = 20 twips
                        if (ctx.range && ctx.range.SetSpacing) {
                            try { ctx.range.SetSpacing(twips); } catch(e) {}
                        }
                        applyToRuns(ctx.paragraph, function(r) {
                            if (r && r.SetSpacing) {
                                try { r.SetSpacing(twips); } catch(e) {}
                            }
                        });
                    }
                },
                tracking: function(ctx, val) { FORMATTERS.letter_spacing(ctx, val); },
                text_case: function(ctx, val) {
                    var tc = String(val).toLowerCase();
                    if (tc === "uppercase") {
                        if (ctx.paragraph && ctx.paragraph.SetCaps) {
                            try { ctx.paragraph.SetCaps(true); } catch(e) {}
                        }
                        if (ctx.range && ctx.range.SetCaps) {
                            try { ctx.range.SetCaps(true); } catch(e) {}
                        }
                        applyToRuns(ctx.paragraph, function(r) {
                            if (r && r.SetCaps) {
                                try { r.SetCaps(true); } catch(e) {}
                            }
                        });
                        return;
                    }
                    if (tc === "small-caps" || tc === "smallcaps") {
                        if (ctx.range && ctx.range.SetSmallCaps) {
                            try { ctx.range.SetSmallCaps(true); } catch(e) {}
                        }
                        applyToRuns(ctx.paragraph, function(r) {
                            if (r && r.SetSmallCaps) {
                                try { r.SetSmallCaps(true); } catch(e) {}
                            }
                        });
                        return;
                    }
                    var targetRange = ctx.range || getSafeRange(ctx.paragraph);
                    if (!targetRange) return;
                    try {
                        var curText = targetRange.GetText();
                        var transformed = curText;
                        if (tc === "lowercase") {
                            transformed = curText.toLowerCase();
                        } else if (tc === "capitalize" || tc === "titlecase") {
                            transformed = curText.replace(/\b\w/g, function(l) { return l.toUpperCase(); });
                        } else if (tc === "sentence-case" || tc === "sentencecase") {
                            transformed = curText.toLowerCase().replace(/(^\s*\w|[.!?]\s*\w)/g, function(l) { return l.toUpperCase(); });
                        }
                        targetRange.Delete();
                        targetRange.AddText(transformed);
                    } catch(e) {}
                },
                case: function(ctx, val) { FORMATTERS.text_case(ctx, val); },
                alignment: function(ctx, val) {
                    var oPara = ctx.paragraph || (ctx.range && ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
                    if (oPara && val) {
                        var alignStr = String(val).toLowerCase().trim();
                        var jc = null;
                        if (alignStr === "center" || alignStr === "centre") jc = "center";
                        else if (alignStr === "right") jc = "right";
                        else if (alignStr === "left") jc = "left";
                        else if (alignStr === "justify" || alignStr === "both") jc = "both";
                        if (jc) {
                            if (oPara.SetJc) { try { oPara.SetJc(jc); } catch(e) {} }
                            try {
                                var pr = oPara.GetParaPr ? oPara.GetParaPr() : null;
                                if (pr && pr.SetJc) pr.SetJc(jc);
                            } catch(e) {}
                        }
                    }
                },
                align: function(ctx, val) { FORMATTERS.alignment(ctx, val); },
                line_spacing: function(ctx, val) {
                    var oPara = ctx.paragraph || (ctx.range && ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
                    if (oPara && oPara.SetSpacingLine) {
                        var mult = parseFloat(val);
                        if (!isNaN(mult)) {
                            try { oPara.SetSpacingLine(mult * 240, "multiple"); } catch(e) {}
                        }
                    }
                },
                linespacing: function(ctx, val) { FORMATTERS.line_spacing(ctx, val); },
                indent: function(ctx, val) {
                    var oPara = ctx.paragraph || (ctx.range && ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
                    if (oPara && oPara.SetIndLeft) {
                        var ind = parseFloat(val);
                        if (!isNaN(ind)) {
                            try { oPara.SetIndLeft(ind * 20); } catch(e) {}
                        }
                    }
                },
                indent_first_line: function(ctx, val) {
                    var oPara = ctx.paragraph || (ctx.range && ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
                    if (oPara && oPara.SetIndFirstLine) {
                        var ind = parseFloat(val);
                        if (!isNaN(ind)) {
                            try { oPara.SetIndFirstLine(ind * 20); } catch(e) {}
                        }
                    }
                },
                spacing_before: function(ctx, val) {
                    var oPara = ctx.paragraph || (ctx.range && ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
                    if (oPara && oPara.SetSpacingBefore) {
                        var sp = parseFloat(val);
                        if (!isNaN(sp)) {
                            try { oPara.SetSpacingBefore(sp * 20); } catch(e) {}
                        }
                    }
                },
                spacing_after: function(ctx, val) {
                    var oPara = ctx.paragraph || (ctx.range && ctx.range.GetParagraph ? ctx.range.GetParagraph(0) : null);
                    if (oPara && oPara.SetSpacingAfter) {
                        var sp = parseFloat(val);
                        if (!isNaN(sp)) {
                            try { oPara.SetSpacingAfter(sp * 20); } catch(e) {}
                        }
                    }
                }
            };

            // Inlined Target Range Locator (Semantic-First, Zero-Index Fragility)
            function locateTarget(doc, param) {
                var allParas = doc.GetAllParagraphs ? doc.GetAllParagraphs() : [];
                if (!allParas || allParas.length === 0) return null;

                // 1. PRIMARY STRATEGY: Semantic Text & Keyword Grounding across all paragraphs
                var rawSearch = param.targetText || param.targetQuery || "";
                if (typeof rawSearch === "string" && rawSearch.trim().length > 0) {
                    var cleanPhrase = rawSearch.replace(/[\t\r\n]+/g, " ").trim();
                    var lowerPhrase = cleanPhrase.toLowerCase();
                    var words = lowerPhrase.split(/[^a-z0-9]+/).filter(function(w) { return w.length >= 2; });

                    // A. Direct full-phrase search in document via doc.Search with Disambiguation Scoring
                    var isHeadingTarget = param.targetType === "heading" || (param.targetId && param.targetId.indexOf("heading") !== -1);
                    try {
                        var docMatches = doc.Search(cleanPhrase, false);
                        if (docMatches && docMatches.length > 0) {
                            var bestMatch = null;
                            var bestMatchScore = -100;
                            for (var m = 0; m < docMatches.length; m++) {
                                var mRange = docMatches[m];
                                var mPara = mRange.GetParagraph ? mRange.GetParagraph(0) : null;
                                if (!mPara) continue;
                                var pRawText = (mPara.GetText ? mPara.GetText() : "").replace(/[\t\r\n]+/g, " ").trim();
                                var pRawLower = pRawText.toLowerCase();

                                var mScore = 10;
                                if (pRawLower === lowerPhrase) {
                                    mScore += 100;
                                }
                                if (pRawText === cleanPhrase) {
                                    mScore += 50;
                                }
                                if (isHeadingTarget) {
                                    if (pRawText.length < 60) mScore += 50;
                                    else mScore -= 40;
                                } else {
                                    if (Math.abs(pRawText.length - cleanPhrase.length) < 25) mScore += 25;
                                }

                                if (mScore > bestMatchScore) {
                                    bestMatchScore = mScore;
                                    bestMatch = { range: mRange, paragraph: mPara, index: null, pText: pRawText };
                                }
                            }

                            if (bestMatch && bestMatchScore > 0) {
                                var fullElRange = getSafeRange(bestMatch.paragraph);
                                if (isHeadingTarget || (param.targetText && Math.abs(param.targetText.length - bestMatch.pText.length) < 25)) {
                                    return { range: fullElRange, paragraph: bestMatch.paragraph, index: null };
                                }
                                return { range: bestMatch.range, paragraph: bestMatch.paragraph, index: null };
                            }
                        }
                    } catch(e) {}

                    // B. Exact substring search inside each paragraph with disambiguation scoring
                    var bestParaMatch = null;
                    var bestParaScore = -100;

                    for (var i = 0; i < allParas.length; i++) {
                        var curP = allParas[i];
                        var pText = curP.GetText();
                        if (!pText) continue;
                        var pNorm = pText.replace(/[\t\r\n]+/g, " ").trim();
                        var pNormLower = pNorm.toLowerCase();

                        if (pNormLower.indexOf(lowerPhrase) !== -1 || (lowerPhrase.length >= 6 && pNormLower.indexOf(lowerPhrase.substring(0, Math.min(30, lowerPhrase.length))) !== -1)) {
                            var pScore = 20;
                            if (pNormLower === lowerPhrase) pScore += 100;
                            if (pNorm === cleanPhrase) pScore += 50;
                            if (isHeadingTarget) {
                                if (pNorm.length < 60) pScore += 50;
                                else pScore -= 40;
                            } else {
                                if (Math.abs(pNorm.length - cleanPhrase.length) < 25) pScore += 25;
                            }

                            if (pScore > bestParaScore) {
                                bestParaScore = pScore;
                                try {
                                    var inParaMatch = curP.Search(cleanPhrase, false);
                                    var rMatch = (inParaMatch && inParaMatch.length > 0) ? inParaMatch[0] : getSafeRange(curP);
                                    bestParaMatch = { range: rMatch, paragraph: curP, index: i, pText: pNorm };
                                } catch(e) {
                                    bestParaMatch = { range: getSafeRange(curP), paragraph: curP, index: i, pText: pNorm };
                                }
                            }
                        }
                    }

                    if (bestParaMatch && bestParaScore > 0) {
                        var fullElRange = getSafeRange(bestParaMatch.paragraph);
                        if (isHeadingTarget || (param.targetText && Math.abs(param.targetText.length - bestParaMatch.pText.length) < 25)) {
                            return { range: fullElRange, paragraph: bestParaMatch.paragraph, index: bestParaMatch.index };
                        }
                        return bestParaMatch;
                    }

                    // C. Token Overlap Scorer (best paragraph matching key words like "NAME", "REG NO", "SARAVANA")
                    var bestPara = null;
                    var bestScore = 0;
                    var bestIndex = -1;
                    var bestWordRange = null;

                    for (var i = 0; i < allParas.length; i++) {
                        var curP = allParas[i];
                        var pText = curP.GetText();
                        if (!pText) continue;
                        var pNorm = pText.replace(/[\t\r\n]+/g, " ").trim().toLowerCase();

                        var score = 0;
                        for (var w = 0; w < words.length; w++) {
                            var word = words[w];
                            if (pNorm.indexOf(word) !== -1) {
                                score += (word.length >= 4 ? 3 : 1);
                            }
                        }

                        if (score > bestScore) {
                            bestScore = score;
                            bestPara = curP;
                            bestIndex = i;
                            bestWordRange = null;
                            for (var w = 0; w < words.length; w++) {
                                var word = words[w];
                                if (word.length >= 4) {
                                    try {
                                        var wrMatch = curP.Search(word, false);
                                        if (wrMatch && wrMatch.length > 0) {
                                            bestWordRange = wrMatch[0];
                                            break;
                                        }
                                    } catch(e) {}
                                }
                            }
                        }
                    }

                    if (bestPara && bestScore >= 2) {
                        return {
                            range: (param.property === "color" && param.targetText && param.targetText.length < 25 && bestWordRange) ? bestWordRange : getSafeRange(bestPara),
                            paragraph: bestPara,
                            index: bestIndex
                        };
                    }
                }

                // 2. Active WYSIWYG Selection if user highlighted text or placed cursor in paragraph
                try {
                    var selRange = doc.GetRangeBySelect();
                    if (selRange) {
                        var oPara = selRange.GetParagraph ? selRange.GetParagraph(0) : null;
                        if (!selRange.IsEmpty()) {
                            return { range: selRange, paragraph: oPara, index: null };
                        } else if (oPara && oPara.GetText && oPara.GetText().trim().length > 0) {
                            return { range: getSafeRange(oPara), paragraph: oPara, index: null };
                        }
                    }
                } catch(e) {}

                // 3. Title Fallback
                if (param.targetId && (param.targetId.indexOf("title") !== -1 || param.targetId === "paragraph_0_0" || param.targetId === "heading_0_0")) {
                    for (var i = 0; i < allParas.length; i++) {
                        if (allParas[i].GetText() && allParas[i].GetText().trim().length > 0) {
                            return { range: getSafeRange(allParas[i]), paragraph: allParas[i], index: i };
                        }
                    }
                }

                // 4. Explicit Numeric Paragraph Index (only if text search yielded nothing)
                if (typeof param.paraIndex === "number" && param.paraIndex >= 0 && param.paraIndex < allParas.length) {
                    var para = allParas[param.paraIndex];
                    return { range: getSafeRange(para), paragraph: para, index: param.paraIndex };
                }

                // Strict Abstention: NEVER fall back to allParas[0] / first paragraph!
                return null;
            }

            try {
                // 1. SET_STYLE
                if (action === "SET_STYLE") {
                    var target = locateTarget(oDocument, p);
                    if (target && (target.range || target.paragraph)) {
                        try {
                            if (target.range && target.range.Select) target.range.Select();
                            else if (target.paragraph && target.paragraph.Select) target.paragraph.Select();
                        } catch(e) {}
                        var ctx = {
                            range: target.range || getSafeRange(target.paragraph),
                            paragraph: target.paragraph,
                            document: oDocument
                        };

                        if (p.updates && typeof p.updates === "object") {
                            for (var k in p.updates) {
                                var fn = FORMATTERS[String(k).toLowerCase()];
                                if (fn) fn(ctx, p.updates[k]);
                            }
                        }

                        if (p.property !== undefined && p.value !== undefined) {
                            var singleFn = FORMATTERS[String(p.property).toLowerCase()];
                            if (singleFn) singleFn(ctx, p.value);
                        }

                        return { success: true, action: action, targetIndex: target.index };
                    }
                    return { success: false, error: "Target not located" };
                }
                // 2. REPLACE_TEXT / EDIT_CONTENT
                else if (action === "REPLACE_TEXT" || action === "EDIT_CONTENT") {
                    var target = locateTarget(oDocument, p);
                    var newText = p.newText || p.value || p.text || "";
                    if (target && (target.range || target.paragraph)) {
                        var oldJc = null;
                        var oldIndLeft = null;
                        var oldIndFirstLine = null;
                        var isOldBold = false;
                        var isOldItalic = false;
                        var oldFontSize = null;
                        var oldFontFamily = null;

                        if (target.paragraph) {
                            try {
                                var oParaPr = target.paragraph.GetParaPr ? target.paragraph.GetParaPr() : null;
                                if (oParaPr && oParaPr.GetJc) oldJc = oParaPr.GetJc();
                                else if (target.paragraph.GetJc) oldJc = target.paragraph.GetJc();

                                if (oParaPr && oParaPr.GetIndLeft) oldIndLeft = oParaPr.GetIndLeft();
                                if (oParaPr && oParaPr.GetIndFirstLine) oldIndFirstLine = oParaPr.GetIndFirstLine();
                            } catch(e) {}

                            try {
                                var elCount = target.paragraph.GetElementsCount ? target.paragraph.GetElementsCount() : 0;
                                for (var ei = 0; ei < elCount; ei++) {
                                    var el = target.paragraph.GetElement(ei);
                                    if (el && el.GetText && el.GetText().trim()) {
                                        if (el.GetBold) isOldBold = el.GetBold();
                                        if (el.GetItalic) isOldItalic = el.GetItalic();
                                        if (el.GetFontSize) oldFontSize = el.GetFontSize();
                                        if (el.GetFontFamily) oldFontFamily = el.GetFontFamily();
                                        break;
                                    }
                                }
                            } catch(e) {}
                        }

                        var restoreFormatting = function(oPara, oRun) {
                            if (!oPara) return;
                            if (oldJc && oPara.SetJc) { try { oPara.SetJc(oldJc); } catch(e) {} }
                            if (oldIndLeft !== null && oldIndLeft !== undefined && oPara.SetIndLeft) { try { oPara.SetIndLeft(oldIndLeft); } catch(e) {} }
                            if (oldIndFirstLine !== null && oldIndFirstLine !== undefined && oPara.SetIndFirstLine) { try { oPara.SetIndFirstLine(oldIndFirstLine); } catch(e) {} }
                            if (oRun) {
                                if (isOldBold && oRun.SetBold) { try { oRun.SetBold(true); } catch(e) {} }
                                if (isOldItalic && oRun.SetItalic) { try { oRun.SetItalic(true); } catch(e) {} }
                                if (oldFontSize && oRun.SetFontSize) { try { oRun.SetFontSize(oldFontSize); } catch(e) {} }
                                if (oldFontFamily && oRun.SetFontFamily) { try { oRun.SetFontFamily(oldFontFamily); } catch(e) {} }
                            }
                        };

                        // Sub-string replacement inside paragraph if targetText was found
                        if (target.paragraph && p.targetText) {
                            var curText = target.paragraph.GetText();
                            if (curText) {
                                var idx = curText.toLowerCase().indexOf(p.targetText.toLowerCase());
                                if (idx !== -1) {
                                    var before = curText.substring(0, idx);
                                    var after = curText.substring(idx + p.targetText.length);
                                    var replaced = before + newText + after;
                                    target.paragraph.RemoveAllElements();
                                    var oRun = target.paragraph.AddText(replaced);
                                    restoreFormatting(target.paragraph, oRun);
                                    return { success: true, action: action, targetIndex: target.index, replaced: true };
                                }
                            }
                        }
                        // Colon label key-value & tab preservation (e.g. "\tNAME\t : SARAVANA" -> "\tNAME\t : sardheesh m")
                        if (target.paragraph) {
                            var pText = target.paragraph.GetText() || "";
                            if (pText.indexOf(":") !== -1) {
                                var parts = pText.split(":");
                                var prefix = parts[0]; // Retain exact leading tabs and spacing
                                var prefixClean = prefix.trim();
                                var cleanNewText = String(newText).trim();
                                var afterPrefix = cleanNewText;
                                if (prefixClean && cleanNewText.toLowerCase().indexOf(prefixClean.toLowerCase()) === 0) {
                                    var escPrefix = prefixClean.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
                                    afterPrefix = cleanNewText.replace(new RegExp("^" + escPrefix + "\\s*:\\s*", "i"), "");
                                }
                                var finalText = prefix + ": " + afterPrefix;
                                target.paragraph.RemoveAllElements();
                                var oRun = target.paragraph.AddText(finalText);
                                restoreFormatting(target.paragraph, oRun);
                                return { success: true, action: action, targetIndex: target.index, replaced: true };
                            } else {
                                target.paragraph.RemoveAllElements();
                                var oRun = target.paragraph.AddText(String(newText));
                                restoreFormatting(target.paragraph, oRun);
                                return { success: true, action: action, targetIndex: target.index, replaced: true };
                            }
                        }
                        var tRange = target.range || getSafeRange(target.paragraph);
                        if (tRange) {
                            tRange.Delete();
                            tRange.AddText(newText);
                            return { success: true, action: action, targetIndex: target.index };
                        }
                    }
                    return { success: false, error: "Target not located" };
                }
                // 3. INSERT_PARAGRAPH / ADD_CONTENT
                else if (action === "INSERT_PARAGRAPH" || action === "ADD_CONTENT" || action === "GENERATE_CONTENT") {
                    var textToInsert = p.text || p.newText || p.value || "";
                    if (!textToInsert) {
                        return { success: false, error: "No text to insert" };
                    }
                    var rawParas = String(textToInsert).split(/\n\s*\n|\n/);
                    var elementsToInsert = [];
                    for (var pi = 0; pi < rawParas.length; pi++) {
                        var pText = rawParas[pi].trim();
                        if (!pText) continue;
                        var isHeading = pText.startsWith("#") || (pi === 0 && rawParas.length > 1 && pText.length < 80);
                        var cleanText = pText.replace(/^#+\s*/, "");
                        var oPara = Api.CreateParagraph();
                        oPara.AddText(cleanText);
                        if (isHeading || p.bold) {
                            try { oPara.SetBold(true); } catch(e) {}
                        }
                        if (isHeading) {
                            try { oPara.SetFontSize(32); } catch(e) {} // 16pt
                            try { oPara.SetSpacingAfter(200); } catch(e) {}
                        } else {
                            var sz = p.fontSize ? parseInt(p.fontSize, 10) : 12;
                            if (sz < 50) sz = sz * 2;
                            try { oPara.SetFontSize(sz); } catch(e) {}
                            try { oPara.SetSpacingAfter(160); } catch(e) {}
                        }
                        elementsToInsert.push(oPara);
                    }
                    if (elementsToInsert.length > 0) {
                        // Check if document is blank / empty canvas
                        try {
                            var elCount = oDocument.GetElementsCount();
                            if (elCount <= 1) {
                                var p0 = elCount === 1 ? oDocument.GetElement(0) : null;
                                var p0Text = p0 && p0.GetText ? p0.GetText().trim() : "";
                                if (!p0Text || p0Text.indexOf("Start typing") !== -1 || p0Text.indexOf("Untitled Document") !== -1) {
                                    if (p0 && p0.Delete) {
                                        try { p0.Delete(); } catch(e) {}
                                    }
                                    oDocument.InsertContent(elementsToInsert);
                                    return { success: true, action: action, count: elementsToInsert.length, blankCanvas: true };
                                }
                            }
                        } catch(e) {}

                        var target = locateTarget(oDocument, p);
                        if (target && target.paragraph && typeof target.paragraph.InsertParagraph === "function") {
                            var prevP = target.paragraph;
                            for (var ei = 0; ei < elementsToInsert.length; ei++) {
                                try {
                                    var nextP = prevP.InsertParagraph(elementsToInsert[ei], "after", true);
                                    if (nextP) prevP = nextP;
                                } catch(e) {
                                    oDocument.InsertContent([elementsToInsert[ei]]);
                                }
                            }
                            return { success: true, action: action, count: elementsToInsert.length, targeted: true };
                        } else {
                            oDocument.InsertContent(elementsToInsert);
                            return { success: true, action: action, count: elementsToInsert.length, targeted: false };
                        }
                    }
                    return { success: false, error: "Empty paragraphs to insert" };
                }
                // 4. DELETE_ELEMENT / DELETE_SELECTION / REMOVE_CONTENT
                else if (action === "DELETE_ELEMENT" || action === "DELETE_SELECTION" || action === "REMOVE_CONTENT") {
                    var target = locateTarget(oDocument, p);
                    if (target && (target.range || target.paragraph)) {
                        var deleted = false;
                        if (target.paragraph && typeof target.paragraph.Delete === "function") {
                            try {
                                target.paragraph.Delete();
                                deleted = true;
                            } catch(e) {}
                        }
                        if (!deleted) {
                            var delRange = target.range || getSafeRange(target.paragraph);
                            if (delRange && typeof delRange.Delete === "function") {
                                try {
                                    delRange.Delete();
                                    deleted = true;
                                } catch(e) {}
                            }
                        }
                        return { success: true, action: action, targetIndex: target.index, deleted: deleted };
                    }
                    return { success: false, error: "Target not located" };
                }
                // 5. CLEAR_STYLE
                else if (action === "CLEAR_STYLE") {
                    var target = locateTarget(oDocument, p);
                    if (target && (target.range || target.paragraph)) {
                        var clrRange = target.range || getSafeRange(target.paragraph);
                        if (clrRange) {
                            try { clrRange.SetBold(false); } catch(e) {}
                            try { clrRange.SetItalic(false); } catch(e) {}
                            try { clrRange.SetUnderline(false); } catch(e) {}
                            try { clrRange.SetStrikeout(false); } catch(e) {}
                            try { clrRange.SetHighlight("none"); } catch(e) {}
                        }
                        if (target.paragraph) {
                            try { target.paragraph.SetBold(false); } catch(e) {}
                            try { target.paragraph.SetItalic(false); } catch(e) {}
                            try { target.paragraph.SetUnderline(false); } catch(e) {}
                            try { target.paragraph.SetStrikeout(false); } catch(e) {}
                            try { target.paragraph.SetHighlight("none"); } catch(e) {}
                        }
                        return { success: true, action: action, targetIndex: target.index };
                    }
                    return { success: false, error: "Target not located" };
                }

                return { success: true, action: action };
            } catch(runtimeErr) {
                return { success: false, error: runtimeErr.toString() };
            }
        }, false, true, function(result) {
            if (window.top) {
                window.top.postMessage({
                    type: "ONESCRIPT_ACTION_COMPLETED",
                    result: result
                }, "*");
            }
        });
    }

    // Direct cross-origin postMessage listener
    window.addEventListener("message", function(event) {
        var msg = event.data;
        if (!msg) return;

        if (typeof msg === "string") {
            try { msg = JSON.parse(msg); } catch(e) {}
        }

        if (msg.type === "ONESCRIPT_PING") {
            announceReady(event.source || window.top);
        } else if (msg.type === "ONESCRIPT_EXECUTE_ACTION") {
            console.log("[OneScript Bridge] Received action from host via postMessage:", msg.data);
            executeAction(msg.data);
        } else if (msg.type === "onExternalPluginMessage") {
            console.log("[OneScript Bridge] Received onExternalPluginMessage via window listener:", msg.data);
            executeAction(msg.data);
        }
    });

    // ONLYOFFICE plugin message fallback
    window.Asc.plugin.onExternalPluginMessage = function(message) {
        var data = message;
        if (typeof message === "string") {
            try { data = JSON.parse(message); } catch(e) {}
        }
        if (data && data.data) data = data.data;
        console.log("[OneScript Bridge] Received action via onExternalPluginMessage callback:", data);
        executeAction(data);
    };
})(window, undefined);
