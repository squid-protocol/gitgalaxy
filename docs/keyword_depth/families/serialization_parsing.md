<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `serialization_parsing`

Child issue #12209 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A call that encodes to or decodes from a structured interchange format -- JSON, XML, YAML, CSV, protocol buffers, a marshal or unmarshal -- at its invocation

Group taxonomy: fixed 2026-12-27 by churn worker for #12209 (edge-case owner rulings still open).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-27 | first | gemini-4-neon-high | 47/124 (37%) | - | #12276 |
| 2026-12-27 | hidden | gemini-4-neon-high | 19/20 (95%) | 6/20 (30%) | - |

## Cells

| language | wave | level | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|
| ada | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V3 | 20 | 0 | 12 | 8 | 9 |
| cobol | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| cpp | 1 | V3 | 20 | 0 | 12 | 8 | 6 |
| crystal | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V3 | 14 | 0 | 10 | 4 | 6 |
| dart | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| db2_sql | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| dockerfile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4 | 14 | 14 | 20 | 8 | 0 |
| haskell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V3 | 14 | 0 | 10 | 4 | 8 |
| javascript | 1 | V3 | 13 | 0 | 9 | 4 | 7 |
| julia | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V3 | 13 | 0 | 9 | 4 | 7 |
| livecode | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ocaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V3 | 14 | 0 | 10 | 4 | 5 |
| pli | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| postgresql | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V3 | 14 | 0 | 10 | 4 | 1 |
| r | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V3 | 14 | 0 | 10 | 4 | 7 |
| rust | 1 | V4 | 20 | 14 | 22 | 12 | 0 |
| scala | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V3 | 14 | 0 | 10 | 4 | 6 |
| typescript | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V1 | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| decode | 6 | 8 | 6 | 9 | 3 | 5 | 5 | 5 | 6 | 7 | 14 | 7 |
| encode | 6 | 4 | 2 | 5 | 2 | 3 | 3 | 3 | 2 | 4 | 6 | 4 |
| native_object | . | . | . | 2 | 2 | 2 | 2 | 2 | 1 | 2 | 1 | 2 |
| schema_binary | 1 | 3 | 1 | 3 | . | 1 | . | . | 1 | . | 4 | . |
| stream_decode | 5 | 4 | 3 | 4 | 5 | 2 | 2 | 2 | 2 | 1 | 6 | 1 |
| stream_encode | 2 | 1 | 2 | 5 | 2 | . | 1 | 2 | 2 | . | 3 | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-serialization_parsing-first-01` | first | decode | cJSON_Parse | counted |
| `c-serialization_parsing-first-02` | first | encode | cJSON_Print | missed |
| `c-serialization_parsing-first-03` | first | decode | sscanf formatted scan | left alone |
| `c-serialization_parsing-first-04` | first | encode | snprintf JSON string | left alone |
| `c-serialization_parsing-first-05` | first | stream_decode | strtok_r tokenization | left alone |
| `c-serialization_parsing-first-06` | first | encode | fwrite plain bytes | left alone |
| `c-serialization_parsing-first-07` | first | decode | cJSON parse from string | counted |
| `c-serialization_parsing-first-08` | first | encode | cJSON print to string | missed |
| `c-serialization_parsing-first-09` | first | stream_decode | jansson load json from file | missed |
| `c-serialization_parsing-first-10` | first | stream_encode | jansson dump json to file | missed |
| `c-serialization_parsing-first-11` | first | decode | libxml2 parse xml memory | counted |
| `c-serialization_parsing-first-12` | first | encode | libxml2 dump xml memory | missed |
| `c-serialization_parsing-first-13` | first | stream_decode | expat parse xml chunk | missed |
| `c-serialization_parsing-first-14` | first | stream_decode | libyaml parse yaml event | missed |
| `c-serialization_parsing-first-15` | first | stream_encode | libyaml emit yaml event | missed |
| `c-serialization_parsing-first-16` | first | schema_binary | nanopb protobuf decode stream | missed |
| `c-serialization_parsing-first-17` | first | decode | sscanf formatted record parse | left alone |
| `c-serialization_parsing-first-18` | first | encode | snprintf formatting json string | left alone |
| `c-serialization_parsing-first-19` | first | stream_decode | fread plain bytes from file | left alone |
| `c-serialization_parsing-first-20` | first | decode | strtok_r splitting comma text | left alone |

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
| `cpp-serialization_parsing-first-08` | first | encode | nlohmann json dump string | missed |
| `cpp-serialization_parsing-first-09` | first | stream_decode | rapidjson parse from stream | counted |
| `cpp-serialization_parsing-first-10` | first | decode | yaml-cpp load from string | missed |
| `cpp-serialization_parsing-first-11` | first | encode | yaml-cpp dump to string | missed |
| `cpp-serialization_parsing-first-12` | first | decode | pugixml load xml string | missed |
| `cpp-serialization_parsing-first-13` | first | stream_encode | pugixml save xml to stream | missed |
| `cpp-serialization_parsing-first-14` | first | schema_binary | protobuf parse from string | counted |
| `cpp-serialization_parsing-first-15` | first | schema_binary | protobuf serialize to string | counted |
| `cpp-serialization_parsing-first-16` | first | stream_decode | protobuf parse from istream | missed |
| `cpp-serialization_parsing-first-17` | first | decode | plain file read of json path | left alone |
| `cpp-serialization_parsing-first-18` | first | encode | std::format json string | left alone |
| `cpp-serialization_parsing-first-19` | first | stream_decode | getline split comma text | left alone |
| `cpp-serialization_parsing-first-20` | first | decode | regex search over xml text | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-serialization_parsing-first-01` | first | decode | JsonSerializer.Deserialize string decode | counted |
| `csharp-serialization_parsing-first-02` | first | encode | JsonSerializer.Serialize string encode | missed |
| `csharp-serialization_parsing-first-03` | first | stream_decode | JsonSerializer.DeserializeAsync stream decode | missed |
| `csharp-serialization_parsing-first-04` | first | stream_encode | JsonSerializer.SerializeAsync stream encode | missed |
| `csharp-serialization_parsing-first-05` | first | decode | JsonDocument.Parse JSON DOM | missed |
| `csharp-serialization_parsing-first-06` | first | decode | XDocument.Parse XML decode | missed |
| `csharp-serialization_parsing-first-07` | first | stream_decode | XmlSerializer.Deserialize stream decode | counted |
| `csharp-serialization_parsing-first-08` | first | stream_encode | XmlSerializer.Serialize stream encode | counted |
| `csharp-serialization_parsing-first-09` | first | decode | Newtonsoft JsonConvert.DeserializeObject | counted |
| `csharp-serialization_parsing-first-10` | first | schema_binary | Protobuf Parser.ParseFrom decode | missed |
| `csharp-serialization_parsing-first-11` | first | stream_decode | plain text file read | left alone |
| `csharp-serialization_parsing-first-12` | first | encode | interpolated JSON string formatting | left alone |
| `csharp-serialization_parsing-first-13` | first | decode | single integer parse | left alone |
| `csharp-serialization_parsing-first-14` | first | decode | comma string split | left alone |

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
| `go-serialization_parsing-holdout-01` | holdout | decode | json.Unmarshal bytes to struct | counted |
| `go-serialization_parsing-holdout-02` | holdout | encode | json.Marshal struct to bytes | counted |
| `go-serialization_parsing-holdout-03` | holdout | stream_decode | json.Decoder Decode from stream | counted |
| `go-serialization_parsing-holdout-04` | holdout | stream_encode | json.Encoder Encode to stream | counted |
| `go-serialization_parsing-holdout-05` | holdout | decode | xml.Unmarshal bytes to struct | counted |
| `go-serialization_parsing-holdout-06` | holdout | encode | xml.MarshalIndent pretty XML | counted |
| `go-serialization_parsing-holdout-07` | holdout | decode | csv.Reader ReadAll records | counted |
| `go-serialization_parsing-holdout-08` | holdout | native_object | gob.Encoder Encode Go value | counted |
| `go-serialization_parsing-holdout-09` | holdout | decode | yaml.Unmarshal bytes to struct | counted |
| `go-serialization_parsing-holdout-10` | holdout | schema_binary | proto.Marshal protobuf message | counted |
| `go-serialization_parsing-holdout-11` | holdout | stream_encode | json.NewEncoder configured without Encode | left alone |
| `go-serialization_parsing-holdout-12` | holdout | encode | base64.Encoding EncodeToString | left alone |
| `go-serialization_parsing-holdout-13` | holdout | schema_binary | binary.Write fixed binary packing | left alone |
| `go-serialization_parsing-holdout-14` | holdout | decode | struct declaration with json tags | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-serialization_parsing-first-01` | first | stream_decode | DocumentBuilder XML parse | missed |
| `java-serialization_parsing-first-02` | first | stream_encode | Transformer XML serialize | missed |
| `java-serialization_parsing-first-03` | first | stream_decode | SAXParser XML parse | missed |
| `java-serialization_parsing-first-04` | first | native_object | ObjectInputStream readObject | counted |
| `java-serialization_parsing-first-05` | first | native_object | ObjectOutputStream writeObject | missed |
| `java-serialization_parsing-first-06` | first | stream_decode | Properties loadFromXML | missed |
| `java-serialization_parsing-first-07` | first | stream_encode | Properties storeToXML | missed |
| `java-serialization_parsing-first-08` | first | stream_decode | XMLDecoder readObject | missed |
| `java-serialization_parsing-first-09` | first | decode | Jackson ObjectMapper readValue | counted |
| `java-serialization_parsing-first-10` | first | encode | Jackson ObjectMapper writeValueAsString | missed |
| `java-serialization_parsing-first-11` | first | stream_decode | plain text file read | left alone |
| `java-serialization_parsing-first-12` | first | encode | String.format JSON formatting | left alone |
| `java-serialization_parsing-first-13` | first | decode | single number parse | left alone |
| `java-serialization_parsing-first-14` | first | decode | comma string split | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-serialization_parsing-first-01` | first | decode | JSON.parse string decode | counted |
| `javascript-serialization_parsing-first-02` | first | encode | JSON.stringify string encode | counted |
| `javascript-serialization_parsing-first-03` | first | stream_decode | Fetch Response.json decode | missed |
| `javascript-serialization_parsing-first-04` | first | decode | DOMParser XML parseFromString | missed |
| `javascript-serialization_parsing-first-05` | first | encode | XMLSerializer serializeToString | missed |
| `javascript-serialization_parsing-first-06` | first | native_object | Node v8.serialize encode | missed |
| `javascript-serialization_parsing-first-07` | first | native_object | Node v8.deserialize decode | missed |
| `javascript-serialization_parsing-first-08` | first | decode | js-yaml load decode | missed |
| `javascript-serialization_parsing-first-09` | first | schema_binary | protobufjs Message.decode | missed |
| `javascript-serialization_parsing-first-10` | first | stream_decode | plain text file read | left alone |
| `javascript-serialization_parsing-first-11` | first | encode | template literal JSON formatting | left alone |
| `javascript-serialization_parsing-first-12` | first | decode | single integer parse | left alone |
| `javascript-serialization_parsing-first-13` | first | decode | comma string split | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-serialization_parsing-first-01` | first | decode | Json.decodeFromString | counted |
| `kotlin-serialization_parsing-first-02` | first | encode | Json.encodeToString | counted |
| `kotlin-serialization_parsing-first-03` | first | decode | DocumentBuilder.parse | missed |
| `kotlin-serialization_parsing-first-04` | first | stream_decode | SAXParser.parse | missed |
| `kotlin-serialization_parsing-first-05` | first | encode | Transformer.transform | missed |
| `kotlin-serialization_parsing-first-06` | first | stream_decode | XMLStreamReader.nextTag | missed |
| `kotlin-serialization_parsing-first-07` | first | stream_encode | XMLStreamWriter.writeStartElement | missed |
| `kotlin-serialization_parsing-first-08` | first | native_object | ObjectInputStream.readObject | missed |
| `kotlin-serialization_parsing-first-09` | first | native_object | ObjectOutputStream.writeObject | missed |
| `kotlin-serialization_parsing-first-10` | first | decode | File.readText plain read | left alone |
| `kotlin-serialization_parsing-first-11` | first | decode | String.split on comma | left alone |
| `kotlin-serialization_parsing-first-12` | first | decode | String.toIntOrNull conversion | left alone |
| `kotlin-serialization_parsing-first-13` | first | encode | String.format JSON string | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-serialization_parsing-first-01` | first | decode | json_decode | counted |
| `php-serialization_parsing-first-02` | first | encode | json_encode | counted |
| `php-serialization_parsing-first-03` | first | decode | simplexml_load_string | counted |
| `php-serialization_parsing-first-04` | first | encode | DOMDocument::saveXML | missed |
| `php-serialization_parsing-first-05` | first | stream_decode | xml_parse | missed |
| `php-serialization_parsing-first-06` | first | stream_encode | XMLWriter::writeElement | missed |
| `php-serialization_parsing-first-07` | first | stream_decode | fgetcsv | missed |
| `php-serialization_parsing-first-08` | first | stream_encode | fputcsv | missed |
| `php-serialization_parsing-first-09` | first | native_object | serialize | counted |
| `php-serialization_parsing-first-10` | first | native_object | unserialize | counted |
| `php-serialization_parsing-first-11` | first | decode | explode string split | left alone |
| `php-serialization_parsing-first-12` | first | encode | sprintf JSON string | left alone |
| `php-serialization_parsing-first-13` | first | decode | file_get_contents plain read | left alone |
| `php-serialization_parsing-first-14` | first | decode | preg_match regex extraction | left alone |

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
| `python-serialization_parsing-first-08` | first | decode | tomllib.loads TOML decode | missed |
| `python-serialization_parsing-first-09` | first | decode | PyYAML safe_load decode | counted |
| `python-serialization_parsing-first-10` | first | schema_binary | protobuf ParseFromString decode | counted |
| `python-serialization_parsing-first-11` | first | stream_decode | plain text file read | left alone |
| `python-serialization_parsing-first-12` | first | decode | comma string split | left alone |
| `python-serialization_parsing-first-13` | first | encode | f-string JSON formatting | left alone |
| `python-serialization_parsing-first-14` | first | decode | regex XML tag extraction | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-serialization_parsing-first-01` | first | decode | JSON.parse | counted |
| `ruby-serialization_parsing-first-02` | first | encode | JSON.generate | missed |
| `ruby-serialization_parsing-first-03` | first | decode | YAML.safe_load | missed |
| `ruby-serialization_parsing-first-04` | first | encode | YAML.dump | missed |
| `ruby-serialization_parsing-first-05` | first | decode | CSV.parse | missed |
| `ruby-serialization_parsing-first-06` | first | stream_decode | CSV.foreach | missed |
| `ruby-serialization_parsing-first-07` | first | encode | CSV.generate_line | missed |
| `ruby-serialization_parsing-first-08` | first | native_object | Marshal.dump | missed |
| `ruby-serialization_parsing-first-09` | first | native_object | Marshal.load | counted |
| `ruby-serialization_parsing-first-10` | first | decode | Nokogiri::XML.parse | counted |
| `ruby-serialization_parsing-first-11` | first | decode | String#split on comma | left alone |
| `ruby-serialization_parsing-first-12` | first | encode | Kernel#format JSON string | left alone |
| `ruby-serialization_parsing-first-13` | first | decode | File.read plain text | left alone |
| `ruby-serialization_parsing-first-14` | first | decode | String#match regex | left alone |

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
| `rust-serialization_parsing-holdout-01` | holdout | decode | serde_json::from_str decode | counted |
| `rust-serialization_parsing-holdout-02` | holdout | encode | serde_json::to_string encode | counted |
| `rust-serialization_parsing-holdout-03` | holdout | stream_decode | serde_json::from_reader stream decode | counted |
| `rust-serialization_parsing-holdout-04` | holdout | stream_encode | serde_json::to_writer_pretty stream encode | counted |
| `rust-serialization_parsing-holdout-05` | holdout | decode | serde_yaml::from_slice decode | counted |
| `rust-serialization_parsing-holdout-06` | holdout | encode | quick_xml::se::to_string encode | counted |
| `rust-serialization_parsing-holdout-07` | holdout | stream_decode | csv::Reader read_record | counted |
| `rust-serialization_parsing-holdout-08` | holdout | schema_binary | prost::Message::decode protobuf | counted |
| `rust-serialization_parsing-holdout-09` | holdout | native_object | bincode::serialize binary object | counted |
| `rust-serialization_parsing-holdout-10` | holdout | decode | scraper::Html::parse_document HTML | counted |
| `rust-serialization_parsing-holdout-11` | holdout | decode | serde derive and attribute on struct | left alone |
| `rust-serialization_parsing-holdout-12` | holdout | stream_decode | csv::ReaderBuilder without reading | left alone |
| `rust-serialization_parsing-holdout-13` | holdout | encode | base64 Engine::encode | left alone |
| `rust-serialization_parsing-holdout-14` | holdout | schema_binary | u32::from_be_bytes fixed binary unpack | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-serialization_parsing-first-01` | first | decode | JSONDecoder.decode | counted |
| `swift-serialization_parsing-first-02` | first | encode | JSONEncoder.encode | counted |
| `swift-serialization_parsing-first-03` | first | decode | JSONSerialization.jsonObject | missed |
| `swift-serialization_parsing-first-04` | first | encode | JSONSerialization.data | missed |
| `swift-serialization_parsing-first-05` | first | decode | PropertyListDecoder.decode | missed |
| `swift-serialization_parsing-first-06` | first | encode | PropertyListEncoder.encode | missed |
| `swift-serialization_parsing-first-07` | first | stream_decode | XMLParser.parse | counted |
| `swift-serialization_parsing-first-08` | first | native_object | NSKeyedArchiver.archivedData | missed |
| `swift-serialization_parsing-first-09` | first | native_object | NSKeyedUnarchiver.unarchivedObject | counted |
| `swift-serialization_parsing-first-10` | first | decode | Yams.load | missed |
| `swift-serialization_parsing-first-11` | first | decode | Data(contentsOf:) file read | left alone |
| `swift-serialization_parsing-first-12` | first | decode | String.split on comma | left alone |
| `swift-serialization_parsing-first-13` | first | decode | Int single-value conversion | left alone |
| `swift-serialization_parsing-first-14` | first | encode | String(format:) JSON string | left alone |

