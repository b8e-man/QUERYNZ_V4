// Panoptic's page (Arthur, 5 December 2026: "all of them", design study items 6 to 11).
//   Ask on demand: the chat pane opens from a button; open or closed is kept for this browser tab.
//   Keys: j / k move between stories, Enter opens one, Esc closes the inspector; with the inspector open, j / k open
//   the next and previous story in it. The page comes back to where it was when a story opens or closes.
//   Copy citation: the inspector's title, date and document address as one line.
//   Compact view: blurbs, names and tags hidden; kept in this browser.
//   Since you last looked: a story this browser has not shown on this domain's page before is marked new (none on a
//   first visit). Every store is this browser's only, and the page works without any of it.
(function () {
  // the Feeds drop-down closes on a click outside it or on Esc (Arthur, 8 December 2026)
  document.addEventListener("click", function (ev) {
    document.querySelectorAll("details.po-feeds[open]").forEach(function (d) {
      if (!d.contains(ev.target)) { d.removeAttribute("open"); }
    });
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") { document.querySelectorAll("details.po-feeds[open]").forEach(function (d) { d.removeAttribute("open"); }); }
  });
})();
(function () {
  var body = document.body;
  var paper = document.querySelector(".paper.civic");
  if (!paper) { return; }
  var domain = paper.getAttribute("data-domain") || "";

  // ── Select all: a tick with data-all="<name>" ticks or clears every box of that name in its form; it shows the
  //    mixed state when some are ticked (a watchlist's related subjects, 6 December 2026) ──
  paper.querySelectorAll("input[data-all]").forEach(function (all) {
    var form = all.form, name = all.getAttribute("data-all");
    if (!form) { return; }
    var boxes = function () { return form.querySelectorAll('input[type=checkbox][name="' + name + '"]'); };
    var sync = function () {
      var n = 0, b = boxes();
      b.forEach(function (x) { if (x.checked) { n += 1; } });
      all.checked = n > 0 && n === b.length;
      all.indeterminate = n > 0 && n < b.length;
    };
    all.addEventListener("change", function () {
      boxes().forEach(function (x) { x.checked = all.checked; });
      all.indeterminate = false;
    });
    boxes().forEach(function (x) { x.addEventListener("change", sync); });
  });

  function get(store, k) { try { return window[store].getItem(k); } catch (e) { return null; } }
  function put(store, k, v) { try { window[store].setItem(k, v); } catch (e) { /* a page without storage works */ } }

  // ── Ask on demand ──
  var ask = paper.querySelector(".pp-ask");
  function setAsk(open) {
    body.classList.toggle("ask-open", open);
    if (ask) {
      ask.setAttribute("aria-expanded", open ? "true" : "false");
      ask.textContent = open ? "Close Ask" : "Ask the registers";
    }
    put("sessionStorage", "panoptic-ask", open ? "1" : "0");
  }
  if (ask) {
    setAsk(get("sessionStorage", "panoptic-ask") === "1");
    ask.addEventListener("click", function () {
      var open = !body.classList.contains("ask-open");
      setAsk(open);
      if (open) { var q = document.querySelector("#chat textarea, #chat input[type=text]"); if (q) { q.focus(); } }
    });
  }

  // ── since you last looked ──
  if (domain) {
    var seenKey = "panoptic-seen-" + domain;
    var raw = get("localStorage", seenKey);
    var seen = {};
    try { (JSON.parse(raw || "[]") || []).forEach(function (k) { seen[k] = 1; }); } catch (e) { raw = null; }
    var keys = [];
    paper.querySelectorAll("[data-key]").forEach(function (el) {
      var k = el.getAttribute("data-key");
      keys.push(k);
      if (raw !== null && !seen[k]) { el.classList.add("is-new"); }
    });
    var keep = keys.concat(Object.keys(seen)).slice(0, 3000);
    put("localStorage", seenKey, JSON.stringify(keep));
  }

  // ── where the page was ──
  var spot = "panoptic-scroll:" + location.pathname + "?" + (new URLSearchParams(location.search).get("tab") || "");
  var was = parseInt(get("sessionStorage", spot) || "", 10);
  if (!isNaN(was) && was > 0) { window.scrollTo(0, was); }
  function remember() { put("sessionStorage", spot, String(Math.round(window.scrollY))); }
  paper.addEventListener("click", function (ev) {
    var a = ev.target.closest && ev.target.closest("a");
    if (a && a.getAttribute("href") && a.target !== "_blank") { remember(); }
  });

  // ── keys ──
  var links = Array.prototype.slice.call(paper.querySelectorAll(".pp-story a.go, .pp-line a.h"));
  var open = new URLSearchParams(location.search).get("open") || "";
  function openIndex() {
    if (!open) { return -1; }
    for (var i = 0; i < links.length; i++) {
      if (new URL(links[i].href, location.href).searchParams.get("open") === open) { return i; }
    }
    return -1;
  }
  var at = openIndex();
  function mark(i) {
    if (i < 0 || i >= links.length) { return; }
    links.forEach(function (l) { l.classList.remove("kb"); });
    at = i;
    links[i].classList.add("kb");
    links[i].focus({ preventScroll: true });
    links[i].scrollIntoView({ block: "nearest" });
  }
  if (at >= 0) { mark(at); }
  document.addEventListener("keydown", function (ev) {
    var t = ev.target;
    if (ev.altKey || ev.ctrlKey || ev.metaKey) { return; }
    if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) { return; }
    var insp = paper.querySelector(".pp-insp");
    if (ev.key === "Escape" && insp) {
      var close = insp.querySelector("a.close");
      if (close) { remember(); location.href = close.href; }
      return;
    }
    if (ev.key !== "j" && ev.key !== "k") { return; }
    if (!links.length) { return; }
    ev.preventDefault();
    var next = at < 0 ? 0 : at + (ev.key === "j" ? 1 : -1);
    next = Math.max(0, Math.min(links.length - 1, next));
    if (insp && links[next] && links[next].href.indexOf("open=") >= 0) { remember(); location.href = links[next].href; return; }
    mark(next);
  });

  // ── copy citation ──
  paper.addEventListener("click", function (ev) {
    var b = ev.target.closest && ev.target.closest("button.cite");
    if (!b) { return; }
    var addr = b.getAttribute("data-href");
    var text = b.getAttribute("data-cite") + (addr ? ". " + new URL(addr, location.href).href : "");
    function done(ok) {
      var was = "Copy citation";
      b.textContent = ok ? "Copied" : "Could not copy: select the title";
      setTimeout(function () { b.textContent = was; }, 1800);
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(false); });
      return;
    }
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    done(ok);
  });
})();
(function () {
  // Layered side panes (Arthur, 9 December 2026: "Make the inspector open in a side pane on top of the report. Not in a
  // new pane. same for any dossier. Make the names of the directors and the other companies clickable and open their
  // dossiers in a layered side pane when clicked"). A click on a dossier link (/panoptic/dossier?d=…) anywhere in
  // Panoptic opens that dossier in a pane over the page; a dossier link inside a pane opens another pane on top, the
  // ones beneath peeking out to the left. Esc or × closes the top pane; a click on the page outside the panes closes
  // them all. A modified click (new tab, new window) is left to the browser. The full page stays one link away.
  var paper = document.querySelector(".paper.civic");
  if (!paper) { return; }
  var stack = [];
  var STEP = 28;                                        // how far each pane beneath peeks out, in pixels

  function isDossier(a) {
    if (!a || !a.getAttribute) { return false; }
    var h = a.getAttribute("href") || "";
    return h.indexOf("/panoptic/dossier?") === 0 && /[?&]d=/.test(h);
  }
  function place() {
    stack.forEach(function (p, i) {
      p.style.right = ((stack.length - 1 - i) * STEP) + "px";
      p.style.zIndex = String(70 + i);
      p.classList.toggle("po-layer-under", i < stack.length - 1);
    });
  }
  function closeTop() {
    var p = stack.pop();
    if (p) { p.remove(); place(); }
  }
  function closeAll() { while (stack.length) { closeTop(); } }

  function open(href) {
    var pane = document.createElement("aside");
    pane.className = "po-layer";
    pane.setAttribute("role", "dialog");
    pane.setAttribute("aria-label", "dossier");
    var bar = document.createElement("div"); bar.className = "po-layer-bar";
    var close = document.createElement("button"); close.type = "button"; close.className = "po-layer-close";
    close.setAttribute("aria-label", "close"); close.textContent = "×";
    close.addEventListener("click", function () { var i = stack.indexOf(pane); while (stack.length > i) { closeTop(); } });
    var full = document.createElement("a"); full.href = href; full.className = "po-layer-full"; full.textContent = "open the full dossier page";
    full.setAttribute("data-full", "1");
    bar.appendChild(full); bar.appendChild(close);
    var body = document.createElement("div"); body.className = "po-layer-body"; body.textContent = "reading the dossier…";
    pane.appendChild(bar); pane.appendChild(body);
    paper.appendChild(pane);                            // inside the page, so its colours and type hold
    stack.push(pane); place();
    fetch(href, { credentials: "same-origin" }).then(function (r) { return r.text(); }).then(function (html) {
      var doc = new DOMParser().parseFromString(html, "text/html");
      var d = doc.querySelector(".pp-dossier") || doc.querySelector(".po-why");
      body.innerHTML = "";
      if (d) { body.appendChild(document.importNode(d, true)); } else { body.textContent = "the dossier could not be read"; }
    }).catch(function () { body.textContent = "the dossier could not be read"; });
  }

  document.addEventListener("click", function (ev) {
    if (ev.defaultPrevented || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) { return; }
    var a = ev.target.closest ? ev.target.closest("a") : null;
    var inPane = ev.target.closest ? ev.target.closest(".po-layer") : null;
    if (a && a.getAttribute("data-full")) { return; }    // the full page, as a page
    if (a && isDossier(a) && !(ev.target.closest && ev.target.closest(".pg-canvas, .pg-side"))) {
      ev.preventDefault();
      if (inPane) {                                     // from a pane: on top of it, the ones above it closed
        var i = stack.indexOf(inPane);
        while (stack.length > i + 1) { closeTop(); }
      } else {
        closeAll();
      }
      open(a.getAttribute("href"));
      return;
    }
    if (!inPane && stack.length && !(ev.target.closest && ev.target.closest("details, summary, button, input, select"))) {
      closeAll();
    }
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && stack.length) { closeTop(); ev.stopPropagation(); }
  }, true);
})();
