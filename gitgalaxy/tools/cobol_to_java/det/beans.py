"""#10913, proto `beans`: a det service's file stores, task region and ports as Spring beans.

Stores: a translated service builds the `DetCics.Store` of each file it names over the file's repository. Those
`case` arms move into `<Name>FileStores`, a `@Component` that takes the repositories by constructor. It is all or
nothing for a service: an arm that names anything but the repositories, the entity, the key helper, `CS` and the
running task leaves the stores as translated.

Task (slice 2): the service takes `CicsTaskFactory` by constructor. Its facades get the task region from it, and
under proto `ports` it binds each task's `CicsPorts` to the service's adapter. The adapter stays an inner class:
its bodies read the program's storage.

Datasets (slice 3): application.yml carries `gitgalaxy.datasets.names`, each DSN the JCL names mapped to itself, and
`DatasetResolver` reads it through an `@Autowired` setter. A value moves that flat dataset; a generation of a group
with a configured location is refused by name.

SQL, file, DL/I and MQ ports (slices 4 and 5, batch, called and CICS programs): with proto `ports`, the service takes
`PortsFactory` by constructor and binds `SqlPorts` / `FilePorts` / `DliPorts` / `MqPorts` to its own adapter through it.

A text pass over the finished Java. The harness facades (runTask / handleLink / handleTransaction) keep their
signatures.

`beans` and `ports` are the structured style's defaults; GITGALAXY_DET_PROTO=-beans / -ports turns one off. The
project's DatasetResolver and application.yml have no style: they are on unless `-beans`."""

from __future__ import annotations

import json
import re
from pathlib import Path

from gitgalaxy.tools.cobol_to_java.det.ports import FAMILIES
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


_RUN_TASK = "    public void runTask(CicsTask task) {\n"
_REGION = "CicsTask.Region region = CicsTask.region();"
_PORTS_FIELD = "    private final CicsPorts ports = new CicsAdapter();\n"
_TASK_SET = re.compile(r"^( +)this\.task = task;\n", re.M)
_FACTORY = "CicsTaskFactory"

# every port but CICS's (bound per task), as det/ports.Ports.members writes them: (interface, field, adapter)
_DATA_PORTS = tuple((i, field, a) for family, (i, a, field, _) in FAMILIES.items() if family != "cics")
_PORTS_FACTORY = "PortsFactory"

_LOCATION = """    private Environment environment;

    /** application.yml `gitgalaxy.datasets.names`: the location of a dataset, by its DSN. */
    @Autowired
    public void setEnvironment(Environment environment) {
        this.environment = environment;
    }

    private String configured(String dsn) {
        String value = environment == null ? null : environment.getProperty("gitgalaxy.datasets.names[" + dsn + "]");
        return value == null || value.isBlank() ? null : value;
    }

    /** A relative location is under `gitgalaxy.datasets.directory`; an absolute one is taken as it is. */
    private Path located(String dsn) {
        String value = configured(dsn);
        return root.resolve(value == null ? dsn : value);
    }

"""
_VALUE_IMPORT = "import org.springframework.beans.factory.annotation.Value;\n"
# (the resolver text, what replaces it, how often it occurs)
_RESOLVER = (
    (_VALUE_IMPORT, "import org.springframework.beans.factory.annotation.Autowired;\n" + _VALUE_IMPORT, 1),
    (
        "import org.springframework.stereotype.Component;\n",
        "import org.springframework.core.env.Environment;\nimport org.springframework.stereotype.Component;\n",
        1,
    ),
    ("    public DatasetResolver(@Value(", _LOCATION + "    public DatasetResolver(@Value(", 1),
    (
        ": root.resolve(dd.dsn());\n        if (dd.generation() == null) {\n            return base;\n        }\n",
        (
            ": located(dd.dsn());\n        if (dd.generation() == null) {\n            return base;\n        }\n"
            "        if (configured(dd.dsn()) != null) {\n"
            '            throw refused(dd, "is a generation of a group with a configured location "\n'
            '                    + "(gitgalaxy.datasets.names), which is not modelled");\n'
            "        }\n"
        ),
        1,
    ),
    ("numbers(root.resolve(dsn))", "numbers(located(dsn))", 1),
    ("numbers(root.resolve(dd.dsn()))", "numbers(located(dd.dsn()))", 2),
)


def resolver(java: str) -> str:
    """The batch runtime's DatasetResolver reading configured dataset locations; as it is under `-beans`."""
    if not proto("beans", structured=True):  # project generation: no style
        return java
    for old, new, count in _RESOLVER:
        if java.count(old) != count:
            raise ValueError(f"DatasetResolver: expected {count} of {old!r}, found {java.count(old)}")
        java = java.replace(old, new)
    return java


def datasets_yml(yml: str, names: list[str]) -> str:
    """application.yml with `gitgalaxy.datasets.names`; as it is under `-beans` or when no dataset is named.
    Keys are in brackets, so that Spring keeps `$ # @ ( )` and the dots of a DSN."""
    if not proto("beans", structured=True) or not names:
        return yml
    block = "  # Where each dataset is: a path under gitgalaxy.datasets.directory, or an absolute one.\n"
    block += "  datasets:\n    names:\n"
    block += "".join(f"      {json.dumps(f'[{n}]')}: {json.dumps(n)}\n" for n in names)
    top = re.search(r"^gitgalaxy:\n", yml, re.M)
    if top is None:
        return f"{yml}\ngitgalaxy:\n{block}"
    return yml[: top.end()] + block + yml[top.end() :]


def split(java: str, structured: bool = False) -> tuple[str, dict[str, str]]:
    """(the service, {relative path: bean Java}); the text as it is and {} when the switch is off or nothing moves."""
    if not proto("beans", structured):
        return java, {}
    java, stores = _stores(java)
    java, factory = _task(java)
    java, data = _data(java)
    return java, {**stores, **factory, **data}


def _task(java: str) -> tuple[str, dict[str, str]]:
    """The task region and the ports through `CicsTaskFactory`; a service with no anchor for either is as it was."""
    cls = re.search(r"^public class (\w+)\b", java, re.M)
    package = re.search(r"^package ([\w.]+)\.service;", java, re.M)
    task_import = re.search(r"^import [\w.]+\.CicsTask;$", java, re.M)
    if not (cls and package and task_import and _RUN_TASK in java):
        return java, {}
    service = cls.group(1)
    ctor = re.search(rf"^    public {service}\((.*)\) \{{\n", java, re.M)
    task_set = _TASK_SET.search(java, java.index(_RUN_TASK))
    ports = _PORTS_FIELD in java and task_set is not None
    if ctor is None or not (ports or _REGION in java):
        return java, {}

    out = java
    if ports and task_set is not None:
        bind = f"{task_set.group(1)}this.ports = cicsTasks.ports(CicsPorts.class, new CicsAdapter());\n"
        out = out[: task_set.end()] + bind + out[task_set.end() :]
        out = out.replace(_PORTS_FIELD, "    private CicsPorts ports;\n")
    out = out.replace(_REGION, "CicsTask.Region region = cicsTasks.region();")
    ctor = re.search(rf"^    public {service}\((.*)\) \{{\n", out, re.M)
    if ctor is None:
        return java, {}
    params = ", ".join([f"{_FACTORY} cicsTasks", *filter(None, [ctor.group(1)])])
    head = f"    private final {_FACTORY} cicsTasks;\n\n    public {service}({params}) {{\n"
    out = out[: ctor.start()] + head + "        this.cicsTasks = cicsTasks;\n" + out[ctor.end() :]
    return out, {f"service/{_FACTORY}.java": _factory(package.group(1), task_import.group(0))}


def _factory(package: str, task_import: str) -> str:
    """One per project: the same text whichever service asked for it."""
    return f"""// gitgalaxy-det-port: the CICS task region and ports of the services (#10913)
package {package}.service;

{task_import}
import org.springframework.stereotype.Component;

/** What a CICS service takes from the application. Replace this bean to run the programs on another region, or
 *  to wrap their CICS commands. */
@Component
public class {_FACTORY} {{

    /** The region the harness joined or the deployment set, looked up at each call. */
    public CicsTask.Region region() {{
        return CicsTask.region();
    }}

    /** The CICS ports of one task; {{@code adapter}} is the program's own, the commands as translated. */
    public <P> P ports(Class<P> type, P adapter) {{
        return adapter;
    }}
}}
"""


def _data(java: str) -> tuple[str, dict[str, str]]:
    """The SQL, file, DL/I and MQ ports through `PortsFactory`; a service with none, or no anchor, is as it was."""
    cls = re.search(r"^public class (\w+)\b", java, re.M)
    package = re.search(r"^package ([\w.]+)\.service;", java, re.M)
    if not (cls and package):
        return java, {}
    service = cls.group(1)
    out, binds = java, []
    for interface, field, adapter in _DATA_PORTS:
        built = f"    private final {interface} {field} = new {adapter}();\n"
        if built in out:
            out = out.replace(built, f"    private final {interface} {field};\n")
            binds.append(f"        this.{field} = portsFactory.ports({interface}.class, new {adapter}());\n")
    ctor = re.search(rf"^    public {service}\((.*)\) \{{\n", out, re.M)
    if ctor is None or not binds:
        return java, {}
    params = ", ".join([f"{_PORTS_FACTORY} portsFactory", *filter(None, [ctor.group(1)])])
    head = f"    public {service}({params}) {{\n" + "".join(binds)
    out = out[: ctor.start()] + head + out[ctor.end() :]
    return out, {f"service/{_PORTS_FACTORY}.java": _ports_factory(package.group(1))}


def _ports_factory(package: str) -> str:
    """One per project: the same text whichever service asked for it."""
    return f"""// gitgalaxy-det-port: the SQL, file, DL/I and MQ ports of the services (#10913)
package {package}.service;

import org.springframework.stereotype.Component;

/** What a service's SQL, file, DL/I and MQ ports are taken from. Replace this bean to wrap a program's calls. */
@Component
public class {_PORTS_FACTORY} {{

    /** The ports of one program; {{@code adapter}} is the program's own, the calls as translated. */
    public <P> P ports(Class<P> type, P adapter) {{
        return adapter;
    }}
}}
"""


def _stores(java: str) -> tuple[str, dict[str, str]]:
    """The file stores as `<Name>FileStores`; the text as it is and {} when nothing moves."""
    switch = _SWITCH.search(java)
    cls = re.search(r"^public class ((\w+?)(?:Service)?)\b", java, re.M)
    package = re.search(r"^package ([\w.]+)\.service;", java, re.M)
    if not (switch and cls and package):
        return java, {}
    service = cls.group(1)
    bean, arms, on = f"{cls.group(2)}FileStores", switch.group("arms"), switch.group("on")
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
    if ctor is None:
        return java, {}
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
        (
            f"    /** The store of CICS file {{@code {'file' if on != 'n' else 'n'}}}; a write is made through the task"
            " that is running when it happens. */"
        ),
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


def apply_dir(service_dir: Path, structured: bool = False) -> None:
    """`split` over a port's service directory, in place."""
    for path in sorted(service_dir.glob("*.java")):
        java, beans = split(path.read_text(encoding="utf-8"), structured)
        if not beans:
            continue
        path.write_text(java, encoding="utf-8")
        for rel, text in beans.items():
            (service_dir.parent / rel).write_text(text, encoding="utf-8")
