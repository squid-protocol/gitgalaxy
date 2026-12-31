"""#12206: the `ui_framework` forms added for Go, PHP, C#, Ruby and Kotlin beyond the blind cases, and their lookalikes."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
from tests.tools.family_planted_runner import run_snippet

# One line per site, then one line per lookalike.
SITES = {
    "go": [
        "win, _ := gtk.WindowNew(gtk.WINDOW_TOPLEVEL)",
        "btn := gtk.NewButton()",
        "gtk.Main()",
        "box.PackEnd(w, true, true, 0)",
        "win.ShowAll()",
        "myWindow.ShowAndRun()",
        'entry.SetPlaceHolder("Name")',
        'w := a.NewWindow("Hello")',
        "w.SetContent(content)",
        "titleLabel.SetText(name)",
        "material.H6(th, title).Layout(gtx)",
        "layout.Rigid(header),",
        "return layout.Flex{Axis: layout.Vertical}.Layout(gtx, rows...)",
        'giu.Button("Save").OnClick(save),',
    ],
    "php": [
        "Select::make('role')->options($roles),",
        "\\Filament\\Tables\\Columns\\IconColumn::make('active'),",
        "<?= DetailView::widget(['model' => $model]) ?>",
        "$form = ActiveForm::begin();",
        "$box = new \\GtkVBox();",
        "Gtk::main();",
        "$box->pack_start($label);",
        "$window->set_title('Orders');",
        "$builder->add('name', TextType::class);",
        "$form = $this->createForm(OrderType::class, $order);",
        "@include('partials.nav')",
        "@livewire('cart')",
    ],
    "csharp": [
        "btnSave.Enabled = false;",
        'txtName.Text = "";',
        "panelError.Visibility = Visibility.Visible;",
        "OrdersList.ItemsSource = orders;",
        'nameBox.DataBindings.Add("Text", order, "Name");',
        "rptItems.DataBind();",
        "Application.Run(shell);",
        "cmbCountry.DataSource = countries;",
        "lstFiles.Items.Add(path);",
        "treeView.Nodes.Clear();",
        'var save = (Button)FindName("Save");',
        'var box = Page.FindControl("name");',
        "protected override async Task OnInitializedAsync() => await Load();",
    ],
    "ruby": [
        'label = FXLabel.new(frame, "Name")',
        'FXMessageBox.information(self, MBOX_OK, "Done", "Saved")',
        "grid.attach label, 0, 1, 1, 1",
        "title_label.set_text(title)",
        "Gtk.main",
        'turbo_stream.replace "cart", partial: "cart"',
        "<%= f.email_field :email %>",
        "form.submit 'Save'",
    ],
    "kotlin": [
        "val scroll = rememberScrollState()",
        "val nav = rememberNavController()",
        "val total = derivedStateOf { a + b }",
        "val state by viewModel.ui.collectAsState()",
        "parent.removeAllViews()",
        "avatar.setImageResource(R.drawable.user)",
        "titleView.setText(name)",
        "adapter.notifyItemInserted(position)",
        "supportFragmentManager.beginTransaction()",
        "AlertDialog.Builder(context)",
    ],
}
LOOKALIKES = {
    "go": [
        "w := limiter.NewWindow(time.Second)",
        "msg.SetContent(body)",
        "record.SetText(line)",
        "m := material.Lookup(name)",
        "var box gtk.Box",
    ],
    "php": [
        "$hash = Hash::make($password);",
        "$report = Report::make($rows);",
        "$set->add('a', 'b');",
        "$record->set_text($line);",
        "$rows = $cache::widget($key);",
    ],
    "csharp": [
        "message.Text = body;",
        "public Control FindName(string id) => null;",
        "config.DataSource = connectionString;",
        "order.Items.Add(line);",
        "if (btnSave.Enabled == false) return;",
    ],
    "ruby": [
        "rate = FXRate.new(1.1)",
        "f.label = 3",
        "mail.attach(report, 1)",
        "doc.set_text(line)",
        'require "gtk3"',
    ],
    "kotlin": [
        "val cache = rememberedValue()",
        "val x = remembrance.rememberState()",
        "message.setText(body)",
        "db.beginTransaction()",
        "fun rememberFormState(): FormState = FormState()",
    ],
}


def _cases(table):
    return [
        pytest.param(lang, code, id=f"{lang}-{n:02d}") for lang, rows in table.items() for n, code in enumerate(rows)
    ]


def _hits(lang: str, code: str) -> int:
    head = "<?php\n" if lang == "php" else ""
    return run_snippet(lang, "ui_framework", head + code + "\n")


@pytest.mark.parametrize(("lang", "code"), _cases(SITES))
def test_the_form_is_a_site(lang, code):
    assert _hits(lang, code) > 0, code


@pytest.mark.parametrize(("lang", "code"), _cases(LOOKALIKES))
def test_the_lookalike_is_not(lang, code):
    assert _hits(lang, code) == 0, code
