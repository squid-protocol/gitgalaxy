"""#10913, proto `beans`: a CICS det service's VSAM file stores as a Spring bean of their own.

A translated service builds the `DetCics.Store` of each file it names over the file's repository. This pass moves those
`case` arms into `<Name>FileStores`, a `@Component` that takes the repositories by constructor; the service takes the
bean by constructor and keeps what is the program's own (the undefined-file check, the per-service cache, the template
instance claim). The harness facades (runTask / handleLink / handleTransaction) are unchanged.

A text pass over the finished Java. It is all or nothing for a service: an arm that names anything but the
repositories, the entity, the key helper, `CS` and the running task leaves the service as translated."""

from __future__ import annotations

import re
from pathlib import Path

from gitgalaxy.tools.cobol_to_java.det.program import proto

_SWITCH = re.compile(
    r"(?P<head>        return \(DetCics\.Store<E>\) stores\.computeIfAbsent\(name, n -> )"
    r"switch \((?P<on>n|fileKey\(n\))\) \{\n"
    r"(?P<arms>(?:            case .*\n)+)"
    r'            default -> throw new Hole\("CICS file " \+ n \+ ": no store in the generated project"\);\n'
    r"        \}\);\n"
)
_HELPER = re.compile(r"    private static [\w.]+ (id_\w+)\(byte\[\] rec\) \{\n(?:        .*\n)+    \}\n\n?")
_REPO_FIELD = re.compile(r"^    private final (\w+Repository) (\w+);\n", re.M)
_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
# a name the arms read: not a member (`.x`, `::x`) and not inside a literal
_NAME = re.compile(r"(?<![\w.:])[A-Za-z_]\w*")
# what an arm may name besides its repositories, entities and key helpers: lambda variables and the runtime's statics
_OWN = {"case", "new", "var", "return", "e", "b", "r", "p", "n", "rec", "CS", "task", "DetCics", "CicsTask"}


def _word(name: str, text: str) -> bool:
    return re.search(rf"(?<![\w]){re.escape(name)}(?![\w])", text) is not None


def _self_contained(arms: str, repos: set[str], helpers: set[str]) -> bool:
    """True when the arms read nothing of the program's own state; the task only to write through it."""
    code = _STRING.sub('""', arms)
    entities = set(re.findall(r"new DetCics\.Store<(\w+)>", code))
    if len(re.findall(r"(?<![\w.])task\b", code)) != code.count("task.write("):
        return False
    return set(_NAME.findall(code)) <= _OWN | repos | helpers | entities


def split(java: str) -> tuple[str, dict[str, str]]:
    """(the service, {relative path: bean Java}); the text as it is and {} when the switch is off or nothing moves."""
    if not proto("beans"):
        return java, {}
    switch = _SWITCH.search(java)
    cls = re.search(r"^public class (\w+?)(?:Service)?\b", java, re.M)
    package = re.search(r"^package ([\w.]+)\.service;", java, re.M)
    if not (switch and cls and package):
        return java, {}
    service = re.search(r"^public class (\w+)", java, re.M).group(1)  # type: ignore[union-attr]
    bean, arms, on = f"{cls.group(1)}FileStores", switch.group("arms"), switch.group("on")
    fields = {name: kind for kind, name in _REPO_FIELD.findall(java)}
    helpers = {m.group(1): m.group(0) for m in _HELPER.finditer(java) if _word(m.group(1), arms)}
    repos = {name for name in fields if _word(name, _STRING.sub('""', arms))}
    ctor = re.search(rf"^    public {service}\((.*)\) \{{\n", java, re.M)
    if ctor is None or not _self_contained(arms, repos, set(helpers)):
        return java, {}

    args = f"{on}, n, () -> task" if on != "n" else "n, () -> task"
    out = java[: switch.start()] + f"{switch.group('head')}fileStores.open({args}));\n" + java[switch.end() :]
    for name, text in helpers.items():
        if len(re.findall(rf"\b{name}\(", out)) == 1:  # only its own declaration is left
            out = out.replace(text, "")

    # the service's constructor: takes the bean, and drops a repository nothing else in the service reads
    ctor = re.search(rf"^    public {service}\((.*)\) \{{\n", out, re.M)
    assert ctor is not None
    params = [f"{bean} fileStores", *ctor.group(1).split(", ")]
    head = f"    private final {bean} fileStores;\n"
    out = out[: ctor.start()] + head + "\n" + out[ctor.start() :]
    for name in sorted(repos):
        kind = fields[name]
        rest = out.replace(f"    private final {kind} {name};\n", "").replace(f"        this.{name} = {name};\n", "")
        rest = rest.replace(f"{kind} {name}, ", "").replace(f", {kind} {name})", ")")
        if _word(name, rest):
            continue
        out = rest
        params = [p for p in params if p != f"{kind} {name}"]
        imported = re.search(rf"^import [\w.]+\.{kind};\n", out, re.M)
        if imported and not _word(kind, out.replace(imported.group(0), "")):
            out = out.replace(imported.group(0), "")
    out = re.sub(
        rf"^    public {service}\(.*\) \{{\n",
        lambda _: f"    public {service}({', '.join(params)}) {{\n        this.fileStores = fileStores;\n",
        out,
        count=1,
        flags=re.M,
    )
    component = _component(java, package.group(1), bean, service, arms, on, repos, fields, helpers)
    return out, {f"service/{bean}.java": component}


def _component(
    java: str,
    package: str,
    bean: str,
    service: str,
    arms: str,
    on: str,
    repos: set[str],
    fields: dict[str, str],
    helpers: dict[str, str],
) -> str:
    ordered = [name for name in fields if name in repos]  # the service's own order
    charset = re.search(r"^    private static final Charset CS = .*\n", java, re.M)
    signature = "String file, String n" if on != "n" else "String n"
    body = [
        "@Component",
        f"public class {bean} {{",
        "",
        *([charset.group(0).rstrip("\n"), ""] if charset else []),
        *[f"    private final {fields[r]} {r};" for r in ordered],
        "",
        f"    public {bean}({', '.join(f'{fields[r]} {r}' for r in ordered)}) {{",
        *[f"        this.{r} = {r};" for r in ordered],
        "    }",
        "",
        f"    /** The store of CICS file {{@code {'file' if on != 'n' else 'n'}}}; a write is made through the task that"
        " is running when it happens. */",
        f"    public DetCics.Store<?> open({signature}, Supplier<CicsTask> task) {{",
        f"        return switch ({'file' if on != 'n' else 'n'}) {{",
        arms.replace("task.write(", "task.get().write(").rstrip("\n"),
        '            default -> throw new Hole("CICS file " + n + ": no store in the generated project");',
        "        };",
        "    }",
        *[line for text in helpers.values() for line in ["", *text.rstrip("\n").split("\n")]],
        "}",
    ]
    code = "\n".join(body)
    imports = [
        line
        for line in re.findall(r"^import [\w.]+(?:\.\*)?;$", java, re.M)
        if line.endswith((".entity.vsam.*;", ".repository.vsam.*;")) or _word(line[:-1].rsplit(".", 1)[1], code)
    ]
    imports += ["import java.util.function.Supplier;", "import org.springframework.stereotype.Component;"]
    header = [
        f"// gitgalaxy-det-port: the VSAM file stores of {service} (#10913)",
        f"package {package}.service;",
        "",
        *imports,
        "",
        f"/** The CICS files {service} names, each over its repository. */",
    ]
    return "\n".join(header) + "\n" + code + "\n"


def apply_dir(service_dir: Path) -> None:
    """`split` over a port's service directory, in place."""
    for path in sorted(service_dir.glob("*.java")):
        java, beans = split(path.read_text(encoding="utf-8"))
        if not beans:
            continue
        path.write_text(java, encoding="utf-8")
        for rel, text in beans.items():
            (service_dir.parent / rel).write_text(text, encoding="utf-8")
