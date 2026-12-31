<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `events`

Child issue #12196 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A site that publishes into or wires up an event or message channel -- an emit or dispatch call, a broker or bus client construction -- in call form

Owner rulings:

- 2026-12-27 (#12170): Ruby ActiveSupport::Notifications.instrument is an events site (in-process publish/subscribe), not telemetry.
- 2026-12-29 (#12170): hooking up a handler (C# `button.Click += OnClick`, Qt connect, g_signal_connect, `.on(..)`, addObserver) is listeners' alone; events keeps the publish or raise and the channel or client construction.

Group taxonomy: fixed 2026-12-28 by churn worker for #12196.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-28 | first | gemini-4-neon-high | 29/29 (100%) | 11/29 (37%) | #12445 |
| 2026-12-28 | hidden | gemini-4-neon-high | 29/29 (100%) | 13/29 (44%) | #12445 |
| 2026-12-29 | first | gemini-4-neon-high | 34/34 (100%) | 8/34 (23%) | #12452 |
| 2026-12-29 | hidden | gemini-4-neon-high | 33/37 (89%) | 6/37 (16%) | #12452 |
| 2026-12-29 | hidden | claude-opus | 4/4 (100%) | - | 12484 |
| 2026-12-29 | hidden | claude-opus | 15/16 (93%) | 8/16 (50%) | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 127/152 (83%) | 35/152 (23%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 6/6 | 0/4 | 12 | 10 | 14 | 8 | 0 |
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 3/3 | 0/4 | 9 | 7 | 8 | 8 | 2 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 1/2 | 0/4 | 5 | 6 | 3 | 8 | 1 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4~ | 9/9 | 0/4 | 12 | 13 | 17 | 8 | 0 |
| cobol | 2 | V4~ | 5/6 | 0/4 | 16 | 18 | 18 | 16 | 1 |
| cpp | 1 | V4~ | 7/7 | 0/4 | 11 | 11 | 12 | 10 | 0 |
| crystal | 3 | V4~ | 6/6 | 0/3 | 9 | 9 | 11 | 7 | 0 |
| csharp | 1 | V4~ | 5/5 | 1/4 | 9 | 9 | 10 | 8 | 1 |
| css | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| dart | 3 | V4~ | 3/7 | 0/4 | 9 | 11 | 12 | 8 | 4 |
| db2_sql | 2 | V4~ | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| dockerfile | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| elixir | 3 | V4~ | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 0 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| fortran | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| fsharp | 3 | V4~ | 5/6 | 0/4 | 9 | 10 | 11 | 8 | 1 |
| go | 1 | V4~ | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 0 |
| groovy | 3 | V4~ | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 0 |
| haskell | 3 | V4~ | 5/6 | 0/4 | 10 | 10 | 12 | 8 | 1 |
| hcl | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| hlasm | 2 | V4~ | 4/4 | 0/4 | 8 | 8 | 8 | 8 | 0 |
| html | 3 | V4~ | 3/4 | 0/4 | 8 | 8 | 8 | 8 | 2 |
| java | 1 | V4~ | 8/10 | 0/4 | 13 | 14 | 19 | 8 | 2 |
| javascript | 1 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| julia | 3 | V4~ | 6/6 | 1/4 | 9 | 10 | 11 | 8 | 2 |
| kotlin | 1 | V4~ | 8/9 | 0/4 | 12 | 13 | 17 | 8 | 1 |
| livecode | 3 | V4~ | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| lua | 3 | V4~ | 3/5 | 0/4 | 10 | 9 | 11 | 8 | 2 |
| matlab | 3 | V4~ | 3/3 | 0/4 | 7 | 7 | 6 | 8 | 0 |
| nim | 3 | V4~ | 2/3 | 0/4 | 8 | 7 | 7 | 8 | 1 |
| objective-c | 3 | V4~ | 6/6 | 1/4 | 11 | 10 | 13 | 8 | 1 |
| ocaml | 3 | V4~ | 6/7 | 0/4 | 10 | 11 | 13 | 8 | 2 |
| perl | 3 | V4~ | 5/6 | 1/3 | 12 | 9 | 14 | 7 | 3 |
| php | 1 | V4~ | 5/6 | 0/4 | 9 | 10 | 11 | 8 | 1 |
| pli | 2 | V4~ | 5/6 | 0/3 | 9 | 9 | 11 | 7 | 1 |
| postgresql | 3 | V4~ | 3/3 | 0/4 | 7 | 7 | 6 | 8 | 0 |
| powershell | 3 | V4~ | 2/3 | 0/4 | 8 | 7 | 7 | 8 | 1 |
| python | 1 | V4~ | 7/7 | 0/4 | 10 | 11 | 13 | 8 | 0 |
| r | 3 | V4~ | 2/3 | 0/3 | 8 | 6 | 7 | 7 | 1 |
| ruby | 1 | V4~ | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| rust | 1 | V4~ | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| scala | 3 | V4~ | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| scheme | 3 | V4~ | 0/2 | 0/4 | 4 | 6 | 2 | 8 | 2 |
| shell | 3 | V4~ | 6/6 | 0/3 | 11 | 9 | 13 | 7 | 0 |
| solidity | 3 | V3~ | - | - | 6 | 4 | 2 | 8 | 0 |
| sqlite | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| swift | 1 | V4~ | 6/7 | 0/4 | 14 | 11 | 16 | 9 | 2 |
| tcl | 3 | V4~ | 2/3 | 0/4 | 7 | 7 | 6 | 8 | 1 |
| typescript | 3 | V4~ | 9/9 | 0/3 | 11 | 12 | 16 | 7 | 0 |
| yaml | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| zig | 3 | V4~ | 0/5 | 0/4 | 4 | 9 | 5 | 8 | 5 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| broadcast | . | . | . | 1 | . | 1 | . | . | 2 | . |
| broker | . | . | . | 2 | . | . | 1 | . | . | . |
| broker_client | . | 2 | 2 | . | 2 | . | . | 2 | . | . |
| bus | . | . | . | 2 | . | 3 | 1 | . | . | . |
| channel | . | . | . | . | . | 1 | . | . | . | . |
| channel_construction | . | . | 1 | . | 8 | . | . | . | . | 2 |
| decl | . | . | . | . | . | 1 | 1 | . | . | . |
| declaration | . | . | . | . | . | 1 | . | . | . | . |
| dispatch | 2 | . | . | 2 | . | 1 | 3 | . | 1 | . |
| emit | . | . | . | 2 | . | 4 | . | . | 1 | . |
| emitter | . | . | . | 1 | . | 1 | . | . | . | . |
| epoll | 2 | . | . | . | . | . | . | . | . | . |
| handler | 1 | . | . | 2 | . | 2 | 2 | . | 1 | . |
| instrument | . | . | . | . | . | . | . | . | 1 | . |
| io | 1 | . | . | . | . | . | 1 | . | 1 | . |
| kqueue | 1 | . | . | . | . | . | . | . | . | . |
| log | 2 | . | . | 2 | . | . | 2 | . | 1 | . |
| notify | 2 | . | . | 2 | . | 2 | . | . | 2 | . |
| poll | 6 | . | . | 2 | . | 2 | 3 | . | 2 | . |
| publish | . | . | . | 4 | . | 2 | . | . | 2 | . |
| publish_call | . | 10 | 9 | . | 14 | . | . | 11 | . | 9 |
| pubsub | . | . | . | 1 | . | 1 | . | . | . | . |
| queue | 1 | . | . | 2 | . | 1 | 1 | . | 2 | . |
| readiness_wait | . | 4 | 8 | . | . | . | . | 7 | . | 1 |
| register | . | . | . | 1 | . | 1 | . | . | . | . |
| select | 1 | . | . | 1 | . | 1 | 3 | . | 1 | . |
| signal | 2 | . | . | . | . | . | . | . | . | . |
| signal_wiring | . | 2 | . | . | 3 | . | . | 1 | . | . |
| wait | . | . | . | . | . | . | . | . | 1 | . |
| write | 1 | . | . | . | . | . | 1 | . | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-events-first-01` | first | poll | POSIX select wait | counted |
| `cpp-events-first-02` | first | poll | POSIX poll wait | counted |
| `cpp-events-first-03` | first | poll | Linux epoll_wait | counted |
| `cpp-events-first-04` | first | poll | Linux epoll_ctl registration | counted |
| `cpp-events-first-05` | first | poll | BSD kevent poll | counted |
| `cpp-events-first-06` | first | signal | Qt QObject::connect | left alone (ruled: owner ruling 2026-12-29: hooking up a handler is listeners' alone) |
| `cpp-events-first-07` | first | dispatch | Qt QCoreApplication::postEvent | counted |
| `cpp-events-first-08` | first | notify | condition_variable notify_one | left alone |
| `cpp-events-first-09` | first | io | POSIX socket send | left alone |
| `cpp-events-first-10` | first | queue | std::queue push | left alone |
| `cpp-events-first-11` | first | log | stderr output mentioning event | left alone |
| `cpp-events-holdout-01` | holdout | select | POSIX select fd wait | counted |
| `cpp-events-holdout-02` | holdout | poll | POSIX poll fd wait | counted |
| `cpp-events-holdout-03` | holdout | epoll | Linux epoll_ctl registration | counted |
| `cpp-events-holdout-04` | holdout | epoll | Linux epoll_wait readiness wait | counted |
| `cpp-events-holdout-05` | holdout | kqueue | BSD kevent readiness wait | counted |
| `cpp-events-holdout-06` | holdout | signal | Qt QObject::connect signal wiring | left alone (ruled: owner ruling 2026-12-29: hooking up a handler is listeners' alone) |
| `cpp-events-holdout-07` | holdout | dispatch | Qt QCoreApplication::postEvent dispatch | counted |
| `cpp-events-holdout-08` | holdout | notify | std::condition_variable notify_one | left alone |
| `cpp-events-holdout-09` | holdout | handler | std::signal handler registration | left alone |
| `cpp-events-holdout-10` | holdout | write | POSIX socket send write | left alone |
| `cpp-events-holdout-11` | holdout | log | std::cerr output mentioning event | left alone |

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

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-events-first-01` | first | poll | Selector.select wait | counted |
| `java-events-first-02` | first | poll | SelectableChannel.register | counted |
| `java-events-first-03` | first | bus | SubmissionPublisher construction | counted |
| `java-events-first-04` | first | publish | SubmissionPublisher.submit | counted |
| `java-events-first-05` | first | bus | PropertyChangeSupport construction | counted |
| `java-events-first-06` | first | emit | PropertyChangeSupport.firePropertyChange | counted |
| `java-events-first-07` | first | dispatch | Component.dispatchEvent | counted |
| `java-events-first-08` | first | publish | Spring publishEvent | counted |
| `java-events-first-09` | first | broker | KafkaProducer construction | counted |
| `java-events-first-10` | first | handler | ActionListener registration | left alone |
| `java-events-first-11` | first | notify | Object.notifyAll monitor signal | left alone |
| `java-events-first-12` | first | queue | BlockingQueue.put | left alone |
| `java-events-first-13` | first | log | Logger.info mentioning event | left alone |
| `java-events-holdout-01` | holdout | select | NIO Selector select | counted |
| `java-events-holdout-02` | holdout | register | NIO channel selector registration | counted |
| `java-events-holdout-03` | holdout | pubsub | SubmissionPublisher construction | counted |
| `java-events-holdout-04` | holdout | publish | SubmissionPublisher submit | counted |
| `java-events-holdout-05` | holdout | emitter | PropertyChangeSupport construction | counted |
| `java-events-holdout-06` | holdout | emit | PropertyChangeSupport firePropertyChange | counted |
| `java-events-holdout-07` | holdout | dispatch | AWT EventQueue postEvent | missed |
| `java-events-holdout-08` | holdout | broadcast | JMX NotificationBroadcasterSupport sendNotification | missed |
| `java-events-holdout-09` | holdout | publish | Spring ApplicationEventPublisher publishEvent | counted |
| `java-events-holdout-10` | holdout | broker | KafkaProducer client construction | counted |
| `java-events-holdout-11` | holdout | notify | Object monitor notifyAll | left alone |
| `java-events-holdout-12` | holdout | handler | Swing ActionListener registration | left alone |
| `java-events-holdout-13` | holdout | queue | BlockingQueue put | left alone |
| `java-events-holdout-14` | holdout | log | Logger message mentioning event | left alone |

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

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-events-first-01` | first | poll | Selector.select wait | counted |
| `kotlin-events-first-02` | first | poll | SelectableChannel.register | counted |
| `kotlin-events-first-03` | first | bus | SubmissionPublisher construction | counted |
| `kotlin-events-first-04` | first | publish | SubmissionPublisher.submit | counted |
| `kotlin-events-first-05` | first | bus | PropertyChangeSupport construction | counted |
| `kotlin-events-first-06` | first | emit | PropertyChangeSupport.firePropertyChange | counted |
| `kotlin-events-first-07` | first | bus | MutableSharedFlow construction | counted |
| `kotlin-events-first-08` | first | emit | MutableSharedFlow.tryEmit | counted |
| `kotlin-events-first-09` | first | queue | Channel.trySend | left alone |
| `kotlin-events-first-10` | first | handler | ActionListener registration | left alone |
| `kotlin-events-first-11` | first | notify | monitor notifyAll | left alone |
| `kotlin-events-first-12` | first | decl | local function named emit | left alone |
| `kotlin-events-holdout-01` | holdout | select | NIO Selector select | counted |
| `kotlin-events-holdout-02` | holdout | register | NIO channel selector registration | counted |
| `kotlin-events-holdout-03` | holdout | pubsub | SubmissionPublisher construction | counted |
| `kotlin-events-holdout-04` | holdout | publish | SubmissionPublisher submit | counted |
| `kotlin-events-holdout-05` | holdout | emitter | PropertyChangeSupport construction | counted |
| `kotlin-events-holdout-06` | holdout | emit | PropertyChangeSupport firePropertyChange | counted |
| `kotlin-events-holdout-07` | holdout | dispatch | AWT EventQueue postEvent | missed |
| `kotlin-events-holdout-08` | holdout | broadcast | MutableSharedFlow construction | counted |
| `kotlin-events-holdout-09` | holdout | emit | MutableSharedFlow emit | counted |
| `kotlin-events-holdout-10` | holdout | notify | Object monitor notify | left alone |
| `kotlin-events-holdout-11` | holdout | handler | Delegates.observable callback binding | left alone |
| `kotlin-events-holdout-12` | holdout | channel | Coroutine Channel send | left alone |
| `kotlin-events-holdout-13` | holdout | declaration | Local function named emit | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-events-first-01` | first | poll | stream_select wait | counted |
| `php-events-first-02` | first | poll | socket_select wait | counted |
| `php-events-first-03` | first | poll | curl_multi_select wait | counted |
| `php-events-first-04` | first | dispatch | Laravel Event::dispatch | counted |
| `php-events-first-05` | first | bus | Symfony EventDispatcher construction | counted |
| `php-events-first-06` | first | handler | EventDispatcher addListener | left alone |
| `php-events-first-07` | first | io | fwrite stream write | left alone |
| `php-events-first-08` | first | log | error_log mentioning event | left alone |
| `php-events-first-09` | first | decl | closure assigned to emit | left alone |
| `php-events-holdout-01` | holdout | select | stream_select readiness wait | counted |
| `php-events-holdout-02` | holdout | select | socket_select readiness wait | counted |
| `php-events-holdout-03` | holdout | select | curl_multi_select readiness wait | counted |
| `php-events-holdout-04` | holdout | dispatch | pcntl_signal_dispatch call | missed |
| `php-events-holdout-05` | holdout | dispatch | Laravel Event::dispatch call | counted |
| `php-events-holdout-06` | holdout | broker | AMQPStreamConnection broker client construction | counted |
| `php-events-holdout-07` | holdout | handler | pcntl_signal handler binding | left alone |
| `php-events-holdout-08` | holdout | write | Stream fwrite call | left alone |
| `php-events-holdout-09` | holdout | queue | SplQueue enqueue | left alone |
| `php-events-holdout-10` | holdout | log | error_log message mentioning event | left alone |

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

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-events-first-01` | first | poll | IO.select wait | counted |
| `ruby-events-first-02` | first | poll | IO#wait_readable | counted |
| `ruby-events-first-03` | first | emit | Observable#notify_observers | counted |
| `ruby-events-first-04` | first | publish | ActiveSupport::Notifications.instrument | counted |
| `ruby-events-first-05` | first | broadcast | ActionCable.server.broadcast | counted |
| `ruby-events-first-06` | first | notify | ConditionVariable#broadcast | left alone |
| `ruby-events-first-07` | first | queue | Thread::Queue#push | left alone |
| `ruby-events-first-08` | first | io | IO#write socket write | left alone |
| `ruby-events-first-09` | first | log | Logger#info mentioning event | left alone |
| `ruby-events-holdout-01` | holdout | select | IO.select socket readiness wait | counted |
| `ruby-events-holdout-02` | holdout | wait | IO#wait_readable readiness wait | counted |
| `ruby-events-holdout-03` | holdout | publish | Observable notify_observers broadcast | counted |
| `ruby-events-holdout-04` | holdout | instrument | ActiveSupport::Notifications.instrument publish | counted |
| `ruby-events-holdout-05` | holdout | broadcast | ActionCable server broadcast | counted |
| `ruby-events-holdout-06` | holdout | notify | ConditionVariable signal | left alone |
| `ruby-events-holdout-07` | holdout | handler | Signal.trap handler binding | left alone |
| `ruby-events-holdout-08` | holdout | queue | Thread Queue push | left alone |
| `ruby-events-holdout-09` | holdout | dispatch | Plain command router dispatch | left alone |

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


671 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/events.json`.
