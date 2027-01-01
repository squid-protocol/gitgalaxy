"""Proto `images` (#12850): starting storage in words. The bytes must be the same, whatever they are."""

from __future__ import annotations

import base64
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import plain_images as PI

SAMPLES = [
    b"\x00\x00",
    b" " * 9,
    b" " * 4 + b"0" * 16,
    b"AB" + b"\x00" * 3 + b"12" + b" " * 40 + b'say "hi" \\ ' + b"\xff" * 5 + b"\x0a\x0d7\x007",
    bytes(range(256)),
    b"???/" + b"\\u0041" + b"\x7f\x80\x9f",
]


def _decl(image: bytes, name: str = "IMAGE_s_A") -> str:
    b64 = base64.b64encode(image).decode()
    pieces = ",\n            ".join(f'"{b64[i : i + 400]}"' for i in range(0, len(b64), 400))
    return f'    private static final byte[] {name} = Base64.getDecoder().decode(String.join("",\n            {pieces}));\n'


def test_what_a_reader_sees() -> None:
    java, n = PI.apply("import java.util.Base64;\n" + _decl(SAMPLES[2]) + _decl(SAMPLES[0], "IMAGE_s_B"))
    assert n == 2
    assert java == (
        '    private static final byte[] IMAGE_s_A =\n            (" ".repeat(4) + "0".repeat(16))'
        ".getBytes(java.nio.charset.StandardCharsets.ISO_8859_1);\n"
        "    private static final byte[] IMAGE_s_B = new byte[2];\n"
    )


@pytest.mark.parametrize("image", SAMPLES)
def test_the_expression_reads_back(image: bytes) -> None:
    said = PI.expression(image)
    assert said is not None and PI.value(said) == image


def test_an_image_of_many_parts_stays_base64_with_its_import() -> None:
    image = b"".join(bytes([i % 250 + 1]) * 5 for i in range(PI.MAX_PARTS + 1))
    port = "import java.util.Base64;\n" + _decl(image)
    assert PI.apply(port) == (port, 0)


@pytest.mark.skipif(shutil.which("javac") is None, reason="needs a JDK")
def test_java_builds_the_same_bytes(tmp_path: Path) -> None:
    rng = random.Random(12850)  # noqa: S311 -- test data
    images = [*SAMPLES]
    for _ in range(60):
        images.append(b"".join(bytes([rng.randrange(256)]) * rng.choice((1, 2, 3, 4, 9)) for _ in range(20)))
    fields = "".join(_decl(im, f"IMAGE_s_{i}") for i, im in enumerate(images))
    plain, n = PI.apply(fields)
    assert n == len(images)
    shows = "".join(
        f"        System.out.println(java.util.HexFormat.of().formatHex(IMAGE_s_{i}));\n" for i in range(len(images))
    )
    src = f"public class T {{\n{plain}    public static void main(String[] a) {{\n{shows}    }}\n}}\n"
    (tmp_path / "T.java").write_text(src, encoding="utf-8")
    javac, java = shutil.which("javac"), shutil.which("java")
    assert javac and java
    subprocess.run([javac, "-encoding", "UTF-8", "T.java"], cwd=tmp_path, check=True, timeout=120)  # noqa: S603
    out = subprocess.run(  # noqa: S603
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(tmp_path), "T"],
        capture_output=True, text=True, check=True, timeout=120,
    )  # fmt: skip
    assert out.stdout.split() == [im.hex() for im in images]
