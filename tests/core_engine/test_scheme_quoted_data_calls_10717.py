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


def test_a_quasiquote_without_a_hole_draws_no_call():
    assert "helper" not in " ".join(_called("(define (go) `(helper 1 2))"))
    assert "helper" not in " ".join(_called("(define (go) (quasiquote (helper 1)))"))


def test_a_quasiquote_keeps_only_its_holes():
    got = " ".join(_called("(define (go) `(skip ,(keep 1) (skip2 ,@(splice 2))))"))
    assert "keep" in got and "splice" in got
    assert "skip" not in got and "skip2" not in got


def test_an_unquote_form_is_a_hole():
    assert "keep" in " ".join(_called("(define (go) (quasiquote (skip (unquote (keep 1)))))"))


def test_a_nested_quasiquote_needs_a_comma_per_level():
    got = " ".join(_called("(define (go) `(a `(b ,(inner 1) ,,(outer 2))))"))
    assert "outer" in got and "inner" not in got


def test_a_vector_quasiquote_and_quoted_vector():
    got = " ".join(_called("(define (go) `#(skip ,(keep 1)) '#(hidden 1))"))
    assert "keep" in got and "skip" not in got and "hidden" not in got


def test_a_comma_in_a_string_or_comment_is_no_hole():
    got = " ".join(_called('(define (go) `("a, (fake 1)" ; ,(fake2 1)\n  (skip 1)))'))
    assert "fake" not in got and "fake2" not in got and "skip" not in got


def test_a_quote_inside_a_hole_is_still_data():
    got = " ".join(_called("(define (go) `(a ,(keep '(hidden 1))))"))
    assert "keep" in got and "hidden" not in got
