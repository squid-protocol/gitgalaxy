<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `serialization_parsing`

Child issue #12209 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A call that encodes to or decodes from a structured interchange format -- JSON, XML, YAML, CSV, protocol buffers, a marshal or unmarshal -- at its invocation

Owner rulings:

- 2026-12-27 (#12170): libraries counted besides the standard library: Python PyYAML; JavaScript js-yaml and PapaParse; Java Jackson and Gson; Kotlin kotlinx.serialization and Jackson; Go gopkg.in/yaml and google.golang.org/protobuf; Rust serde_json and prost; C# Newtonsoft.Json; C++ nlohmann/json and protobuf; C cJSON and libxml2; Ruby Nokogiri; PHP symfony/yaml; Swift Yams. Platform APIs (Foundation coders, System.Text.Json, System.Xml, javax.xml, Java object streams) are standard library.
- 2026-12-27 (#12170): Java and Kotlin Transformer.transform is not a site: the same call runs XSLT and no pattern can tell the two apart. Known gap, kept as a strict xfail.
- 2026-12-29 (#12170): COBOL STRING and UNSTRING are not sites: they join and split plain text and name no interchange format; STRING and UNSTRING stay state_mutation sites.

Group taxonomy: fixed 2026-12-27 by churn worker for #12209 (edge-case owner rulings still open).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-27 | first | gemini-4-neon-high | 47/124 (37%) | - | #12276 |
| 2026-12-27 | hidden | gemini-4-neon-high | 80/88 (90%) | 39/88 (44%) | 12293 |
| 2026-12-27 | hidden | gemini-4-neon-high | 19/20 (95%) | 6/20 (30%) | - |
| 2026-12-29 | hidden | claude-opus | 10/10 (100%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 62/65 (95%) | 49/65 (75%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 2/2 | 0/4 | 20 | 6 | 14 | 12 | 2 |
| cobol | 2 | V4~ | 10/10 | 0/3 | 28 | 27 | 40 | 15 | 0 |
| cpp | 1 | V4 | 2/2 | 0/4 | 20 | 6 | 14 | 12 | 1 |
| crystal | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| dart | 3 | V4~ | 4/5 | 0/3 | 11 | 8 | 12 | 7 | 1 |
| db2_sql | 2 | V4~ | 7/7 | 0/3 | 14 | 10 | 17 | 7 | 0 |
| dockerfile | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4 | family | - | 14 | 28 | 30 | 12 | 0 |
| groovy | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| haskell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V4~ | 6/6 | 0/3 | 11 | 9 | 13 | 7 | 0 |
| java | 1 | V4 | 6/9 | 0/4 | 14 | 13 | 19 | 8 | 2 |
| javascript | 1 | V4 | 7/7 | 0/4 | 13 | 11 | 16 | 8 | 1 |
| julia | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V4 | 6/6 | 0/4 | 13 | 10 | 15 | 8 | 3 |
| livecode | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V4~ | 8/9 | 0/3 | 14 | 12 | 19 | 7 | 1 |
| ocaml | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 2 |
| pli | 2 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| postgresql | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V4 | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| r | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| rust | 1 | V4 | family | - | 20 | 19 | 23 | 16 | 0 |
| scala | 3 | V4~ | 6/7 | 0/4 | 13 | 11 | 16 | 8 | 1 |
| scheme | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V4 | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| tcl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V4~ | 8/8 | 0/4 | 13 | 12 | 17 | 8 | 0 |
| zig | 3 | V4~ | 4/4 | 0/3 | 11 | 7 | 11 | 7 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| csv | . | . | . | 1 | . | 1 | . | 2 | 2 | 2 | . | . |
| declaration | . | . | . | . | . | . | . | . | . | . | 1 | . |
| decode | 6 | 8 | 6 | 9 | 3 | 5 | 5 | 5 | 6 | 7 | 14 | 7 |
| encode | 6 | 4 | 2 | 5 | 2 | 3 | 3 | 3 | 2 | 4 | 5 | 4 |
| import | . | . | . | . | . | . | . | . | . | 1 | . | . |
| io | 2 | 1 | 1 | 1 | 1 | 1 | 2 | 2 | 1 | 1 | 1 | 1 |
| json | 1 | 1 | 6 | 5 | 2 | 3 | 2 | 2 | 4 | 2 | 2 | 4 |
| literal | . | . | . | . | . | 1 | . | . | . | . | . | . |
| marshal | . | . | . | . | 2 | . | 2 | 2 | . | 2 | . | 2 |
| native_object | . | . | . | 2 | 2 | 2 | 2 | 2 | 1 | 2 | 1 | 2 |
| number | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| plist | . | . | . | . | . | . | . | . | . | . | . | 2 |
| primitive | . | . | 1 | 1 | 1 | 1 | . | . | 1 | . | 1 | . |
| protobuf | . | 1 | . | 1 | . | . | . | . | . | . | . | . |
| schema_binary | 1 | 3 | 1 | 3 | . | 1 | . | . | 1 | . | 4 | . |
| stream | . | . | 1 | 1 | 1 | . | . | . | 1 | . | . | . |
| stream_decode | 5 | 4 | 3 | 4 | 5 | 2 | 2 | 2 | 2 | 1 | 6 | 1 |
| stream_encode | 2 | 1 | 2 | 5 | 2 | . | 1 | 2 | 2 | . | 3 | . |
| string | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| type | . | 1 | . | . | . | . | . | . | . | . | . | 1 |
| xml | 1 | . | 4 | 2 | 5 | 2 | 2 | 2 | 2 | 2 | . | 1 |
| yaml | . | . | . | 1 | . | 1 | . | 2 | 2 | 2 | . | 1 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-serialization_parsing-first-01` | first | decode | cJSON_Parse | counted |
| `c-serialization_parsing-first-02` | first | encode | cJSON_Print | counted |
| `c-serialization_parsing-first-03` | first | decode | sscanf formatted scan | left alone |
| `c-serialization_parsing-first-04` | first | encode | snprintf JSON string | left alone |
| `c-serialization_parsing-first-05` | first | stream_decode | strtok_r tokenization | left alone |
| `c-serialization_parsing-first-06` | first | encode | fwrite plain bytes | left alone |
| `c-serialization_parsing-first-07` | first | decode | cJSON parse from string | counted |
| `c-serialization_parsing-first-08` | first | encode | cJSON print to string | counted |
| `c-serialization_parsing-first-09` | first | stream_decode | jansson load json from file | counted |
| `c-serialization_parsing-first-10` | first | stream_encode | jansson dump json to file | counted |
| `c-serialization_parsing-first-11` | first | decode | libxml2 parse xml memory | counted |
| `c-serialization_parsing-first-12` | first | encode | libxml2 dump xml memory | counted |
| `c-serialization_parsing-first-13` | first | stream_decode | expat parse xml chunk | missed |
| `c-serialization_parsing-first-14` | first | stream_decode | libyaml parse yaml event | counted |
| `c-serialization_parsing-first-15` | first | stream_encode | libyaml emit yaml event | counted |
| `c-serialization_parsing-first-16` | first | schema_binary | nanopb protobuf decode stream | missed |
| `c-serialization_parsing-first-17` | first | decode | sscanf formatted record parse | left alone |
| `c-serialization_parsing-first-18` | first | encode | snprintf formatting json string | left alone |
| `c-serialization_parsing-first-19` | first | stream_decode | fread plain bytes from file | left alone |
| `c-serialization_parsing-first-20` | first | decode | strtok_r splitting comma text | left alone |
| `c-serialization_parsing-holdout-01` | holdout | json | cJSON_Parse JSON decode | counted |
| `c-serialization_parsing-holdout-02` | holdout | xml | libxml2 xmlReadMemory decode | counted |
| `c-serialization_parsing-holdout-03` | holdout | string | snprintf manual JSON string | left alone |
| `c-serialization_parsing-holdout-04` | holdout | number | strtol integer parse | left alone |
| `c-serialization_parsing-holdout-05` | holdout | io | fread plain byte read | left alone |
| `c-serialization_parsing-holdout-06` | holdout | io | fclose stream close | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-serialization_parsing-first-01` | first | decode | nlohmann::json::parse | counted |
| `cpp-serialization_parsing-first-02` | first | schema_binary | protobuf SerializeToString | counted |
| `cpp-serialization_parsing-first-03` | first | stream_decode | std::getline delimiter split | left alone |
| `cpp-serialization_parsing-first-04` | first | decode | std::from_chars integer conversion | left alone |
| `cpp-serialization_parsing-first-05` | first | encode | std::format JSON string | left alone |
| `cpp-serialization_parsing-first-06` | first | decode | std::regex_search extraction | left alone |
| `cpp-serialization_parsing-first-07` | first | decode | nlohmann json parse string | counted |
| `cpp-serialization_parsing-first-08` | first | encode | nlohmann json dump string | counted |
| `cpp-serialization_parsing-first-09` | first | stream_decode | rapidjson parse from stream | counted |
| `cpp-serialization_parsing-first-10` | first | decode | yaml-cpp load from string | counted |
| `cpp-serialization_parsing-first-11` | first | encode | yaml-cpp dump to string | counted |
| `cpp-serialization_parsing-first-12` | first | decode | pugixml load xml string | counted |
| `cpp-serialization_parsing-first-13` | first | stream_encode | pugixml save xml to stream | missed |
| `cpp-serialization_parsing-first-14` | first | schema_binary | protobuf parse from string | counted |
| `cpp-serialization_parsing-first-15` | first | schema_binary | protobuf serialize to string | counted |
| `cpp-serialization_parsing-first-16` | first | stream_decode | protobuf parse from istream | counted |
| `cpp-serialization_parsing-first-17` | first | decode | plain file read of json path | left alone |
| `cpp-serialization_parsing-first-18` | first | encode | std::format json string | left alone |
| `cpp-serialization_parsing-first-19` | first | stream_decode | getline split comma text | left alone |
| `cpp-serialization_parsing-first-20` | first | decode | regex search over xml text | left alone |
| `cpp-serialization_parsing-holdout-01` | holdout | json | nlohmann::json::parse decode | counted |
| `cpp-serialization_parsing-holdout-02` | holdout | protobuf | Protobuf SerializeToString encode | counted |
| `cpp-serialization_parsing-holdout-03` | holdout | string | manual JSON string concatenation | left alone |
| `cpp-serialization_parsing-holdout-04` | holdout | number | std::stoi integer parse | left alone |
| `cpp-serialization_parsing-holdout-05` | holdout | io | ifstream raw byte read | left alone |
| `cpp-serialization_parsing-holdout-06` | holdout | type | local struct named Json | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-serialization_parsing-first-01` | first | decode | JsonSerializer.Deserialize string decode | counted |
| `csharp-serialization_parsing-first-02` | first | encode | JsonSerializer.Serialize string encode | counted |
| `csharp-serialization_parsing-first-03` | first | stream_decode | JsonSerializer.DeserializeAsync stream decode | counted |
| `csharp-serialization_parsing-first-04` | first | stream_encode | JsonSerializer.SerializeAsync stream encode | counted |
| `csharp-serialization_parsing-first-05` | first | decode | JsonDocument.Parse JSON DOM | counted |
| `csharp-serialization_parsing-first-06` | first | decode | XDocument.Parse XML decode | counted |
| `csharp-serialization_parsing-first-07` | first | stream_decode | XmlSerializer.Deserialize stream decode | counted |
| `csharp-serialization_parsing-first-08` | first | stream_encode | XmlSerializer.Serialize stream encode | counted |
| `csharp-serialization_parsing-first-09` | first | decode | Newtonsoft JsonConvert.DeserializeObject | counted |
| `csharp-serialization_parsing-first-10` | first | schema_binary | Protobuf Parser.ParseFrom decode | missed |
| `csharp-serialization_parsing-first-11` | first | stream_decode | plain text file read | left alone |
| `csharp-serialization_parsing-first-12` | first | encode | interpolated JSON string formatting | left alone |
| `csharp-serialization_parsing-first-13` | first | decode | single integer parse | left alone |
| `csharp-serialization_parsing-first-14` | first | decode | comma string split | left alone |
| `csharp-serialization_parsing-holdout-01` | holdout | json | json serializer deserialize | counted |
| `csharp-serialization_parsing-holdout-02` | holdout | json | json serializer serialize | counted |
| `csharp-serialization_parsing-holdout-03` | holdout | json | json document parse | counted |
| `csharp-serialization_parsing-holdout-04` | holdout | json | json node parse | counted |
| `csharp-serialization_parsing-holdout-05` | holdout | xml | linq xdocument parse | counted |
| `csharp-serialization_parsing-holdout-06` | holdout | xml | xmldocument loadxml | counted |
| `csharp-serialization_parsing-holdout-07` | holdout | xml | xmlserializer serialize | counted |
| `csharp-serialization_parsing-holdout-08` | holdout | xml | xmlserializer deserialize | counted |
| `csharp-serialization_parsing-holdout-09` | holdout | json | newtonsoft deserialize object | counted |
| `csharp-serialization_parsing-holdout-10` | holdout | json | newtonsoft serialize object | counted |
| `csharp-serialization_parsing-holdout-11` | holdout | string | interpolated manual json string | left alone |
| `csharp-serialization_parsing-holdout-12` | holdout | primitive | integer tryparse | left alone |
| `csharp-serialization_parsing-holdout-13` | holdout | io | plain file text read | left alone |
| `csharp-serialization_parsing-holdout-14` | holdout | stream | close json stream | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-serialization_parsing-first-01` | first | decode | json.Unmarshal bytes decode | counted |
| `go-serialization_parsing-first-02` | first | encode | json.Marshal bytes encode | counted |
| `go-serialization_parsing-first-03` | first | stream_decode | json.Decoder Decode stream | counted |
| `go-serialization_parsing-first-04` | first | stream_encode | json.Encoder Encode stream | counted |
| `go-serialization_parsing-first-05` | first | decode | xml.Unmarshal bytes decode | counted |
| `go-serialization_parsing-first-06` | first | stream_decode | csv.Reader ReadAll stream | counted |
| `go-serialization_parsing-first-07` | first | stream_encode | csv.Writer WriteAll stream | counted |
| `go-serialization_parsing-first-08` | first | native_object | gob.Decoder Decode stream | counted |
| `go-serialization_parsing-first-09` | first | schema_binary | proto.Unmarshal protobuf decode | counted |
| `go-serialization_parsing-first-10` | first | decode | yaml.Unmarshal YAML decode | counted |
| `go-serialization_parsing-first-11` | first | encode | struct declaration with json tags | left alone |
| `go-serialization_parsing-first-12` | first | stream_decode | plain bytes file read | left alone |
| `go-serialization_parsing-first-13` | first | stream_encode | formatted record output | left alone |
| `go-serialization_parsing-first-14` | first | decode | single integer conversion | left alone |
| `go-serialization_parsing-holdout-01` | holdout | json | json marshal | counted |
| `go-serialization_parsing-holdout-02` | holdout | json | json unmarshal | counted |
| `go-serialization_parsing-holdout-03` | holdout | json | json marshal indent | counted |
| `go-serialization_parsing-holdout-04` | holdout | json | stream decoder decode | counted |
| `go-serialization_parsing-holdout-05` | holdout | json | stream encoder encode | counted |
| `go-serialization_parsing-holdout-06` | holdout | xml | xml marshal | counted |
| `go-serialization_parsing-holdout-07` | holdout | xml | xml unmarshal | counted |
| `go-serialization_parsing-holdout-08` | holdout | csv | csv reader readall | counted |
| `go-serialization_parsing-holdout-09` | holdout | yaml | yaml unmarshal | counted |
| `go-serialization_parsing-holdout-10` | holdout | protobuf | protobuf marshal | counted |
| `go-serialization_parsing-holdout-11` | holdout | string | sprintf manual json | left alone |
| `go-serialization_parsing-holdout-12` | holdout | primitive | strconv atoi parse | left alone |
| `go-serialization_parsing-holdout-13` | holdout | io | plain file byte read | left alone |
| `go-serialization_parsing-holdout-14` | holdout | stream | close response body stream | left alone |
| `go-serialization_parsing-holdout-15` | holdout | decode | json.Unmarshal bytes to struct | counted |
| `go-serialization_parsing-holdout-16` | holdout | encode | json.Marshal struct to bytes | counted |
| `go-serialization_parsing-holdout-17` | holdout | stream_decode | json.Decoder Decode from stream | counted |
| `go-serialization_parsing-holdout-18` | holdout | stream_encode | json.Encoder Encode to stream | counted |
| `go-serialization_parsing-holdout-19` | holdout | decode | xml.Unmarshal bytes to struct | counted |
| `go-serialization_parsing-holdout-20` | holdout | encode | xml.MarshalIndent pretty XML | counted |
| `go-serialization_parsing-holdout-21` | holdout | decode | csv.Reader ReadAll records | counted |
| `go-serialization_parsing-holdout-22` | holdout | native_object | gob.Encoder Encode Go value | counted |
| `go-serialization_parsing-holdout-23` | holdout | decode | yaml.Unmarshal bytes to struct | counted |
| `go-serialization_parsing-holdout-24` | holdout | schema_binary | proto.Marshal protobuf message | counted |
| `go-serialization_parsing-holdout-25` | holdout | stream_encode | json.NewEncoder configured without Encode | left alone |
| `go-serialization_parsing-holdout-26` | holdout | encode | base64.Encoding EncodeToString | left alone |
| `go-serialization_parsing-holdout-27` | holdout | schema_binary | binary.Write fixed binary packing | left alone |
| `go-serialization_parsing-holdout-28` | holdout | decode | struct declaration with json tags | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-serialization_parsing-first-01` | first | stream_decode | DocumentBuilder XML parse | counted |
| `java-serialization_parsing-first-02` | first | stream_encode | Transformer XML serialize | missed |
| `java-serialization_parsing-first-03` | first | stream_decode | SAXParser XML parse | counted |
| `java-serialization_parsing-first-04` | first | native_object | ObjectInputStream readObject | counted |
| `java-serialization_parsing-first-05` | first | native_object | ObjectOutputStream writeObject | counted |
| `java-serialization_parsing-first-06` | first | stream_decode | Properties loadFromXML | counted |
| `java-serialization_parsing-first-07` | first | stream_encode | Properties storeToXML | counted |
| `java-serialization_parsing-first-08` | first | stream_decode | XMLDecoder readObject | counted |
| `java-serialization_parsing-first-09` | first | decode | Jackson ObjectMapper readValue | counted |
| `java-serialization_parsing-first-10` | first | encode | Jackson ObjectMapper writeValueAsString | counted |
| `java-serialization_parsing-first-11` | first | stream_decode | plain text file read | left alone |
| `java-serialization_parsing-first-12` | first | encode | String.format JSON formatting | left alone |
| `java-serialization_parsing-first-13` | first | decode | single number parse | left alone |
| `java-serialization_parsing-first-14` | first | decode | comma string split | left alone |
| `java-serialization_parsing-holdout-01` | holdout | xml | dom xml parse | counted |
| `java-serialization_parsing-holdout-02` | holdout | xml | sax xml parse | counted |
| `java-serialization_parsing-holdout-03` | holdout | xml | xml transformer serialize | missed |
| `java-serialization_parsing-holdout-04` | holdout | xml | properties loadFromXML | counted |
| `java-serialization_parsing-holdout-05` | holdout | xml | properties storeToXML | counted |
| `java-serialization_parsing-holdout-06` | holdout | marshal | object stream deserialize | counted |
| `java-serialization_parsing-holdout-07` | holdout | marshal | object stream serialize | counted |
| `java-serialization_parsing-holdout-08` | holdout | json | jackson readValue | counted |
| `java-serialization_parsing-holdout-09` | holdout | json | jackson writeValueAsString | counted |
| `java-serialization_parsing-holdout-10` | holdout | string | string format manual json | left alone |
| `java-serialization_parsing-holdout-11` | holdout | primitive | integer text parse | left alone |
| `java-serialization_parsing-holdout-12` | holdout | io | plain file string read | left alone |
| `java-serialization_parsing-holdout-13` | holdout | stream | close json reader stream | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-serialization_parsing-first-01` | first | decode | JSON.parse string decode | counted |
| `javascript-serialization_parsing-first-02` | first | encode | JSON.stringify string encode | counted |
| `javascript-serialization_parsing-first-03` | first | stream_decode | Fetch Response.json decode | counted |
| `javascript-serialization_parsing-first-04` | first | decode | DOMParser XML parseFromString | counted |
| `javascript-serialization_parsing-first-05` | first | encode | XMLSerializer serializeToString | counted |
| `javascript-serialization_parsing-first-06` | first | native_object | Node v8.serialize encode | counted |
| `javascript-serialization_parsing-first-07` | first | native_object | Node v8.deserialize decode | counted |
| `javascript-serialization_parsing-first-08` | first | decode | js-yaml load decode | counted |
| `javascript-serialization_parsing-first-09` | first | schema_binary | protobufjs Message.decode | missed |
| `javascript-serialization_parsing-first-10` | first | stream_decode | plain text file read | left alone |
| `javascript-serialization_parsing-first-11` | first | encode | template literal JSON formatting | left alone |
| `javascript-serialization_parsing-first-12` | first | decode | single integer parse | left alone |
| `javascript-serialization_parsing-first-13` | first | decode | comma string split | left alone |
| `javascript-serialization_parsing-holdout-01` | holdout | json | json string parse | counted |
| `javascript-serialization_parsing-holdout-02` | holdout | json | json string serialize | counted |
| `javascript-serialization_parsing-holdout-03` | holdout | json | fetch response json decode | counted |
| `javascript-serialization_parsing-holdout-04` | holdout | xml | dom parser xml decode | counted |
| `javascript-serialization_parsing-holdout-05` | holdout | xml | xml serializer encode | counted |
| `javascript-serialization_parsing-holdout-06` | holdout | yaml | js-yaml load | counted |
| `javascript-serialization_parsing-holdout-07` | holdout | csv | papaparse csv parse | counted |
| `javascript-serialization_parsing-holdout-08` | holdout | string | template literal manual json | left alone |
| `javascript-serialization_parsing-holdout-09` | holdout | primitive | integer text parse | left alone |
| `javascript-serialization_parsing-holdout-10` | holdout | io | plain file text read | left alone |
| `javascript-serialization_parsing-holdout-11` | holdout | literal | object literal with mime strings | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-serialization_parsing-first-01` | first | decode | Json.decodeFromString | counted |
| `kotlin-serialization_parsing-first-02` | first | encode | Json.encodeToString | counted |
| `kotlin-serialization_parsing-first-03` | first | decode | DocumentBuilder.parse | counted |
| `kotlin-serialization_parsing-first-04` | first | stream_decode | SAXParser.parse | counted |
| `kotlin-serialization_parsing-first-05` | first | encode | Transformer.transform | missed |
| `kotlin-serialization_parsing-first-06` | first | stream_decode | XMLStreamReader.nextTag | missed |
| `kotlin-serialization_parsing-first-07` | first | stream_encode | XMLStreamWriter.writeStartElement | missed |
| `kotlin-serialization_parsing-first-08` | first | native_object | ObjectInputStream.readObject | counted |
| `kotlin-serialization_parsing-first-09` | first | native_object | ObjectOutputStream.writeObject | counted |
| `kotlin-serialization_parsing-first-10` | first | decode | File.readText plain read | left alone |
| `kotlin-serialization_parsing-first-11` | first | decode | String.split on comma | left alone |
| `kotlin-serialization_parsing-first-12` | first | decode | String.toIntOrNull conversion | left alone |
| `kotlin-serialization_parsing-first-13` | first | encode | String.format JSON string | left alone |
| `kotlin-serialization_parsing-holdout-01` | holdout | json | kotlinx.serialization Json.decodeFromString | counted |
| `kotlin-serialization_parsing-holdout-02` | holdout | json | Jackson ObjectMapper.writeValueAsString | counted |
| `kotlin-serialization_parsing-holdout-03` | holdout | xml | DocumentBuilder.parse XML decode | counted |
| `kotlin-serialization_parsing-holdout-04` | holdout | xml | SAXParser.parse XML stream decode | counted |
| `kotlin-serialization_parsing-holdout-05` | holdout | marshal | ObjectInputStream.readObject decode | counted |
| `kotlin-serialization_parsing-holdout-06` | holdout | marshal | ObjectOutputStream.writeObject encode | counted |
| `kotlin-serialization_parsing-holdout-07` | holdout | string | string template manual JSON | left alone |
| `kotlin-serialization_parsing-holdout-08` | holdout | number | String.toInt number parse | left alone |
| `kotlin-serialization_parsing-holdout-09` | holdout | io | File.readText plain file read | left alone |
| `kotlin-serialization_parsing-holdout-10` | holdout | io | stream close call | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-serialization_parsing-first-01` | first | decode | json_decode | counted |
| `php-serialization_parsing-first-02` | first | encode | json_encode | counted |
| `php-serialization_parsing-first-03` | first | decode | simplexml_load_string | counted |
| `php-serialization_parsing-first-04` | first | encode | DOMDocument::saveXML | counted |
| `php-serialization_parsing-first-05` | first | stream_decode | xml_parse | missed |
| `php-serialization_parsing-first-06` | first | stream_encode | XMLWriter::writeElement | missed |
| `php-serialization_parsing-first-07` | first | stream_decode | fgetcsv | counted |
| `php-serialization_parsing-first-08` | first | stream_encode | fputcsv | counted |
| `php-serialization_parsing-first-09` | first | native_object | serialize | counted |
| `php-serialization_parsing-first-10` | first | native_object | unserialize | counted |
| `php-serialization_parsing-first-11` | first | decode | explode string split | left alone |
| `php-serialization_parsing-first-12` | first | encode | sprintf JSON string | left alone |
| `php-serialization_parsing-first-13` | first | decode | file_get_contents plain read | left alone |
| `php-serialization_parsing-first-14` | first | decode | preg_match regex extraction | left alone |
| `php-serialization_parsing-holdout-01` | holdout | json | json_decode JSON decode | counted |
| `php-serialization_parsing-holdout-02` | holdout | json | json_encode JSON encode | counted |
| `php-serialization_parsing-holdout-03` | holdout | xml | simplexml_load_string XML decode | counted |
| `php-serialization_parsing-holdout-04` | holdout | xml | DOMDocument::loadXML parse | counted |
| `php-serialization_parsing-holdout-05` | holdout | csv | str_getcsv CSV decode | counted |
| `php-serialization_parsing-holdout-06` | holdout | csv | fputcsv CSV encode | counted |
| `php-serialization_parsing-holdout-07` | holdout | marshal | serialize PHP marshal encode | counted |
| `php-serialization_parsing-holdout-08` | holdout | marshal | unserialize PHP marshal decode | counted |
| `php-serialization_parsing-holdout-09` | holdout | yaml | Symfony Yaml::parse decode | counted |
| `php-serialization_parsing-holdout-10` | holdout | yaml | Symfony Yaml::dump encode | counted |
| `php-serialization_parsing-holdout-11` | holdout | string | sprintf manual JSON text | left alone |
| `php-serialization_parsing-holdout-12` | holdout | number | intval integer parse | left alone |
| `php-serialization_parsing-holdout-13` | holdout | io | file_get_contents plain read | left alone |
| `php-serialization_parsing-holdout-14` | holdout | io | fclose stream close | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-serialization_parsing-first-01` | first | decode | json.loads string decode | counted |
| `python-serialization_parsing-first-02` | first | encode | json.dumps string encode | counted |
| `python-serialization_parsing-first-03` | first | stream_decode | json.load file decode | counted |
| `python-serialization_parsing-first-04` | first | stream_encode | json.dump file encode | counted |
| `python-serialization_parsing-first-05` | first | decode | ElementTree.fromstring XML decode | counted |
| `python-serialization_parsing-first-06` | first | stream_encode | csv.writer writerow encode | counted |
| `python-serialization_parsing-first-07` | first | native_object | pickle.loads object decode | counted |
| `python-serialization_parsing-first-08` | first | decode | tomllib.loads TOML decode | counted |
| `python-serialization_parsing-first-09` | first | decode | PyYAML safe_load decode | counted |
| `python-serialization_parsing-first-10` | first | schema_binary | protobuf ParseFromString decode | counted |
| `python-serialization_parsing-first-11` | first | stream_decode | plain text file read | left alone |
| `python-serialization_parsing-first-12` | first | decode | comma string split | left alone |
| `python-serialization_parsing-first-13` | first | encode | f-string JSON formatting | left alone |
| `python-serialization_parsing-first-14` | first | decode | regex XML tag extraction | left alone |
| `python-serialization_parsing-holdout-01` | holdout | json | json string decode | counted |
| `python-serialization_parsing-holdout-02` | holdout | json | json string encode | counted |
| `python-serialization_parsing-holdout-03` | holdout | json | json stream decode | counted |
| `python-serialization_parsing-holdout-04` | holdout | json | json stream encode | counted |
| `python-serialization_parsing-holdout-05` | holdout | csv | csv dict reader | counted |
| `python-serialization_parsing-holdout-06` | holdout | csv | csv writer row | counted |
| `python-serialization_parsing-holdout-07` | holdout | xml | xml string parse | counted |
| `python-serialization_parsing-holdout-08` | holdout | xml | xml element serialize | counted |
| `python-serialization_parsing-holdout-09` | holdout | yaml | yaml safe load | counted |
| `python-serialization_parsing-holdout-10` | holdout | yaml | yaml safe dump | counted |
| `python-serialization_parsing-holdout-11` | holdout | string | manual json f-string | left alone |
| `python-serialization_parsing-holdout-12` | holdout | primitive | integer text parse | left alone |
| `python-serialization_parsing-holdout-13` | holdout | io | plain file text read | left alone |
| `python-serialization_parsing-holdout-14` | holdout | stream | close json file stream | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-serialization_parsing-first-01` | first | decode | JSON.parse | counted |
| `ruby-serialization_parsing-first-02` | first | encode | JSON.generate | counted |
| `ruby-serialization_parsing-first-03` | first | decode | YAML.safe_load | counted |
| `ruby-serialization_parsing-first-04` | first | encode | YAML.dump | counted |
| `ruby-serialization_parsing-first-05` | first | decode | CSV.parse | counted |
| `ruby-serialization_parsing-first-06` | first | stream_decode | CSV.foreach | counted |
| `ruby-serialization_parsing-first-07` | first | encode | CSV.generate_line | counted |
| `ruby-serialization_parsing-first-08` | first | native_object | Marshal.dump | counted |
| `ruby-serialization_parsing-first-09` | first | native_object | Marshal.load | counted |
| `ruby-serialization_parsing-first-10` | first | decode | Nokogiri::XML.parse | counted |
| `ruby-serialization_parsing-first-11` | first | decode | String#split on comma | left alone |
| `ruby-serialization_parsing-first-12` | first | encode | Kernel#format JSON string | left alone |
| `ruby-serialization_parsing-first-13` | first | decode | File.read plain text | left alone |
| `ruby-serialization_parsing-first-14` | first | decode | String#match regex | left alone |
| `ruby-serialization_parsing-holdout-01` | holdout | json | JSON.parse decode | counted |
| `ruby-serialization_parsing-holdout-02` | holdout | json | JSON.generate encode | counted |
| `ruby-serialization_parsing-holdout-03` | holdout | yaml | YAML.safe_load decode | counted |
| `ruby-serialization_parsing-holdout-04` | holdout | yaml | YAML.dump encode | counted |
| `ruby-serialization_parsing-holdout-05` | holdout | csv | CSV.parse decode | counted |
| `ruby-serialization_parsing-holdout-06` | holdout | csv | CSV.generate_line encode | counted |
| `ruby-serialization_parsing-holdout-07` | holdout | marshal | Marshal.load decode | counted |
| `ruby-serialization_parsing-holdout-08` | holdout | marshal | Marshal.dump encode | counted |
| `ruby-serialization_parsing-holdout-09` | holdout | xml | REXML::Document.new parse | counted |
| `ruby-serialization_parsing-holdout-10` | holdout | xml | Nokogiri::XML parse | counted |
| `ruby-serialization_parsing-holdout-11` | holdout | string | interpolated JSON string | left alone |
| `ruby-serialization_parsing-holdout-12` | holdout | number | Integer string conversion | left alone |
| `ruby-serialization_parsing-holdout-13` | holdout | io | File.read plain file read | left alone |
| `ruby-serialization_parsing-holdout-14` | holdout | import | require json module | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-serialization_parsing-first-01` | first | decode | serde_json::from_str JSON decode | counted |
| `rust-serialization_parsing-first-02` | first | encode | serde_json::to_string JSON encode | counted |
| `rust-serialization_parsing-first-03` | first | decode | serde derive struct declaration | left alone |
| `rust-serialization_parsing-first-04` | first | decode | local use import statement | left alone |
| `rust-serialization_parsing-first-05` | first | stream_decode | plain text file read | left alone |
| `rust-serialization_parsing-first-06` | first | decode | single integer parse | left alone |
| `rust-serialization_parsing-first-07` | first | decode | serde_json decode from string | counted |
| `rust-serialization_parsing-first-08` | first | encode | serde_json encode to string | counted |
| `rust-serialization_parsing-first-09` | first | stream_decode | serde_json decode from reader | counted |
| `rust-serialization_parsing-first-10` | first | stream_encode | serde_json encode to writer | counted |
| `rust-serialization_parsing-first-11` | first | decode | serde_yaml decode from string | counted |
| `rust-serialization_parsing-first-12` | first | stream_decode | csv reader deserialize records | counted |
| `rust-serialization_parsing-first-13` | first | stream_encode | csv writer serialize record | counted |
| `rust-serialization_parsing-first-14` | first | decode | quick_xml decode from string | counted |
| `rust-serialization_parsing-first-15` | first | schema_binary | prost protobuf decode bytes | counted |
| `rust-serialization_parsing-first-16` | first | schema_binary | prost protobuf encode bytes | counted |
| `rust-serialization_parsing-first-17` | first | decode | plain file read of json path | left alone |
| `rust-serialization_parsing-first-18` | first | encode | format macro json string | left alone |
| `rust-serialization_parsing-first-19` | first | decode | string split on comma | left alone |
| `rust-serialization_parsing-first-20` | first | decode | serde deserialize derive declaration | left alone |
| `rust-serialization_parsing-holdout-01` | holdout | json | serde json from_str | counted |
| `rust-serialization_parsing-holdout-02` | holdout | json | serde json to_string | counted |
| `rust-serialization_parsing-holdout-03` | holdout | string | format macro manual json | left alone |
| `rust-serialization_parsing-holdout-04` | holdout | primitive | integer text parse | left alone |
| `rust-serialization_parsing-holdout-05` | holdout | io | plain file string read | left alone |
| `rust-serialization_parsing-holdout-06` | holdout | declaration | serde derive struct declaration | left alone |
| `rust-serialization_parsing-holdout-07` | holdout | decode | serde_json::from_str decode | counted |
| `rust-serialization_parsing-holdout-08` | holdout | stream_decode | serde_json::from_reader stream decode | counted |
| `rust-serialization_parsing-holdout-09` | holdout | stream_encode | serde_json::to_writer_pretty stream encode | counted |
| `rust-serialization_parsing-holdout-10` | holdout | decode | serde_yaml::from_slice decode | counted |
| `rust-serialization_parsing-holdout-11` | holdout | encode | quick_xml::se::to_string encode | counted |
| `rust-serialization_parsing-holdout-12` | holdout | stream_decode | csv::Reader read_record | counted |
| `rust-serialization_parsing-holdout-13` | holdout | schema_binary | prost::Message::decode protobuf | counted |
| `rust-serialization_parsing-holdout-14` | holdout | native_object | bincode::serialize binary object | counted |
| `rust-serialization_parsing-holdout-15` | holdout | decode | scraper::Html::parse_document HTML | counted |
| `rust-serialization_parsing-holdout-16` | holdout | decode | serde derive and attribute on struct | left alone |
| `rust-serialization_parsing-holdout-17` | holdout | stream_decode | csv::ReaderBuilder without reading | left alone |
| `rust-serialization_parsing-holdout-18` | holdout | encode | base64 Engine::encode | left alone |
| `rust-serialization_parsing-holdout-19` | holdout | schema_binary | u32::from_be_bytes fixed binary unpack | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-serialization_parsing-first-01` | first | decode | JSONDecoder.decode | counted |
| `swift-serialization_parsing-first-02` | first | encode | JSONEncoder.encode | counted |
| `swift-serialization_parsing-first-03` | first | decode | JSONSerialization.jsonObject | counted |
| `swift-serialization_parsing-first-04` | first | encode | JSONSerialization.data | counted |
| `swift-serialization_parsing-first-05` | first | decode | PropertyListDecoder.decode | counted |
| `swift-serialization_parsing-first-06` | first | encode | PropertyListEncoder.encode | counted |
| `swift-serialization_parsing-first-07` | first | stream_decode | XMLParser.parse | counted |
| `swift-serialization_parsing-first-08` | first | native_object | NSKeyedArchiver.archivedData | counted |
| `swift-serialization_parsing-first-09` | first | native_object | NSKeyedUnarchiver.unarchivedObject | counted |
| `swift-serialization_parsing-first-10` | first | decode | Yams.load | counted |
| `swift-serialization_parsing-first-11` | first | decode | Data(contentsOf:) file read | left alone |
| `swift-serialization_parsing-first-12` | first | decode | String.split on comma | left alone |
| `swift-serialization_parsing-first-13` | first | decode | Int single-value conversion | left alone |
| `swift-serialization_parsing-first-14` | first | encode | String(format:) JSON string | left alone |
| `swift-serialization_parsing-holdout-01` | holdout | json | JSONDecoder.decode JSON decode | counted |
| `swift-serialization_parsing-holdout-02` | holdout | json | JSONEncoder.encode JSON encode | counted |
| `swift-serialization_parsing-holdout-03` | holdout | json | JSONSerialization.jsonObject decode | counted |
| `swift-serialization_parsing-holdout-04` | holdout | json | JSONSerialization.data encode | counted |
| `swift-serialization_parsing-holdout-05` | holdout | plist | PropertyListDecoder.decode | counted |
| `swift-serialization_parsing-holdout-06` | holdout | plist | PropertyListEncoder.encode | counted |
| `swift-serialization_parsing-holdout-07` | holdout | xml | XMLParser.parse XML decode | counted |
| `swift-serialization_parsing-holdout-08` | holdout | marshal | NSKeyedArchiver.archivedData encode | counted |
| `swift-serialization_parsing-holdout-09` | holdout | marshal | NSKeyedUnarchiver.unarchivedObject | counted |
| `swift-serialization_parsing-holdout-10` | holdout | yaml | Yams.load YAML decode | counted |
| `swift-serialization_parsing-holdout-11` | holdout | string | interpolated manual JSON string | left alone |
| `swift-serialization_parsing-holdout-12` | holdout | number | Int string parse | left alone |
| `swift-serialization_parsing-holdout-13` | holdout | io | Data(contentsOf:) plain read | left alone |
| `swift-serialization_parsing-holdout-14` | holdout | type | Codable struct declaration | left alone |


238 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/serialization_parsing.json`.
