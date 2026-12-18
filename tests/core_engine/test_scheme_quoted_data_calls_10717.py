"""#10717: a quoted list is data, so a name at its head is no call (Scheme `_calls_out_rewrite`)."""

from gitgalaxy.standards.language_standards.languages.scheme import _blank_call_noise


def _called(text: str) -> list[str]:
    from gitgalaxy.standards.language_standards.languages.scheme import DEFINITION

    out = _blank_call_noise(text)
    assert len(out) == len(text)
    return [m.group(1) if m.groups() else m.group(0) for m in DEFINITION["rules"]["calls_out"].finditer(out)]


def test_a_quoted_list_draws_no_call():
    assert "helper" not in " ".join(_called("(define (go)\n  '(helper 1))"))


def test_a_quote_form_and_nested_quote_draw_no_call():
    assert "helper" not in " ".join(_called("(define (go) (quote (helper 1)) ''(helper 2))"))


def test_a_real_call_beside_a_quoted_list_stays():
    assert "helper" in " ".join(_called("(define (go) '(other 1) (helper 2))"))


def test_a_quasiquote_unquote_hole_is_left_alone():
    assert "helper" in " ".join(_called("(define (go) `(a ,(helper 1)))"))


def test_a_quote_character_literal_is_not_a_quote():
    assert "helper" in " ".join(_called("(define (go) (list #\\' (helper 1)))"))


def test_a_syntax_template_is_code_not_a_quote():
    assert "helper" in " ".join(_called("(define (go) #'(lambda (x) (helper x)))"))


def test_an_apostrophe_in_a_comment_or_string_quotes_nothing():
    assert "helper" in " ".join(_called("; don't '(\n(define (go) (display \"it's '(\") (helper 1))"))


def test_a_quote_holding_an_unquote_hole_keeps_its_calls():
    assert "helper" in " ".join(_called("#`[(quote #,(helper alt)) 1]"))
