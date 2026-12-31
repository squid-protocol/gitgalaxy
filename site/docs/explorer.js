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
  const waves = [...langMenu.querySelectorAll("optgroup")].map((g) => ({ title: g.label, langs: [...g.children].map((o) => o.value) }));
  const shown = waves.flatMap((w) => w.langs);
  // Families recognized by the shape of the code: a word list would mislead.
  const BY_FORM = new Set([...famMenu.options].filter((o) => "form" in o.dataset).map((o) => o.value));

  const make = (tag, props = {}, ...children) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
  };
  const scoreText = (cell) => (cell[0] === null ? "built, not tested" : `built, measured ${cell[0]}%`);
  // The score bands of every GitGalaxy chart (tests/tools/chart_scale.py, SCORE_EDGES in build_docs.py).
  const band = (score) => `s${[50, 80, 98].filter((edge) => score >= edge).length + 2}`;
  // What a square shows: a rule with no score or in one of four bands, a known gap, a cell nobody has checked, or N/A.
  function status(lang, family) {
    const { families, missing, unchecked, name } = langs[lang], cell = families[family];
    if (cell) return { mark: cell[0] === null ? "s1" : band(cell[0]), text: scoreText(cell) };
    if (family in missing) return { mark: "gap", text: `not built yet. ${name} has ${missing[family]}, and there is no rule for it` };
    if (family in unchecked)
      return { mark: "ask", text: `not yet assessed${unchecked[family] ? ` (in question: ${unchecked[family]})` : ""}` };
    return { mark: "na", text: `N/A, ${name} does not have this` };
  }
  const fold = (title, ...children) => make("details", {}, make("summary", {}, title), ...children);

  function words(family, cell) {
    if (BY_FORM.has(family) || !cell[1].length)
      return make("span", { className: "words note" }, "Recognized by its form, not by a list of words.");
    return make("span", { className: "words" }, ...cell[1].flatMap((w) => [make("code", {}, w), " "]));
  }
  const row = (label, onclick, family, cell) => make("li", {},
    make("button", { type: "button", onclick }, label),
    make("span", { className: "score" }, scoreText(cell)), words(family, cell));
  const gapRow = (label, onclick, construct) => make("li", {},
    make("button", { type: "button", onclick }, label), ...(construct ? [make("code", {}, construct)] : []));
  const gapList = (title, note, className, rows) => rows.length
    ? [make("details", { className }, make("summary", {}, `${title} (${rows.length})`), make("p", { className: "note" }, note), make("ul", {}, ...rows))]
    : [];
  const names = (title, list) => (list.length ? [fold(`${title} (${list.length})`, make("p", { className: "note" }, `${list.join(", ")}.`))] : []);

  function show(lang, family) {
    langMenu.value = lang; famMenu.value = family;
    answer.replaceChildren();
    if (lang && family) {
      const cell = langs[lang].families[family], state = status(lang, family);
      answer.append(make("h3", {}, `${famName[family]} in ${langs[lang].name}`), make("p", { className: "note" }, famText[family]));
      if (cell)
        answer.append(make("p", { className: "note" }, `Rule ${state.text}.${BY_FORM.has(family) || !cell[1].length ? "" : " These are the fixed words in the rule. Some count only in certain positions, and the rule can match other forms too."}`), words(family, cell));
      else answer.append(make("p", { className: state.mark }, `${state.text[0].toUpperCase()}${state.text.slice(1)}.`));
      answer.append(make("p", {},
        make("button", { type: "button", onclick: () => go(lang, "") }, `Everything in ${langs[lang].name}`),
        make("button", { type: "button", onclick: () => go("", family) }, `${famName[family]} in every language`)));
    } else if (lang) {
      const { families: have, missing, unchecked, files, name } = langs[lang], all = groups.flatMap((g) => g.families);
      answer.append(make("h3", {}, name),
        make("p", { className: "note" }, `${Object.keys(have).length} keyword families in this language. Files: ${files.join(" ")}`));
      for (const g of groups) {
        const present = g.families.filter((f) => have[f]);
        if (present.length) answer.append(fold(`${g.title} (${present.length})`,
          make("ul", {}, ...present.map((f) => row(famName[f], () => go(lang, f), f, have[f])))));
      }
      answer.append(
        ...gapList("Not built yet", `${name} has these, and there is no rule for them.`, "gaps",
          all.filter((f) => f in missing).map((f) => gapRow(famName[f], () => go(lang, f), missing[f]))),
        ...gapList("Not yet assessed", "There is no rule, and we have not settled whether there should be.", "",
          all.filter((f) => f in unchecked).map((f) => gapRow(famName[f], () => go(lang, f), unchecked[f]))),
        ...names(`N/A: ${name} does not have these`, all.filter((f) => status(lang, f).mark === "na").map((f) => famName[f])));
    } else if (family) {
      const having = shown.filter((l) => langs[l].families[family]);
      answer.append(make("h3", {}, famName[family]), make("p", { className: "note" }, `${famText[family]} ${having.length === 1 ? "1 language has" : `${having.length} languages have`} a rule for it.`));
      for (const w of waves) {
        const present = w.langs.filter((l) => having.includes(l));
        if (present.length) answer.append(fold(`${w.title} (${present.length})`,
          make("ul", {}, ...present.map((l) => row(langs[l].name, () => go(l, family), family, langs[l].families[family])))));
      }
      answer.append(
        ...gapList("Not built yet", "These languages have it, and there is no rule for it.", "gaps",
          shown.filter((l) => family in langs[l].missing).map((l) => gapRow(langs[l].name, () => go(l, family), langs[l].missing[family]))),
        ...gapList("Not yet assessed", "There is no rule, and we have not settled whether there should be.", "",
          shown.filter((l) => family in langs[l].unchecked).map((l) => gapRow(langs[l].name, () => go(l, family), langs[l].unchecked[family]))),
        ...names("N/A: these languages do not have it", shown.filter((l) => status(l, family).mark === "na").map((l) => langs[l].name)));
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
    const band = make("tr", { className: "wave" }, make("th"), ...waves.map((w) => make("th", { colSpan: w.langs.length }, w.title.replace(/ languages$/, ""))));
    const head = make("tr", {}, make("th"), ...shown.map((l) => make("th", {}, make("span", {}, langs[l].name))));
    const rows = groups.flatMap((g) => g.families).map((f) => make("tr", {}, make("th", {}, famName[f]),
      ...shown.map((l) => {
        const square = make("i", { className: status(l, f).mark });
        square.dataset.lang = l; square.dataset.family = f;
        return make("td", {}, square);
      })));
    box.append(make("table", {}, make("thead", {}, band, head), make("tbody", {}, ...rows)));
    box.onpointerover = ({ target: { dataset: d } }) => {
      if (!d.lang) return;
      label.textContent = `${famName[d.family]} in ${langs[d.lang].name}: ${status(d.lang, d.family).text}`;
    };
    box.onclick = ({ target: { dataset: d } }) => d.lang && go(d.lang, d.family);
  });
})();
