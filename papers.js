/* Shows the papers in papers.json on any web page:

     <div id="open-papers" data-layout="row"></div>
     <script src="https://cjerzak.github.io/open-papers/papers.js" defer></script>

   data-layout: row (default) or grid
   data-show:   all (default), published or preprint

   Anything already inside the div stays visible if the papers cannot be loaded. */
(function () {
  "use strict";

  var HOME = "https://cjerzak.github.io/open-papers/";
  var src = (document.currentScript && document.currentScript.src) || "";
  // WordPress plugins may copy this script to the site itself, so only trust its own URL.
  var BASE = /\/papers\.js(\?|$)/.test(src) && src.indexOf("/wp-content/") < 0
    ? src.replace(/papers\.js.*$/, "") : HOME;

  var CSS =
    ":host{display:block;color:inherit;font:inherit}" +
    "*{box-sizing:border-box}" +
    ".bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:0 0 16px}" +
    ".bar .space{flex:1}" +
    "button{font:inherit;color:inherit;background:none;border:0;cursor:pointer}" +
    ".tab,.arrow{font-size:14px;line-height:20px;padding:6px 12px;border:1px solid;border-color:color-mix(in srgb,currentColor 28%,transparent);border-radius:6px}" +
    ".tab[aria-pressed=true]{border-color:currentColor;font-weight:600}" +
    ".arrow{width:36px;padding:6px 0;text-align:center}" +
    ".arrow:disabled{opacity:.35;cursor:default}" +
    "button:focus-visible,a:focus-visible,ul:focus-visible{outline:2px solid currentColor;outline-offset:2px}" +
    "ul{list-style:none;margin:0;padding:0}" +
    ".row{display:flex;gap:20px;overflow-x:auto;scroll-snap-type:x proximity;padding:2px 2px 14px}" +
    ".row li{flex:0 0 196px;scroll-snap-align:start}" +
    ".grid{display:grid;gap:32px 20px;grid-template-columns:repeat(auto-fill,minmax(min(196px,100%),1fr))}" +
    "li{display:flex;flex-direction:column;min-width:0;margin:0}" +
    "a{color:inherit}" +
    ".main{text-decoration:none}" +
    ".main:hover .title{text-decoration:underline;text-underline-offset:3px}" +
    ".thumb{display:block;width:100%;height:auto;aspect-ratio:17/22;object-fit:cover;object-position:top;background:#fff;border:1px solid;border-color:color-mix(in srgb,currentColor 22%,transparent);border-radius:4px}" +
    ".title{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:4;overflow:hidden;margin:10px 0 4px;font-size:15px;line-height:20px;font-weight:600}" +
    ".meta{font-size:13px;line-height:18px;opacity:.8;margin:0 0 6px;overflow-wrap:anywhere}" +
    ".refs{display:flex;flex-wrap:wrap;gap:2px 12px;margin-top:auto;font-size:13px;line-height:24px}" +
    ".refs a,.refs button{padding:0;font-size:13px;line-height:24px;text-decoration:underline;text-underline-offset:3px}";

  function el(tag, props, children) {
    var node = document.createElement(tag);
    Object.keys(props || {}).forEach(function (k) {
      if (k in node) node[k] = props[k]; else node.setAttribute(k, props[k]);
    });
    (children || []).forEach(function (c) { node.append(c); });
    return node;
  }

  function surname(name) { return /(?:(?:de|van|von|der) )*\S+$/.exec(name)[0]; }

  function byline(authors) {
    var s = authors.map(surname);
    if (s.length > 3) return s[0] + " et al.";
    return s.length < 2 ? s[0] : s.slice(0, -1).join(", ") + " & " + s[s.length - 1];
  }

  var bib;
  function citation(id) {
    bib = bib || fetch(BASE + "papers.bib").then(function (r) { return r.text(); });
    return bib.then(function (text) {
      return text.split(/\n(?=@)/).filter(function (e) { return e.indexOf("{" + id + ",") > 0; })[0].trim();
    });
  }

  function cite(paper) {
    var button = el("button", { type: "button", textContent: "BibTeX", title: "Copy BibTeX" });
    button.addEventListener("click", function () {
      citation(paper.id).then(function (text) {
        return navigator.clipboard.writeText(text);
      }).then(function () {
        button.textContent = "Copied";
        setTimeout(function () { button.textContent = "BibTeX"; }, 1500);
      }).catch(function () { window.open(BASE + "papers.bib", "_blank", "noopener"); });
    });
    return button;
  }

  function card(paper) {
    var pdf = BASE + paper.pdf;
    var thumb = BASE + "thumbs/" + paper.pdf.split("/").pop().replace(/\.pdf$/, ".webp");
    var refs = [el("a", { href: pdf, textContent: "PDF" })];
    if (paper.doi) refs.push(el("a", { href: "https://doi.org/" + paper.doi, textContent: "DOI" }));
    if (paper.arxiv) refs.push(el("a", { href: "https://arxiv.org/abs/" + paper.arxiv, textContent: "arXiv" }));
    if (paper.page) refs.push(el("a", { href: paper.page, textContent: "Overview" }));
    refs.push(cite(paper));
    return el("li", {}, [
      el("a", { className: "main", href: pdf, title: paper.title }, [
        el("img", { className: "thumb", src: thumb, alt: "", loading: "lazy", width: 440, height: 569 }),
        el("span", { className: "title", textContent: paper.title })
      ]),
      el("p", { className: "meta", textContent: byline(paper.authors).replace(/\.$/, "") + ". " + paper.venue + ", " + paper.year }),
      el("div", { className: "refs" }, refs)
    ]);
  }

  function render(host, papers) {
    var row = host.dataset.layout !== "grid";
    var show = host.dataset.show || "all";
    var root = host.shadowRoot || host.attachShadow({ mode: "open" });
    var list = el("ul", { className: row ? "row" : "grid", "aria-label": "Papers" });
    if (row) list.tabIndex = 0;

    var tabs = [["all", "All"], ["published", "Published"], ["preprint", "Preprints"]].map(function (t) {
      var n = papers.filter(function (p) { return t[0] === "all" || p.status === t[0]; }).length;
      var b = el("button", { type: "button", className: "tab", textContent: t[1] + " (" + n + ")" });
      b.addEventListener("click", function () { show = t[0]; draw(); });
      b.key = t[0];
      return b;
    });

    function arrow(label, text, dir) {
      var b = el("button", { type: "button", className: "arrow", textContent: text, "aria-label": label });
      b.addEventListener("click", function () {
        list.scrollBy({ left: dir * Math.max(216, list.clientWidth - 216), behavior: "smooth" });
      });
      return b;
    }
    var prev = arrow("Previous papers", "\u2190", -1), next = arrow("More papers", "\u2192", 1);
    function edges() {
      prev.disabled = list.scrollLeft < 4;
      next.disabled = list.scrollLeft + list.clientWidth > list.scrollWidth - 4;
    }

    function draw() {
      tabs.forEach(function (b) { b.setAttribute("aria-pressed", String(b.key === show)); });
      list.replaceChildren.apply(list, papers.filter(function (p) {
        return show === "all" || p.status === show;
      }).map(card));
      list.scrollLeft = 0;
      edges();
    }

    var bar = el("div", { className: "bar" }, tabs);
    if (row) {
      bar.append(el("span", { className: "space" }), prev, next);
      list.addEventListener("scroll", edges, { passive: true });
      window.addEventListener("resize", edges);
    }
    root.replaceChildren(el("style", { textContent: CSS }), bar, list);
    draw();
  }

  function start() {
    var host = document.getElementById("open-papers");
    if (!host) return;
    fetch(BASE + "papers.json").then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    }).then(function (papers) {
      papers.sort(function (a, b) { return b.year - a.year; });
      render(host, papers);
    }).catch(function (err) { console.error("open-papers:", err); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
