"""#10697: dependency_injection fires on real IoC markers only, not generic words."""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _rule(lang):
    return LANGUAGE_DEFINITIONS[lang]["rules"]["dependency_injection"]


JS_FALSE = [
    "new Promise((resolve) => setTimeout(resolve, 30))",
    "tmpdir.resolve('append-sync2.txt')",
    "const $ = state.doc.resolve(start)",
    "export function resolve(specifier, context, next) {",
    "navigator.serviceWorker.register('/sw.js')",
    "const el = document.getElementById('container')",
]
JS_TRUE = [
    "@Injectable()",
    "constructor(@Inject(TOKEN) private t: T) {}",
    "import { Container } from 'inversify'",
    "const c = new Container()",
    "container.register('db', Db)",
    "appContainer.resolve(Service)",
    "container.bind(T).to(Impl)",
]


@pytest.mark.parametrize("lang", ["javascript", "typescript"])
def test_js_family(lang):
    rule = _rule(lang)
    for text in JS_FALSE:
        assert not rule.search(text), text
    for text in JS_TRUE:
        assert rule.search(text), text


def test_python():
    rule = _rule("python")
    for text in [
        "from collections.abc import Container",
        "isinstance(x, collections.abc.Container)",
        "class MyContainer(Container):",
        "env_betsy.Depends(target, deps)",
    ]:
        assert not rule.search(text), text
    for text in [
        "db: Session = Depends(get_db)",
        "x = fastapi.Depends(get_db)",
        "svc: Svc = Provide[Container.svc]",
        "from dependency_injector import containers",
        "class C(containers.DeclarativeContainer):",
    ]:
        assert rule.search(text), text


def test_c():
    rule = _rule("c")
    for text in [
        "ctx->vtable = &br_eax_vtable;",
        "static const struct clnt_ops clnt_reconnect_ops = {",
        "struct proto_ops *ops;",
    ]:
        assert not rule.search(text), text
    assert rule.search("plugin_register(&p);")


def test_go_qualified_shape_stays():
    rule = _rule("go")
    assert rule.search("wire.Build(NewApp)")
    assert not rule.search("resolve(x)")
