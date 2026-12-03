# ruff: noqa: S101
"""#8723: every Equivalence E2E job that restores the Maven cache fetches the Spring Boot parent POM, retried, before any
test runs, so a throttled Central cannot fail a whole shard past the in-test -U retry (#8375)."""

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "equivalence-e2e.yml"


def _jobs_restoring_maven() -> dict[str, list[dict]]:
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    return {
        name: job["steps"]
        for name, job in jobs.items()
        if any(s.get("id") == "maven_dependencies" for s in job.get("steps", []))
    }


def test_there_are_maven_cache_jobs():
    assert len(_jobs_restoring_maven()) >= 2


def test_each_maven_cache_job_prefetches_the_parent_pom_with_retry():
    for name, steps in _jobs_restoring_maven().items():
        ids = [s.get("id") for s in steps]
        cache_at = ids.index("maven_dependencies")
        fetch = [
            (i, s)
            for i, s in enumerate(steps)
            if "spring-boot-starter-parent" in s.get("run", "") and "dependency:get" in s["run"]
        ]
        assert len(fetch) == 1, name
        at, step = fetch[0]
        assert at > cache_at, f"{name}: the fetch must follow the cache restore"
        assert "ci_retry.sh" in step["run"], name
        # a cache hit costs no network: the step is skipped on a hit, or (db2, #9696) it fetches only what is absent
        assert "cache-hit != 'true'" in step.get("if", "") or '[ ! -f "$parent" ]' in step["run"], name
        # the version comes from the pin the generated pom uses, not a copy
        assert "SpringBoot().version" in step["run"], name
        # and it runs before the first step that runs tests
        for later in steps[:at]:
            assert "pytest" not in later.get("run", ""), name


def test_the_pin_the_step_reads_exists():
    from gitgalaxy.tools.cobol_to_java.java_target import SpringBoot

    assert SpringBoot().version.count(".") == 2


def test_the_db2_job_prefetches_the_jcc_driver_into_its_own_cache():
    """#9696: the db2 job exact-hit cics-crucible-m2, saved by jobs that never build a Db2 port, so IBM's jcc driver was
    fetched from Central on every run and a 429 failed 8 Db2 tests at once. It now keeps its own key, fetches jcc (only
    when absent, retried) before the tests, and saves under the key it restores."""
    from equivalence_db2 import JCC

    steps = _jobs_restoring_maven()["db2"]
    restore = next(s for s in steps if s.get("id") == "maven_dependencies")
    save = [s for s in steps if "actions/cache/save" in s.get("uses", "") and s["with"]["path"] == "~/.m2/repository"]
    assert restore["with"]["key"].startswith("equivalence-db2-m2-")
    assert [s["with"]["key"] for s in save] == [restore["with"]["key"]]
    fetch = next(s for s in steps if "dependency:get" in s.get("run", ""))
    assert '"-Dartifact=${jcc}"' in fetch["run"] and '[ ! -f "$driver" ]' in fetch["run"]
    assert "tests/tools/equivalence_db2.py" in fetch["run"] and JCC[0] == "com.ibm.db2"  # read from the pin, not a copy


def _all_jobs() -> list[tuple[str, str, list[dict]]]:
    return [
        (path.name, name, job.get("steps", []))
        for path in sorted((ROOT / ".github" / "workflows").glob("*.yml"))
        for name, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items()
    ]


def _maven_restores(steps: list[dict]) -> list[tuple[int, dict]]:
    """The steps that restore the Maven repository: `actions/cache` or `actions/cache/restore` on it."""
    return [
        (i, s)
        for i, s in enumerate(steps)
        if s.get("uses", "").startswith(("actions/cache@", "actions/cache/restore@"))
        and s["with"]["path"] == "~/.m2/repository"
    ]


def _db2_proof_jobs() -> dict[tuple[str, str], list[dict]]:
    """Every job of every workflow that restores the Maven repository and loads the Db2 image: it runs Db2-backed
    proofs, whose Java ports add IBM's jcc driver."""
    return {
        (workflow, name): steps
        for workflow, name, steps in _all_jobs()
        if _maven_restores(steps) and any("db2_image_cache.py load" in s.get("run", "") for s in steps)
    }


def test_the_db2_proof_jobs_are_found():
    assert {
        ("equivalence-e2e.yml", "shard"),
        ("equivalence-e2e.yml", "db2"),
        ("det-sweep.yml", "db2"),
        ("evidence-refresh.yml", "db2-part"),
    } <= set(_db2_proof_jobs())


def test_every_db2_proof_job_prefetches_the_jcc_driver_with_retry():
    """#10034: the e2e shard job exact-hit a cache no Db2 job saves, so cbsa-updacc fetched jcc from Central mid-test and
    a 429 turned main red. #9696 fixed one job; this holds for every job of the class."""
    for key, steps in _db2_proof_jobs().items():
        restore_at = _maven_restores(steps)[0][0]
        fetch = [(i, s) for i, s in enumerate(steps) if '"-Dartifact=${jcc}"' in s.get("run", "")]
        assert len(fetch) == 1, key
        at, step = fetch[0]
        assert at > restore_at, f"{key}: the fetch must follow the cache restore"
        assert "if" not in step, f"{key}: an exact cache hit can still lack jcc"
        run = step["run"]
        assert 'ci_retry.sh 4 15 -- mvn -B -q -U dependency:get "-Dartifact=${jcc}"' in run, key
        assert '[ ! -f "$driver" ]' in run, f"{key}: fetch only what is absent"
        assert "tests/tools/equivalence_db2.py" in run, f"{key}: the version is read from the pin"
        assert "_remote.repositories" in run and "*.lastUpdated" in run, key
        for earlier in steps[:at]:
            assert "pytest" not in earlier.get("run", ""), key


def test_a_db2_proof_job_saves_only_a_maven_cache_that_holds_jcc():
    """#10034: a key shared with a job that never fetches jcc can be saved without it, and an exact hit then never saves
    again. So each Db2 proof job's key is hashed on the jcc pin and no job outside the class saves it."""
    db2 = _db2_proof_jobs()
    keys = {}
    for job, steps in db2.items():
        key = _maven_restores(steps)[0][1]["with"]["key"]
        assert "equivalence_db2.py" in key, job
        keys[job] = key.split("${{")[0]
        saves = [
            s["with"]["key"]
            for s in steps
            if s.get("uses", "").startswith("actions/cache/save@") and s["with"]["path"] == "~/.m2/repository"
        ]
        assert saves in ([], [key]), f"{job}: saves under the key it restores"
    for workflow, name, steps in _all_jobs():
        if (workflow, name) in db2:
            continue
        for s in steps:
            saving = s.get("uses", "").startswith(("actions/cache@", "actions/cache/save@"))
            if saving and s["with"]["path"] == "~/.m2/repository":
                assert s["with"]["key"].split("${{")[0] not in keys.values(), (workflow, name)


def test_the_pin_the_fetch_reads_is_found_by_its_sed():
    import re

    from equivalence_db2 import JCC

    text = (ROOT / "tests" / "tools" / "equivalence_db2.py").read_text(encoding="utf-8")
    assert re.findall(r'^JCC = \("([^"]*)", "([^"]*)", "([^"]*)"\)$', text, re.M) == [JCC]
