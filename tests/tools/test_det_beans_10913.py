"""#10913, `beans` (det/beans.py): a det service's file stores, CICS task region and ports as beans;
datasets in application.yml; the SQL, file, DL/I and MQ ports."""

import re
from types import SimpleNamespace

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import _RUNTIME, BatchForge
from gitgalaxy.tools.cobol_to_java.det import beans
from gitgalaxy.tools.cobol_to_java.det import ports as ports_mod
from gitgalaxy.tools.cobol_to_java.det.ports import Ports
from gitgalaxy.tools.cobol_to_java.det.program import proto

CUSTOMER = (
    '            case "CUSTOMER" -> new DetCics.Store<Customer>(customerRepository::findAll, e -> e.toRecord(CS), '
    'b -> Customer.fromRecord(b, CS), e -> task.write("CUSTOMER", () -> customerRepository.save(e)), '
    'e -> task.write("CUSTOMER", () -> customerRepository.delete(e)), 0, 16, CS)'
    ".withFindById(rec -> customerRepository.findById(id_Customer(rec))).withLengths(CicsTask.recordLengths("
    '"Customer"));\n'
)
# #7965: a template file, one Store per instance; `n` is the run-time name and the switch is on fileKey(n)
INSTANCE = (
    '            case "ZC@ID@FILE" -> new DetCics.Store<Zc>(() -> zcRepository.findAll().stream().filter(r -> '
    "n.stripTrailing().equals(r.getVsamInstance())).toList(), e -> e.toRecord(CS), b -> Zc.fromRecord(b, CS), "
    'e -> task.write("ZC@ID@FILE", () -> { e.setVsamInstance(n.stripTrailing()); zcRepository.save(e); }), '
    'e -> task.write("ZC@ID@FILE", () -> zcRepository.delete(e)), 0, 16, CS)'
    ".withFindById(rec -> { var p = Zc.fromRecord(rec, CS); p.getId().setVsamInstance(n.stripTrailing()); "
    'return zcRepository.findById(p.getId()); }).withLengths(CicsTask.recordLengths("Zc", n));\n'
)
HELPER = "    private static Long id_Customer(byte[] rec) {\n        Storage s = Storage.of(rec);\n        return 1L;\n    }\n"


def service(arms: str, repos: tuple[str, ...] = ("CustomerRepository",), on: str = "n", extra: str = "") -> str:
    fields = "".join(f"    private final {r} {r[0].lower()}{r[1:]};\n" for r in repos)
    params = ", ".join(f"{r} {r[0].lower()}{r[1:]}" for r in repos)
    assigns = "".join(f"        this.{r[0].lower()}{r[1:]} = {r[0].lower()}{r[1:]};\n" for r in repos)
    imports = "".join(f"import x.repository.vsam.{r};\n" for r in repos)
    return (
        "package x.service;\n\n"
        "import x.cics.CicsTask;\n"
        "import x.cobolrt.cics.DetCics;\n"
        "import x.cobolrt.Hole;\n"
        "import x.cobolrt.Storage;\n"
        "import x.entity.vsam.*;\n"
        f"{imports}"
        "import java.nio.charset.Charset;\n\n"
        "@Service\n"
        "public class InqService extends DetProgram {\n\n"
        '    private static final Charset CS = Charset.forName("IBM037");\n\n'
        f"{HELPER}\n"
        "    private CicsTask task;\n\n"
        "    private <E> DetCics.Store<E> store(String name) {\n"
        "        return (DetCics.Store<E>) stores.computeIfAbsent(name, n -> switch "
        f"({on}) {{\n"
        f"{arms}"
        '            default -> throw new Hole("CICS file " + n + ": no store in the generated project");\n'
        "        });\n"
        "    }\n"
        f"{extra}\n"
        f"{fields}"
        f"    public InqService({params}, MainframeClock clock) {{\n"
        f"{assigns}"
        "        this.clock = clock;\n"
        "    }\n"
        "}\n"
    )


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "ports,beans")


def test_the_switch_off_leaves_the_port_as_translated(monkeypatch):
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "ports,-beans")
    java = service(CUSTOMER)
    assert beans.split(java) == (java, {})


def test_the_store_and_its_key_helper_move_to_the_bean(on):
    java, files = beans.split(service(CUSTOMER))
    bean = files["service/InqFileStores.java"]
    assert "@Component\npublic class InqFileStores {" in bean
    assert "public InqFileStores(CustomerRepository customerRepository)" in bean
    assert "public DetCics.Store<?> open(String n, Supplier<CicsTask> task)" in bean
    assert "private static Long id_Customer" in bean and "private static final Charset CS" in bean
    # the service caches stores across tasks: a write goes through the task running when it happens
    assert bean.count("task.get().write(") == 2 and "task.write(" not in bean
    assert "computeIfAbsent(name, n -> fileStores.open(n, () -> task));" in java
    assert "public InqService(InqFileStores fileStores, MainframeClock clock) {" in java
    assert "this.fileStores = fileStores;" in java
    assert "CustomerRepository" not in java and "id_Customer" not in java


def test_an_instance_store_keeps_the_run_time_name(on):
    java, files = beans.split(service(INSTANCE, ("ZcRepository",), on="fileKey(n)"))
    assert "fileStores.open(fileKey(n), n, () -> task)" in java
    bean = files["service/InqFileStores.java"]
    assert "open(String file, String n, Supplier<CicsTask> task)" in bean and "switch (file)" in bean


def test_a_repository_the_service_still_reads_stays_injected(on):
    use = "    long count() { return customerRepository.count(); }\n"
    java, _ = beans.split(service(CUSTOMER + INSTANCE, ("CustomerRepository", "ZcRepository"), extra=use))
    assert "public InqService(InqFileStores fileStores, CustomerRepository customerRepository, MainframeClock" in java
    assert "this.customerRepository = customerRepository;" in java
    assert "ZcRepository" not in java


@pytest.mark.parametrize("state", ["f12_WS_KEY", "this.limit", "task.sysid()"])
def test_a_store_that_reads_the_programs_state_stays_in_the_service(on, state):
    java = service(CUSTOMER.replace("0, 16, CS)", f"0, {state}, CS)"))
    assert beans.split(java) == (java, {})


def test_a_program_with_no_file_store_is_unchanged(on):
    java = "package x.service;\n\npublic class AService {\n    private <E> DetCics.Store<E> store(String name) { }\n}\n"
    assert beans.split(java) == (java, {})


def test_apply_dir_writes_the_bean_beside_the_service(on, tmp_path):
    (tmp_path / "service").mkdir()
    (tmp_path / "service" / "InqService.java").write_bytes(service(CUSTOMER).encode("utf-8"))
    beans.apply_dir(tmp_path / "service")
    assert sorted(p.name for p in (tmp_path / "service").iterdir()) == ["InqFileStores.java", "InqService.java"]
    assert "fileStores.open(" in (tmp_path / "service" / "InqService.java").read_text(encoding="utf-8")


# -- slice 2: the CICS task region and ports --

FACADE = (
    "    public void {name}(Object request) {{\n"
    "        CicsTask.Region region = CicsTask.region();\n"
    '        CicsTask task = region.linked("INQ", request);\n'
    "    }}\n"
)


def online(ports: bool = True, facades: tuple[str, ...] = ("handleLink",), params: str = "MainframeClock clock",
           arms: str = "") -> str:  # fmt: skip
    """A CICS service as the translator writes it: the adapter field, runTask (nested, as under a profile wrapper)."""
    store = (
        "    private <E> DetCics.Store<E> store(String name) {\n"
        "        return (DetCics.Store<E>) stores.computeIfAbsent(name, n -> switch (n) {\n"
        f"{arms}"
        '            default -> throw new Hole("CICS file " + n + ": no store in the generated project");\n'
        "        });\n"
        "    }\n"
    )
    repo = "    private final CustomerRepository customerRepository;\n" if arms else ""
    return (
        "package x.service;\n\n"
        "import x.cics.CicsTask;\n"
        "import x.repository.vsam.CustomerRepository;\n\n"
        "public class InqService extends DetProgram {\n\n"
        "    private CicsTask task;\n"
        + (HELPER + store if arms else "")
        + ("    private final CicsPorts ports = new CicsAdapter();\n\n" if ports else "")
        + repo
        + f"    public InqService({params}) {{\n"
        + "        this.clock = clock;\n"
        "    }\n\n"
        "    public void runTask(CicsTask task) {\n"
        "        Cobol.run(() -> {\n"
        "            this.task = task;\n"
        "        });\n"
        "    }\n\n" + "".join(FACADE.format(name=f) for f in facades) + "}\n"
    )


def test_the_service_takes_its_region_and_ports_from_the_factory(on):
    java, files = beans.split(online(facades=("handleLink", "handleTransaction")))
    assert "public InqService(CicsTaskFactory cicsTasks, MainframeClock clock) {" in java
    assert "this.cicsTasks = cicsTasks;" in java and "private final CicsTaskFactory cicsTasks;" in java
    assert java.count("cicsTasks.region();") == 2 and "CicsTask.region()" not in java
    assert "    private CicsPorts ports;\n" in java
    bound = (
        "            this.task = task;\n            this.ports = cicsTasks.ports(CicsPorts.class, new CicsAdapter());\n"
    )
    assert bound in java
    factory = files["service/CicsTaskFactory.java"]
    assert "@Component\npublic class CicsTaskFactory {" in factory and "import x.cics.CicsTask;" in factory
    assert "return CicsTask.region();" in factory
    assert "public void runTask(CicsTask task) {" in java and "public void handleLink(Object request) {" in java


def test_without_ports_only_the_region_is_wired(on):
    java, files = beans.split(online(ports=False))
    assert "cicsTasks.region();" in java and "cicsTasks.ports(" not in java
    assert list(files) == ["service/CicsTaskFactory.java"]


def test_a_program_with_no_region_facade_still_gets_its_ports(on):
    java, files = beans.split(online(facades=()))
    assert "cicsTasks.ports(" in java and list(files) == ["service/CicsTaskFactory.java"]


def test_a_constructor_with_no_parameters_takes_the_factory_alone(on):
    java, _ = beans.split(online(params=""))
    assert "public InqService(CicsTaskFactory cicsTasks) {" in java


def test_stores_and_task_are_both_wired(on):
    java, files = beans.split(
        online(arms=CUSTOMER, params="CustomerRepository customerRepository, MainframeClock clock")
    )
    assert "public InqService(CicsTaskFactory cicsTasks, InqFileStores fileStores, MainframeClock clock) {" in java
    assert sorted(files) == ["service/CicsTaskFactory.java", "service/InqFileStores.java"]


def test_a_store_that_stays_does_not_keep_the_task_from_the_factory(on):
    arm = CUSTOMER.replace("0, 16, CS)", "0, f12_WS_KEY, CS)")
    java, files = beans.split(online(arms=arm, params="CustomerRepository customerRepository, MainframeClock clock"))
    assert "f12_WS_KEY" in java and list(files) == ["service/CicsTaskFactory.java"]


@pytest.mark.parametrize(
    "anchor",
    [
        "    public InqService(MainframeClock clock) {\n",
        "import x.cics.CicsTask;\n",
        "    public void runTask(CicsTask task) {\n",
    ],
)
def test_a_service_without_an_anchor_is_as_translated(on, anchor):
    java = online().replace(anchor, "")
    assert beans.split(java) == (java, {})


def test_nothing_to_wire_adds_no_bean(on):
    java = online(ports=False, facades=())
    assert beans.split(java) == (java, {})


def test_apply_dir_writes_one_factory_for_the_project(on, tmp_path):
    (tmp_path / "service").mkdir()
    for name in ("InqService", "UpdService"):
        (tmp_path / "service" / f"{name}.java").write_bytes(online().replace("InqService", name).encode("utf-8"))
    beans.apply_dir(tmp_path / "service")
    assert sorted(p.name for p in (tmp_path / "service").iterdir()) == [
        "CicsTaskFactory.java",
        "InqService.java",
        "UpdService.java",
    ]


# -- slice 3: datasets in application.yml -----------------------------------------------------------------------------

CULTURE = 'server:\n  port: 1\n\ngitgalaxy:\n  # culture\n  culture:\n    zone: "UTC"\n'
DATASETS = ["A.B.CUSTOMER", "A.LIB(MEM1)", "A.$X.#Y.@Z"]


def test_the_datasets_switch_off_leaves_the_resolver_and_yml(monkeypatch):
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-beans")
    assert beans.resolver(_RUNTIME["DatasetResolver"]) == _RUNTIME["DatasetResolver"]
    assert beans.datasets_yml(CULTURE, DATASETS) == CULTURE


@pytest.mark.parametrize("yml", ["server:\n  port: 1\n", CULTURE])
def test_the_datasets_are_listed_under_one_gitgalaxy_key(on, yml):
    yaml = pytest.importorskip("yaml")
    out = yaml.safe_load(beans.datasets_yml(yml, DATASETS))
    assert out["gitgalaxy"]["datasets"]["names"] == {f"[{n}]": n for n in DATASETS}
    assert beans.datasets_yml(yml, DATASETS).count("\ngitgalaxy:\n") == 1
    assert ("culture" in out["gitgalaxy"]) == ("culture" in yml)


def test_no_dataset_leaves_the_yml(on):
    assert beans.datasets_yml(CULTURE, []) == CULTURE


def test_the_real_resolver_reads_the_configured_location(on):
    java = beans.resolver(_RUNTIME["DatasetResolver"])
    assert "public void setEnvironment(Environment environment)" in java
    assert 'public DatasetResolver(@Value("${gitgalaxy.datasets.directory:datasets}") String root)' in java
    assert "root.resolve(dd.dsn())" not in java and "numbers(root.resolve" not in java
    assert "with a configured location" in java


def test_a_resolver_without_an_anchor_is_refused(on):
    with pytest.raises(ValueError, match="DatasetResolver"):
        beans.resolver(_RUNTIME["DatasetResolver"].replace("numbers(root.resolve(dsn))", "numbers(x)"))


def test_only_flat_catalogued_datasets_are_named():
    dsns = ["B.FLAT", "A.FLAT", "&&TEMP", "*.STEP1.DD1", "NULLFILE", "A.GDG", "A.GDG.G0001V00"]
    rows = {dsn: [{"dd": "IN"}] for dsn in dsns} | {"A.LOADLIB": [{"dd": "STEPLIB"}, {"dd": "JOBLIB"}]}
    forge = SimpleNamespace(
        enabled=True, applications=[1], file_runtime_only=False, estate_dds=rows, gdg_bases={"A.GDG"}
    )
    assert BatchForge.dataset_names(forge) == ["A.FLAT", "B.FLAT"]
    forge.applications = []
    assert BatchForge.dataset_names(forge) == []


# -- slices 4 and 5: the SQL, file, DL/I and MQ ports -----------------------------------------------------------------

_BODY = ["        run();"]


def ported(*families: str, params: str = "MainframeClock clock", cics: bool = False) -> str:
    """A service with the port members exactly as det/ports.py writes them."""
    built = Ports()
    if "sql" in families:
        built.sql("EXEC SQL COMMIT END-EXEC", _BODY, 1, "        ")
    if "file" in families:
        built.file("OPEN", "IN-FILE", _BODY, "        ")
    if "dli" in families:
        built.dli("CBLTDLI", "PCB", _BODY, "        ")
    if "mq" in families:
        built.mq("MQOPEN", _BODY, "        ")
    members = "\n".join(built.members())
    if cics:
        return online(params=params).replace(
            "    private final CicsPorts ports", f"{members}\n    private final CicsPorts ports"
        )
    return (
        "package x.service;\n\n"
        "public class InqService extends DetProgram {\n\n"
        f"{members}\n"
        f"    public InqService({params}) {{\n"
        "        this.clock = clock;\n"
        "    }\n"
        "}\n"
    )


_BOUND = {
    "sql": "        this.sqlPorts = portsFactory.ports(SqlPorts.class, new SqlAdapter());\n",
    "file": "        this.filePorts = portsFactory.ports(FilePorts.class, new FileAdapter());\n",
    "dli": "        this.dliPorts = portsFactory.ports(DliPorts.class, new DliAdapter());\n",
    "mq": "        this.mqPorts = portsFactory.ports(MqPorts.class, new MqAdapter());\n",
}


@pytest.mark.parametrize(
    "families", [("sql",), ("file",), ("dli",), ("mq",), ("sql", "file"), ("file", "dli"), tuple(_BOUND)]
)
def test_the_data_ports_come_from_the_factory(on, families):
    java, files = beans.split(ported(*families))
    assert list(files) == ["service/PortsFactory.java"]
    assert "public InqService(PortsFactory portsFactory, MainframeClock clock) {\n" in java
    for family, bound in _BOUND.items():
        assert (bound in java) == (family in families)
    assert not re.search(r"private final \w+Ports \w+ = new", java)
    assert java.count("private final class") == len(families)  # the adapters stay inner classes
    factory = files["service/PortsFactory.java"]
    assert "package x.service;" in factory and "@Component\npublic class PortsFactory {" in factory


def test_a_constructor_with_no_parameters_takes_the_ports_factory_alone(on):
    java, _ = beans.split(ported("file", params=""))
    assert "public InqService(PortsFactory portsFactory) {" in java


@pytest.mark.parametrize("families", [("sql",), ("dli", "mq")])
def test_a_cics_service_takes_both_factories(on, families):
    java, files = beans.split(ported(*families, cics=True))
    assert "public InqService(PortsFactory portsFactory, CicsTaskFactory cicsTasks, MainframeClock clock) {" in java
    assert all(_BOUND[f] in java for f in families)
    assert "cicsTasks.ports(CicsPorts.class, new CicsAdapter());" in java
    assert sorted(files) == ["service/CicsTaskFactory.java", "service/PortsFactory.java"]


@pytest.mark.parametrize("anchor", ["    public InqService(MainframeClock clock) {\n", "package x.service;\n"])
def test_ports_without_an_anchor_are_as_translated(on, anchor):
    java = ported(*_BOUND).replace(anchor, "")
    assert beans.split(java) == (java, {})


@pytest.mark.parametrize("switch", ["", "ports", "-beans"])
def test_beans_off_leaves_the_ports(monkeypatch, switch):
    monkeypatch.setenv("GITGALAXY_DET_PROTO", switch)
    java = ported(*_BOUND)
    assert beans.split(java) == (java, {})


def test_apply_dir_writes_one_ports_factory_for_the_project(on, tmp_path):
    (tmp_path / "service").mkdir()
    for name in ("InqService", "UpdService"):
        (tmp_path / "service" / f"{name}.java").write_bytes(ported("dli").replace("InqService", name).encode("utf-8"))
    beans.apply_dir(tmp_path / "service")
    assert sorted(p.name for p in (tmp_path / "service").iterdir()) == [
        "InqService.java",
        "PortsFactory.java",
        "UpdService.java",
    ]


@pytest.mark.parametrize("switch", ["ports,beans", "ports"])  # (a forged sort step is a dispatch translation)
def test_the_det_sort_services_of_the_batch_forge_are_wired(monkeypatch, switch):
    monkeypatch.setenv("GITGALAXY_DET_PROTO", switch)
    steps = [SimpleNamespace(sort_service=n, sort_java=ported("file").replace("InqService", n)) for n in ("A", "B")]
    forge = SimpleNamespace(package="x", applications=[SimpleNamespace(steps=steps)])
    services = BatchForge._sort_sources(forge)[("base_pkg", "service")]
    if switch == "ports":
        assert services == {st.sort_service: st.sort_java for st in steps}
        return
    assert sorted(services) == ["A", "B", "PortsFactory"]
    assert "public A(PortsFactory portsFactory, MainframeClock clock) {" in services["A"]


# -- promotion: the structured style's default ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("switch", "structured", "beans_on", "ports_on"),
    [
        (None, False, False, False),
        (None, True, True, True),
        ("jumps", True, True, True),
        ("-beans", True, False, True),
        ("-ports", True, True, False),
        ("-beans, -ports", True, False, False),
        ("beans", False, True, False),
        ("beans,-beans", True, False, True),
    ],
)
def test_beans_and_ports_are_the_structured_default(monkeypatch, switch, structured, beans_on, ports_on):
    if switch is None:
        monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    else:
        monkeypatch.setenv("GITGALAXY_DET_PROTO", switch)
    assert proto("beans", structured) is beans_on and proto("ports", structured) is ports_on
    assert (ports_mod.for_program(structured) is not None) is ports_on
    assert proto("variants", structured) is False  # a switch not yet promoted


def _service_kinds():
    """Every kind of det service (CICS, batch, called, forged DFSORT step) x every data port family."""
    for family in _BOUND:
        yield pytest.param(ported(family, cics=True), family, id=f"cics-{family}")
        for kind in ("BatchService", "CalledService", "SortService"):
            yield pytest.param(ported(family).replace("InqService", kind), family, id=f"{kind}-{family}")


@pytest.mark.parametrize(("java", "family"), list(_service_kinds()))
def test_by_default_every_service_kind_and_port_is_wired_when_structured(monkeypatch, java, family):
    monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    out, files = beans.split(java, structured=True)
    assert _BOUND[family] in out and "service/PortsFactory.java" in files
    assert beans.split(java) == (java, {})  # dispatch: as translated
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-beans")
    assert beans.split(java, structured=True) == (java, {})


def test_by_default_a_store_that_reads_program_state_stays(monkeypatch):
    monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    java = service(CUSTOMER.replace("0, 16, CS)", "0, f12_WS_KEY, CS)"))
    assert beans.split(java, structured=True) == (java, {})


def test_apply_dir_follows_the_style(monkeypatch, tmp_path):
    monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    (tmp_path / "service").mkdir()
    path = tmp_path / "service" / "InqService.java"
    path.write_bytes(service(CUSTOMER).encode("utf-8"))
    beans.apply_dir(tmp_path / "service")
    assert path.read_text(encoding="utf-8") == service(CUSTOMER)
    beans.apply_dir(tmp_path / "service", structured=True)
    assert "fileStores.open(" in path.read_text(encoding="utf-8")


def test_a_relocated_dataset_is_read_through_the_configuration_by_default(monkeypatch):
    """PR #11039: every place the resolver locates a flat dataset reads application.yml first, and a generation of a
    relocated group is refused."""
    monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    java = beans.resolver(_RUNTIME["DatasetResolver"])
    assert java.count("located(dd.dsn())") == 3 and "numbers(located(dsn))" in java
    assert 'environment.getProperty("gitgalaxy.datasets.names[" + dsn + "]")' in java
    assert java.index("if (configured(dd.dsn()) != null) {") > java.index("if (dd.generation() == null) {")
    assert '"[A.B.CUSTOMER]": "A.B.CUSTOMER"' in beans.datasets_yml(CULTURE, DATASETS)
