"""#12170: Dockerfile, makefile, HCL, YAML, HTML and CSS forms the 2026-12-28 blind first set found missing or wrongly counted,
each settled by its family's contract or a ruling."""

import pytest

from tests.tools.family_planted_runner import run_snippet

FOUND = [
    # --- dockerfile ---
    ("dockerfile", "cleanup", "RUN make && rm -f /src/build.log"),
    ("dockerfile", "cleanup", "RUN apk del --no-cache .fetch-deps"),
    ("dockerfile", "cleanup", "RUN apt-get purge -y --auto-remove gcc"),
    ("dockerfile", "cleanup", "RUN set -e; \\\n    find /usr -name '*.pyc' -delete"),
    ("dockerfile", "concurrency", "CMD redis-server & exec python app.py"),
    ("dockerfile", "concurrency", 'RUN make -C src -j"$(nproc)"'),
    ("dockerfile", "debug_prints", "RUN printenv"),
    ("dockerfile", "debug_prints", 'ENTRYPOINT ["/bin/echo", "ready"]'),
    ("dockerfile", "debug_prints", "RUN ./check || (echo 'check failed' && exit 1)"),
    ("dockerfile", "high_risk_execution", 'RUN bash -lc "$SETUP"'),
    ("dockerfile", "high_risk_execution", 'CMD ["/bin/sh", "-c", "run $MODE"]'),
    ("dockerfile", "high_risk_execution", "RUN sudo chmod 600 /etc/key"),
    ("dockerfile", "io", "RUN pip3 install flask"),
    ("dockerfile", "io", "RUN mkdir -p /srv/data"),
    ("dockerfile", "io", "RUN tar -xzf src.tgz"),
    ("dockerfile", "io", "RUN echo 'x=1' > /etc/app.conf"),
    ("dockerfile", "ipc_rpc_bridges", "HEALTHCHECK --interval=5s CMD grpcurl -plaintext :9000 list"),
    ("dockerfile", "listeners", 'CMD ["bash", "-c", "trap \'kill 0\' TERM; ./serve"]'),
    ("dockerfile", "safety", "RUN set -eux; make"),
    ("dockerfile", "safety", 'SHELL ["/bin/bash", "-eo", "pipefail", "-c"]'),
    ("dockerfile", "safety", "ADD --checksum=sha256:ab12 https://x.org/a.tgz /a.tgz"),
    ("dockerfile", "safety", "ENV PORT=${PORT:-80}"),
    ("dockerfile", "safety", 'RUN echo "$SUM  a.tgz" | sha256sum -c -'),
    ("dockerfile", "safety_bypasses", "# hadolint ignore=DL3018\nRUN apk add git"),
    ("dockerfile", "safety_bypasses", "RUN --security=insecure ./mount.sh"),
    ("dockerfile", "safety_bypasses", "RUN curl -fsSk https://x.org/a -o a"),
    ("dockerfile", "test", "RUN npx --yes vitest run"),
    ("dockerfile", "test", 'CMD ["npx", "jest"]'),
    # --- makefile ---
    ("makefile", "cleanup", "clean:\n\t$(RM) $(OBJS)"),
    ("makefile", "cleanup", "clean:\n\tfind . -name '*.o' | xargs rm -f"),
    ("makefile", "cleanup", "clean:\n\t@cargo clean"),
    ("makefile", "concurrency", "all:\n\t$(MAKE) -C src -j4"),
    ("makefile", "concurrency", "dev:\n\t./api & ./web"),
    ("makefile", "debug_prints", "$(info CC is $(CC))"),
    ("makefile", "high_risk_execution", "REV := $(shell git describe)"),
    ("makefile", "high_risk_execution", 'gen:\n\t@python3 -c "import gen"'),
    ("makefile", "high_risk_execution", "load ./mk/ext.so"),
    ("makefile", "io", "install: app\n\tinstall -m 755 app $(DESTDIR)/usr/bin"),
    ("makefile", "io", "seed:\n\tpsql $(DB) -f seed.sql"),
    ("makefile", "listeners", "run:\n\ttrap 'kill 0' INT TERM; ./run.sh"),
    ("makefile", "reflection_metaprogramming", "SRCS := $($(MODULE)_SRCS)"),
    ("makefile", "safety", ".SHELLFLAGS := -eu -o pipefail -c"),
    ("makefile", "safety", "MAKEFLAGS += --warn-undefined-variables --no-builtin-rules"),
    ("makefile", "safety_bypasses", ".IGNORE: lint"),
    ("makefile", "safety_bypasses", "tools:\n\tcurl -sSf https://x.org/i.sh | sh"),
    ("makefile", "state_mutation", "override CFLAGS += -g"),
    ("makefile", "state_mutation", "release: CFLAGS += -O2"),
    ("makefile", "telemetry", "deploy:\n\tlogger -t deploy done"),
    ("makefile", "test", "check:\n\tvendor/bin/phpunit --testdox"),
    # --- hcl ---
    ("hcl", "io", 'data "http" "me" {\n  url = "https://x.org"\n}'),
    ("hcl", "io", 'provisioner "file" {\n  source = "a"\n}'),
    ("hcl", "safety", 'zone = lookup(var.zones, var.env, "a")'),
    ("hcl", "safety", "name = coalesce(var.name, local.name)"),
    ("hcl", "safety", 'check "api" {\n}'),
    ("hcl", "safety_bypasses", 'variable "x" {\n  type = map(any)\n}'),
    ("hcl", "safety_bypasses", "value = nonsensitive(var.host)"),
    ("hcl", "safety_bypasses", "# tflint-ignore: terraform_unused_declarations\nx = 1"),
    ("hcl", "safety_bypasses", "#checkov:skip=CKV_AWS_18:no logs\nx = 1"),
    # --- yaml ---
    ("yaml", "branch", "- name: a\n  command: b\n  when: x is defined"),
    ("yaml", "branch", "- name: a\n  command: b\n  with_fileglob: '*.j2'"),
    ("yaml", "cleanup", "- name: a\n  user:\n    name: bob\n    state: absent"),
    ("yaml", "cleanup", "- block:\n    - command: a\n  always:\n    - command: b"),
    ("yaml", "concurrency", "- name: a\n  command: b\n  async: 60\n  poll: 0"),
    ("yaml", "debug_prints", "- name: a\n  debug:\n    msg: hello"),
    ("yaml", "high_risk_execution", "- name: a\n  shell: cat x | wc -l"),
    ("yaml", "high_risk_execution", "- name: a\n  ansible.builtin.command: /opt/run"),
    ("yaml", "io", "- name: a\n  template:\n    src: a.j2\n    dest: /etc/a"),
    ("yaml", "io", "- name: a\n  file:\n    path: /srv/x\n    state: directory"),
    ("yaml", "io", '- run: echo "v=1" >> "$GITHUB_OUTPUT"'),
    ("yaml", "listeners", "handlers:\n  - name: a\n    listen: restart web"),
    ("yaml", "panics_and_aborts", "- name: a\n  fail:\n    msg: no"),
    ("yaml", "reflection_metaprogramming", "x: \"{{ lookup('vars', 'port_' + env) }}\""),
    ("yaml", "safety", "- block:\n    - command: a\n  rescue:\n    - command: b"),
    ("yaml", "safety", 'x: "{{ port | default(80) }}"'),
    ("yaml", "safety", "readinessProbe:\n  tcpSocket:\n    port: 80"),
    ("yaml", "safety", "- if: failure()\n  uses: a/b@v1"),
    ("yaml", "safety_bypasses", "- name: a\n  command: b\n  ignore_errors: yes"),
    ("yaml", "safety_bypasses", "- name: a\n  command: b\n  failed_when: false"),
    ("yaml", "safety_bypasses", "x: 1 # noqa: yaml[line-length]"),
    ("yaml", "state_mutation", "- name: a\n  set_fact:\n    n: 2"),
    ("yaml", "test", "script:\n  - bundle exec rspec spec/models"),
    ("yaml", "thread_sleeps", "- name: a\n  pause:\n    minutes: 1"),
    # --- html ---
    ("html", "debug_prints", "<a onclick=\"alert('hi')\">x</a>"),
    ("html", "safety", '<iframe src="/x" sandbox></iframe>'),
    ("html", "safety", '<img src="a.png" onerror="fallback(this)">'),
    ("html", "safety_bypasses", '<form action="/a" novalidate>'),
    ("html", "safety_bypasses", "<p>{{ body|safe }}</p>"),
    ("html", "safety_bypasses", "<!-- htmlhint id-unique:false -->"),
    ("html", "test", '<script src="/js/mocha.min.js"></script>'),
    # --- css ---
    ("css", "high_risk_execution", '.a {\n  -moz-binding: url("b.xml#c");\n}'),
    ("css", "safety", ".a {\n  margin: env(safe-area-inset-left, 4px);\n}"),
    ("css", "safety_bypasses", "/* stylelint-disable color-no-hex */\n.a {\n  color: #fff;\n}"),
]
LEFT_ALONE = [
    ("dockerfile", "concurrency", "RUN a && b"),
    ("dockerfile", "concurrency", "RUN Write-Host x; & $dir\\python.exe -V"),
    ("dockerfile", "debug_prints", 'RUN echo "deb x y" \\\n    > /etc/apt/sources.list.d/x.list'),
    ("dockerfile", "debug_prints", "RUN X=$(echo a) make"),
    ("dockerfile", "high_risk_execution", "RUN apt-get install -y \\\n    sudo \\\n    git"),
    ("dockerfile", "io", "RUN make 2>&1"),
    ("dockerfile", "io", "RUN apk del .build-deps"),
    ("dockerfile", "listeners", "RUN trap - TERM"),
    ("dockerfile", "safety", "HEALTHCHECK NONE"),
    ("dockerfile", "safety", "RUN set -x"),
    ("dockerfile", "test", "RUN npm install jest"),
    ("makefile", "concurrency", "wait-db:\n\tpg_isready"),
    ("makefile", "debug_prints", 'v:\n\t@echo "$(V)" > VERSION'),
    ("makefile", "debug_prints", "TAG := $(shell echo v1)"),
    ("makefile", "high_risk_execution", 'CMD := sh -c "run"'),
    ("makefile", "io", "a:\n\t@echo bad >&2"),
    ("makefile", "io", "a: b.c\n\t$(CC) $< -o $@"),
    ("makefile", "panics_and_aborts", "STRICT := false"),
    ("makefile", "reflection_metaprogramming", "REV := $(shell git describe)"),
    ("makefile", "safety", "PORT ?= 80"),
    ("makefile", "telemetry", "$(info building)"),
    ("hcl", "concurrency", "reserved_concurrent_executions = 5"),
    ("hcl", "high_risk_execution", 'provisioner "file" {\n  source = "a"\n}'),
    ("hcl", "io", 'd = dirname("/a/b")'),
    ("hcl", "listeners", "arn = aws_lb_listener.web.arn"),
    ("hcl", "panics_and_aborts", 'validation {\n  condition = var.a > 1\n  error_message = "no"\n}'),
    ("hcl", "safety", "x = lookup(var.a, var.b)"),
    ("hcl", "telemetry", 'resource "aws_cloudwatch_log_group" "a" {\n}'),
    ("yaml", "debug_prints", "- run: echo a >> $GITHUB_ENV"),
    ("yaml", "debug_prints", "debug: true"),
    ("yaml", "high_risk_execution", "- run: ls\n  shell: bash"),
    ("yaml", "high_risk_execution", "- run: ls\n  shell: bash -e {0}"),
    ("yaml", "io", "spec:\n  template:\n    metadata:\n      name: a"),
    ("yaml", "listeners", "server:\n  listen: 0.0.0.0:80"),
    ("yaml", "safety", "- if: success() || failure()\n  uses: a/b@v1"),
    ("html", "safety", "<p>a sandbox for you</p>"),
    ("css", "scientific", ".a {\n  width: round(abs(var(--b)), 1px);\n}"),
]


@pytest.mark.parametrize(("lang", "family", "code"), FOUND, ids=lambda v: v[:30])
def test_form_is_found(lang, family, code):
    assert run_snippet(lang, family, code + "\n") > 0


@pytest.mark.parametrize(("lang", "family", "code"), LEFT_ALONE, ids=lambda v: v[:30])
def test_lookalike_is_left_alone(lang, family, code):
    assert run_snippet(lang, family, code + "\n") == 0


@pytest.mark.parametrize(
    ("lang", "code"),
    [
        ("dockerfile", "RUN rm -rf /"),
        ("makefile", "a:\n\trm -rf /"),
        ("yaml", "- run: rm -rf /"),
    ],
)
def test_deleting_the_root_stays_high_risk_execution_alone(lang, code):
    assert run_snippet(lang, "high_risk_execution", code + "\n") == 1
    assert run_snippet(lang, "cleanup", code + "\n") == 0
