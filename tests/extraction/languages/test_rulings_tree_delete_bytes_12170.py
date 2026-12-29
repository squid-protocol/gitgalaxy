"""#12170: two owner rulings of 2026-12-29, through the real pipeline, language by language.

`high_risk_execution`: a recursive tree delete, and setting a setuid or setgid bit, are sites. A delete of one file or of an
empty directory is not; where an option decides (`recursive: true`, `-Recurse`), the call without it is not.
`explicit_casts`: turning text into bytes or bytes into text is a site. An `encode`, `decode` or `bytes` of another codec
(base64, JSON, JWT, a model's tokenizer, an HTTP body) is not.
"""

import pytest

from tests.tools.family_planted_runner import run_snippet

# lang -> (sites, lookalikes)
TREE_AND_SETID: dict[str, tuple[list[str], list[str]]] = {
    "shell": (
        [
            'rm -rf "$work"',
            "rm -r build",
            "rm -f -R build",
            "rm --recursive --force build",
            "sudo /bin/rm -fr /opt/x",
            "aws s3 rm s3://b/p --recursive",
            "chmod u+s bin/tool",
            "chmod -R g+s share",
            "chmod 4755 bin/tool",
            "chmod 02775 share",
            "chmod u=rwxs,g=rx bin/tool",
            "install -o root -m 4755 tool /usr/bin/tool",
        ],
        [
            "rm -f notes.txt",
            "rm notes.txt",
            "rmdir empty",
            "git rm -r --cached vendor",
            "docker run --rm -it img",
            "chmod u-s bin/tool",
            "chmod 0755 bin/tool",
            "chmod 1777 spool",
            "chmod +x run.sh",
            "chmod a+r docs",
            "install -m 0755 tool /usr/bin/tool",
            "ls -R src",
        ],
    ),
    "dockerfile": (
        [
            "RUN rm -rf /var/lib/apt/lists/*",
            "RUN make && rm -r /src",
            "RUN chmod g+s /srv",
            "COPY --chmod=4755 su /bin/su",
        ],
        ["RUN rm -f /etc/motd", "RUN chmod 755 /bin/x", "COPY --chmod=0755 a /b", "RUN docker run --rm x"],
    ),
    "makefile": (
        [
            "clean:\n\trm -r out",
            "clean:\n\t$(RM) -r out",
            "clean:\n\t@rm -fr out",
            "all:\n\tinstall -m 2755 g /usr/bin/g",
        ],
        ["clean:\n\trm -f a.o", "clean:\n\t$(RM) a.o", "all:\n\tinstall -m 755 g /usr/bin/g", "all:\n\tchmod g-s d"],
    ),
    "yaml": (
        [
            "steps:\n  - run: rm -rf dist",
            "steps:\n  - run: |\n      rm -r dist",
            "- file:\n    path: /bin/x\n    mode: '4755'",
            "- file:\n    mode: u+s",
        ],
        ["steps:\n  - run: rm -f a.log", "- file:\n    mode: '0755'", "- file:\n    mode: u+x", "mode: standalone"],
    ),
    "python": (
        [
            "shutil.rmtree(work, ignore_errors=True)",
            "rmtree(work)",
            "fs.rm(path, recursive=True)",
            "os.chmod(p, 0o4755)",
            "os.chmod(p, os.stat(p).st_mode | stat.S_ISUID)",
        ],
        [
            "os.remove(p)",
            "os.rmdir(p)",
            "p.unlink()",
            "fs.rm(path)",
            "fs.rm(path, recursive=False)",
            "os.chmod(p, 0o755)",
            "os.chmod(p, m & ~stat.S_ISUID)",
            "from shutil import rmtree",
        ],
    ),
    "embedded_python": (["shutil.rmtree(d)"], ["os.remove(d)", "os.rmdir(d)"]),
    "ruby": (
        [
            "FileUtils.rm_rf(out)",
            "FileUtils.rm_r out",
            "rm_rf out",
            "FileUtils.remove_dir(out)",
            "File.chmod(04755, f)",
            "FileUtils.chmod 'u+s', f",
        ],
        ["FileUtils.rm(f)", "File.delete(f)", "Dir.rmdir(d)", "File.chmod(0755, f)", "send(:rm_rf, d)"],
    ),
    "crystal": (
        ["FileUtils.rm_rf(out)", "FileUtils.rm_r out", "File.chmod(f, 0o4755)"],
        ["File.delete(f)", "Dir.delete(d)", "File.chmod(f, 0o755)"],
    ),
    "perl": (
        [
            "rmtree($d);",
            "remove_tree $d;",
            "File::Path::remove_tree($d);",
            "path($d)->remove_tree;",
            "chmod 04755, $f;",
            "chmod(02755, $f);",
        ],
        ["unlink $f;", "rmdir $d;", "use File::Path qw(rmtree remove_tree);", "chmod 0755, $f;"],
    ),
    "php": (
        [
            "Storage::deleteDirectory($d);",
            "$disk->deleteDirectory($d);",
            "$wp_filesystem->delete($d, true);",
            "chmod($f, 04755);",
        ],
        ["unlink($f);", "rmdir($d);", "Storage::delete($f);", "$wp_filesystem->delete($f);", "chmod($f, 0755);"],
    ),
    "javascript": (
        [
            "fs.rmSync(d, { recursive: true });",
            "await rm(path.join(a, b), { force: true, recursive: true });",
            "fs.rmdirSync(d, { recursive: true });",
            "await Deno.remove(d, { recursive: true });",
            "rimraf.sync(d);",
            "fse.emptyDirSync(d);",
            "fs.chmodSync(f, 0o4755);",
        ],
        [
            "fs.unlinkSync(f);",
            "fs.rmSync(f);",
            "fs.rmSync(f, { recursive: false });",
            "fs.rmdirSync(d);",
            "fs.mkdirSync(d, { recursive: true });",
            "fs.chmodSync(f, 0o755);",
        ],
    ),
    "typescript": (
        ["await fs.promises.rm(d, { recursive: true, force: true });", "rimrafSync(d);"],
        ["await fs.promises.rm(f);", "await mkdir(d, { recursive: true });"],
    ),
    "go": (
        [
            "defer os.RemoveAll(dir)",
            "err := afs.RemoveAll(dir)",
            "syscall.Chmod(p, 04755)",
            "os.Chmod(p, 0755|os.ModeSetuid)",
        ],
        ["os.Remove(p)", "list.RemoveAll()", "clean := os.RemoveAll", "os.Chmod(p, 0755)"],
    ),
    "rust": (
        ["fs::remove_dir_all(&d)?;", "tokio::fs::remove_dir_all(d).await?;", "let p = Permissions::from_mode(0o4755);"],
        [
            "fs::remove_dir(&d)?;",
            "fs::remove_file(&f)?;",
            "let p = Permissions::from_mode(0o755);",
            "use std::fs::remove_dir_all;",
        ],
    ),
    "java": (
        [
            "FileUtils.deleteDirectory(d);",
            "FileSystemUtils.deleteRecursively(d);",
            "fs.delete(new Path(p), true);",
            "FileUtils.cleanDirectory(d);",
        ],
        ["Files.delete(p);", "f.delete();", "fs.delete(new Path(p), false);", "Files.deleteIfExists(p);"],
    ),
    "kotlin": (["d.deleteRecursively()", "fileSystem.deleteRecursively(p)"], ["f.delete()", "Files.delete(p)"]),
    "groovy": (["d.deleteDir()", "deleteDir()", "FileUtils.deleteDirectory(d)"], ["f.delete()"]),
    "scala": (
        ["FileUtils.deleteDirectory(d)", "Directory(d).deleteRecursively()", "os.remove.all(p)"],
        ["os.remove(p)", "f.delete()"],
    ),
    "csharp": (
        ["Directory.Delete(Path.Combine(a, b), true);", "Directory.Delete(d, recursive: true);", "info.Delete(true);"],
        ["Directory.Delete(d);", "Directory.Delete(d, false);", "File.Delete(f);", "info.Delete();"],
    ),
    "fsharp": (["Directory.Delete(d, true)", "info.Delete(true)"], ["Directory.Delete(d)", "File.Delete(f)"]),
    "powershell": (
        [
            "Remove-Item -Path $d -Recurse -Force",
            "rm -r $d",
            "Remove-Item `\n  $d -Recurse",
            "[IO.Directory]::Delete($d, $true)",
            "chmod u+s $f",
        ],
        [
            "Remove-Item $f -Force",
            "Remove-Item $f -Recurse:$false",
            "Get-ChildItem $d -Recurse",
            "[IO.File]::Delete($f)",
            "chmod +x $f",
        ],
    ),
    "c": (
        ["chmod(path, 04755);", "fchmod(fd, st.st_mode | S_ISUID);"],
        ["chmod(path, 0755);", "fchmod(fd, st.st_mode & ~S_ISUID);", "unlink(path);", "rmdir(path);"],
    ),
    "cpp": (
        [
            "std::filesystem::remove_all(d);",
            "fs::remove_all(d, ec);",
            "QDir(d).removeRecursively();",
            "chmod(p, 02755);",
        ],
        ["std::filesystem::remove(f);", "items.remove_all(x);", "chmod(p, 0644);"],
    ),
    "objective-c": (["chmod(path, 04755);"], ["chmod(path, 0755);"]),
    "swift": (["chmod(path, 0o4755)"], ["chmod(path, 0o755)", "try fm.removeItem(at: url)"]),
    "dart": (
        ["await d.delete(recursive: true);", "d.deleteSync(recursive: true);"],
        ["await f.delete();", "d.deleteSync();", "d.createSync(recursive: true);"],
    ),
    "lua": (
        ["dir.rmtree(d)", 'vim.fn.delete(d, "rf")', "vim.fs.rm(d, { recursive = true })"],
        ["vim.fn.delete(f)", 'vim.fn.delete(d, "d")', "lfs.rmdir(d)"],
    ),
    "r": (
        ["unlink(file.path(a, b), recursive = TRUE)", "fs::dir_delete(d)"],
        ["unlink(f)", "unlink(d, recursive = FALSE)", "list.files(d, recursive = TRUE)"],
    ),
    "julia": (
        ["rm(joinpath(a, b), force=true, recursive=true)", "chmod(p, 0o4755)"],
        ["rm(f)", "rm(f, force=true)", "chmod(p, 0o755, recursive=true)"],
    ),
    "elixir": (
        ["File.rm_rf(d)", "File.rm_rf!(d)", ":file.del_dir_r(d)"],
        ["File.rm(f)", "File.rmdir(d)", "Enum.each(ds, &File.rm_rf/1)"],
    ),
    "erlang": (["f(D) -> file:del_dir_r(D)."], ["f(D) -> file:del_dir(D).", "f(D) -> file:delete(D)."]),
    "haskell": (
        ["f = do\n  removeDirectoryRecursive dir", "f = do\n  removePathForcibly (a </> b)"],
        [
            "f = do\n  removeDirectory dir",
            "f = do\n  removeFile p",
            "import System.Directory (removeDirectoryRecursive, removeFile)",
        ],
    ),
    "ocaml": (["let f d =\n  Fpath.rm_rf d"], ["let f d =\n  Sys.remove d", "let f d =\n  Unix.rmdir d"]),
    "nim": (["removeDir(d)", "removeDir d"], ["removeFile(f)", "createDir(d)"]),
    "tcl": (
        ["file delete -force $d", "file attributes $f -permissions 04755"],
        ["file delete $f", "file attributes $f -permissions 0755", "file copy -force $a $b"],
    ),
    "zig": (
        ["try cwd.deleteTree(d);", "try std.fs.deleteTreeAbsolute(d);"],
        ["try cwd.deleteFile(f);", "try cwd.deleteDir(d);"],
    ),
    "matlab": (["rmdir(d, 's')", "rmdir tmpdir s"], ["rmdir(d)", "delete(f)"]),
    "ada": (
        ["procedure F is\nbegin\n   Ada.Directories.Delete_Tree (D);\nend F;"],
        ["procedure F is\nbegin\n   Ada.Directories.Delete_Directory (D);\n   Delete_File (N);\nend F;"],
    ),
    "scheme": (
        ["(delete-directory/files d)", "(delete-file-recursively d)"],
        ["(delete-file f)", "(delete-directory d)"],
    ),
    "livecode": (["on f\n  revDeleteFolder tDir\nend f"], ["on f\n  delete file tPath\nend f"]),
}

BYTES_AND_TEXT: dict[str, tuple[list[str], list[str]]] = {
    "python": (
        [
            'b = t.encode("latin-1")',
            "b = t.encode()",
            't = b.decode("utf-8", "ignore")',
            't = b.decode(errors="replace")',
            "t = b.decode(encoding)",
            't = codecs.decode(b, "utf-8")',
            "b = os.fsencode(p)",
        ],
        [
            "t = jwt.encode(claims, key)",
            "ids = tokenizer.encode(text)",
            "o = json.JSONDecoder().decode(s)",
            'h = b.encode("hex")',
            "b = base64.b64encode(raw)",
            "x = resp.bytes",
        ],
    ),
    "embedded_python": (["b = t.encode()", "t = b.decode('utf-8')"], ["b = codec.encode(frame)"]),
    "java": (
        [
            "byte[] b = t.getBytes();",
            'byte[] b = t.getBytes("UTF-8");',
            "String t = new String(b, StandardCharsets.UTF_8);",
            "String t = out.toString(StandardCharsets.UTF_8);",
            "ByteBuffer b = UTF_8.encode(t);",
        ],
        [
            'byte[] b = rs.getBytes("photo");',
            "buf.getBytes(0, dst);",
            "byte[] b = Base64.getDecoder().decode(t);",
            'String t = new String("x");',
            "String[] a = new String[3];",
        ],
    ),
    "kotlin": (
        [
            "val b = t.toByteArray(Charsets.UTF_8)",
            "val b = t.encodeToByteArray()",
            "val t = String(b)",
            "val t = b.toString(Charsets.UTF_8)",
        ],
        [
            "val b = stream.toByteArray()",
            "val b = uuid.toByteArray()",
            "val s = Json.encodeToString(x)",
            "val x = Json.decodeFromString(s)",
        ],
    ),
    "scala": (
        ["val b = t.getBytes", "val t = new String(b, UTF_8)"],
        ['val b = row.getBytes("c")', "val j = enc.encode(x)"],
    ),
    "groovy": (
        ["def t = new String(b, 'UTF-8')", "def b = t.getBytes()"],
        ["def b = resp.bytes", "def b = t.decodeBase64()"],
    ),
    "csharp": (
        [
            "var t = Encoding.ASCII.GetString(b);",
            "var b = new UTF8Encoding(false).GetBytes(t);",
            "var b = encoding.GetBytes(t);",
        ],
        [
            "var t = reader.GetString(0);",
            "rng.GetBytes(salt);",
            "var u = WebUtility.UrlEncode(t);",
            "var n = Encoding.UTF8.GetByteCount(t);",
        ],
    ),
    "fsharp": (["let t = Encoding.UTF8.GetString(b)"], ["rng.GetBytes(salt)", "let t = reader.GetString(0)"]),
    "powershell": (
        [
            "$t = [System.Text.Encoding]::ASCII.GetString($b)",
            "$b = [Text.Encoding]::GetEncoding(1252).GetBytes($t)",
            "$b = $enc.GetBytes($t)",
        ],
        ["$rng.GetBytes($salt)", "$t = $reader.GetString(0)"],
    ),
    "javascript": (
        [
            "const t = new TextDecoder('utf-8').decode(b);",
            "const b = encoder.encode(t);",
            "const b = Buffer.from(t, 'utf8');",
            "const b = Buffer.from('abc');",
            "const t = b.toString('utf8');",
        ],
        [
            "const b = Buffer.from(t, 'base64');",
            "const b = Buffer.from(array);",
            "const h = b.toString('hex');",
            "const b = await resp.bytes();",
            "const s = base64.encode(b);",
            "const o = codec.decode(b);",
            "const s = videoEncoder.encode(frame);",
        ],
    ),
    "typescript": (
        ["const t = new TextDecoder().decode(b);", 'const b = Buffer.from(t, "utf-8");'],
        ["const b = Buffer.from(t, 'base64');", "const o = msgpack.decode(b);"],
    ),
    "go": (
        ["b := []byte(t)", "t := string(b)", "t := unsafe.String(p, n)"],
        ["t := base64.StdEncoding.EncodeToString(b)", "err := json.NewDecoder(r).Decode(&v)", "b := buf.Bytes()"],
    ),
    "rust": (
        [
            "let b = t.into_bytes();",
            "let t = str::from_utf8(b)?;",
            "let t = String::from_utf8_lossy(&b);",
            "let s = c.encode_utf8(&mut buf);",
        ],
        ["let b = resp.bytes().await?;", "let t = STANDARD.encode(b);", "let v = hex::decode(t)?;"],
    ),
    "ruby": (
        ["b = t.bytes", "t.each_byte { |x| f(x) }", "t = b.force_encoding('UTF-8')", "a = t.unpack('C*')"],
        [
            "b = resp.bytes",
            "k = SecureRandom.bytes(16)",
            "n = 5.bytes",
            "j = JSON.generate(x)",
            "h = b.unpack('H*')",
            "t = Base64.encode64(b)",
        ],
    ),
    "crystal": (
        ["t = String.new(b)", 'b = t.encode("UTF-8")'],
        ["t = String.new", "b = io.to_slice", "t = Base64.encode(b)"],
    ),
    "php": (
        [
            "$a = unpack('C*', $t);",
            "$t = mb_convert_encoding($b, 'UTF-8', 'ISO-8859-1');",
            "$t = iconv('UTF-8', 'ASCII', $t);",
        ],
        ["$t = base64_encode($b);", "$h = unpack('Nlen', $b);", "$j = json_encode($x);", "$u = urlencode($t);"],
    ),
    "perl": (
        ["my $t = decode('UTF-8', $b);", "my $b = encode_utf8($t);", "utf8::decode($t);", "my @b = unpack('C*', $t);"],
        [
            "my $t = encode_base64($b);",
            "my $j = $json->encode($x);",
            "my $x = decode_json($t);",
            "my ($n) = unpack('N', $b);",
        ],
    ),
    "swift": (
        [
            "let b = Data(t.utf8)",
            "let b = [UInt8](t.utf8)",
            "let c = t.utf8CString",
            "let t = String(data: b, encoding: .utf8)",
        ],
        ["let x = try JSONDecoder().decode(T.self, from: b)", "let s = b.base64EncodedString()"],
    ),
    "objective-c": (
        [
            "NSData *d = [t dataUsingEncoding:NSUTF8StringEncoding];",
            "const char *c = [t UTF8String];",
            "NSString *t = [NSString stringWithUTF8String:c];",
        ],
        ["NSString *t = [d base64EncodedStringWithOptions:0];", "const void *p = [d bytes];"],
    ),
    "c": (
        ["n = MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n);", "r = iconv(cd, &in, &il, &out, &ol);"],
        ["n = base64_encode(dst, src, len);"],
    ),
    "cpp": (
        ["auto b = text.toUtf8();", "auto t = QString::fromUtf8(b);"],
        ["auto t = base64::encode(b);", "auto t = QString::number;"],
    ),
    "dart": (
        ["final t = utf8.decode(b);", "final t = String.fromCharCodes(b);", "final b = t.codeUnits;"],
        ["final t = base64.encode(b);", "final x = json.decode(t);", "final b = resp.bodyBytes;"],
    ),
    "lua": (
        ["local a = { t:byte(1, -1) }", "local t = string.char(table.unpack(a))"],
        ["local n = t:byte(1)", "local j = json.encode(x)"],
    ),
    "r": (
        ["t <- rawToChar(b)", "t <- iconv(t, 'latin1', 'UTF-8')"],
        ["t <- base64enc::base64encode(b)", "j <- toJSON(x)"],
    ),
    "julia": (
        ["b = Vector{UInt8}(t)", "b = transcode(UInt8, t)"],
        ["b = Vector{UInt8}(undef, n)", "t = base64encode(b)"],
    ),
    "elixir": (
        [":unicode.characters_to_binary(t)", "String.to_charlist(t)", ":binary.list_to_bin(l)"],
        ["Base.encode64(b)", "Jason.decode(t)", "@spec to_charlist(atom) :: charlist"],
    ),
    "erlang": (["f(T) -> unicode:characters_to_binary(T)."], ["f(B) -> base64:encode(B)."]),
    "haskell": (
        ["f t = TE.encodeUtf8 t", "f = decodeUtf8 . g", "f = g . encodeUtf8", "f s = BC.pack s"],
        ["import Data.Text.Encoding (encodeUtf8, decodeUtf8)", "f x = Aeson.encode x", "f x = B64.encode x"],
    ),
    "ocaml": (
        ["let b = Bytes.of_string t", "let t = Bytes.to_string b"],
        ["let b = Base64.encode_string t", "let b = Bytes.create 4"],
    ),
    "nim": (["f(t.toOpenArrayByte(0, t.high))"], ["let t = encode(b)"]),
    "tcl": (
        ["set b [encoding convertto utf-8 $t]", "binary scan $t c* l"],
        ["set t [binary encode base64 $b]", "binary scan $b I n"],
    ),
    "matlab": (
        ["b = unicode2native(t, 'UTF-8');", "t = native2unicode(b, 'UTF-8');", "t = char(rawBytes);"],
        ["t = matlab.net.base64encode(b);", "x = jsondecode(t);"],
    ),
    "ada": (
        ["procedure F is\nbegin\n   B := Ada.Strings.UTF_Encoding.Strings.Encode (T);\nend F;"],
        ["procedure F is\nbegin\n   B := Base64.Encode (T);\nend F;"],
    ),
    "scheme": (["(string->utf8 t)", "(bytes->string/utf-8 b)"], ["(base64-encode b)", "(bytes-length b)"]),
    "livecode": (['put textEncode(tText, "UTF-8") into tData'], ["put base64Encode(tData) into tText"]),
    "solidity": (
        ["contract A {\n  function f() public {\n    s = string(b);\n  }\n}"],
        ["contract A {\n  function f() public {\n    s = string.concat(a, b);\n  }\n}"],
    ),
    "postgresql": (
        ["SELECT convert_from(b, 'UTF8') FROM t;", "SELECT convert_to(a, 'UTF8') FROM t;"],
        ["SELECT encode(b, 'base64') FROM t;", "SELECT decode(a, 'hex') FROM t;"],
    ),
    "abap": (["cl_bcs_convert=>string_to_xstring( lv_text )."], ["cl_http_utility=>encode_base64( lv_text )."]),
}


def _flat(table: dict[str, tuple[list[str], list[str]]], family: str, side: int) -> list[tuple[str, str, str]]:
    return [(lang, family, code) for lang, sides in table.items() for code in sides[side]]


@pytest.mark.parametrize(
    "lang,family,code",
    _flat(TREE_AND_SETID, "high_risk_execution", 0) + _flat(BYTES_AND_TEXT, "explicit_casts", 0),
)
def test_the_ruled_form_is_a_site(lang: str, family: str, code: str) -> None:
    assert run_snippet(lang, family, code + "\n") > 0


@pytest.mark.parametrize(
    "lang,family,code",
    _flat(TREE_AND_SETID, "high_risk_execution", 1) + _flat(BYTES_AND_TEXT, "explicit_casts", 1),
)
def test_the_lookalike_is_not(lang: str, family: str, code: str) -> None:
    assert run_snippet(lang, family, code + "\n") == 0


@pytest.mark.parametrize(
    "lang,family,code,sites",
    [
        ("shell", "high_risk_execution", "rm -rf a && rm -rf b", 2),
        ("shell", "high_risk_execution", "rm -rf / ", 1),
        ("python", "explicit_casts", 't = str(x).encode("utf-8").decode("ascii")', 3),
        ("typescript", "explicit_casts", 'const t = b.toString("utf8");', 1),
        (
            "javascript",
            "explicit_casts",
            "const enc = new TextEncoder();\nconst n = Number(x);\nconst b = enc.encode(t);",
            2,
        ),
    ],
)
def test_one_site_is_one_hit(lang: str, family: str, code: str, sites: int) -> None:
    assert run_snippet(lang, family, code + "\n") == sites
