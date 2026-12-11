/* Browser typesetter for hw2tex sheets. Math goes through KaTeX when present. */
(function () {
  "use strict";

  var SHEETS = ["case-01", "case-02", "case-03", "case-04", "case-05", "case-06", "case-07", "case-08", "case-09"];

  var ARG_STYLE = {
    textbf: "bold",
    textit: "italic",
    emph: "italic",
    texttt: "tt",
    textsc: "smallcaps",
    underline: "uline",
    mbox: "",
    hbox: "",
    text: "",
  };

  var DECL_STYLE = {
    large: "large",
    Large: "Large",
    LARGE: "LARGE",
    small: "small",
    footnotesize: "small",
    huge: "huge",
    Huge: "Huge",
    bfseries: "bold",
    bf: "bold",
    itshape: "italic",
    it: "italic",
    em: "italic",
    tt: "tt",
    ttfamily: "tt",
    rmfamily: "",
    mdseries: "",
    upshape: "",
    normalsize: "",
  };

  var MATH_ENVS = {
    equation: true,
    "equation*": true,
    displaymath: true,
    align: "aligned",
    "align*": "aligned",
    aligned: "aligned",
    gather: "gathered",
    "gather*": "gathered",
    gathered: "gathered",
    flalign: "aligned",
    "flalign*": "aligned",
    multline: "gathered",
    "multline*": "gathered",
    eqnarray: "aligned",
    "eqnarray*": "aligned",
  };

  var SKIP_COMMANDS = {
    usepackage: 1,
    documentclass: 1,
    pagestyle: 1,
    thispagestyle: 1,
    fancyhf: 0,
    fancyfoot: 1,
    fancyhead: 1,
    setlength: 2,
    renewcommand: 2,
    newcommand: 2,
    providecommand: 2,
    newenvironment: 3,
    renewenvironment: 3,
    setcounter: 2,
    addtocounter: 2,
  };

  function esc(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function stripComments(src) {
    var out = "";
    var i = 0;
    while (i < src.length) {
      if (src.charAt(i) === "\\") {
        out += src.charAt(i);
        i += 1;
        if (i < src.length) {
          out += src.charAt(i);
          i += 1;
        }
        continue;
      }
      if (src.charAt(i) === "%") {
        while (i < src.length && src.charAt(i) !== "\n") i += 1;
        out += "\n";
        continue;
      }
      out += src.charAt(i);
      i += 1;
    }
    return out;
  }

  function skipSpace(src, i) {
    while (src.charAt(i) === " " || src.charAt(i) === "\t") i += 1;
    return i;
  }

  function readCommand(src, i) {
    if (src.charAt(i) !== "\\") return { name: "", end: i };
    var j = i + 1;
    if (j >= src.length) return { name: "", end: j };
    var c = src.charAt(j);
    if (/[a-zA-Z]/.test(c)) {
      var name = "";
      while (j < src.length && /[a-zA-Z]/.test(src.charAt(j))) {
        name += src.charAt(j);
        j += 1;
      }
      if (src.charAt(j) === "*") {
        name += "*";
        j += 1;
      }
      return { name: name, end: j };
    }
    return { name: c, end: j + 1 };
  }

  function readGroup(src, i) {
    if (src.charAt(i) !== "{") return null;
    var depth = 1;
    var start = i + 1;
    for (var j = i + 1; j < src.length; j += 1) {
      var c = src.charAt(j);
      if (c === "\\") {
        j += 1;
        continue;
      }
      if (c === "{") depth += 1;
      else if (c === "}") {
        depth -= 1;
        if (depth === 0) return { body: src.slice(start, j), end: j + 1 };
      }
    }
    return { body: src.slice(start), end: src.length };
  }

  function readOptional(src, i) {
    i = skipSpace(src, i);
    if (src.charAt(i) !== "[") return null;
    var depth = 0;
    var brace = 0;
    var start = i + 1;
    for (var j = i + 1; j < src.length; j += 1) {
      var c = src.charAt(j);
      if (c === "\\") {
        j += 1;
        continue;
      }
      if (c === "{") brace += 1;
      else if (c === "}") brace = Math.max(0, brace - 1);
      else if (brace === 0 && c === "[") depth += 1;
      else if (brace === 0 && c === "]") {
        if (depth === 0) return { body: src.slice(start, j), end: j + 1 };
        depth -= 1;
      }
    }
    return { body: src.slice(start), end: src.length };
  }

  function skipMath(src, i) {
    if (src.charAt(i) !== "$") return i + 1;
    if (src.charAt(i + 1) === "$") {
      var end = src.indexOf("$$", i + 2);
      return end === -1 ? src.length : end + 2;
    }
    for (var j = i + 1; j < src.length; j += 1) {
      if (src.charAt(j) === "\\") {
        j += 1;
        continue;
      }
      if (src.charAt(j) === "$") return j + 1;
    }
    return src.length;
  }

  function splitDocument(src) {
    var begin = src.search(/\\begin\{document\}/);
    if (begin === -1) return { preamble: "", body: src };
    var bodyStart = begin + "\\begin{document}".length;
    var rest = src.slice(bodyStart);
    var endMatch = rest.search(/\\end\{document\}/);
    var body = endMatch === -1 ? rest : rest.slice(0, endMatch);
    return { preamble: src.slice(0, begin), body: body };
  }

  function readMeta(src) {
    var meta = { title: "", author: "", date: "", fancyL: "", fancyR: "" };
    var i = 0;
    while (i < src.length) {
      if (src.charAt(i) !== "\\") {
        i += 1;
        continue;
      }
      var cmd = readCommand(src, i);
      i = cmd.end;
      if (cmd.name === "title" || cmd.name === "author" || cmd.name === "date") {
        var group = readGroup(src, skipSpace(src, i));
        if (group) {
          meta[cmd.name] = group.body;
          i = group.end;
        }
      } else if (cmd.name === "fancyhead") {
        var opt = readOptional(src, i);
        var after = opt ? opt.end : i;
        var head = readGroup(src, skipSpace(src, after));
        if (head) {
          var which = opt ? opt.body : "";
          if (which.indexOf("L") !== -1) meta.fancyL = head.body;
          if (which.indexOf("R") !== -1) meta.fancyR = head.body;
          i = head.end;
        }
      }
    }
    return meta;
  }

  function cssLen(dimen) {
    var raw = String(dimen || "").trim();
    if (raw === "\\linewidth" || raw === "\\textwidth" || raw === "\\hsize") return "100%";
    var match = raw.match(/^(-?\d*\.?\d+)\s*(cm|mm|in|pt|em|ex|px)$/);
    if (!match) return "4em";
    return match[1] + match[2];
  }

  function renderMath(tex, display) {
    var clean = String(tex).replace(/\\label\{[^{}]*\}/g, "").replace(/\\(?:notag|nonumber)\b/g, "").trim();
    var fallback = '<span class="math-fallback' + (display ? " display" : "") + '">' + esc(tex) + "</span>";
    if (!clean) return fallback;
    var katex = typeof window !== "undefined" ? window.katex : undefined;
    if (!katex) return fallback;
    try {
      return katex.renderToString(clean, {
        displayMode: !!display,
        throwOnError: true,
        strict: "ignore",
        trust: false,
      });
    } catch (err) {
      return fallback;
    }
  }

  function innerOfP(html) {
    return String(html).replace(/^<p[^>]*>/, "").replace(/<\/p>$/, "");
  }

  function joinBlocks(blocks) {
    return blocks.map(function (block) { return block.html; }).join("\n");
  }

  function unwrapBlocks(blocks) {
    if (!blocks.length) return "";
    return blocks.map(function (block) {
      return block.type === "p" ? innerOfP(block.html) : block.html;
    }).join(" ");
  }

  function inlineHtml(src, meta) {
    if (!src || !String(src).trim()) return "";
    return unwrapBlocks(parseRegion(src, meta));
  }

  function solutionHtml(body, meta) {
    var inner = joinBlocks(parseRegion(body, meta));
    return '<div class="solution"><div class="sol-label">Solution</div><div class="sol-body">' + inner + "</div></div>";
  }

  function parseAligns(spec) {
    var aligns = [];
    var i = 0;
    while (i < spec.length) {
      var c = spec.charAt(i);
      if (c === "l") aligns.push("left");
      else if (c === "c") aligns.push("center");
      else if (c === "r") aligns.push("right");
      else if (c === "p" || c === "m" || c === "b") {
        aligns.push(c === "c" ? "center" : "left");
        if (spec.charAt(i + 1) === "{") {
          var width = readGroup(spec, i + 1);
          if (width) {
            i = width.end;
            continue;
          }
        }
      } else if ((c === "@" || c === "!" || c === "*") && spec.charAt(i + 1) === "{") {
        var group = readGroup(spec, i + 1);
        if (c === "*" && group) {
          var repeat = readGroup(spec, skipSpace(spec, group.end));
          var count = parseInt(group.body, 10);
          if (repeat && count > 0 && count < 20) {
            var piece = parseAligns(repeat.body);
            for (var n = 0; n < count; n += 1) aligns = aligns.concat(piece);
            i = repeat.end;
            continue;
          }
        }
        if (group) {
          i = group.end;
          continue;
        }
      }
      i += 1;
    }
    if (!aligns.length) aligns.push("left");
    return aligns;
  }

  function splitTopLevel(src, separator) {
    var parts = [];
    var start = 0;
    var i = 0;
    var brace = 0;
    var env = 0;
    while (i < src.length) {
      var c = src.charAt(i);
      if (c === "$") {
        i = skipMath(src, i);
        continue;
      }
      if (c === "{") {
        brace += 1;
        i += 1;
        continue;
      }
      if (c === "}") {
        if (brace > 0) brace -= 1;
        i += 1;
        continue;
      }
      if (c === "\\") {
        var cmd = readCommand(src, i);
        if (separator === "\\\\" && cmd.name === "\\" && brace === 0 && env === 0) {
          parts.push(src.slice(start, i));
          i = cmd.end;
          if (src.charAt(i) === "*") i += 1;
          var opt = readOptional(src, i);
          if (opt) i = opt.end;
          start = i;
          continue;
        }
        if (cmd.name === "begin" && brace === 0) env += 1;
        if (cmd.name === "end" && brace === 0 && env > 0) env -= 1;
        i = cmd.end;
        continue;
      }
      if (separator === "&" && c === "&" && brace === 0 && env === 0) {
        parts.push(src.slice(start, i));
        i += 1;
        start = i;
        continue;
      }
      i += 1;
    }
    parts.push(src.slice(start));
    return parts;
  }

  function peelRules(row) {
    var rules = [];
    var src = row;
    var lead = /^[\s]*\\(toprule|midrule|bottomrule|hline|addlinespace)(?![a-zA-Z])(?:\s*\[[^\]]*\])?\s*|^[\s]*\\cmidrule(?![a-zA-Z])(?:\s*\([^)]*\))?(?:\s*\[[^\]]*\])?\s*\{[^{}]*\}\s*/;
    var changed = true;
    while (changed) {
      changed = false;
      var match = lead.exec(src);
      if (match) {
        rules.push(match[1] || "midrule");
        src = src.slice(match[0].length);
        changed = true;
      }
    }
    var trail = /[\s]*\\(toprule|midrule|bottomrule|hline)(?![a-zA-Z])(?:\s*\[[^\]]*\])?\s*$/;
    var trailing = trail.exec(src);
    while (trailing) {
      rules.push(trailing[1]);
      src = src.slice(0, trailing.index);
      trailing = trail.exec(src);
    }
    return { rules: rules, content: src };
  }

  function renderTabular(spec, body, meta) {
    var aligns = parseAligns(spec || "l");
    var rows = splitTopLevel(body, "\\\\");
    var pending = [];
    var html = [];
    function pushRow(cells, borders) {
      var unique = [];
      borders.forEach(function (rule) {
        var cls = rule === "addlinespace" ? "addspace" : rule;
        if (unique.indexOf(cls) === -1) unique.push(cls);
      });
      var tds = cells.map(function (cell, index) {
        var align = aligns[Math.min(index, aligns.length - 1)] || "left";
        return '<td style="text-align:' + align + '">' + inlineHtml(cell, meta) + "</td>";
      });
      html.push('<tr class="' + unique.join(" ") + '">' + tds.join("") + "</tr>");
    }
    rows.forEach(function (row) {
      var peeled = peelRules(row);
      if (!peeled.content.trim()) {
        pending = pending.concat(peeled.rules);
        return;
      }
      var borders = pending.concat(peeled.rules);
      pending = [];
      pushRow(splitTopLevel(peeled.content, "&"), borders);
    });
    if (pending.length && html.length) {
      html[html.length - 1] = html[html.length - 1].replace('class="', 'class="' + pending.join(" ") + " ");
    }
    if (!html.length) {
      return '<div class="unknown-env"><code>' + esc("\\begin{tabular}") + "</code></div>";
    }
    return '<table class="booktabs">' + html.join("") + "</table>";
  }

  function findEnvironmentEnd(src, start, envName) {
    var depth = 1;
    var brace = 0;
    var i = start;
    while (i < src.length) {
      var c = src.charAt(i);
      if (c === "$") {
        i = skipMath(src, i);
        continue;
      }
      if (c === "{") {
        brace += 1;
        i += 1;
        continue;
      }
      if (c === "}") {
        if (brace > 0) brace -= 1;
        i += 1;
        continue;
      }
      if (c === "\\") {
        var cmd = readCommand(src, i);
        if (brace === 0 && (cmd.name === "begin" || cmd.name === "end")) {
          var group = readGroup(src, skipSpace(src, cmd.end));
          if (group && group.body === envName) {
            if (cmd.name === "begin") depth += 1;
            else {
              depth -= 1;
              if (depth === 0) return { body: src.slice(start, i), end: group.end };
            }
          }
          i = group ? group.end : cmd.end;
          continue;
        }
        i = cmd.end;
        continue;
      }
      i += 1;
    }
    return { body: src.slice(start), end: src.length };
  }

  function splitItems(body) {
    var items = [];
    var current = null;
    var i = 0;
    var brace = 0;
    var env = 0;
    function close(at) {
      if (!current) return;
      current.body = body.slice(current.start, at);
      items.push(current);
      current = null;
    }
    while (i < body.length) {
      var c = body.charAt(i);
      if (c === "$") {
        i = skipMath(body, i);
        continue;
      }
      if (c === "{") {
        brace += 1;
        i += 1;
        continue;
      }
      if (c === "}") {
        if (brace > 0) brace -= 1;
        i += 1;
        continue;
      }
      if (c === "\\") {
        var cmd = readCommand(body, i);
        if (cmd.name === "begin" && brace === 0) env += 1;
        if (cmd.name === "end" && brace === 0 && env > 0) env -= 1;
        if (cmd.name === "item" && brace === 0 && env === 0) {
          close(i);
          var j = cmd.end;
          var label = null;
          var opt = readOptional(body, j);
          if (opt) {
            label = opt.body;
            j = opt.end;
          }
          current = { label: label, start: j };
          i = j;
          continue;
        }
        i = cmd.end;
        continue;
      }
      i += 1;
    }
    close(body.length);
    return items;
  }

  function autoMarker(index, opt, ordered) {
    if (!ordered) return "•";
    var spec = opt || "";
    var n = index + 1;
    if (spec.indexOf("\\Alph") !== -1) return "(" + String.fromCharCode(64 + n) + ")";
    if (spec.indexOf("\\alph") !== -1) return "(" + String.fromCharCode(96 + n) + ")";
    if (spec.indexOf("\\Roman") !== -1 || spec.indexOf("\\roman") !== -1) {
      var romans = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"];
      var roman = romans[index] || String(n);
      if (spec.indexOf("\\Roman") !== -1) roman = roman.toUpperCase();
      return "(" + roman + ")";
    }
    return n + ".";
  }

  function renderList(body, opt, ordered, meta) {
    var items = splitItems(body);
    if (!items.length) {
      var name = ordered ? "enumerate" : "itemize";
      return '<div class="unknown-env"><code>' + esc("\\begin{" + name + "}") + "</code></div>";
    }
    var lis = items.map(function (item, index) {
      var marker = item.label != null && item.label !== ""
        ? inlineHtml(item.label, meta)
        : esc(autoMarker(index, opt, ordered));
      var content = unwrapBlocks(parseRegion(item.body, meta));
      return '<li><span class="marker">' + marker + "</span> " + content + "</li>";
    }).join("");
    var tag = ordered ? "ol" : "ul";
    return "<" + tag + ' class="texlist">' + lis + "</" + tag + ">";
  }

  function renderMathEnv(env, body) {
    var tex = body.trim();
    var wrap = MATH_ENVS[env];
    if (typeof wrap === "string") tex = "\\begin{" + wrap + "}" + tex + "\\end{" + wrap + "}";
    return renderMath(tex, true);
  }

  function renderEnvironment(name, opt, body, meta) {
    if (name === "center" || name === "flushleft" || name === "flushright") {
      var align = name === "flushright" ? "right" : name === "flushleft" ? "left" : "center";
      var blocks = parseRegion(body, meta, align);
      return '<div class="' + align + '">' + joinBlocks(blocks) + "</div>";
    }
    if (name === "quote" || name === "quotation") {
      return "<blockquote>" + joinBlocks(parseRegion(body, meta)) + "</blockquote>";
    }
    if (name === "solution" || name === "sol" || name === "solution*") {
      return solutionHtml(body, meta);
    }
    if (name === "enumerate" || name === "itemize" || name === "description") {
      return renderList(body, opt, name === "enumerate", meta);
    }
    if (name === "verbatim" || name === "lstlisting") {
      return "<pre class=\"verbatim\">" + esc(body) + "</pre>";
    }
    if (name === "tabular" || name === "tabular*" || name === "array") {
      var spec = name === "tabular*" ? "" : (opt || "");
      if (name === "tabular*") {
        var width = readGroup("{" + (opt || "") + "}", 0);
        spec = body ? opt : opt;
        var specGroup = null;
        if (opt && opt.indexOf("}") !== -1) {
          spec = opt.replace(/^\{[^{}]*\}/, "").replace(/^[\s]*\{?/, "").replace(/\}?$/, "");
        }
        if (!spec) spec = "l";
        void width;
        void specGroup;
      }
      if (name === "tabular*" ) {
        var starSpec = opt || "";
        var starMatch = starSpec.match(/\{([^{}]*)\}\s*$/);
        starSpec = starMatch ? starMatch[1] : "ll";
        return renderTabular(starSpec, body, meta);
      }
      return renderTabular(opt || "l", body, meta);
    }
    if (Object.prototype.hasOwnProperty.call(MATH_ENVS, name)) {
      return renderMathEnv(name, body);
    }
    if (name === "figure" || name === "table" || name === "figure*" || name === "table*") {
      var inner = joinBlocks(parseRegion(body, meta));
      if (!inner.trim()) {
        return '<div class="unknown-env"><code>' + esc("\\begin{" + name + "}") + "</code></div>";
      }
      return "<figure>" + inner + "</figure>";
    }
    var rendered = joinBlocks(parseRegion(body, meta));
    return '<div class="unknown-env"><div class="env-label">' + esc("\\begin{" + name + "} ... \\end{" + name + "}") + "</div>" + rendered + "</div>";
  }

  function parseRegion(src, meta, align) {
    var parser = new Parser(src, meta, align || null);
    return parser.run();
  }

  function Parser(src, meta, align) {
    this.src = src || "";
    this.meta = meta;
    this.i = 0;
    this.inline = [];
    this.blocks = [];
    this.align = align;
  }

  Parser.prototype.run = function () {
    while (this.i < this.src.length) this.step();
    this.flush();
    return this.blocks;
  };

  Parser.prototype.addSpace = function () {
    if (!this.inline.length) return;
    var last = this.inline[this.inline.length - 1];
    if (last === " " || last.endsWith("<br>")) return;
    this.inline.push(" ");
  };

  Parser.prototype.flush = function () {
    if (!this.inline.length) return;
    var html = this.inline.join("").trim();
    this.inline = [];
    if (!html) return;
    var cls = "";
    if (html.indexOf('class="hfill"') !== -1) cls += " spread";
    if (this.align) cls += " " + this.align;
    cls = cls.trim();
    this.blocks.push({
      type: "p",
      html: "<p" + (cls ? ' class="' + cls + '"' : "") + ">" + html + "</p>",
    });
  };

  Parser.prototype.pushBlock = function (html) {
    this.flush();
    if (html) this.blocks.push({ type: "block", html: html });
  };

  Parser.prototype.emitText = function (text) {
    if (!text) return;
    var styled = text.replace(/---/g, "—").replace(/--/g, "–").replace(/``/g, "“").replace(/''/g, "”");
    this.inline.push(esc(styled));
  };

  Parser.prototype.peekGroup = function () {
    var at = skipSpace(this.src, this.i);
    if (this.src.charAt(at) !== "{") return null;
    return readGroup(this.src, at);
  };

  Parser.prototype.takeGroup = function () {
    var group = this.peekGroup();
    if (!group) return null;
    this.i = group.end;
    return group.body;
  };

  Parser.prototype.takeOptional = function () {
    var opt = readOptional(this.src, this.i);
    if (!opt) return null;
    this.i = opt.end;
    return opt.body;
  };

  Parser.prototype.step = function () {
    var c = this.src.charAt(this.i);
    if (c === "{") {
      this.group();
      return;
    }
    if (c === "}") {
      this.i += 1;
      return;
    }
    if (c === "$") {
      this.math();
      return;
    }
    if (c === "~") {
      this.inline.push("\u00a0");
      this.i += 1;
      return;
    }
    if (c === "&") {
      this.emitText("&");
      this.i += 1;
      return;
    }
    if (c === "\n") {
      this.newline();
      return;
    }
    if (c === " " || c === "\t") {
      this.addSpace();
      this.i += 1;
      return;
    }
    if (c === "\\") {
      this.command();
      return;
    }
    var j = this.i;
    while (j < this.src.length && "{\\} $&\n\t~".indexOf(this.src.charAt(j)) === -1) j += 1;
    this.emitText(this.src.slice(this.i, j));
    this.i = j;
  };

  Parser.prototype.newline = function () {
    var j = this.i;
    var newlines = 0;
    while (j < this.src.length && (this.src.charAt(j) === "\n" || this.src.charAt(j) === " " || this.src.charAt(j) === "\t")) {
      if (this.src.charAt(j) === "\n") newlines += 1;
      j += 1;
    }
    this.i = j;
    if (newlines >= 2) this.flush();
    else this.addSpace();
  };

  Parser.prototype.group = function () {
    var group = readGroup(this.src, this.i);
    this.i = group.end;
    var blocks = parseRegion(group.body, this.meta, this.align);
    if (!blocks.length) return;
    if (blocks.length === 1 && blocks[0].type === "p") {
      this.inline.push(innerOfP(blocks[0].html));
      return;
    }
    this.flush();
    var self = this;
    blocks.forEach(function (block) { self.blocks.push(block); });
  };

  Parser.prototype.math = function () {
    var src = this.src;
    if (src.charAt(this.i + 1) === "$") {
      var end = src.indexOf("$$", this.i + 2);
      var body = end === -1 ? src.slice(this.i + 2) : src.slice(this.i + 2, end);
      this.i = end === -1 ? src.length : end + 2;
      this.pushBlock(renderMath(body, true));
      return;
    }
    var j = this.i + 1;
    while (j < src.length) {
      if (src.charAt(j) === "\\") {
        j += 2;
        continue;
      }
      if (src.charAt(j) === "$") break;
      j += 1;
    }
    var inline = src.slice(this.i + 1, j);
    this.i = j < src.length ? j + 1 : j;
    this.inline.push(renderMath(inline, false));
  };

  Parser.prototype.captureUntilSection = function () {
    var src = this.src;
    var start = this.i;
    var i = this.i;
    var brace = 0;
    while (i < src.length) {
      var c = src.charAt(i);
      if (c === "$") {
        i = skipMath(src, i);
        continue;
      }
      if (c === "{") {
        brace += 1;
        i += 1;
        continue;
      }
      if (c === "}") {
        if (brace === 0) break;
        brace -= 1;
        i += 1;
        continue;
      }
      if (c === "\\" && brace === 0) {
        var cmd = readCommand(src, i);
        var base = cmd.name.replace(/\*$/, "");
        if (base === "section" || base === "subsection" || base === "subsubsection" || cmd.name === "sol" || cmd.name === "hrule" || cmd.name === "textbf") break;
        if (cmd.name === "end") {
          var group = readGroup(src, skipSpace(src, cmd.end));
          if (group && (group.body === "document" || group.body === "solution")) break;
        }
        i = cmd.end;
        continue;
      }
      i += 1;
    }
    this.i = i;
    return src.slice(start, i);
  };

  Parser.prototype.eatArgs = function (groups) {
    var eaten = 0;
    while (eaten < groups) {
      var at = skipSpace(this.src, this.i);
      if (this.src.charAt(at) === "[") {
        var opt = readOptional(this.src, at);
        if (!opt) break;
        this.i = opt.end;
        continue;
      }
      if (this.src.charAt(at) !== "{") break;
      var group = readGroup(this.src, at);
      this.i = group.end;
      eaten += 1;
    }
  };

  Parser.prototype.command = function () {
    var cmd = readCommand(this.src, this.i);
    this.i = cmd.end;
    var name = cmd.name;
    if (/^[a-zA-Z]/.test(name) && this.src.charAt(this.i) === " ") this.i += 1;
    this.dispatch(name);
  };

  Parser.prototype.dispatch = function (name) {
    var self = this;
    if (name === "\\") {
      if (this.src.charAt(this.i) === "*") this.i += 1;
      this.takeOptional();
      this.inline.push("<br>");
      return;
    }
    if (name === "[") {
      var displayEnd = this.src.indexOf("\\]", this.i);
      var displayBody = displayEnd === -1 ? this.src.slice(this.i) : this.src.slice(this.i, displayEnd);
      this.i = displayEnd === -1 ? this.src.length : displayEnd + 2;
      this.pushBlock(renderMath(displayBody, true));
      return;
    }
    if (name === "(") {
      var inlineEnd = this.src.indexOf("\\)", this.i);
      var inlineBody = inlineEnd === -1 ? this.src.slice(this.i) : this.src.slice(this.i, inlineEnd);
      this.i = inlineEnd === -1 ? this.src.length : inlineEnd + 2;
      this.inline.push(renderMath(inlineBody, false));
      return;
    }
    if (name === "]" || name === ")") {
      this.inline.push("<code class=\"unknown\">" + esc("\\" + name) + "</code>");
      return;
    }

    var symbols = {
      "%": "%",
      "&": "&",
      "$": "$",
      "#": "#",
      "{": "{",
      "}": "}",
      "_": "_",
      " ": " ",
      ",": "\u2009",
      ";": "\u2002",
      ":": "\u205f",
      "!": "",
      "/": "",
      "-": "",
    };
    if (Object.prototype.hasOwnProperty.call(symbols, name)) {
      if (symbols[name]) this.emitText(symbols[name]);
      return;
    }

    if (name === "begin") {
      var envName = this.takeGroup();
      if (envName == null) {
        this.inline.push("<code class=\"unknown\">\\begin</code>");
        return;
      }
      var opt = null;
      if (this.src.charAt(skipSpace(this.src, this.i)) === "[") opt = this.takeOptional();
      var found = findEnvironmentEnd(this.src, this.i, envName);
      this.i = found.end;
      this.pushBlock(renderEnvironment(envName, opt, found.body, this.meta));
      return;
    }
    if (name === "end") {
      var ended = this.takeGroup();
      this.inline.push("<code class=\"unknown\">" + esc("\\end{" + (ended || "") + "}") + "</code>");
      return;
    }
    if (name === "item") {
      var itemLabel = this.takeOptional();
      var marker = itemLabel != null ? inlineHtml(itemLabel, this.meta) : "•";
      this.inline.push('<span class="marker">' + marker + "</span> ");
      return;
    }
    if (name === "maketitle") {
      var title = inlineHtml(this.meta.title, this.meta);
      var author = inlineHtml(this.meta.author, this.meta);
      var date = inlineHtml(this.meta.date, this.meta);
      if (!title && !author && !date) {
        this.inline.push("<code class=\"unknown\">\\maketitle</code>");
        return;
      }
      this.pushBlock(
        '<div class="maketitle">' +
          (title ? '<div class="sheet-title">' + title + "</div>" : "") +
          (author ? '<div class="sheet-author">' + author + "</div>" : "") +
          (date ? '<div class="sheet-date">' + date + "</div>" : "") +
        "</div>"
      );
      return;
    }
    if (name === "title" || name === "author" || name === "date") {
      var value = this.takeGroup();
      if (value != null) this.meta[name] = value;
      return;
    }
    if (name === "section" || name === "section*" || name === "subsection" || name === "subsection*" || name === "subsubsection" || name === "subsubsection*") {
      var heading = this.takeGroup();
      var tag = name.indexOf("subsubsection") === 0 ? "h4" : name.indexOf("subsection") === 0 ? "h3" : "h2";
      this.pushBlock("<" + tag + ">" + inlineHtml(heading || "", this.meta) + "</" + tag + ">");
      return;
    }
    if (name === "paragraph" || name === "paragraph*") {
      var para = this.takeGroup();
      this.pushBlock('<p class="paragraph-title">' + inlineHtml(para || "", this.meta) + "</p>");
      return;
    }
    if (name === "sol") {
      var solGroup = this.peekGroup();
      var solBody = solGroup ? (this.i = solGroup.end, solGroup.body) : this.captureUntilSection();
      this.pushBlock(solutionHtml(solBody, this.meta));
      return;
    }
    if (Object.prototype.hasOwnProperty.call(ARG_STYLE, name)) {
      var arg = this.takeGroup();
      if (arg == null) arg = this.takeToken();
      if (name === "underline" && /^\\hspace\*?\{[^}]*\}$/.test(String(arg).trim())) {
        var dim = /\{([^}]*)\}/.exec(arg);
        this.inline.push('<span class="blank" style="min-width:' + cssLen(dim ? dim[1] : "4cm") + '"></span>');
        return;
      }
      var styled = inlineHtml(arg || "", this.meta);
      if (ARG_STYLE[name]) this.inline.push('<span class="' + ARG_STYLE[name] + '">' + styled + "</span>");
      else this.inline.push(styled);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(DECL_STYLE, name)) {
      var rest = this.src.slice(this.i);
      this.i = this.src.length;
      var blocks = parseRegion(rest, this.meta, this.align);
      var cls = DECL_STYLE[name];
      if (!blocks.length) return;
      var onlyInline = blocks.every(function (block) { return block.type === "p"; });
      if (onlyInline) {
        var html = blocks.map(function (block) { return innerOfP(block.html); }).join("<br>");
        this.inline.push(cls ? '<span class="' + cls + '">' + html + "</span>" : html);
        return;
      }
      this.flush();
      blocks.forEach(function (block) {
        if (cls && block.type === "p") {
          self.blocks.push({ type: "p", html: block.html.replace(/^(<p[^>]*>)/, '$1<span class="' + cls + '">').replace(/<\/p>$/, "</span></p>") });
        } else self.blocks.push(block);
      });
      return;
    }
    if (name === "hspace" || name === "hspace*") {
      var space = this.takeGroup();
      this.inline.push('<span class="hspace" style="width:' + cssLen(space || "1em") + '"></span>');
      return;
    }
    if (name === "vspace" || name === "vspace*") {
      this.takeOptional();
      var vspace = this.takeGroup();
      this.pushBlock('<div class="space" style="height:' + cssLen(vspace || "1em") + '"></div>');
      return;
    }
    if (name === "hrule") {
      this.pushBlock('<hr class="texrule heavy">');
      return;
    }
    if (name === "rule") {
      this.takeOptional();
      this.takeGroup();
      this.takeGroup();
      this.pushBlock('<hr class="texrule">');
      return;
    }
    if (name === "tabtitle") {
      var tabCaption = this.takeGroup() || "";
      this.pushBlock('<p class="tabtitle"><span class="italic">' + inlineHtml(tabCaption, this.meta) + "</span></p>");
      return;
    }
    if (name === "includegraphics") {
      this.takeOptional();
      var path = this.takeGroup() || "";
      this.pushBlock('<figure class="fig-missing">' + esc(path || "\\includegraphics") + "</figure>");
      return;
    }
    if (name === "hfill") {
      this.inline.push('<span class="hfill"></span>');
      return;
    }
    if (name === "par") {
      this.flush();
      return;
    }
    if (name === "medskip" || name === "smallskip" || name === "bigskip") {
      this.pushBlock('<div class="space ' + name + '"></div>');
      return;
    }
    if (name === "noindent" || name === "nopagebreak" || name === "leavevmode" || name === "linebreak" || name === "newline" || name === "allowbreak" || name === "ignorespaces" || name === "relax") {
      if (name === "newline" || name === "linebreak") this.inline.push("<br>");
      return;
    }
    if (name === "centering") {
      this.align = "center";
      return;
    }
    if (name === "raggedright") {
      this.align = "left";
      return;
    }
    if (name === "raggedleft") {
      this.align = "right";
      return;
    }
    if (name === "label") {
      this.takeGroup();
      return;
    }
    if (name === "ref" || name === "eqref" || name === "cite" || name === "url") {
      var ref = this.takeGroup();
      this.inline.push("<code class=\"unknown\">" + esc("\\" + name + "{" + (ref || "") + "}") + "</code>");
      return;
    }
    if (name === "href") {
      var href = this.takeGroup() || "";
      var hrefText = this.takeGroup();
      this.inline.push(inlineHtml(hrefText != null ? hrefText : href, this.meta));
      return;
    }
    if (name === "quad") {
      this.inline.push('<span class="hspace" style="width:1em"></span>');
      return;
    }
    if (name === "qquad") {
      this.inline.push('<span class="hspace" style="width:2em"></span>');
      return;
    }
    if (name === "ldots" || name === "dots" || name === "textellipsis") {
      this.emitText("…");
      return;
    }
    if (name === "cdots") {
      this.emitText("⋯");
      return;
    }
    if (name === "thepage") {
      this.emitText("1");
      return;
    }
    if (name === "textbackslash") {
      this.takeGroup();
      this.emitText("\\");
      return;
    }
    if (name === "textasciitilde") {
      this.takeGroup();
      this.emitText("~");
      return;
    }
    if (name === "textasciicircum") {
      this.takeGroup();
      this.emitText("^");
      return;
    }
    if (name === "ensuremath") {
      var mathArg = this.takeGroup();
      this.inline.push(renderMath(mathArg || "", false));
      return;
    }
    if (Object.prototype.hasOwnProperty.call(SKIP_COMMANDS, name)) {
      this.eatArgs(SKIP_COMMANDS[name]);
      return;
    }
    if (name === "toprule" || name === "midrule" || name === "bottomrule" || name === "hline") {
      this.takeOptional();
      this.pushBlock('<hr class="texrule ' + (name === "midrule" || name === "hline" ? "light" : "heavy") + '">');
      return;
    }
    if (name === "cmidrule") {
      this.takeOptional();
      if (this.src.charAt(skipSpace(this.src, this.i)) === "(") {
        var close = this.src.indexOf(")", this.i);
        if (close !== -1) this.i = close + 1;
      }
      this.takeGroup();
      this.pushBlock('<hr class="texrule light">');
      return;
    }

    var raw = "\\" + name;
    var guard = 0;
    while (guard < 4) {
      var at = skipSpace(this.src, this.i);
      if (this.src.charAt(at) === "[") {
        var optArg = readOptional(this.src, at);
        if (!optArg) break;
        raw += "[" + optArg.body + "]";
        this.i = optArg.end;
        guard += 1;
        continue;
      }
      if (this.src.charAt(at) === "{") {
        var braced = readGroup(this.src, at);
        raw += "{" + braced.body + "}";
        this.i = braced.end;
        guard += 1;
        continue;
      }
      break;
    }
    this.inline.push('<code class="unknown">' + esc(raw) + "</code>");
  };

  Parser.prototype.takeToken = function () {
    var i = skipSpace(this.src, this.i);
    if (i >= this.src.length) return "";
    if (this.src.charAt(i) === "\\") {
      var cmd = readCommand(this.src, i);
      this.i = cmd.end;
      return "\\" + cmd.name;
    }
    this.i = i + 1;
    return this.src.charAt(i);
  };

  function typesetLatex(source) {
    var clean = stripComments(String(source == null ? "" : source).replace(/\r\n?/g, "\n"));
    var parts = splitDocument(clean);
    var meta = readMeta(parts.preamble);
    var blocks = parseRegion(parts.body, meta);
    var head = "";
    if ((meta.fancyL && meta.fancyL.trim()) || (meta.fancyR && meta.fancyR.trim())) {
      head = '<div class="runhead"><span>' + inlineHtml(meta.fancyL, meta) + "</span><span>" + inlineHtml(meta.fancyR, meta) + "</span></div>";
    }
    var body = joinBlocks(blocks);
    if (!head && !body.trim()) {
      return '<p class="preview-error">Nothing in this sheet could be typeset.</p><pre class="math-fallback display">' + esc(source) + "</pre>";
    }
    return head + body;
  }

  function fallbackLabel(id) {
    return id;
  }

  function parseLabels(markdown) {
    var labels = {};
    String(markdown || "").split("\n").forEach(function (line) {
      var match = /^(case-\d+):\s*([^;\n]+)/.exec(line.trim());
      if (match && SHEETS.indexOf(match[1]) !== -1) labels[match[1]] = match[2].trim();
    });
    return labels;
  }

  function sheetFromLocation() {
    if (typeof location === "undefined") return "case-01";
    var requested = new URLSearchParams(location.search).get("sheet") || "case-01";
    return SHEETS.indexOf(requested) === -1 ? "case-01" : requested;
  }

  function initPreview() {
    var select = document.getElementById("sheet");
    var source = document.getElementById("source");
    var paper = document.getElementById("paper");
    var name = document.getElementById("source-name");
    var status = document.getElementById("status");
    if (!select || !source || !paper) return;

    function fillSelect(labels) {
      var current = select.value || sheetFromLocation();
      select.innerHTML = "";
      SHEETS.forEach(function (id) {
        var option = document.createElement("option");
        option.value = id;
        option.textContent = id + " — " + (labels[id] || fallbackLabel(id));
        select.appendChild(option);
      });
      select.value = current;
    }

    fillSelect({});

    function showError(message, raw) {
      status.textContent = message;
      paper.innerHTML = '<p class="preview-error">' + esc(message) + "</p>" +
        (raw ? '<pre class="math-fallback display">' + esc(raw) + "</pre>" : "");
    }

    function load(id, updateUrl) {
      select.value = id;
      status.textContent = "Loading " + id + "…";
      if (name) name.textContent = "examples/" + id + ".tex";
      fetch("examples/" + id + ".tex")
        .then(function (response) {
          if (!response.ok) throw new Error("Could not load examples/" + id + ".tex");
          return response.text();
        })
        .then(function (text) {
          source.textContent = text;
          try {
            paper.innerHTML = typesetLatex(text);
            status.textContent = "";
          } catch (err) {
            showError("This construct could not be typeset. The source is on the left.", text);
          }
          if (updateUrl && typeof history !== "undefined") {
            var url = new URL(location.href);
            url.searchParams.set("sheet", id);
            history.replaceState(null, "", url.pathname + url.search);
          }
        })
        .catch(function (err) {
          source.textContent = "";
          showError(err && err.message ? err.message : "Could not load that sheet.");
        });
    }

    select.addEventListener("change", function () {
      load(select.value, true);
    });

    fetch("examples/README.md")
      .then(function (response) { return response.ok ? response.text() : ""; })
      .then(function (markdown) { if (markdown) fillSelect(parseLabels(markdown)); })
      .catch(function () {});

    load(sheetFromLocation(), false);
  }

  if (typeof window !== "undefined") window.typesetLatex = typesetLatex;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = { typesetLatex: typesetLatex, parseLabels: parseLabels, SHEETS: SHEETS };
  }
  if (typeof document !== "undefined" && document.getElementById && document.getElementById("paper")) {
    initPreview();
  }
})();
