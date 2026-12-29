<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `events`

Child issue #12196 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A site that publishes into or wires up an event or message channel -- an emit or dispatch call, a broker or bus client construction, a signal connect -- in call form

Owner rulings:

- 2026-12-27 (#12170): Ruby ActiveSupport::Notifications.instrument is an events site (in-process publish/subscribe), not telemetry.

Group taxonomy: fixed 2026-12-28 by churn worker for #12196.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-28 | first | gemini-4-neon-high | 29/29 (100%) | 11/29 (37%) | #12445 |
| 2026-12-28 | hidden | gemini-4-neon-high | 29/29 (100%) | 13/29 (44%) | #12445 |

## Cells

| language | wave | level | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|
| abap | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| acs | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V1 | 0 | 0 | 0 | 0 | 0 |
| cobol | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| cpp | 1 | V1 | 0 | 0 | 0 | 0 | 0 |
| crystal | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4~ | 9 | 9 | 10 | 8 | 1 |
| css | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| dart | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| db2_sql | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| dockerfile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4~ | 10 | 10 | 12 | 8 | 0 |
| groovy | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| haskell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| html | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V1 | 0 | 0 | 0 | 0 | 0 |
| javascript | 1 | V4~ | 14 | 13 | 19 | 8 | 0 |
| julia | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V1 | 0 | 0 | 0 | 0 | 0 |
| livecode | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ocaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V1 | 0 | 0 | 0 | 0 | 0 |
| pli | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| postgresql | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V4~ | 10 | 11 | 13 | 8 | 0 |
| r | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V1 | 0 | 0 | 0 | 0 | 0 |
| rust | 1 | V4~ | 6 | 6 | 4 | 8 | 0 |
| scala | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| scheme | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V1 | 0 | 0 | 0 | 0 | 0 |
| tcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| zscript | 3 | V1 | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | csharp | go | javascript | python | rust |
|---|---:|---:|---:|---:|---:|
| broker_client | 2 | 2 | 2 | 2 | . |
| channel_construction | . | 1 | 8 | . | 2 |
| publish_call | 10 | 9 | 14 | 11 | 9 |
| readiness_wait | 4 | 8 | . | 7 | 1 |
| signal_wiring | 2 | . | 3 | 1 | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-events-first-01` | first | publish_call | EventHandler Invoke call | counted |
| `csharp-events-first-02` | first | readiness_wait | Socket.Select readiness wait | counted |
| `csharp-events-first-03` | first | readiness_wait | Socket.Poll readiness check | counted |
| `csharp-events-first-04` | first | publish_call | RabbitMQ.Client BasicPublish | counted |
| `csharp-events-first-05` | first | broker_client | Azure ServiceBusClient construction | counted |
| `csharp-events-first-06` | first | signal_wiring | ordinary arithmetic compound assignment | left alone |
| `csharp-events-first-07` | first | publish_call | ILogger LogInformation call | left alone |
| `csharp-events-first-08` | first | publish_call | plain NetworkStream Write | left alone |
| `csharp-events-first-09` | first | publish_call | local function named PublishOrder | left alone |
| `csharp-events-holdout-01` | holdout | publish_call | event delegate Invoke call | counted |
| `csharp-events-holdout-02` | holdout | readiness_wait | Socket.Select readiness wait | counted |
| `csharp-events-holdout-03` | holdout | readiness_wait | Socket.Poll readiness check | counted |
| `csharp-events-holdout-04` | holdout | publish_call | MassTransit Publish call | counted |
| `csharp-events-holdout-05` | holdout | broker_client | Azure ServiceBusClient construction | counted |
| `csharp-events-holdout-06` | holdout | publish_call | plain ChannelWriter WriteAsync | left alone |
| `csharp-events-holdout-07` | holdout | signal_wiring | arithmetic compound addition | left alone |
| `csharp-events-holdout-08` | holdout | publish_call | local function declaration named Publish | false hit |
| `csharp-events-holdout-09` | holdout | publish_call | Trace logging call with event text | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-events-first-01` | first | readiness_wait | syscall.EpollCtl readiness registration | counted |
| `go-events-first-02` | first | readiness_wait | syscall.EpollWait readiness wait | counted |
| `go-events-first-03` | first | readiness_wait | syscall.Select readiness wait | counted |
| `go-events-first-04` | first | readiness_wait | syscall.Kevent readiness wait | counted |
| `go-events-first-05` | first | broker_client | NATS client connect | counted |
| `go-events-first-06` | first | publish_call | amqp091 PublishWithContext | counted |
| `go-events-first-07` | first | publish_call | plain goroutine channel send | left alone |
| `go-events-first-08` | first | publish_call | plain net.Conn Write | left alone |
| `go-events-first-09` | first | publish_call | slog logging with event string | left alone |
| `go-events-first-10` | first | publish_call | function literal named emitEvent | left alone |
| `go-events-holdout-01` | holdout | readiness_wait | syscall.EpollWait readiness wait | counted |
| `go-events-holdout-02` | holdout | readiness_wait | syscall.EpollCtl readiness registration | counted |
| `go-events-holdout-03` | holdout | readiness_wait | syscall.Kevent readiness wait | counted |
| `go-events-holdout-04` | holdout | readiness_wait | syscall.Select readiness wait | counted |
| `go-events-holdout-05` | holdout | broker_client | NATS broker connect | counted |
| `go-events-holdout-06` | holdout | publish_call | NATS publish call | counted |
| `go-events-holdout-07` | holdout | publish_call | plain goroutine channel send | left alone |
| `go-events-holdout-08` | holdout | publish_call | plain net.Conn write | left alone |
| `go-events-holdout-09` | holdout | channel_construction | struct declaration with event field | left alone |
| `go-events-holdout-10` | holdout | publish_call | slog logging call with event text | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-events-first-01` | first | publish_call | Node EventEmitter emit | counted |
| `javascript-events-first-02` | first | publish_call | EventTarget dispatchEvent | counted |
| `javascript-events-first-03` | first | publish_call | BroadcastChannel postMessage | counted |
| `javascript-events-first-04` | first | publish_call | Node diagnostics_channel publish | counted |
| `javascript-events-first-05` | first | channel_construction | Node EventEmitter construction | counted |
| `javascript-events-first-06` | first | channel_construction | EventTarget construction | counted |
| `javascript-events-first-07` | first | channel_construction | BroadcastChannel construction | counted |
| `javascript-events-first-08` | first | channel_construction | MessageChannel construction | counted |
| `javascript-events-first-09` | first | broker_client | KafkaJS client construction | counted |
| `javascript-events-first-10` | first | signal_wiring | amqplib queue-to-exchange bind | counted |
| `javascript-events-first-11` | first | publish_call | function declaration named emit | left alone |
| `javascript-events-first-12` | first | publish_call | plain HTTP fetch POST | left alone |
| `javascript-events-first-13` | first | publish_call | console logging with event string | left alone |
| `javascript-events-first-14` | first | signal_wiring | ordinary arithmetic compound assignment | left alone |
| `javascript-events-holdout-01` | holdout | publish_call | EventTarget dispatchEvent call | counted |
| `javascript-events-holdout-02` | holdout | publish_call | EventEmitter emit call | counted |
| `javascript-events-holdout-03` | holdout | publish_call | BroadcastChannel postMessage call | counted |
| `javascript-events-holdout-04` | holdout | channel_construction | EventEmitter construction | counted |
| `javascript-events-holdout-05` | holdout | channel_construction | EventTarget construction | counted |
| `javascript-events-holdout-06` | holdout | channel_construction | BroadcastChannel construction | counted |
| `javascript-events-holdout-07` | holdout | channel_construction | MessageChannel construction | counted |
| `javascript-events-holdout-08` | holdout | broker_client | kafkajs Kafka client construction | counted |
| `javascript-events-holdout-09` | holdout | publish_call | amqplib channel publish call | counted |
| `javascript-events-holdout-10` | holdout | publish_call | plain socket write | left alone |
| `javascript-events-holdout-11` | holdout | publish_call | function declaration named emit | left alone |
| `javascript-events-holdout-12` | holdout | publish_call | console info log with event text | left alone |
| `javascript-events-holdout-13` | holdout | signal_wiring | arithmetic compound addition | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-events-first-01` | first | readiness_wait | select.select socket readiness wait | counted |
| `python-events-first-02` | first | readiness_wait | selectors register for readiness | counted |
| `python-events-first-03` | first | readiness_wait | select.epoll poll wait | counted |
| `python-events-first-04` | first | publish_call | tkinter virtual event_generate | counted |
| `python-events-first-05` | first | publish_call | pika AMQP basic_publish | counted |
| `python-events-first-06` | first | broker_client | kafka-python KafkaProducer construction | counted |
| `python-events-first-07` | first | publish_call | function declaration named publish | left alone |
| `python-events-first-08` | first | publish_call | plain socket sendall | left alone |
| `python-events-first-09` | first | publish_call | logging call with event string | left alone |
| `python-events-first-10` | first | signal_wiring | ordinary arithmetic compound assignment | left alone |
| `python-events-holdout-01` | holdout | publish_call | tkinter event_generate call | counted |
| `python-events-holdout-02` | holdout | readiness_wait | select.select socket readiness wait | counted |
| `python-events-holdout-03` | holdout | readiness_wait | selectors register socket readiness | counted |
| `python-events-holdout-04` | holdout | readiness_wait | selectors select readiness wait | counted |
| `python-events-holdout-05` | holdout | readiness_wait | epoll poll readiness wait | counted |
| `python-events-holdout-06` | holdout | broker_client | KafkaProducer client construction | counted |
| `python-events-holdout-07` | holdout | publish_call | pika basic_publish call | counted |
| `python-events-holdout-08` | holdout | publish_call | plain queue put between tasks | left alone |
| `python-events-holdout-09` | holdout | publish_call | function declaration named publish | left alone |
| `python-events-holdout-10` | holdout | publish_call | logging call with event text | left alone |
| `python-events-holdout-11` | holdout | publish_call | plain socket sendall | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-events-first-01` | first | channel_construction | tokio broadcast channel construction | counted |
| `rust-events-first-02` | first | readiness_wait | mio Poll readiness wait | counted |
| `rust-events-first-03` | first | publish_call | plain channel tx.send | left alone |
| `rust-events-first-04` | first | publish_call | plain TCP stream write_all | left alone |
| `rust-events-first-05` | first | publish_call | function declaration named emit | left alone |
| `rust-events-first-06` | first | publish_call | log macro with event string | left alone |
| `rust-events-holdout-01` | holdout | channel_construction | tokio broadcast channel construction | counted |
| `rust-events-holdout-02` | holdout | publish_call | redis pubsub publish call | counted |
| `rust-events-holdout-03` | holdout | publish_call | plain mpsc channel send | left alone |
| `rust-events-holdout-04` | holdout | publish_call | plain TcpStream write_all | left alone |
| `rust-events-holdout-05` | holdout | publish_call | function declaration named emit | left alone |
| `rust-events-holdout-06` | holdout | publish_call | format string with event words | left alone |

