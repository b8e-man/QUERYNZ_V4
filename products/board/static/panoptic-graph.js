// Panoptic's graph in the dossier (Arthur, 5 December 2026: "let's also get an graph in the dossier too. And allow edge
// categories to be turned on and off. And give it a beneficial ownership mode"; products/board/panoptic/graph.py).
//   Plain SVG, no library. Reads /panoptic/graph.json for the section's data-ref; sends nothing else.
//   Connections: the entity at the centre and one step out; a click on a node adds that node's own step around it.
//   Beneficial ownership, left to right, upstream to downstream (Arthur, 7 December 2026: "change the orientation so that
//   it runs left to right, upstream to downstream. also clearer tiers with fewer long run lines"): the holders in
//   columns to the company's left, ten levels; its holdings in columns to its right; one column a tier, each column
//   ordered to keep the lines short and uncrossed. A "+" on a company at the left edge fetches one more level; a hover
//   on a company offers its owners (its own dossier, opened on its ownership) and its holdings (drawn here).
//   A click on a node opens its menu (Arthur, 8 December 2026): expand it (connections: its own step; ownership: its
//   owners one more level, its holdings), collapse what its expansion brought in, and open its dossier in a panel over
//   the page, without the graph (the Dossier page read and its dossier block shown; a link to the full page).
//   The edge-category tick boxes hide and show edges here, without asking again; the choice is kept in this browser.
(function () {
  "use strict";
  var NS = "http://www.w3.org/2000/svg";
  var STORE = "panoptic-graph-kinds";

  function get(k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } }
  function put(k, v) { try { window.localStorage.setItem(k, v); } catch (e) { /* a page without storage works */ } }
  function el(name, attrs, parent) {
    var x = document.createElementNS(NS, name);
    Object.keys(attrs || {}).forEach(function (k) { x.setAttribute(k, attrs[k]); });
    if (parent) { parent.appendChild(x); }
    return x;
  }
  function cut(s, n) { s = String(s || ""); return s.length > n ? s.slice(0, n - 1) + "…" : s; }
  function pct(f) {
    var x = f * 100;
    if (Math.abs(x - Math.round(x)) < 0.05) { return Math.round(x) + "%"; }
    return (x >= 1 ? x.toFixed(1) : x.toPrecision(2)) + "%";
  }

  function Graph(box) {
    this.box = box;
    this.ref = box.getAttribute("data-ref");
    this.src = box.getAttribute("data-src");
    this.depth = parseInt(box.getAttribute("data-depth") || "10", 10);
    this.canvas = box.querySelector(".pg-canvas");
    this.info = box.querySelector(".pg-info");
    this.noteList = box.querySelector("ul.pg-notes");
    this.colours = {};
    this.kinds = {};
    var self = this;
    var saved = null;
    try { saved = JSON.parse(get(STORE) || "null"); } catch (e) { saved = null; }
    box.querySelectorAll(".pg-kinds input").forEach(function (i) {
      if (saved && typeof saved[i.value] === "boolean") { i.checked = saved[i.value]; }
      self.kinds[i.value] = i.checked;
      i.addEventListener("change", function () {
        self.kinds[i.value] = i.checked;
        put(STORE, JSON.stringify(self.kinds));
        self.draw();
      });
    });
    box.querySelectorAll(".pg-mode button").forEach(function (b) {
      b.addEventListener("click", function () { self.start(b.getAttribute("data-mode")); });
    });
    // "Capture watchlist": every person and organisation drawn now (the ticked categories), as one new watchlist
    var cap = box.querySelector(".pg-capture");
    if (cap) {
      cap.addEventListener("submit", function (ev) {
        var items = self.entities();
        if (!items.length) { ev.preventDefault(); self.info.textContent = "the graph holds no person or organisation to watch"; return; }
        cap.querySelector("input[name=items]").value = JSON.stringify(items);
      });
    }
    this.start(box.getAttribute("data-mode") || "connections");
  }

  Graph.prototype.start = function (mode) {
    this.mode = mode;
    this.box.setAttribute("data-mode", mode);
    this.box.querySelectorAll(".pg-mode button").forEach(function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-mode") === mode ? "true" : "false");
    });
    this.nodes = {}; this.order = []; this.edges = []; this.edgeKeys = {}; this.notes = []; this.opened = {}; this.downOpened = {};
    this.root = null; this.selected = null; this.placed = false; this.anchor = null; this.drawn = null;
    this.info.textContent = "";
    this.canvas.innerHTML = '<p class="pg-notes">drawing the graph…</p>';
    this.load(this.ref, mode === "ownership" ? this.depth : 0, null, mode === "ownership" ? 1 : 0);
  };

  Graph.prototype.load = function (ref, depth, from, down) {
    var self = this;
    var q = "?d=" + encodeURIComponent(ref) + "&mode=" + encodeURIComponent(this.mode) +
            (this.mode === "ownership" ? "&depth=" + (depth || 0) + "&down=" + (down || 0) : "");
    if (down) { this.downOpened[ref] = true; }
    var mode = this.mode;
    this.opened[ref] = true;
    if (from) { this.anchor = from; }
    fetch(this.src + q, { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (x) {
      if (mode !== self.mode) { return; }
      if (!x.ok) {
        if (!self.root) { self.canvas.innerHTML = ""; self.say(x.why || "nothing to draw"); }
        else { self.info.textContent = x.why || "nothing more to draw"; }
        return;
      }
      (x.categories || []).forEach(function (c) { self.colours[c.key] = c.colour; });
      self.merge(x, from);
      self.draw();
    }).catch(function () {
      self.info.textContent = "the graph could not be read";
    });
  };

  Graph.prototype.say = function (why) {
    var p = document.createElement("p");
    p.className = "pg-notes";
    p.textContent = why;
    this.canvas.appendChild(p);
  };

  Graph.prototype.merge = function (x, from) {
    var self = this;
    var base = from && this.nodes[from] ? (this.nodes[from].depth || 0) : 0;
    if (!this.root) { this.root = x.centre; }
    x.nodes.forEach(function (n) {
      var had = self.nodes[n.id];
      if (had) {
        if (n.more === undefined && from === n.id) { had.more = false; }
        if (n.down_more === undefined && from === n.id && self.downOpened[n.id]) { had.down_more = false; }
        ["issued", "note", "matched"].forEach(function (k) { if (n[k] && !had[k]) { had[k] = n[k]; } });
        if (from !== n.id && n.more) { had.more = had.more || false; }
        return;
      }
      n.depth = (n.depth || 0) + base;
      n.parent = from || null;
      self.nodes[n.id] = n;
      self.order.push(n.id);
    });
    if (from && this.nodes[from]) { this.nodes[from].more = false; }
    x.edges.forEach(function (e) {
      var k = e.from + "|" + e.to + "|" + e.cat + "|" + (e.via || e.label);
      if (!self.edgeKeys[k]) { self.edgeKeys[k] = true; self.edges.push(e); }
    });
    (x.notes || []).forEach(function (t) { if (self.notes.indexOf(t) < 0) { self.notes.push(t); } });
    if (this.mode === "ownership") { this.effective(); }
  };

  // each node's effective share of the root: over every path down to it, the product of the steps (computed)
  Graph.prototype.effective = function () {
    var self = this, up = {};
    this.edges.forEach(function (e) {
      if (e.cat === "shareholding") { (up[e.from] = up[e.from] || []).push(e); }
    });
    var memo = {};
    function walk(n, path) {
      if (n === self.root) { return 1; }
      if (Object.prototype.hasOwnProperty.call(memo, n)) { return memo[n]; }
      var total = 0, ok = false, list = up[n] || [];
      for (var i = 0; i < list.length; i++) {
        var e = list[i], step;
        if (path[e.to]) { return null; }
        if (e.label === "joint holder") { step = 1; }
        else if (typeof e.share !== "number") { continue; }
        else { step = e.share; }
        var p2 = Object.assign({}, path); p2[n] = true;
        var below = walk(e.to, p2);
        if (below === null) { return null; }
        total += step * below; ok = true;
      }
      memo[n] = ok ? total : null;
      return memo[n];
    }
    this.order.forEach(function (id) {
      var n = self.nodes[id];
      if (id === self.root || n.kind === "parcel") { return; }
      var got = walk(id, {});
      if (got === null) { delete n.effective; } else { n.effective = got; }
    });
  };

  Graph.prototype.visible = function () {
    var self = this, shown = {}, edges = [];
    if (this.mode === "ownership") {
      edges = this.edges.slice();
    } else {
      edges = this.edges.filter(function (e) { return self.kinds[e.cat] !== false; });
    }
    shown[this.root] = true;
    // a node is drawn when a drawn edge reaches it from the root
    var changed = true;
    while (changed) {
      changed = false;
      edges.forEach(function (e) {
        if (shown[e.from] && !shown[e.to]) { shown[e.to] = true; changed = true; }
        if (shown[e.to] && !shown[e.from]) { shown[e.from] = true; changed = true; }
      });
    }
    return { nodes: this.order.filter(function (id) { return shown[id]; }),
             edges: edges.filter(function (e) { return shown[e.from] && shown[e.to]; }) };
  };

  Graph.prototype.layout = function (ids, edges) {
    var self = this, pos = {};
    if (this.mode === "ownership") {
      // one column a tier: the holders upstream to the left (depth 1, 2 … columns -1, -2 …), the holdings downstream
      // to the right; a joint parcel just right of its holders. Within a column, the order that keeps each node level
      // with its neighbours (barycentre sweeps, both ways), then the places pushed apart to a fixed gap
      var cols = {}, colOf = {}, colGap = 250, rowGap = 60, margin = 150;
      ids.forEach(function (id) {
        var n = self.nodes[id], c = -((n.depth || 0) - (n.kind === "parcel" ? 0.45 : 0));
        colOf[id] = c; (cols[c] = cols[c] || []).push(id);
      });
      var keys = Object.keys(cols).map(Number).sort(function (a, b) { return a - b; });
      var nb = {};
      edges.forEach(function (e) {
        (nb[e.from] = nb[e.from] || []).push(e.to); (nb[e.to] = nb[e.to] || []).push(e.from);
      });
      var y = {};
      function stack(c) { cols[c].forEach(function (id, i) { y[id] = (i - (cols[c].length - 1) / 2) * rowGap; }); }
      keys.forEach(stack);
      function mean(id, side) {          // the mean place of the neighbours on one side (-1 left, +1 right, 0 both)
        var ys = (nb[id] || []).filter(function (o) {
          return y[o] !== undefined && (side === 0 || (side < 0 ? colOf[o] < colOf[id] : colOf[o] > colOf[id]));
        }).map(function (o) { return y[o]; });
        return ys.length ? ys.reduce(function (a, b) { return a + b; }, 0) / ys.length : null;
      }
      function settle(c, side) {          // the column's order by its neighbours, then spaced around where they want
        var list = cols[c], want = {};
        list.forEach(function (id) { var m = mean(id, side); want[id] = m === null ? y[id] : m; });
        list.sort(function (a, b) { return want[a] - want[b] || y[a] - y[b] || (a < b ? -1 : 1); });
        var ys = [], drift = 0;
        list.forEach(function (id, i) { ys[i] = i ? Math.max(want[id], ys[i - 1] + rowGap) : want[id]; drift += want[id] - ys[i]; });
        drift /= Math.max(1, list.length);
        list.forEach(function (id, i) { y[id] = ys[i] + drift; });
      }
      var rootCol = colOf[this.root] || 0;
      for (var pass = 0; pass < 4; pass++) {
        // outward from the company both ways, each column placed by the side nearer the company, then back by both
        keys.filter(function (c) { return c > rootCol; }).forEach(function (c) { settle(c, -1); });
        keys.filter(function (c) { return c < rootCol; }).reverse().forEach(function (c) { settle(c, 1); });
        keys.forEach(function (c) { if (c !== rootCol) { settle(c, 0); } });
      }
      var minC = keys[0], maxC = keys[keys.length - 1];
      var all = ids.map(function (id) { return y[id]; });
      var lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
      ids.forEach(function (id) { pos[id] = { x: margin + (colOf[id] - minC) * colGap, y: 60 + y[id] - lo }; });
      var tiers = keys.filter(function (c) { return c === Math.round(c); }).map(function (c) {
        var t = c === rootCol ? "the company" : c < rootCol ? (c === rootCol - 1 ? "its owners" : "owners, tier " + (rootCol - c))
                                                          : (c === rootCol + 1 ? "its holdings" : "holdings, tier " + (c - rootCol));
        return { x: margin + (c - minC) * colGap, label: t };
      });
      return { pos: pos, w: 2 * margin + (maxC - minC) * colGap, h: 110 + hi - lo, tiers: tiers };
    }
    // connections: the root in the middle, its step on a ring by category; an opened node's step on an arc beyond it
    var kids = {};
    ids.forEach(function (id) {
      var p = self.nodes[id].parent;
      if (id !== self.root) { (kids[p || self.root] = kids[p || self.root] || []).push(id); }
    });
    var catOf = {};
    edges.forEach(function (e) { if (!catOf[e.to] || e.from === self.root) { catOf[e.to] = e.cat; } if (!catOf[e.from]) { catOf[e.from] = e.cat; } });
    var first = (kids[this.root] || []).slice().sort(function (a, b) { return (catOf[a] || "").localeCompare(catOf[b] || ""); });
    // two arcs, right and left, leaving the top and the bottom clear: labels read sideways and never sit on one another
    var half = Math.ceil(first.length / 2), span = 140 * Math.PI / 180;             // ±70° about the horizontal
    var ry = Math.max(150, half * 16 / (2 * Math.sin(span / 2))), rx = ry * 1.1 + 40;
    pos[this.root] = { x: 0, y: 0, a: 0 };
    first.forEach(function (id, i) {
      var right = i < half, j = right ? i : i - half, n = right ? half : first.length - half;
      var y = n === 1 ? 0 : ry * Math.sin(span / 2) * (-1 + 2 * j / (n - 1));   // even rows, on the ellipse
      var t = Math.asin(y / ry), a = right ? t : Math.PI - t;
      pos[id] = { x: rx * Math.cos(a), y: y, a: a };
    });
    var queue = first.slice();
    while (queue.length) {
      var p = queue.shift(), list = (kids[p] || []).filter(function (id) { return !pos[id]; });
      if (!list.length || !pos[p]) { continue; }
      var base = pos[p].a, spread = Math.min(Math.PI * 1.1, list.length * 0.2);
      var r2 = Math.max(150, list.length > 1 ? (list.length - 1) * 20 / spread : 0);      // 20px between neighbours
      list.forEach(function (id, i) {
        var a = base + (list.length === 1 ? 0 : -spread / 2 + spread * i / (list.length - 1));
        pos[id] = { x: pos[p].x + r2 * Math.cos(a), y: pos[p].y + r2 * Math.sin(a), a: a };
        queue.push(id);
      });
    }
    ids.forEach(function (id) { if (!pos[id]) { pos[id] = { x: 0, y: 0, a: 0 }; } });
    var xs = ids.map(function (id) { return pos[id].x; }), ys = ids.map(function (id) { return pos[id].y; });
    var minX = Math.min.apply(null, xs) - 240, maxX = Math.max.apply(null, xs) + 240;
    var minY = Math.min.apply(null, ys) - 40, maxY = Math.max.apply(null, ys) + 40;
    ids.forEach(function (id) { pos[id].x -= minX; pos[id].y -= minY; });
    return { pos: pos, w: maxX - minX, h: maxY - minY };
  };

  Graph.prototype.draw = function () {
    var self = this, v = this.visible(), L = this.layout(v.nodes, v.edges);
    var own = this.mode === "ownership";
    var keep = { x: this.canvas.scrollLeft, y: this.canvas.scrollTop }, anchor = this.anchor || this.root;
    var was = this.drawn && this.drawn[anchor];
    this.canvas.innerHTML = "";
    var w = Math.max(L.w, this.canvas.clientWidth || 600), h = Math.max(L.h, 200);
    var svg = el("svg", { width: w, height: h, viewBox: "0 0 " + w + " " + h, role: "img",
                         "aria-label": own ? "holders up the chain" : "connections" }, this.canvas);
    var dx = (w - L.w) / 2;
    var defs = el("defs", {}, svg);
    var m = el("marker", { id: "pg-arrow", viewBox: "0 0 10 10", refX: "10", refY: "5", markerWidth: "7", markerHeight: "7", orient: "auto-start-reverse" }, defs);
    el("path", { d: "M0,0 L10,5 L0,10 z", fill: "#5b6876" }, m);
    var P = function (id) { return { x: L.pos[id].x + dx, y: L.pos[id].y }; };
    var gT = el("g", { "class": "tiers" }, svg), gE = el("g", {}, svg), gN = el("g", {}, svg);
    (L.tiers || []).forEach(function (t) {     // each tier a faint column under its name
      el("line", { x1: t.x + dx, y1: 26, x2: t.x + dx, y2: h - 10, stroke: "#5b6876", "stroke-opacity": 0.12,
                   "stroke-dasharray": "2 6" }, gT);
    });
    if (L.tiers) {                             // the tier names stay at the top while the graph scrolls under them
      var bar = document.createElement("div");
      bar.className = "pg-tiers"; bar.style.width = w + "px";
      L.tiers.forEach(function (t) {
        var sp = document.createElement("span"); sp.textContent = t.label; sp.style.left = (t.x + dx) + "px"; bar.appendChild(sp);
      });
      this.canvas.insertBefore(bar, svg);
    }
    v.edges.forEach(function (e) {
      var a = P(e.from), b = P(e.to);
      var g = el("g", { "class": "e" }, gE);
      var colour = self.colours[e.home || e.cat] || "#5b6876";
      var ln, mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      if (own) {                         // a curve leaving and arriving level, its arrow at the holding
        var sx = b.x > a.x ? 1 : b.x < a.x ? -1 : 0, ex = b.x - 12 * sx, h = (ex - a.x) / 2;
        var d = sx ? "M" + a.x + "," + a.y + " C" + (a.x + h) + "," + a.y + " " + (ex - h) + "," + b.y + " " + ex + "," + b.y
                   : "M" + a.x + "," + a.y + " L" + b.x + "," + (b.y - 12 * (b.y > a.y ? 1 : -1));
        ln = el("path", { d: d, fill: "none", stroke: e.cycle ? "#b3261e" : colour,
                          "stroke-width": e.cycle ? 2 : 1.5, "stroke-opacity": 0.85, "marker-end": "url(#pg-arrow)" }, g);
        mid = { x: (a.x + ex) / 2, y: (a.y + b.y) / 2 };
      } else {
        ln = el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: e.cycle ? "#b3261e" : colour,
                          "stroke-width": e.cycle ? 2 : 1.5, "stroke-opacity": 0.85 }, g);
      }
      if (e.dashed || e.grade === "near") { ln.setAttribute("stroke-dasharray", "6 4"); }
      var t = el("title", {}, g);
      t.textContent = (e.label || e.cat) + (e.via_label ? " · as filed: " + e.via_label : "") + (e.computed ? " · " + e.computed : "");
      if (own && e.label && e.label !== "joint holder") {
        var tx = el("text", { x: mid.x, y: mid.y - 5, "text-anchor": "middle", "class": "el" }, g);
        tx.textContent = cut(e.label.split(" (")[0] + (e.cycle ? " · cycle" : ""), 22);
      }
    });
    v.nodes.forEach(function (id) {
      var n = self.nodes[id], p = P(id);
      var g = el("g", { "class": "n" + (id === self.root ? " c" : "") + (id === self.selected ? " sel" : ""), tabindex: "0",
                        role: "button", "data-id": id }, gN);
      var r = id === self.root ? 9 : 7;
      if (n.kind === "organisation") { el("rect", { x: p.x - r, y: p.y - r, width: 2 * r, height: 2 * r, rx: 2 }, g); }
      else if (n.kind === "parcel") { el("rect", { x: p.x - 6, y: p.y - 6, width: 12, height: 12, transform: "rotate(45 " + p.x + " " + p.y + ")" }, g); }
      else { el("circle", { cx: p.x, cy: p.y, r: r }, g); }
      var side = own ? "middle" : (p.x + 0.5 < L.pos[self.root].x + dx ? "end" : (p.x - 0.5 > L.pos[self.root].x + dx ? "start" : "middle"));
      var lx = own ? p.x : p.x + (side === "end" ? -12 : side === "start" ? 12 : 0);
      var ly = own ? p.y + 22 : p.y + (side === "middle" ? (p.y < L.pos[self.root].y ? -14 : 22) : 4);
      if (id === self.root && !own) { ly = p.y + 26; side = "middle"; lx = p.x; }
      var t = el("text", { x: lx, y: ly, "text-anchor": side }, g);
      var tags = (n.tags || []).filter(function (x) { return x !== "met twice"; }).join(" · ");
      t.textContent = cut(n.label, own ? 30 : 34) + (!own && tags ? " · " + tags : "");
      var extra = own ? tags : "";
      if (own && typeof n.effective === "number") { extra = (extra ? extra + " · " : "") + pct(n.effective) + " effective"; }
      if (extra) {
        var t2 = el("text", { x: lx, y: ly + 13, "text-anchor": side, "class": "sub" }, g);
        t2.textContent = cut(extra, 34);
      }
      var tt = el("title", {}, g);
      tt.textContent = n.label + (n.note ? " · " + n.note : "") + (n.matched ? " · matched " + n.matched : "");
      // a click on a node opens its menu: expand, collapse, its dossier in a side panel (Arthur, 8 December 2026)
      g.addEventListener("click", function (ev) { ev.stopPropagation(); self.pick(id); });
      g.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); self.pick(id); } });
      if (own && n.more) {
        var plus = el("g", { "class": "plus", role: "button", tabindex: "0", "aria-label": "one more level of owners of " + n.label }, g);
        el("circle", { cx: p.x - 16, cy: p.y, r: 8 }, plus);      // on the upstream side, where the owners go
        var pt = el("text", { x: p.x - 16, y: p.y + 4.5, "text-anchor": "middle" }, plus);
        pt.textContent = "+";
        var go = function (ev) { ev.stopPropagation(); self.load(id, 1, id, 0); };
        plus.addEventListener("click", go);
        plus.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { go(ev); } });
      }
    });
    this.drawn = {};
    v.nodes.forEach(function (id) { self.drawn[id] = P(id); });
    this.hover = null;
    var nameBox = this.box.querySelector(".pg-capture input[name=name]"), rootNode = this.nodes[this.root];
    if (nameBox && rootNode && (!nameBox.value || nameBox.value === nameBox.getAttribute("data-auto"))) {
      nameBox.value = ("graph of " + rootNode.label + (this.mode === "ownership" ? " (ownership)" : "")).slice(0, 80);
      nameBox.setAttribute("data-auto", nameBox.value);    // a name typed by hand is kept when the mode changes
    }
    if (!this.placed) {                      // the first drawing opens on the root
      this.placed = true;
      var rp = P(this.root);
      this.canvas.scrollLeft = Math.max(0, rp.x - this.canvas.clientWidth / 2);
      this.canvas.scrollTop = Math.max(0, rp.y - this.canvas.clientHeight / 2);
    } else if (was && this.drawn[anchor]) {  // a redraw keeps the node last clicked where the reader saw it
      this.canvas.scrollLeft = Math.max(0, keep.x + this.drawn[anchor].x - was.x);
      this.canvas.scrollTop = Math.max(0, keep.y + this.drawn[anchor].y - was.y);
    } else {
      this.canvas.scrollLeft = keep.x; this.canvas.scrollTop = keep.y;
    }
    this.noteList.innerHTML = "";
    this.notes.forEach(function (t) { var li = document.createElement("li"); li.textContent = t; self.noteList.appendChild(li); });
    if (!own) {
      var hidden = this.edges.length - v.edges.length;
      if (hidden > 0) {
        var li = document.createElement("li");
        li.textContent = hidden + " edge" + (hidden === 1 ? "" : "s") + " hidden by the categories unticked above";
        this.noteList.appendChild(li);
      }
    }
  };

  Graph.prototype.pick = function (id) {
    var n = this.nodes[id], self = this;
    this.selected = id;
    this.anchor = id;
    this.info.innerHTML = "";
    var b = document.createElement("strong");
    b.textContent = n.label;
    this.info.appendChild(b);
    (n.tags || []).forEach(function (t) {
      var s = document.createElement("span"); s.className = "pg-tag"; s.textContent = t; self.info.appendChild(s);
    });
    var bits = [];
    if (n.note) { bits.push(n.note); }
    if (n.matched) { bits.push("followed " + n.matched); }
    if (this.mode === "ownership" && typeof n.effective === "number") { bits.push("effective share " + pct(n.effective) + " (computed)"); }
    if (n.cycle) { bits.push("a cycle: it holds, through others, a company that holds it; followed no further"); }
    if (bits.length) { this.info.appendChild(document.createTextNode(" · " + bits.join(" · "))); }
    this.draw();
    if (this.drawn && this.drawn[id]) { this.menu(id, this.drawn[id]); }
  };

  // what a node's menu can do: [label, function] in order; expand and collapse by mode, then the dossier
  Graph.prototype.actions = function (id) {
    var self = this, n = this.nodes[id], out = [];
    var expand = function (depth, down) { return function () { self.remember(id); self.load(id, depth, id, down); }; };
    if (this.mode === "connections") {
      if (!this.opened[id] && n.kind !== "parcel") { out.push(["Expand: its own connections", expand(0, 0)]); }
    } else if (n.view === "companies") {
      if (n.more) { out.push(["Expand ◀ its owners, one more level", expand(1, 0)]); }
      if (!this.downOpened[id]) { out.push(["Expand ▶ its holdings", expand(0, 1)]); }
    }
    if (id !== this.root && this.children(id).length) {
      out.push(["Collapse: hide what it expanded", function () { self.collapse(id); }]);
    }
    if (n.href) { out.push(["Open its dossier", function () { self.side(n); }]); }
    return out;
  };

  // the nodes a node's own expansion brought in, and theirs in turn (never the root)
  Graph.prototype.children = function (id) {
    var self = this, out = [], seen = {};
    (function sweep(p) {
      self.order.forEach(function (c) {
        var m = self.nodes[c];
        if (m && m.parent === p && c !== self.root && !seen[c]) { seen[c] = true; out.push(c); sweep(c); }
      });
    })(id);
    return out;
  };

  Graph.prototype.remember = function (id) {   // a node's "+" before an expansion, so a collapse can give it back
    var n = this.nodes[id];
    if (n && n.moreWas === undefined) { n.moreWas = n.more; }
  };

  Graph.prototype.collapse = function (id) {
    var self = this, gone = {};
    this.children(id).forEach(function (c) { gone[c] = true; });
    this.order = this.order.filter(function (c) { return !gone[c]; });
    Object.keys(gone).forEach(function (c) { delete self.nodes[c]; delete self.opened[c]; delete self.downOpened[c]; });
    this.edges = this.edges.filter(function (e) { return !gone[e.from] && !gone[e.to]; });
    this.edgeKeys = {};
    this.edges.forEach(function (e) { self.edgeKeys[e.from + "|" + e.to + "|" + e.cat + "|" + (e.via || e.label)] = true; });
    var n = this.nodes[id];
    delete this.opened[id]; delete this.downOpened[id];
    if (n && n.moreWas !== undefined) { n.more = n.moreWas; delete n.moreWas; }
    if (this.mode === "ownership") { this.effective(); }
    this.hide();
    this.draw();
  };

  // the node's dossier in a panel over the page, without its graph: the Dossier page read and its dossier block shown
  Graph.prototype.side = function (n) {
    var self = this;
    this.hide();
    if (!this.sideBox) {
      this.sideBox = document.createElement("aside");
      this.sideBox.className = "pg-side";
      this.sideBox.setAttribute("role", "dialog");
      this.sideBox.setAttribute("aria-label", "dossier");
      (this.box.closest(".paper") || document.body).appendChild(this.sideBox);   // inside the page, so its colours hold
      document.addEventListener("keydown", function (ev) { if (ev.key === "Escape") { self.sideBox.style.display = "none"; } });
    }
    var s = this.sideBox;
    s.innerHTML = "";
    var close = document.createElement("button"); close.type = "button"; close.className = "pg-side-close";
    close.setAttribute("aria-label", "close"); close.textContent = "×";
    close.addEventListener("click", function () { s.style.display = "none"; });
    var full = document.createElement("a"); full.href = n.href; full.className = "pg-side-full"; full.textContent = "open the full dossier page";
    var body = document.createElement("div"); body.className = "pg-side-body"; body.textContent = "reading the dossier…";
    s.appendChild(close); s.appendChild(full); s.appendChild(body);
    s.style.display = "block";
    fetch(n.href, { credentials: "same-origin" }).then(function (r) { return r.text(); }).then(function (html) {
      var doc = new DOMParser().parseFromString(html, "text/html");
      var d = doc.querySelector(".pp-dossier") || doc.querySelector(".po-why");
      body.innerHTML = "";
      if (d) { body.appendChild(document.importNode(d, true)); } else { body.textContent = "the dossier could not be read"; }
    }).catch(function () { body.textContent = "the dossier could not be read"; });
  };

  // the people and organisations drawn now: [[ref, label]], no joint parcel, no event, no suppressed name, at most 250
  Graph.prototype.entities = function () {
    var self = this, out = [];
    Object.keys(this.drawn || {}).forEach(function (id) {
      var n = self.nodes[id];
      if (!n || n.suppressed || (n.kind !== "person" && n.kind !== "organisation")) { return; }
      if (out.length < 250) { out.push([id, String(n.label || "").slice(0, 200)]); }
    });
    return out;
  };

  // the hover over a company: its owners (its own dossier, which opens on its ownership) and its holdings (drawn here)
  Graph.prototype.menu = function (id, p) {
    var self = this, n = this.nodes[id];
    clearTimeout(this.menuTimer);
    if (!this.hoverBox) {
      this.hoverBox = document.createElement("div");
      this.hoverBox.className = "pg-hover";
      this.hoverBox.addEventListener("mouseenter", function () { clearTimeout(self.menuTimer); });
      this.hoverBox.addEventListener("click", function (ev) { ev.stopPropagation(); });
      this.canvas.addEventListener("click", function () { self.hide(); });   // a click elsewhere closes the menu
      this.canvas.appendChild(this.hoverBox);
    }
    if (this.hoverBox.parentNode !== this.canvas) { this.canvas.appendChild(this.hoverBox); }
    var b = this.hoverBox;
    b.innerHTML = "";
    var name = document.createElement("div"); name.className = "pg-hover-name"; name.textContent = cut(n.label, 40);
    b.appendChild(name);
    var acts = this.actions(id);
    acts.forEach(function (a) {
      var btn = document.createElement("button"); btn.type = "button"; btn.textContent = a[0];
      btn.addEventListener("click", function (ev) { ev.stopPropagation(); self.hide(); a[1](); });
      b.appendChild(btn);
    });
    if (!acts.length) {
      var none = document.createElement("span"); none.className = "pg-hover-said"; none.textContent = "nothing more to open here";
      b.appendChild(none);
    }
    b.style.left = Math.max(0, p.x + 16) + "px";
    b.style.top = Math.max(0, p.y - 10) + "px";
    b.style.display = "block";
  };

  Graph.prototype.menuLater = function () {
    var self = this;
    clearTimeout(this.menuTimer);
    this.menuTimer = setTimeout(function () { self.hide(); }, 350);
  };

  Graph.prototype.hide = function () {
    if (this.hoverBox) { this.hoverBox.style.display = "none"; }
  };

  document.querySelectorAll("section.pg-graph").forEach(function (box) {
    if (box.getAttribute("data-ref")) { new Graph(box); }
  });
})();
