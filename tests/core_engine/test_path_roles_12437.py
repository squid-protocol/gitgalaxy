"""#12437: one answer to "is this path a test?" and "is it production?", by each ecosystem's convention."""

import pytest

from gitgalaxy.core.path_roles import is_non_production_path, is_test_path


@pytest.mark.parametrize(
    "path",
    [
        # handled before #12437
        "x/tests/a.c",
        "pkg/foo_test.go",
        "pkg/foo_test.py",
        "src/foo_test.rs",
        "test_foo.py",
        "web/app.test.ts",
        "web/app.spec.ts",
        # Gradle source sets
        "okhttp/src/jvmTest/kotlin/okhttp3/Fixtures.kt",
        "lib/src/commonTest/kotlin/Helper.kt",
        "app/src/androidTest/java/Helper.java",
        "app/src/integrationTest/java/Helper.java",
        "app/src/testFixtures/java/Helper.java",
        "app/src/testDebug/java/Helper.java",
        # test modules and projects
        "android-test/src/main/java/Helper.java",
        "okhttp-testing-support/src/main/kotlin/Helper.kt",
        "src/Acme.Orders.Tests/Helper.cs",
        "GhosttyUITests/AppKitExtensions.swift",
        # file names
        "src/main/java/FooTest.java",
        "src/HTTPTest.java",
        "src/FooTests.cs",
        "src/IList.Generic.Tests.cs",
        "src/gc-test.cs",
        "src/foo_test.cc",
        "impeller/buffer_view_unittests.cc",
        "lib/foo_spec.rb",
        "app\\src\\jvmTest\\Foo.kt",
    ],
)
def test_test_paths_are_not_production(path):
    assert is_test_path(path)
    assert is_non_production_path(path)


@pytest.mark.parametrize(
    "path",
    [
        "latest/api.c",
        "src/latest/Api.java",
        "src/contest.c",
        "src/Attest.java",
        "src/Contest.kt",
        "src/main/java/com/acme/speedTest/Runner.java",
        "features/ab-test/assign.ts",
        "features/ab_testing/assign.py",
        "pkg/pod_spec.go",
        "jobs/job_spec.py",
        "src/TypeSpec.kt",
        "src/protest/march.py",
        "attestation/verify.go",
        "main.c",
        "",
    ],
)
def test_look_alike_names_stay_production(path):
    assert not is_test_path(path)
    assert not is_non_production_path(path)


@pytest.mark.parametrize("path", ["examples/a.py", "docs/conf.py", "benchmarks/run.go", "a/mocks/b.ts", "src/bench.rs"])
def test_examples_and_benchmarks_are_neither_production_nor_tests(path):
    assert is_non_production_path(path)
    assert not is_test_path(path)
