"""#12170: forms the core-language practice sets showed missing or wrongly counted, one block per family.

Each entry is (language, snippet, sites): the snippet is read by the real detector inside a small function, and must add exactly
that many sites. A 0 is a lookalike that must count nothing.
"""

import pytest

from tests.extraction.test_keyword_depth import WRAP
from tests.tools.family_planted_runner import run_snippet

UI_FRAMEWORK = [
    ("python", "ok = ttk.Checkbutton(bar, text='On')", 1),
    ("python", "side_panel.pack(side='left')", 1),
    ("python", "title_label.configure(text='Ready')", 1),
    ("python", "layout.addWidget(editor)", 1),
    ("python", "box = QtWidgets.QComboBox(self)", 1),
    ("python", "name = st.selectbox('Name', names)", 1),
    ("python", "return render(request, 'index.html')", 1),
    ("python", "body = mail_template.render(user=user)", 0),
    ("python", "data = struct.pack('<I', size)", 0),
    ("python", "ax.grid(True)", 0),
    ("python", "app.config(debug=True)", 0),
    ("python", "names = st.text(min_size=1)", 0),
    ("javascript", "row.removeAttribute('hidden');", 1),
    ("javascript", "badge.textContent = String(count);", 1),
    ("javascript", "const cells = row.getElementsByTagName('td');", 1),
    ("javascript", "createRoot(node);", 1),
    ("javascript", "$('.menu').hide();", 1),
    ("javascript", "span.setAttribute('http.route', route);", 0),
    ("javascript", "geometry.setAttribute('position', new BufferAttribute(v, 3));", 0),
    ("javascript", "if (a.innerHTML === b) return;", 0),
    ("java", 'JLabel status = new JLabel("Ready");', 1),
    ("java", "nameLabel.setText(name);", 1),
    ("java", "sidePanel.add(tree);", 1),
    ("java", "View row = inflater.inflate(R.layout.row, parent, false);", 1),
    ("java", "int n = inflater.inflate(buffer);", 0),
    ("java", "Label start = new Label();", 0),
    ("java", "message.setText(body);", 0),
    ("java", "names.add(name);", 0),
    ("c", "gtk_widget_show(window);", 1),
    ("c", "ShowWindow(hwnd, SW_SHOW);", 1),
    ("c", "GType t = gtk_label_get_type();", 0),
    ("cpp", "auto *box = new QVBoxLayout(this);", 1),
    ("cpp", "QFileDialog::getOpenFileName(this);", 1),
    ("cpp", "nameLabel->setText(name);", 1),
    ("cpp", "auto *menu = new wxMenu();", 1),
    ("cpp", "builder.addLayout(shader);", 0),
    ("csharp", "var name = new TextBox();", 1),
    ("csharp", "rootPanel.Children.Add(editor);", 1),
    ("csharp", "nameLabel.Text = person.Name;", 1),
    ("csharp", "cache.Invalidate();", 0),
    ("csharp", "message.Text = body;", 0),
    ("go", 'node.Call("setAttribute", "class", "row")', 1),
    ("go", 'entry := widget.NewLabel("Name")', 1),
    ("go", 'handler.Call("process", item)', 0),
    ("rust", "ui.label(text);", 1),
    ("rust", "let name = use_effect(move || {});", 1),
    ("rust", "node.set_text_content(Some(text));", 1),
    ("rust", 'let l = gtk::Button::with_label("Ok");', 1),
    ("rust", "tree.set_child(index, node);", 0),
    ("ruby", "title = TkLabel.new(root)", 1),
    ("ruby", "title.grid(row: 0, column: 1)", 1),
    ("ruby", "button = Gtk::Button.new(label: 'Ok')", 1),
    ("ruby", "content_tag(:div, text)", 1),
    ("ruby", "bytes = [size].pack('N')", 0),
    ("php", "add_menu_page('Reports', 'Reports', 'read', 'reports');", 1),
    ("php", "return $this->render('home.html.twig');", 1),
    ("php", "$html = $this->twig->render($name);", 1),
    ("php", "$text = $reportFormatter->render($report);", 0),
    ("kotlin", "DisposableEffect(id) { onDispose { } }", 1),
    ("kotlin", "titleView.text = title", 1),
    ("kotlin", 'val name = JTextField("x")', 1),
    ("kotlin", "message.text = body", 0),
    ("swift", "let name = UITextField()", 1),
    ("swift", "stack.addArrangedSubview(row)", 1),
    ("swift", "titleLabel.text = title", 1),
    ("swift", "row.frame(width: 40)", 1),
    ("swift", 'let s = name.padding(toLength: 8, withPad: " ", startingAt: 0)', 0),
    ("swift", "message.text = body", 0),
]

REGEX_EXECUTION = [
    ("python", 'ok = names.str.contains("^a")', 1),
    ("python", 'ok = names.str.contains("a.b", regex=False)', 0),
    ("python", 'out = names.str.replace("a", "b")', 0),
    ("java", 'String id = in.findWithinHorizon("[0-9]+", 0);', 1),
    ("c", "int rc = pcre_exec(re, NULL, s, n, 0, 0, ov, 30);", 1),
    ("c", "gchar **parts = g_regex_split(re, s, 0);", 1),
    ("cpp", "std::cregex_iterator it(p, p + n, word);", 1),
    ("cpp", "auto last = std::sregex_iterator();", 0),
    ("cpp", 'RE2 word("[a-z]+");', 1),
    ("csharp", "var parts = _blankRegex.Split(row);", 1),
    ("csharp", "var p = baseRelativePath.Replace(a, b);", 0),
    ("rust", "let set = RegexSet::new(names)?;", 1),
    ("rust", "if WORD_RE.is_match(&word) {}", 1),
    ("rust", "if globs.is_match(&path) {}", 0),
    ("rust", "let parts = store.split(',');", 0),
    ("ruby", "clean = name.gsub(blank, '-')", 1),
    ("ruby", "clean = name.gsub('_', '-')", 0),
    ("ruby", "ok = name.match('a+')", 1),
    ("php", "$hits = preg_grep($pattern, $names);", 1),
    ("php", "$ok = mb_ereg_match('a', $name);", 1),
    ("kotlin", "val hit = wordRegex.find(line)", 1),
    ("kotlin", "val hit = users.find { it.ok }", 0),
    ("kotlin", 'val path = filePattern.replace("#", n)', 0),
    ("swift", "let n = wordRegex.numberOfMatches(in: s, range: r)", 1),
    ("swift", "let word = /[a-z]+/", 1),
    ("swift", 'let parts = row.split(separator: ",")', 0),
]

CASES = {"ui_framework": UI_FRAMEWORK, "regex_execution": REGEX_EXECUTION}


@pytest.mark.parametrize(
    ("family", "lang", "code", "sites"),
    [(family, *case) for family, cases in CASES.items() for case in cases],
)
def test_first_set_gap(family: str, lang: str, code: str, sites: int) -> None:
    head, tail, indent = WRAP[lang]
    body = "\n".join(indent + line for line in code.split("\n"))
    assert run_snippet(lang, family, head + body + tail) - run_snippet(lang, family, head + tail) == sites
