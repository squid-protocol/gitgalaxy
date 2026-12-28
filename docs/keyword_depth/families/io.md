<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `io`

Child issue #12184 (epic #12170). Contract status `stated`; doc `docs/io_rule_contract.md`.

> An operation that moves data between the program and a system outside its own runtime

Owner rulings:

- 2026-12-11 (#8863): closing a file, socket or connection is not io -- it moves no data; it is cleanup's hit.
- 2026-12-27 (#12170): writing text to the console or a diagnostic stream for a developer is debug_prints' site, not io; reading standard input and reading or writing files, sockets and other outside systems stay io.

Group taxonomy: fixed 2026-12-27 by churn worker for #12184.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-27 | first | gemini-4-neon-high | 74/115 (64%) | - | 12316 |

## Cells

| language | wave | level | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|
| abap | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| acs | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V3 | 14 | 0 | 10 | 4 | 2 |
| clist | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| cobol | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| cpp | 1 | V3 | 14 | 0 | 10 | 4 | 5 |
| crystal | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V3 | 13 | 0 | 9 | 4 | 3 |
| css | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| dart | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| db2_sql | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| dockerfile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| easytrieve | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V3 | 13 | 0 | 9 | 4 | 3 |
| groovy | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| haskell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| html | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V3 | 13 | 0 | 9 | 4 | 5 |
| javascript | 1 | V3 | 13 | 0 | 9 | 4 | 4 |
| jcl | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| julia | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V3 | 14 | 0 | 10 | 4 | 6 |
| livecode | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| m4 | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ocaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V3 | 14 | 0 | 10 | 4 | 2 |
| pli | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| postgresql | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V3 | 14 | 0 | 10 | 4 | 3 |
| r | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| rexx | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V3 | 14 | 0 | 9 | 5 | 4 |
| rust | 1 | V3 | 13 | 0 | 9 | 4 | 6 |
| scala | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| scheme | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V3 | 14 | 0 | 10 | 4 | 4 |
| tcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| yacc | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| zscript | 3 | V1 | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| buffer | 1 | 1 | 2 | 2 | 2 | 1 | 1 | 1 | 1 | 1 | 2 | 1 |
| cleanup | 2 | 2 | 1 | 1 | 1 | 1 | 2 | 2 | 1 | 2 | . | 2 |
| database | . | . | 2 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | . |
| declaration | 1 | . | 1 | 1 | 1 | 1 | . | . | 1 | . | 1 | . |
| descriptor | 2 | . | . | . | . | . | . | . | . | . | . | . |
| file | 5 | 7 | 3 | 3 | 3 | 3 | 3 | 6 | 3 | 5 | 3 | 6 |
| filesystem | . | 1 | . | . | . | . | 1 | . | . | . | . | 1 |
| http | 1 | . | 1 | 2 | 2 | 3 | 2 | 1 | 3 | 1 | 1 | 2 |
| import | . | . | . | . | . | 1 | . | . | 1 | . | 1 | . |
| path | . | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| process | . | . | . | . | . | . | . | . | . | 1 | . | . |
| socket | 2 | 2 | 2 | 1 | 1 | 2 | 1 | 2 | 1 | 2 | 2 | 1 |
| stream | . | . | 1 | 2 | 2 | . | 2 | . | 2 | . | 2 | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-io-first-01` | first | file | fopen file open | counted |
| `c-io-first-02` | first | file | fread binary read | counted |
| `c-io-first-03` | first | file | fwrite binary write | counted |
| `c-io-first-04` | first | file | fgets file line read | counted |
| `c-io-first-05` | first | file | fprintf formatted file write | missed |
| `c-io-first-06` | first | descriptor | POSIX read syscall | counted |
| `c-io-first-07` | first | descriptor | POSIX write syscall | counted |
| `c-io-first-08` | first | socket | socket recv call | counted |
| `c-io-first-09` | first | socket | socket send call | counted |
| `c-io-first-10` | first | http | libcurl perform request | missed |
| `c-io-first-11` | first | cleanup | fclose file close | left alone |
| `c-io-first-12` | first | cleanup | POSIX close descriptor | left alone |
| `c-io-first-13` | first | buffer | snprintf memory buffer | left alone |
| `c-io-first-14` | first | declaration | FILE pointer declaration | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-io-first-01` | first | file | ifstream open call | missed |
| `cpp-io-first-02` | first | file | std::getline file read | missed |
| `cpp-io-first-03` | first | file | ifstream read call | missed |
| `cpp-io-first-04` | first | file | ofstream write call | missed |
| `cpp-io-first-05` | first | filesystem | std::filesystem copy_file | counted |
| `cpp-io-first-06` | first | file | std::fopen file open | counted |
| `cpp-io-first-07` | first | file | std::fread binary read | counted |
| `cpp-io-first-08` | first | file | std::fwrite binary write | counted |
| `cpp-io-first-09` | first | socket | Boost.Asio socket write | counted |
| `cpp-io-first-10` | first | socket | Boost.Asio socket read | counted |
| `cpp-io-first-11` | first | cleanup | ofstream close call | left alone |
| `cpp-io-first-12` | first | cleanup | Boost.Asio socket close | left alone |
| `cpp-io-first-13` | first | buffer | std::ostringstream memory buffer | left alone |
| `cpp-io-first-14` | first | path | filesystem path build | false hit |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-io-first-01` | first | file | File.ReadAllText file read | counted |
| `csharp-io-first-02` | first | file | File.WriteAllBytesAsync file write | counted |
| `csharp-io-first-03` | first | file | File.OpenRead file handle open | counted |
| `csharp-io-first-04` | first | stream | FileStream ReadAsync call | counted |
| `csharp-io-first-05` | first | http | HttpClient.GetStringAsync request | counted |
| `csharp-io-first-06` | first | socket | Socket.SendAsync network send | counted |
| `csharp-io-first-07` | first | socket | UdpClient.ReceiveAsync receive | missed |
| `csharp-io-first-08` | first | database | DbCommand ExecuteReaderAsync | missed |
| `csharp-io-first-09` | first | database | Dapper QueryAsync SQL query | missed |
| `csharp-io-first-10` | first | cleanup | FileStream Close call | left alone |
| `csharp-io-first-11` | first | buffer | MemoryStream in-memory write | left alone |
| `csharp-io-first-12` | first | buffer | StringBuilder in-memory append | left alone |
| `csharp-io-first-13` | first | declaration | Path.Combine without IO | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-io-first-01` | first | file | os.ReadFile whole-file read | counted |
| `go-io-first-02` | first | file | os.WriteFile whole-file write | counted |
| `go-io-first-03` | first | file | os.Open file handle open | counted |
| `go-io-first-04` | first | stream | io.ReadAll stream read | counted |
| `go-io-first-05` | first | stream | io.Copy file transfer | counted |
| `go-io-first-06` | first | http | http.Get HTTP request | counted |
| `go-io-first-07` | first | http | http.Client.Do request | missed |
| `go-io-first-08` | first | socket | net.Conn Write call | missed |
| `go-io-first-09` | first | database | database/sql QueryContext | missed |
| `go-io-first-10` | first | cleanup | deferred file close | left alone |
| `go-io-first-11` | first | buffer | bytes.Buffer in-memory write | left alone |
| `go-io-first-12` | first | buffer | strings.Builder in-memory write | left alone |
| `go-io-first-13` | first | declaration | filepath.Join without IO | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-io-first-01` | first | file | Files.readString file read | counted |
| `java-io-first-02` | first | file | Files.writeString file write | counted |
| `java-io-first-03` | first | file | Files.newBufferedReader file open | counted |
| `java-io-first-04` | first | stream | InputStream read call | missed |
| `java-io-first-05` | first | stream | OutputStream write call | missed |
| `java-io-first-06` | first | http | HttpClient.send HTTP request | missed |
| `java-io-first-07` | first | socket | DatagramSocket receive call | missed |
| `java-io-first-08` | first | database | JDBC PreparedStatement executeQuery | counted |
| `java-io-first-09` | first | http | OkHttp Call execute | missed |
| `java-io-first-10` | first | cleanup | JDBC connection close | left alone |
| `java-io-first-11` | first | buffer | StringBuilder in-memory append | left alone |
| `java-io-first-12` | first | buffer | ByteArrayOutputStream in-memory write | left alone |
| `java-io-first-13` | first | declaration | Path construction without IO | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-io-first-01` | first | file | fs.readFileSync file read | counted |
| `javascript-io-first-02` | first | file | fs.promises.writeFile async write | counted |
| `javascript-io-first-03` | first | file | fs.createReadStream file open | counted |
| `javascript-io-first-04` | first | http | fetch HTTP request | counted |
| `javascript-io-first-05` | first | http | Node http.get request | counted |
| `javascript-io-first-06` | first | socket | net.Socket write call | missed |
| `javascript-io-first-07` | first | socket | dgram UDP socket send | missed |
| `javascript-io-first-08` | first | http | axios HTTP get request | counted |
| `javascript-io-first-09` | first | database | pg pool SQL query | missed |
| `javascript-io-first-10` | first | cleanup | file handle close | left alone |
| `javascript-io-first-11` | first | buffer | Buffer in-memory write | left alone |
| `javascript-io-first-12` | first | declaration | URL construction without IO | left alone |
| `javascript-io-first-13` | first | import | CommonJS fs module require | false hit |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-io-first-01` | first | file | Kotlin File readText | counted |
| `kotlin-io-first-02` | first | file | Kotlin File writeText | counted |
| `kotlin-io-first-03` | first | file | NIO Files readAllBytes | counted |
| `kotlin-io-first-04` | first | filesystem | NIO Files copy | counted |
| `kotlin-io-first-05` | first | stream | BufferedReader readLine | missed |
| `kotlin-io-first-06` | first | stream | OutputStream write | missed |
| `kotlin-io-first-07` | first | socket | JDK Socket connect | counted |
| `kotlin-io-first-08` | first | http | JDK HttpClient send | missed |
| `kotlin-io-first-09` | first | database | JDBC executeQuery | missed |
| `kotlin-io-first-10` | first | http | OkHttp call execute | missed |
| `kotlin-io-first-11` | first | cleanup | OutputStream close call | left alone |
| `kotlin-io-first-12` | first | cleanup | Connection close call | left alone |
| `kotlin-io-first-13` | first | buffer | StringBuilder memory append | left alone |
| `kotlin-io-first-14` | first | path | File path instantiation | false hit |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-io-first-01` | first | file | file_get_contents read | counted |
| `php-io-first-02` | first | file | file_put_contents write | counted |
| `php-io-first-03` | first | file | fopen file handle | counted |
| `php-io-first-04` | first | file | fread stream read | counted |
| `php-io-first-05` | first | file | fwrite stream write | counted |
| `php-io-first-06` | first | file | fgetcsv CSV row read | counted |
| `php-io-first-07` | first | http | curl_exec HTTP request | counted |
| `php-io-first-08` | first | socket | socket_recv socket read | missed |
| `php-io-first-09` | first | socket | stream_socket_client connect | counted |
| `php-io-first-10` | first | database | PDO query execution | missed |
| `php-io-first-11` | first | cleanup | fclose file close | left alone |
| `php-io-first-12` | first | cleanup | curl_close handle close | left alone |
| `php-io-first-13` | first | buffer | json_encode memory serialize | left alone |
| `php-io-first-14` | first | path | path string concatenation | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-io-first-01` | first | file | builtin open file handle | counted |
| `python-io-first-02` | first | file | Path.read_text file read | counted |
| `python-io-first-03` | first | file | Path.write_bytes file write | counted |
| `python-io-first-04` | first | stream | file object read call | counted |
| `python-io-first-05` | first | stream | file object write call | counted |
| `python-io-first-06` | first | http | urllib urlopen request | counted |
| `python-io-first-07` | first | socket | socket recv call | missed |
| `python-io-first-08` | first | database | DB-API cursor execute | missed |
| `python-io-first-09` | first | http | requests POST call | counted |
| `python-io-first-10` | first | http | httpx GET call | counted |
| `python-io-first-11` | first | cleanup | file handle close | left alone |
| `python-io-first-12` | first | buffer | StringIO in-memory write | false hit |
| `python-io-first-13` | first | declaration | Path construction without IO | left alone |
| `python-io-first-14` | first | import | socket module import | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-io-first-01` | first | file | File.read full file | counted |
| `ruby-io-first-02` | first | file | File.write full file | counted |
| `ruby-io-first-03` | first | file | File.open handle | counted |
| `ruby-io-first-04` | first | file | IO gets line read | missed |
| `ruby-io-first-05` | first | file | IO write byte write | counted |
| `ruby-io-first-06` | first | socket | TCPSocket open connection | counted |
| `ruby-io-first-07` | first | socket | Socket recv read | missed |
| `ruby-io-first-08` | first | http | Net::HTTP get_response request | counted |
| `ruby-io-first-09` | first | process | Open3 capture3 subprocess | left alone (ruled: io contract C2 (#2841, docs/io_rule_contract.md): executing a command is high_risk_execution's, not io) |
| `ruby-io-first-10` | first | database | PG exec_params query | missed |
| `ruby-io-first-11` | first | cleanup | File close call | left alone |
| `ruby-io-first-12` | first | cleanup | Socket close call | left alone |
| `ruby-io-first-13` | first | buffer | StringIO in-memory write | false hit |
| `ruby-io-first-14` | first | path | File.join path build | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-io-first-01` | first | file | std::fs::read_to_string file read | counted |
| `rust-io-first-02` | first | file | std::fs::write file write | counted |
| `rust-io-first-03` | first | file | File::open handle open | counted |
| `rust-io-first-04` | first | stream | BufRead read_line call | missed |
| `rust-io-first-05` | first | stream | Write::write_all to file | missed |
| `rust-io-first-06` | first | socket | TcpStream read call | missed |
| `rust-io-first-07` | first | socket | UdpSocket send_to call | missed |
| `rust-io-first-08` | first | http | reqwest HTTP get call | counted |
| `rust-io-first-09` | first | database | sqlx query fetch_one | counted |
| `rust-io-first-10` | first | buffer | Cursor in-memory write | false hit |
| `rust-io-first-11` | first | buffer | std::fmt::write to String | left alone |
| `rust-io-first-12` | first | declaration | PathBuf construction without IO | left alone |
| `rust-io-first-13` | first | import | std::fs::File use import | false hit |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-io-first-01` | first | file | Data contentsOf file read | counted |
| `swift-io-first-02` | first | file | Data write file write | counted |
| `swift-io-first-03` | first | file | String contentsOf text read | counted |
| `swift-io-first-04` | first | file | FileHandle open for reading | counted |
| `swift-io-first-05` | first | file | FileHandle read chunk | missed |
| `swift-io-first-06` | first | file | FileHandle write bytes | missed |
| `swift-io-first-07` | first | filesystem | FileManager copyItem | counted |
| `swift-io-first-08` | first | http | URLSession async data fetch | counted |
| `swift-io-first-09` | first | socket | NWConnection socket send | missed |
| `swift-io-first-10` | first | http | Alamofire HTTP request | missed |
| `swift-io-first-11` | first | cleanup | FileHandle close call | left alone |
| `swift-io-first-12` | first | cleanup | InputStream close call | left alone |
| `swift-io-first-13` | first | buffer | Data in-memory append | left alone |
| `swift-io-first-14` | first | path | URL path construction | left alone |

