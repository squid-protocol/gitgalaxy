/* The lookup on /docs/languages/: a language, a keyword family, or both. Data: languages.json (a snapshot of the engine)
   and the family names already in the page's second menu. The address keeps the choice: #python, #io or #python/io. */
(async () => {
  const byId = (id) => document.getElementById(id);
  const langMenu = byId("pick-language"), famMenu = byId("pick-family"), answer = byId("answer");
  let langs;
  try {
    const reply = await fetch("/docs/languages.json");
    if (!reply.ok) throw new Error(reply.status);
    langs = (await reply.json()).languages;
  } catch {
    answer.textContent = "The lookup data did not load. Reload the page to try again.";
    return;
  }
  const groups = [...famMenu.querySelectorAll("optgroup")].map((g) => ({
    title: g.label, families: [...g.children].map((o) => o.value),
  }));
  const famName = Object.fromEntries([...famMenu.options].filter((o) => o.value).map((o) => [o.value, o.text]));
  const famText = Object.fromEntries([...famMenu.options].filter((o) => o.value).map((o) => [o.value, o.dataset.text]));
  const shown = Object.keys(langs).filter((l) => Object.keys(langs[l].families).length);
  // Families recognized by the shape of the code: a word list would mislead.
  const BY_FORM = new Set([...famMenu.options].filter((o) => "form" in o.dataset).map((o) => o.value));

  const make = (tag, props = {}, ...children) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
  };
  const scoreText = (cell) => (cell[0] === null ? "not measured" : `measured, ${cell[0]}%`);
  const level = (cell) => (!cell ? 0 : cell[0] === null ? 1 : cell[0] < 80 ? 2 : 3);

  function words(family, cell, limit) {
    const list = cell[1];
    if (BY_FORM.has(family) || !list.length)
      return make("span", { className: "words note" }, "Recognized by its form, not by a list of words.");
    const box = make("span", { className: "words" }, ...list.slice(0, limit).map((w) => make("code", {}, w)));
    if (list.length > limit) box.append(` and ${list.length - limit} more`);
    return box;
  }
  const row = (label, onclick, family, cell, limit) => make("li", {},
    make("button", { type: "button", onclick }, label),
    make("span", { className: "score" }, scoreText(cell)), words(family, cell, limit));

  function show(lang, family) {
    langMenu.value = lang; famMenu.value = family;
    answer.replaceChildren();
    if (lang && family) {
      const cell = langs[lang].families[family];
      answer.append(make("h3", {}, `${famName[family]} in ${langs[lang].name}`));
      if (cell) {
        answer.append(make("p", { className: "note" }, `${famText[family]} Rule in use, ${scoreText(cell)}. These are the fixed words in the rule. Some count only in certain positions, and the rule can match other forms too.`), words(family, cell, Infinity));
      } else {
        answer.append(make("p", {}, `There is no rule for this family in ${langs[lang].name}.`));
      }
      answer.append(make("p", {},
        make("button", { type: "button", onclick: () => go(lang, "") }, `Everything in ${langs[lang].name}`),
        make("button", { type: "button", onclick: () => go("", family) }, `${famName[family]} in every language`)));
    } else if (lang) {
      const have = langs[lang].families;
      answer.append(make("h3", {}, langs[lang].name),
        make("p", { className: "note" }, `${Object.keys(have).length} keyword families. Files: ${langs[lang].files.join(" ")}`));
      for (const g of groups) {
        const present = g.families.filter((f) => have[f]);
        if (present.length) answer.append(make("h4", {}, g.title),
          make("ul", {}, ...present.map((f) => row(famName[f], () => go(lang, f), f, have[f], 8))));
      }
    } else if (family) {
      const having = shown.filter((l) => langs[l].families[family]);
      const without = shown.filter((l) => !langs[l].families[family]).map((l) => langs[l].name);
      answer.append(make("h3", {}, famName[family]), make("p", { className: "note" }, `${famText[family]} ${having.length} languages have a rule for it.`),
        make("ul", {}, ...having.map((l) => row(langs[l].name, () => go(l, family), family, langs[l].families[family], 8))));
      if (without.length) answer.append(make("p", { className: "note" }, `No rule: ${without.join(", ")}.`));
    }
  }
  function go(lang, family) {
    const hash = [lang, family].filter(Boolean).join("/");
    history.pushState(null, "", hash ? `#${hash}` : location.pathname);
    show(lang, family);
    if (answer.getBoundingClientRect().top < 0 || answer.getBoundingClientRect().top > innerHeight)
      byId("explorer").scrollIntoView();
  }
  function fromAddress(scroll) {
    const parts = decodeURIComponent(location.hash.slice(1)).split("/");
    const lang = parts.find((p) => shown.includes(p)) || "", family = parts.find((p) => famName[p]) || "";
    if (!lang && !family && location.hash) return;  // an ordinary link to a heading
    show(lang, family);
    if (scroll && location.hash) byId("explorer").scrollIntoView();
  }

  langMenu.onchange = famMenu.onchange = () => go(langMenu.value, famMenu.value);
  addEventListener("popstate", () => fromAddress(true));
  fromAddress(true);

  // The matrix is drawn when it is first opened. The two menus give the same facts without a pointer.
  byId("matrix-fold").addEventListener("toggle", () => {
    const box = byId("matrix"), label = byId("matrix-label");
    if (box.firstChild) return;
    const head = make("tr", {}, make("th"), ...shown.map((l) => make("th", {}, make("span", {}, langs[l].name))));
    const rows = groups.flatMap((g) => g.families).map((f) => make("tr", {}, make("th", {}, famName[f]),
      ...shown.map((l) => {
        const square = make("i", { className: `s${level(langs[l].families[f])}` });
        square.dataset.lang = l; square.dataset.family = f;
        return make("td", {}, square);
      })));
    box.append(make("table", {}, make("thead", {}, head), make("tbody", {}, ...rows)));
    box.onpointerover = ({ target: { dataset: d } }) => {
      if (!d.lang) return;
      const cell = langs[d.lang].families[d.family];
      label.textContent = `${famName[d.family]} in ${langs[d.lang].name}: ${cell ? scoreText(cell) : "no rule"}`;
    };
    box.onclick = ({ target: { dataset: d } }) => d.lang && go(d.lang, d.family);
  });
})();
