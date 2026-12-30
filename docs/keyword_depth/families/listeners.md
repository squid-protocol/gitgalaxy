<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `listeners`

Child issue #12201 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A registration to receive from an external broadcast -- an event-listener, subscription or handler-binding call -- at its invocation

Owner rulings:

- 2026-12-26 (#12170): waiting for a file descriptor or socket to be ready (epoll_ctl, kevent, selectors.register, NIO register) is events', not listeners'.
- 2026-12-26 (#12170): installing a shutdown or crash hook (addShutdownHook, panic::set_hook) is a site, like a signal handler.
- 2026-12-26 (#12170): assigning a handler property (el.onclick = fn) is a site, as C#'s += is; assigning null is not.
- 2026-12-29 (#12170): CICS HANDLE ABEND / HANDLE CONDITION and LE CEEHDLR install a failure handler: safety's, not listeners'.
- 2026-12-29 (#12170): hooking up a handler is a site here and not an events site, in every language (C# `+=`, Qt connect, g_signal_connect, `.on(..)`).

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-26 | hidden | gemini-4-neon-high | 95/99 (95%) | 40/99 (40%) | #12178 |
| 2026-12-29 | hidden | claude-opus | 3/7 (42%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 55/66 (83%) | 17/66 (25%) | 12484 |
| 2026-12-30 | hidden | gemini-4-neon-high | 27/30 (90%) | 10/30 (33%) | 12558 |
| 2026-12-30 | hidden | gemini-4-neon-high | 32/36 (88%) | 3/36 (8%) | 12576 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| acs | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4~ | family | - | 13 | 11 | 13 | 11 | 0 |
| cobol | 2 | V4~ | 3/5 | 0/3 | 22 | 19 | 13 | 28 | 1 |
| cpp | 1 | V4~ | family | - | 12 | 13 | 17 | 8 | 0 |
| crystal | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4~ | family | - | 12 | 12 | 16 | 8 | 0 |
| css | 3 | V0 | - | - | 4 | 0 | 0 | 4 | 0 |
| dart | 3 | V4~ | 8/8 | 0/3 | 12 | 11 | 16 | 7 | 0 |
| db2_sql | 2 | V4~ | 2/2 | 0/4 | 8 | 6 | 6 | 8 | 0 |
| dockerfile | 3 | V3~ | - | - | 5 | 0 | 1 | 4 | 0 |
| elixir | 3 | V4~ | 7/8 | 0/4 | 12 | 12 | 16 | 8 | 1 |
| embedded_python | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 9/10 | 0/4 | 13 | 14 | 19 | 8 | 1 |
| fsharp | 3 | V4~ | 7/9 | 0/4 | 13 | 13 | 18 | 8 | 2 |
| go | 1 | V4~ | family | - | 11 | 10 | 13 | 8 | 0 |
| groovy | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| haskell | 3 | V4~ | 4/4 | 0/4 | 8 | 8 | 8 | 8 | 0 |
| hcl | 3 | V0 | - | - | 4 | 0 | 0 | 4 | 1 |
| hlasm | 2 | V4~ | 4/8 | 0/4 | 14 | 12 | 17 | 9 | 6 |
| html | 3 | V3~ | - | - | 10 | 0 | 6 | 4 | 0 |
| java | 1 | V4~ | family | - | 14 | 13 | 18 | 9 | 0 |
| javascript | 1 | V4~ | family | - | 13 | 13 | 18 | 8 | 0 |
| julia | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V4~ | family | - | 13 | 14 | 19 | 8 | 0 |
| livecode | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V4~ | 2/3 | 0/4 | 8 | 7 | 7 | 8 | 2 |
| makefile | 3 | V3~ | - | - | 5 | 0 | 1 | 4 | 0 |
| matlab | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V4~ | 9/9 | 1/4 | 14 | 13 | 19 | 8 | 1 |
| ocaml | 3 | V4~ | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| perl | 3 | V4~ | 4/4 | 0/4 | 8 | 8 | 8 | 8 | 0 |
| php | 1 | V4~ | family | - | 13 | 13 | 18 | 8 | 0 |
| pli | 2 | V4~ | 2/7 | 0/4 | 14 | 11 | 12 | 13 | 7 |
| postgresql | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| python | 1 | V4~ | family | - | 13 | 13 | 16 | 10 | 0 |
| r | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V4~ | family | - | 11 | 11 | 14 | 8 | 0 |
| rust | 1 | V4~ | family | - | 10 | 10 | 12 | 8 | 0 |
| scala | 3 | V4~ | 9/9 | 0/4 | 12 | 13 | 17 | 8 | 0 |
| scheme | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V4~ | 5/6 | 0/4 | 9 | 10 | 11 | 8 | 1 |
| sqlite | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V4~ | family | - | 13 | 14 | 19 | 8 | 0 |
| tcl | 3 | V4~ | 6/7 | 0/4 | 9 | 11 | 12 | 8 | 1 |
| typescript | 3 | V4~ | 8/8 | 0/4 | 13 | 12 | 17 | 8 | 0 |
| yaml | 3 | V3~ | - | - | 7 | 0 | 3 | 4 | 1 |
| zscript | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| event_handler | 7 | 6 | 9 | 2 | 10 | 12 | 9 | 11 | 7 | 5 | 1 | 6 |
| message_consumer | 2 | 3 | 3 | 2 | 4 | 4 | 2 | 3 | 2 | 2 | 2 | . |
| observer | 2 | 2 | 3 | 2 | 5 | 2 | 6 | 3 | 3 | 5 | 3 | 7 |
| other | 4 | 5 | 4 | 4 | 5 | 4 | 5 | 4 | 5 | 4 | 6 | 4 |
| signal | 9 | 8 | 3 | 7 | 1 | 2 | 1 | 2 | 5 | 2 | 4 | 4 |
| subscription | . | 1 | 2 | 4 | 2 | 2 | 4 | 3 | 4 | 4 | 4 | 6 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-listeners-first-01` | first | signal | C stdlib signal registration | counted |
| `c-listeners-first-02` | first | signal | POSIX sigaction registration | counted |
| `c-listeners-first-03` | first | event_handler | Linux epoll_ctl event registration | left alone (ruled: readiness registration is `events`' (owner 2026-12-26)) |
| `c-listeners-first-04` | first | observer | Linux inotify_add_watch observer | counted |
| `c-listeners-first-05` | first | event_handler | BSD kqueue kevent registration | left alone (ruled: readiness registration is `events`' (owner 2026-12-26)) |
| `c-listeners-first-06` | first | signal | libuv uv_signal_start handler | counted |
| `c-listeners-first-07` | first | event_handler | libuv uv_poll_start handler | left alone (ruled: readiness registration is `events`' (owner 2026-12-26)) |
| `c-listeners-first-08` | first | signal | GLib g_signal_connect handler | counted |
| `c-listeners-first-09` | first | message_consumer | libmosquitto MQTT topic subscribe | counted |
| `c-listeners-first-10` | first | event_handler | epoll_ctl delete removal | left alone |
| `c-listeners-first-11` | first | signal | raise signal emission | left alone |
| `c-listeners-first-12` | first | other | qsort comparator callback | left alone |
| `c-listeners-first-13` | first | signal | signal handler function declaration | left alone |
| `c-listeners-holdout-01` | holdout | signal | C signal handler | counted |
| `c-listeners-holdout-02` | holdout | signal | POSIX sigaction handler | counted |
| `c-listeners-holdout-03` | holdout | other | atexit shutdown hook | counted |
| `c-listeners-holdout-04` | holdout | event_handler | GLib g_signal_connect | counted |
| `c-listeners-holdout-05` | holdout | signal | libuv uv_signal_start | counted |
| `c-listeners-holdout-06` | holdout | observer | libuv uv_fs_event_start | counted |
| `c-listeners-holdout-07` | holdout | message_consumer | librdkafka rd_kafka_subscribe | counted |
| `c-listeners-holdout-08` | holdout | event_handler | GLib g_signal_handler_disconnect | left alone |
| `c-listeners-holdout-09` | holdout | event_handler | GLib g_signal_emit_by_name | left alone |
| `c-listeners-holdout-10` | holdout | other | epoll_ctl I/O registration | left alone |
| `c-listeners-holdout-11` | holdout | other | qsort comparator callback | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-listeners-first-01` | first | signal | std::signal handler registration | counted |
| `cpp-listeners-first-02` | first | signal | POSIX sigaction registration | counted |
| `cpp-listeners-first-03` | first | signal | Qt QObject::connect signal binding | counted |
| `cpp-listeners-first-04` | first | event_handler | Qt installEventFilter registration | counted |
| `cpp-listeners-first-05` | first | message_consumer | Qt D-Bus signal subscription | counted |
| `cpp-listeners-first-06` | first | signal | Boost.Signals2 connect registration | counted |
| `cpp-listeners-first-07` | first | event_handler | GLFW input callback registration | counted |
| `cpp-listeners-first-08` | first | message_consumer | librdkafka consumer subscribe | counted |
| `cpp-listeners-first-09` | first | signal | Qt QObject::disconnect unbind | left alone |
| `cpp-listeners-first-10` | first | event_handler | Qt postEvent dispatch | left alone |
| `cpp-listeners-first-11` | first | other | std::for_each collection callback | left alone |
| `cpp-listeners-first-12` | first | signal | signal handler function declaration | left alone |
| `cpp-listeners-holdout-01` | holdout | signal | std::signal handler | counted |
| `cpp-listeners-holdout-02` | holdout | signal | POSIX sigaction registration | counted |
| `cpp-listeners-holdout-03` | holdout | other | std::atexit shutdown hook | counted |
| `cpp-listeners-holdout-04` | holdout | other | std::set_terminate crash hook | counted |
| `cpp-listeners-holdout-05` | holdout | event_handler | Qt QObject::connect | counted |
| `cpp-listeners-holdout-06` | holdout | observer | Qt installEventFilter | counted |
| `cpp-listeners-holdout-07` | holdout | observer | Boost.Signals2 connect | counted |
| `cpp-listeners-holdout-08` | holdout | message_consumer | Kafka consumer subscribe | counted |
| `cpp-listeners-holdout-09` | holdout | subscription | RxCpp observable subscribe | counted |
| `cpp-listeners-holdout-10` | holdout | event_handler | Qt QObject::disconnect | left alone |
| `cpp-listeners-holdout-11` | holdout | event_handler | Qt emit signal | left alone |
| `cpp-listeners-holdout-12` | holdout | other | std::for_each callback | left alone |
| `cpp-listeners-holdout-13` | holdout | other | epoll_ctl fd registration | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-listeners-first-01` | first | event_handler | C# event += subscription | counted |
| `csharp-listeners-first-02` | first | subscription | IObservable.Subscribe | counted |
| `csharp-listeners-first-03` | first | signal | CancellationToken.Register | counted |
| `csharp-listeners-first-04` | first | signal | PosixSignalRegistration.Create | counted |
| `csharp-listeners-first-05` | first | event_handler | EventInfo.AddEventHandler | counted |
| `csharp-listeners-first-06` | first | observer | ChangeToken.OnChange | counted |
| `csharp-listeners-first-07` | first | event_handler | SignalR HubConnection.On | counted |
| `csharp-listeners-first-08` | first | message_consumer | RabbitMQ BasicConsume | counted |
| `csharp-listeners-first-09` | first | event_handler | C# event -= unsubscribe | left alone |
| `csharp-listeners-first-10` | first | event_handler | event invocation emission | left alone |
| `csharp-listeners-first-11` | first | other | LINQ Where/Select lambdas | left alone |
| `csharp-listeners-first-12` | first | other | arithmetic += assignment | left alone |
| `csharp-listeners-holdout-01` | holdout | event_handler | C# event += subscription | counted |
| `csharp-listeners-holdout-02` | holdout | other | AppDomain.UnhandledException crash hook | counted |
| `csharp-listeners-holdout-03` | holdout | signal | PosixSignalRegistration.Create signal hook | counted |
| `csharp-listeners-holdout-04` | holdout | subscription | IObservable.Subscribe | counted |
| `csharp-listeners-holdout-05` | holdout | event_handler | CancellationToken.Register callback | counted |
| `csharp-listeners-holdout-06` | holdout | observer | IChangeToken.RegisterChangeCallback | counted |
| `csharp-listeners-holdout-07` | holdout | message_consumer | SignalR HubConnection.On | counted |
| `csharp-listeners-holdout-08` | holdout | message_consumer | RabbitMQ.Client BasicConsume | counted |
| `csharp-listeners-holdout-09` | holdout | event_handler | C# event -= unsubscription | left alone |
| `csharp-listeners-holdout-10` | holdout | event_handler | event invocation dispatch | left alone |
| `csharp-listeners-holdout-11` | holdout | other | List.ForEach callback with numeric += | left alone |
| `csharp-listeners-holdout-12` | holdout | observer | FileSystemWatcher instantiation only | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-listeners-first-01` | first | signal | signal.Notify registration | counted |
| `go-listeners-first-02` | first | signal | signal.NotifyContext | counted |
| `go-listeners-first-03` | first | event_handler | context.AfterFunc callback | counted |
| `go-listeners-first-04` | first | event_handler | http.ServeMux.HandleFunc | counted |
| `go-listeners-first-05` | first | subscription | NATS Conn.Subscribe | counted |
| `go-listeners-first-06` | first | message_consumer | AMQP Channel.Consume | counted |
| `go-listeners-first-07` | first | observer | Viper OnConfigChange | counted |
| `go-listeners-first-08` | first | signal | signal.Stop unsubscribe | left alone |
| `go-listeners-first-09` | first | subscription | NATS Publish emission | left alone |
| `go-listeners-first-10` | first | other | slices.SortFunc comparator | left alone |
| `go-listeners-first-11` | first | signal | handler function declaration | left alone |
| `go-listeners-holdout-01` | holdout | signal | signal.Notify registration | counted |
| `go-listeners-holdout-02` | holdout | signal | signal.NotifyContext registration | counted |
| `go-listeners-holdout-03` | holdout | other | http.Server RegisterOnShutdown hook | counted |
| `go-listeners-holdout-04` | holdout | subscription | NATS Subscribe handler | counted |
| `go-listeners-holdout-05` | holdout | message_consumer | AMQP channel Consume | counted |
| `go-listeners-holdout-06` | holdout | observer | Viper OnConfigChange observer | counted |
| `go-listeners-holdout-07` | holdout | signal | signal.Stop unregistration | left alone |
| `go-listeners-holdout-08` | holdout | subscription | NATS Publish event | left alone |
| `go-listeners-holdout-09` | holdout | other | syscall.EpollCtl fd readiness | left alone |
| `go-listeners-holdout-10` | holdout | other | sort.Slice comparator callback | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-listeners-first-01` | first | event_handler | Swing addActionListener | counted |
| `java-listeners-first-02` | first | observer | PropertyChangeSupport.addPropertyChangeListener | counted |
| `java-listeners-first-03` | first | observer | WatchService Path.register | counted |
| `java-listeners-first-04` | first | signal | Runtime.addShutdownHook | counted |
| `java-listeners-first-05` | first | event_handler | NIO SelectableChannel.register | left alone (ruled: readiness registration is `events`' (owner 2026-12-26)) |
| `java-listeners-first-06` | first | subscription | Flow.Publisher.subscribe | counted |
| `java-listeners-first-07` | first | observer | JMX addNotificationListener | counted |
| `java-listeners-first-08` | first | event_handler | Spring @EventListener annotation | counted |
| `java-listeners-first-09` | first | message_consumer | RabbitMQ channel.basicConsume | counted |
| `java-listeners-first-10` | first | message_consumer | JMS setMessageListener | counted |
| `java-listeners-first-11` | first | event_handler | Swing removeActionListener | left alone |
| `java-listeners-first-12` | first | event_handler | Spring publishEvent emission | left alone |
| `java-listeners-first-13` | first | other | Collection.forEach callback | left alone |
| `java-listeners-first-14` | first | observer | PropertyChangeSupport constructor | left alone |
| `java-listeners-holdout-01` | holdout | event_handler | Swing addActionListener | counted |
| `java-listeners-holdout-02` | holdout | observer | PropertyChangeSupport listener | counted |
| `java-listeners-holdout-03` | holdout | other | Runtime.addShutdownHook | counted |
| `java-listeners-holdout-04` | holdout | other | Thread uncaught exception handler | counted |
| `java-listeners-holdout-05` | holdout | subscription | Flow.Publisher.subscribe | counted |
| `java-listeners-holdout-06` | holdout | event_handler | Spring @EventListener annotation | counted |
| `java-listeners-holdout-07` | holdout | message_consumer | JMS setMessageListener | counted |
| `java-listeners-holdout-08` | holdout | event_handler | Guava EventBus.register | counted |
| `java-listeners-holdout-09` | holdout | message_consumer | RabbitMQ basicConsume | counted |
| `java-listeners-holdout-10` | holdout | event_handler | Swing removeActionListener | left alone |
| `java-listeners-holdout-11` | holdout | event_handler | Spring publishEvent dispatch | left alone |
| `java-listeners-holdout-12` | holdout | other | NIO Selector channel registration | left alone |
| `java-listeners-holdout-13` | holdout | other | collection forEach callback | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-listeners-first-01` | first | event_handler | EventTarget.addEventListener | counted |
| `javascript-listeners-first-02` | first | event_handler | EventEmitter.on | counted |
| `javascript-listeners-first-03` | first | signal | EventEmitter.once | counted |
| `javascript-listeners-first-04` | first | event_handler | EventEmitter.addListener | counted |
| `javascript-listeners-first-05` | first | event_handler | EventEmitter.prependListener | counted |
| `javascript-listeners-first-06` | first | message_consumer | DOM on-event property | counted |
| `javascript-listeners-first-07` | first | observer | ResizeObserver.observe | counted |
| `javascript-listeners-first-08` | first | subscription | RxJS Observable.subscribe | counted |
| `javascript-listeners-first-09` | first | message_consumer | amqplib channel.consume | counted |
| `javascript-listeners-first-10` | first | event_handler | EventTarget.removeEventListener | left alone |
| `javascript-listeners-first-11` | first | event_handler | EventEmitter.emit emission | left alone |
| `javascript-listeners-first-12` | first | other | Array filter and map callbacks | left alone |
| `javascript-listeners-first-13` | first | event_handler | EventEmitter constructor | left alone |
| `javascript-listeners-holdout-01` | holdout | event_handler | DOM addEventListener | counted |
| `javascript-listeners-holdout-02` | holdout | other | window.onerror crash hook | counted |
| `javascript-listeners-holdout-03` | holdout | event_handler | EventEmitter.on handler | counted |
| `javascript-listeners-holdout-04` | holdout | event_handler | EventEmitter.once handler | counted |
| `javascript-listeners-holdout-05` | holdout | signal | Node process signal handler | counted |
| `javascript-listeners-holdout-06` | holdout | observer | MutationObserver.observe registration | counted |
| `javascript-listeners-holdout-07` | holdout | message_consumer | WebSocket onmessage handler | counted |
| `javascript-listeners-holdout-08` | holdout | subscription | RxJS Observable.subscribe | counted |
| `javascript-listeners-holdout-09` | holdout | message_consumer | amqplib channel.consume | counted |
| `javascript-listeners-holdout-10` | holdout | event_handler | DOM removeEventListener | left alone |
| `javascript-listeners-holdout-11` | holdout | event_handler | EventEmitter.emit dispatch | left alone |
| `javascript-listeners-holdout-12` | holdout | other | Array.filter callback | left alone |
| `javascript-listeners-holdout-13` | holdout | other | EventEmitter instantiation only | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-listeners-first-01` | first | observer | PropertyChangeSupport addPropertyChangeListener | counted |
| `kotlin-listeners-first-02` | first | event_handler | Android View setOnClickListener | counted |
| `kotlin-listeners-first-03` | first | observer | Android LiveData observe | counted |
| `kotlin-listeners-first-04` | first | event_handler | Android Context registerReceiver | counted |
| `kotlin-listeners-first-05` | first | observer | Android Lifecycle addObserver | counted |
| `kotlin-listeners-first-06` | first | event_handler | SharedPreferences change listener registration | counted |
| `kotlin-listeners-first-07` | first | subscription | RxJava Observable subscribe | counted |
| `kotlin-listeners-first-08` | first | message_consumer | KafkaConsumer subscribe topics | counted |
| `kotlin-listeners-first-09` | first | subscription | EventBus register subscriber | counted |
| `kotlin-listeners-first-10` | first | event_handler | Android unregisterReceiver removal | left alone |
| `kotlin-listeners-first-11` | first | event_handler | EventBus post publish | left alone |
| `kotlin-listeners-first-12` | first | other | collection forEach callback | left alone |
| `kotlin-listeners-first-13` | first | event_handler | handler function declaration | left alone |
| `kotlin-listeners-holdout-01` | holdout | other | Runtime.addShutdownHook | counted |
| `kotlin-listeners-holdout-02` | holdout | other | setDefaultUncaughtExceptionHandler | counted |
| `kotlin-listeners-holdout-03` | holdout | observer | addPropertyChangeListener | counted |
| `kotlin-listeners-holdout-04` | holdout | signal | JVM Signal.handle | counted |
| `kotlin-listeners-holdout-05` | holdout | event_handler | Android setOnClickListener | counted |
| `kotlin-listeners-holdout-06` | holdout | observer | Android LiveData.observe | counted |
| `kotlin-listeners-holdout-07` | holdout | event_handler | Android registerReceiver | counted |
| `kotlin-listeners-holdout-08` | holdout | subscription | Ktor monitor.subscribe | counted |
| `kotlin-listeners-holdout-09` | holdout | message_consumer | KafkaConsumer.subscribe | counted |
| `kotlin-listeners-holdout-10` | holdout | subscription | RxJava Observable.subscribe | counted |
| `kotlin-listeners-holdout-11` | holdout | observer | Lifecycle.removeObserver | left alone |
| `kotlin-listeners-holdout-12` | holdout | event_handler | Spring publishEvent | left alone |
| `kotlin-listeners-holdout-13` | holdout | other | Iterable.forEach callback | left alone |
| `kotlin-listeners-holdout-14` | holdout | other | Java NIO Channel.register | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-listeners-first-01` | first | signal | pcntl_signal POSIX handler | counted |
| `php-listeners-first-02` | first | observer | SplSubject attach observer | counted |
| `php-listeners-first-03` | first | event_handler | Laravel Event::listen registration | counted |
| `php-listeners-first-04` | first | subscription | Laravel Event::subscribe registration | counted |
| `php-listeners-first-05` | first | message_consumer | Laravel Redis::subscribe channel | counted |
| `php-listeners-first-06` | first | event_handler | Symfony EventDispatcher addListener | counted |
| `php-listeners-first-07` | first | subscription | Symfony EventDispatcher addSubscriber | counted |
| `php-listeners-first-08` | first | event_handler | WordPress add_action hook | counted |
| `php-listeners-first-09` | first | message_consumer | php-amqplib basic_consume consumer | counted |
| `php-listeners-first-10` | first | event_handler | Laravel Event::dispatch emit | left alone |
| `php-listeners-first-11` | first | observer | SplSubject detach removal | left alone |
| `php-listeners-first-12` | first | other | array_map collection callback | left alone |
| `php-listeners-first-13` | first | event_handler | handler method declaration | left alone |
| `php-listeners-holdout-01` | holdout | signal | pcntl_signal handler | counted |
| `php-listeners-holdout-02` | holdout | other | register_shutdown_function hook | counted |
| `php-listeners-holdout-03` | holdout | other | set_exception_handler crash hook | counted |
| `php-listeners-holdout-04` | holdout | event_handler | Laravel Event::listen | counted |
| `php-listeners-holdout-05` | holdout | subscription | Laravel Event::subscribe | counted |
| `php-listeners-holdout-06` | holdout | observer | Eloquent Model::observe | counted |
| `php-listeners-holdout-07` | holdout | event_handler | Symfony addListener | counted |
| `php-listeners-holdout-08` | holdout | event_handler | WordPress add_action hook | counted |
| `php-listeners-holdout-09` | holdout | message_consumer | php-amqplib basic_consume | counted |
| `php-listeners-holdout-10` | holdout | event_handler | Symfony dispatch event | left alone |
| `php-listeners-holdout-11` | holdout | event_handler | Symfony removeListener | left alone |
| `php-listeners-holdout-12` | holdout | other | array_map callback | left alone |
| `php-listeners-holdout-13` | holdout | event_handler | handler function declaration | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-listeners-first-01` | first | signal | signal.signal handler registration | counted |
| `python-listeners-first-02` | first | signal | asyncio add_signal_handler | counted |
| `python-listeners-first-03` | first | event_handler | tkinter widget.bind | counted |
| `python-listeners-first-04` | first | observer | tkinter Variable.trace_add | counted |
| `python-listeners-first-05` | first | event_handler | selectors BaseSelector.register | left alone (ruled: readiness registration is `events`' (owner 2026-12-26)) |
| `python-listeners-first-06` | first | event_handler | asyncio loop.add_reader | left alone (ruled: readiness registration is `events`' (owner 2026-12-26)) |
| `python-listeners-first-07` | first | signal | Django Signal.connect | counted |
| `python-listeners-first-08` | first | message_consumer | pika channel.basic_consume | counted |
| `python-listeners-first-09` | first | subscription | redis pubsub.subscribe | counted |
| `python-listeners-first-10` | first | event_handler | asyncio loop.remove_reader | left alone |
| `python-listeners-first-11` | first | subscription | redis pubsub.publish emission | left alone |
| `python-listeners-first-12` | first | other | sorted key callback | left alone |
| `python-listeners-first-13` | first | event_handler | handler function declaration | left alone |
| `python-listeners-holdout-01` | holdout | signal | signal.signal handler registration | counted |
| `python-listeners-holdout-02` | holdout | signal | asyncio loop signal handler | counted |
| `python-listeners-holdout-03` | holdout | other | atexit shutdown hook | counted |
| `python-listeners-holdout-04` | holdout | other | sys.excepthook crash hook | counted |
| `python-listeners-holdout-05` | holdout | event_handler | tkinter widget event binding | counted |
| `python-listeners-holdout-06` | holdout | observer | Django signal connect | counted |
| `python-listeners-holdout-07` | holdout | observer | SQLAlchemy event.listen | counted |
| `python-listeners-holdout-08` | holdout | subscription | redis pubsub subscribe | counted |
| `python-listeners-holdout-09` | holdout | message_consumer | pika basic_consume consumer | counted |
| `python-listeners-holdout-10` | holdout | other | atexit hook removal | left alone |
| `python-listeners-holdout-11` | holdout | subscription | redis event publish | left alone |
| `python-listeners-holdout-12` | holdout | other | selectors I/O readiness registration | left alone |
| `python-listeners-holdout-13` | holdout | event_handler | collection sort key callback | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-listeners-first-01` | first | signal | Signal.trap OS signal handler | counted |
| `ruby-listeners-first-02` | first | observer | Observable add_observer registration | counted |
| `ruby-listeners-first-03` | first | subscription | ActiveSupport::Notifications.subscribe | counted |
| `ruby-listeners-first-04` | first | subscription | ActionCable stream_from subscription | counted |
| `ruby-listeners-first-05` | first | message_consumer | Bunny AMQP queue.subscribe | counted |
| `ruby-listeners-first-06` | first | event_handler | Faye::WebSocket on event handler | counted |
| `ruby-listeners-first-07` | first | observer | Listen.to filesystem watcher | counted |
| `ruby-listeners-first-08` | first | observer | Observable delete_observer removal | left alone |
| `ruby-listeners-first-09` | first | event_handler | ActiveSupport::Notifications.instrument emit | left alone |
| `ruby-listeners-first-10` | first | other | Enumerable each collection callback | left alone |
| `ruby-listeners-first-11` | first | event_handler | handler method declaration | left alone |
| `ruby-listeners-holdout-01` | holdout | signal | Signal.trap handler | counted |
| `ruby-listeners-holdout-02` | holdout | other | at_exit shutdown hook | counted |
| `ruby-listeners-holdout-03` | holdout | observer | Observable#add_observer | counted |
| `ruby-listeners-holdout-04` | holdout | subscription | ActiveSupport::Notifications.subscribe | counted |
| `ruby-listeners-holdout-05` | holdout | subscription | ActionCable stream_from | counted |
| `ruby-listeners-holdout-06` | holdout | message_consumer | Bunny queue.subscribe | counted |
| `ruby-listeners-holdout-07` | holdout | event_handler | Wisper event .on listener | counted |
| `ruby-listeners-holdout-08` | holdout | observer | Observable#delete_observer | left alone |
| `ruby-listeners-holdout-09` | holdout | event_handler | ActiveSupport::Notifications.instrument | left alone |
| `ruby-listeners-holdout-10` | holdout | other | Enumerable#each callback | left alone |
| `ruby-listeners-holdout-11` | holdout | other | nio4r selector.register | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-listeners-first-01` | first | other | std::panic::set_hook | counted |
| `rust-listeners-first-02` | first | signal | tokio unix signal listener | counted |
| `rust-listeners-first-03` | first | subscription | tokio broadcast subscribe | counted |
| `rust-listeners-first-04` | first | signal | ctrlc::set_handler | counted |
| `rust-listeners-first-05` | first | observer | notify Watcher::watch | counted |
| `rust-listeners-first-06` | first | message_consumer | redis PubSub::psubscribe | counted |
| `rust-listeners-first-07` | first | observer | notify Watcher::unwatch | left alone |
| `rust-listeners-first-08` | first | subscription | broadcast Sender::send emission | left alone |
| `rust-listeners-first-09` | first | other | Iterator::filter callback | left alone |
| `rust-listeners-first-10` | first | event_handler | handler function declaration | left alone |
| `rust-listeners-holdout-01` | holdout | other | std::panic::set_hook crash hook | counted |
| `rust-listeners-holdout-02` | holdout | signal | tokio unix signal listener | counted |
| `rust-listeners-holdout-03` | holdout | subscription | tokio broadcast subscribe | counted |
| `rust-listeners-holdout-04` | holdout | signal | ctrlc signal handler | counted |
| `rust-listeners-holdout-05` | holdout | observer | notify Watcher::watch | counted |
| `rust-listeners-holdout-06` | holdout | message_consumer | lapin AMQP basic_consume | counted |
| `rust-listeners-holdout-07` | holdout | other | std::panic::take_hook removal | left alone |
| `rust-listeners-holdout-08` | holdout | subscription | broadcast channel send | left alone |
| `rust-listeners-holdout-09` | holdout | other | mio socket I/O readiness registration | left alone |
| `rust-listeners-holdout-10` | holdout | other | slice sort_by_key callback | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-listeners-first-01` | first | observer | NotificationCenter addObserver closure | counted |
| `swift-listeners-first-02` | first | event_handler | UIControl addTarget action | counted |
| `swift-listeners-first-03` | first | subscription | Combine Publisher sink subscription | counted |
| `swift-listeners-first-04` | first | observer | Foundation KVO observe | counted |
| `swift-listeners-first-05` | first | event_handler | UIView addGestureRecognizer | counted |
| `swift-listeners-first-06` | first | signal | DispatchSource setEventHandler | counted |
| `swift-listeners-first-07` | first | subscription | SwiftUI onReceive modifier | counted |
| `swift-listeners-first-08` | first | signal | POSIX signal handler registration | counted |
| `swift-listeners-first-09` | first | subscription | RxSwift Observable subscribe | counted |
| `swift-listeners-first-10` | first | observer | NotificationCenter post broadcast | left alone |
| `swift-listeners-first-11` | first | observer | NotificationCenter removeObserver | left alone |
| `swift-listeners-first-12` | first | other | Array map collection callback | left alone |
| `swift-listeners-first-13` | first | event_handler | objc action handler declaration | left alone |
| `swift-listeners-holdout-01` | holdout | observer | NotificationCenter.addObserver | counted |
| `swift-listeners-holdout-02` | holdout | subscription | Combine Publisher.sink | counted |
| `swift-listeners-holdout-03` | holdout | observer | KVO observe keypath | counted |
| `swift-listeners-holdout-04` | holdout | event_handler | UIControl.addTarget | counted |
| `swift-listeners-holdout-05` | holdout | event_handler | SwiftUI .onReceive | counted |
| `swift-listeners-holdout-06` | holdout | signal | POSIX signal handler | counted |
| `swift-listeners-holdout-07` | holdout | signal | DispatchSource.setEventHandler | counted |
| `swift-listeners-holdout-08` | holdout | other | NSSetUncaughtExceptionHandler crash hook | counted |
| `swift-listeners-holdout-09` | holdout | other | atexit shutdown hook | counted |
| `swift-listeners-holdout-10` | holdout | subscription | RxSwift Observable.subscribe | counted |
| `swift-listeners-holdout-11` | holdout | observer | NotificationCenter.removeObserver | left alone |
| `swift-listeners-holdout-12` | holdout | event_handler | NotificationCenter.post | left alone |
| `swift-listeners-holdout-13` | holdout | other | Sequence.forEach callback | left alone |
| `swift-listeners-holdout-14` | holdout | subscription | AnyCancellable.cancel | left alone |


478 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/listeners.json`.
