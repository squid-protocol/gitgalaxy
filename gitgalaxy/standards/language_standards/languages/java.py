# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

from typing import Any

from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use
from gitgalaxy.standards.language_standards.identifiers import CAPITAL, ID_CONTINUE, ID_START

from .._shared_patterns import (
    CALLS_OUT_C_STYLE_GENERIC_NO_ANNOTATION,
    COMMENTED_STATEMENT_C_FAMILY,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    SIZED_ARG,
    commented_keyword_statement,
)
from .._tree_and_bytes import ARGS, CHARSET, SETID_OCTAL

# scientific (#12195): Apache Commons Math (linear algebra, decompositions, statistics) and ND4J (n-dimensional arrays), the two
# dominant JVM numeric libraries (owner ruling 2026-12-28: up to two per job). Shared with kotlin.
_JVM_SCIENTIFIC_LIBS = (
    r"\b(?:MatrixUtils|RealMatrix|RealVector|Array2DRowRealMatrix|BlockRealMatrix|ArrayRealVector|OpenMapRealMatrix"
    r"|(?:LU|QR|Cholesky|Eigen|SingularValue)Decomposition|DescriptiveStatistics|SummaryStatistics|SimpleRegression"
    r"|OLSMultipleLinearRegression|PearsonsCorrelation|NormalDistribution|Nd4j|INDArray)\b|\borg\.apache\.commons\.math3?\."
)

# #12170 ui_framework: Swing's component classes. Shared with kotlin.
_SWING_WIDGETS = (
    r"J(?:Button|ToggleButton|Label|TextField|FormattedTextField|TextArea|TextPane|EditorPane|PasswordField|CheckBox"
    r"|CheckBoxMenuItem|RadioButton|RadioButtonMenuItem|ComboBox|List|Table|Tree|ScrollPane|SplitPane|TabbedPane"
    r"|LayeredPane|DesktopPane|InternalFrame|Dialog|Window|Menu|MenuBar|MenuItem|PopupMenu|ToolBar|Slider|Spinner"
    r"|ProgressBar|ScrollBar|Separator|FileChooser|ColorChooser)"
)


def _not_after_keywords(*keywords: str) -> str:
    """#9424: negative lookbehinds so a `(` right after a control keyword (0-2 blanks) opens a condition, never a cast."""
    return "".join(rf"(?<!\b{k})(?<!\b{k}[ \t])(?<!\b{k}[ \t][ \t])" for k in keywords)


# #9780 / #9782: the type inside a cast's parentheses -- a primitive, or a (package-qualified) capitalised name, with optional type arguments and array brackets.
_JAVA_CAST_TYPE = (
    r"(?:int|long|short|byte|char|float|double|boolean|(?:[a-z]\w*\.)*[A-Z][A-Za-z0-9_]*(?:\.[A-Z][A-Za-z0-9_]*)*"
    r"(?:<[^()<>]*(?:<[^()<>]*>[^()<>]*)*>)?)(?:\s*\[\s*\])*"
)


# #9938: a declared return type -- a (qualified) name with optional array brackets and type arguments, the arguments written with the blanks
# and commas Java allows (`Map<String, Integer>`, `Map<String, List<Integer>>`, `Function<? super T, ? extends R>`); the flat form without blanks
# stays as the second alternative. Not a newline, `;`, `{`, `}` or `=` inside the brackets: a comparison is never a type.
_JAVA_RETURN_TYPE = r"(?:(?:[\w\[\]?.]|<(?:[^<>()\n;{}=]|<(?:[^<>()\n;{}=]|<[^<>()\n;{}=]*>)*>)*>)+|[\w<>\[\]?.,]+)"

# #9890: a switch label still open at the lookback's end (`case A, `, `case Point`, `case X x when x.ok`): the arrow after
# it is the arm's, not a lambda's. Parentheses must balance, so a lambda inside a `when` guard's call is still read.
_JAVA_OPEN_CASE_LABEL = (
    r"\bcase\b(?:[^;{}:()\-]|::|-(?!>)"
    r"|\((?:[^;{}()]|\([^;{}()]*\))*\))*\Z"
)


# #9769 / #9771: an atomic read-modify-write call, and a lock / unlock / acquire / release call. Shared with Kotlin.
# #12170 (owner ruling 2026-12-26): signalling a condition or latch counts too. `notify(id, n)` with arguments is a UI notification.
# serialization_parsing (#12209): the JVM's JSON / XML / object-stream calls, encode and decode, by instance as well as by type.
# A constructor or a type name is not the call (contract: "at its invocation"), so only the pre-existing type names stay.
# Standard library (ObjectInput/OutputStream, javax.xml, JAXB, XMLEncoder) plus Jackson and Gson (library ruling 2026-12-27).
# The parse receivers must name an XML reader (`saxParser`, `docBuilder`, `xmlParser`): a bare `parser.parse(` is a CLI or
# expression parser. `Transformer.transform` is XSLT as often as serialisation, so it is a ruled non-site.
_JVM_SERIALIZATION = (
    r"\b(?:ObjectMapper|ObjectInputStream|DocumentBuilder|SAXParser|readValue|readTree|fromJson)\b"
    # the factory chain that ends in a parse: `DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(in)`
    r"|\bnew(?:DocumentBuilder|SAXParser)[ \t]*\([ \t]*\)[ \t]*\.parse[ \t]*\("
    r"|\.[ \t]*(?:toJson|writeValueAsString|writeValueAsBytes|writeValue|writeObject|readObject|unmarshal|marshal|loadFromXML|storeToXML)[ \t]*\("
    r"|\b\w{0,40}(?:[Ss][Aa][Xx]|[Dd]oc(?:ument)?[Bb]uilder|[Xx][Mm][Ll])\w{0,40}\.parse[ \t]*\("
)
# telemetry (#12194): log calls on any logger-named receiver (`auditLogger.log(Level.SEVERE, ..)`, kotlin-logging's `logger.warn { }`),
# java.util.logging and System.Logger by chain, Micrometer meters, and OpenTelemetry spans (library ruling 2026-12-27: SLF4J and Log4j2
# for logs, Micrometer for metrics, OpenTelemetry for traces). Ruling 2026-12-27: only a call that records counts, so no `@Slf4j`,
# no logger or meter creation and no level check; a metric counts where a value is recorded to it.
_JVM_LOG_METHODS = r"(?:info|error|warn|warning|debug|trace|fatal|severe|fine|finer|finest|config|log|logp|logrb|entering|exiting|throwing)"
# a call's arguments, one level of nesting deep
_JVM_ARGS = r"\((?:[^()]|\([^()]{0,60}\)){0,200}\)"
_JVM_TELEMETRY = (
    r"\b(?:log|logger|LOGGER|LoggerFactory|LogManager|MDC|Tracer|Span)\.(?:info|error|warn|warning|debug|trace|log)\b"
    r"|\b\w{0,30}[Ll]ogger\." + _JVM_LOG_METHODS + r"[ \t]*[({]"
    r"|\bgetLogger\([^()\n]{0,80}\)\." + _JVM_LOG_METHODS + r"[ \t]*[({]"
    # created (or looked up) and recorded to in one chain
    r"|\b\w{0,30}(?:[Rr]egistry|[Mm]eter)\.(?:counter|timer|summary)[ \t]*"
    + _JVM_ARGS
    + r"\s{0,40}\.[ \t]*(?:increment[ \t]*\(|(?:record|recordCallable)[ \t]*[({])"
    r"|\b(?:Counter|Timer|DistributionSummary)\.builder[ \t]*\([^;]{0,300}?\.register[ \t]*\([^()\n]{0,60}\)"
    r"\s{0,40}\.[ \t]*(?:increment[ \t]*\(|(?:record|recordCallable)[ \t]*[({])"
    # a held instrument, known by its name
    r"|\b\w{0,30}(?:[Cc]ounter|COUNTER)\.(?:increment|add)[ \t]*\("
    r"|\b\w{0,30}(?:[Tt]imer|TIMER|[Hh]istogram|HISTOGRAM|[Ss]ummary|SUMMARY)\.(?:record|recordCallable)[ \t]*[({]"
    r"|\.[ \t]*(?:spanBuilder|startSpan|startActiveSpan|recordException)[ \t]*\("
)
# memory_alloc (#12170, ruling 2026-12-27): an array with a dimension, a sized collection or builder, NIO buffers, Arrays.copyOf, a manual
# capacity request, a reflective array, a foreign-memory arena and Unsafe. `new Foo()` is no site.
# #12208: the capacity factories (`HashMap.newHashMap(n)`) and `FileChannel.map`; the `SegmentAllocator` type word requests nothing.
_JVM_COLLECTION = r"(?:ArrayList|LinkedList|HashMap|HashSet|LinkedHashMap|ArrayDeque|StringBuilder|StringBuffer|Vector|PriorityQueue|ConcurrentHashMap|ByteArrayOutputStream)"
# Read by java, kotlin and groovy only: scala.py splices the constant above into its own rule.
_JVM_MORE_COLLECTIONS = r"(?:LinkedHashSet|IdentityHashMap|WeakHashMap|ArrayBlockingQueue|LinkedBlockingQueue|LinkedBlockingDeque|PriorityBlockingQueue)"
_JVM_MEMORY_ALLOC = (
    r"\b(?:Arena\.ofConfined|Arena\.ofShared|Arena\.ofAuto|Arena\.global|allocateFrom|ByteBuffer\.allocateDirect)\b"
    r"|\b(?:Byte|Char|Short|Int|Long|Float|Double)Buffer\.allocate(?:Direct)?[ \t]*\("
    r"|\bArrays\.copyOf(?:Range)?[ \t]*\(|\bArray\.newInstance[ \t]*\(|\.[ \t]*(?:ensureCapacity|allocateMemory|reallocateMemory)[ \t]*\("
    r"|\b\w{0,30}[Aa]rena\.allocate\w{0,10}[ \t]*\("
    r"|\.[ \t]*new(?:HashMap|HashSet|LinkedHashMap|LinkedHashSet|WeakHashMap)[ \t]*\((?![ \t]*(?:0[ \t]*)?\))"
    r"|\.[ \t]*map[ \t]*\(\s{0,40}(?:FileChannel\.)?MapMode\."
    r"|\bnew[ \t]+(?:"
    + _JVM_COLLECTION
    + r"|"
    + _JVM_MORE_COLLECTIONS
    + r")(?:<[^<>\n]{0,60}>)?[ \t]*\("
    + SIZED_ARG
    + r"|\bnew[ \t]+[\w.]{1,60}(?:<[^<>\n]{0,40}>)?[ \t]*(?:\[[ \t]*(?!0[ \t]*\])[^\]\s][^\]\n]{0,60}\]){1,4}"
)
_JVM_SYNC_CALLS = (
    r"\.[ \t]*(?:lock|unlock|tryLock|lockInterruptibly|unlockRead|unlockWrite|acquire|acquireUninterruptibly|tryAcquire)[ \t]*\("
    r"|\.[ \t]*(?:incrementAndGet|decrementAndGet|getAndIncrement|getAndDecrement|addAndGet|getAndAdd|getAndSet|compareAndSet"
    r"|weakCompareAndSet\w*|compareAndExchange\w*|updateAndGet|getAndUpdate|accumulateAndGet|getAndAccumulate)[ \t]*\("
    r"|\.[ \t]*(?:signal|signalAll|countDown)[ \t]*\([ \t]*\)|(?<!void )(?<!fun )\bnotify(?:All)?[ \t]*\([ \t]*\)"
)

# #12170: the socket opens and sends, RMI, the native bridges (FFM, JNA, `System.loadLibrary`) and gRPC channels and servers.
# Shared by java and groovy (kotlin and scala write their own forms of these).
_JVM_SOCKET_CALLS = (
    r"\bnew[ \t]+(?:java\.net\.)?(?:Socket|ServerSocket|DatagramSocket|MulticastSocket)[ \t]*\("
    # ruling 2026-12-29: a JNI declaration, read from `native` to `name(` so modifiers, type parameters, generic and array
    # return types and a parameter list over several lines all count (#11125: reflection no longer counts `native`).
    r"|\bnative\s{1,40}(?:(?:public|protected|private|static|final|synchronized|strictfp)\s{1,40}){0,5}"
    r"(?:@[\w.]{1,80}\s{1,40}){0,3}(?:<[^()\n;{}=]{1,120}>[ \t]*)?[\w.]{1,80}(?:<[^()\n;{}=]{1,120}>)?(?:[ \t]?\[\]){0,3}"
    r"\s{1,40}\w{1,80}[ \t]*\("
    r"|\b(?:SocketChannel|ServerSocketChannel|DatagramChannel)\.open[ \t]*\("
    r"|\b(?:socketChannel|datagramChannel)\.(?:write|send)[ \t]*\(|\b(?:socket|\w{0,30}Socket)\.send[ \t]*\("
    r"|\bLocateRegistry\.(?:create|get)Registry[ \t]*\(|\bNaming\.(?:lookup|bind|rebind)[ \t]*\(|\bUnicastRemoteObject\.exportObject[ \t]*\("
    r"|\.downcallHandle[ \t]*\(|\.upcallStub[ \t]*\(|\bNative\.load(?:Library)?[ \t]*\(|\bSystem\.load(?:Library)?[ \t]*\("
    r"|\b(?:ManagedChannelBuilder|NettyChannelBuilder|OkHttpChannelBuilder)\.for(?:Address|Target)[ \t]*\("
    r"|\b(?:NettyServerBuilder|ServerBuilder)\.for(?:Port|Address)[ \t]*\("
)

# #12204: more bridge forms every JVM language writes the same way -- a child process and its stdin pipe, socket factories and
# ZeroMQ, asynchronous and local sockets, a pipe, a WebSocket send, gRPC stubs, JMX, and native libraries.
_JVM_BRIDGE_CALLS = (
    r"\bRuntime\.(?:getRuntime\(\)\.|runtime\.)?(?:exec|load|loadLibrary)[ \t]*\(|(?<![\w.])runtime\.(?:exec|load|loadLibrary)[ \t]*\("
    r"|\.[ \t]*create(?:Server)?Socket[ \t]*\(|\.socket\([ \t]*(?:ZMQ|SocketType)\."
    r"|\bAsynchronous(?:Server)?SocketChannel\.open[ \t]*\(|\bPipe\.open[ \t]*\("
    r"|\bnew[ \t]+(?:android\.net\.)?Local(?:Server)?Socket[ \t]*\("
    r"|[pP]roc(?:ess)?\.(?:getOutputStream[ \t]*\(|outputStream\b)"
    r"|(?:\bws(?:[A-Z_]\w{0,20})?|(?:[sS]ocket|[rR]emote)(?:\(\))?)\.send(?:Text|Binary)[ \t]*\("
    r"|Grpc\.new(?:Blocking(?:V2)?|Future)?Stub[ \t]*\(|\bGrpc\.new(?:Channel|Server)Builder(?:ForPort|ForAddress)?[ \t]*\("
    r"|\bJMXConnector(?:Server)?Factory\.(?:connect|newJMXConnector(?:Server)?)[ \t]*\("
    r"|\bSymbolLookup\.libraryLookup[ \t]*\(|\bNative\.register[ \t]*\("
)

# #12170: ends a process, starts a program, runs script text, loads native code or jars, rewrites a loaded class, or wipes a store.
_JVM_RISK_CALLS = (
    r"\b(?:Runtime\.getRuntime\(\)\.(?:exec|halt|exit|load|loadLibrary)|System\.(?:exit|load|loadLibrary)|URLClassLoader\.newInstance|DefaultExecutor\(\)\.execute)[ \t]*\("
    r"|\bThread\.stop\b|\.[ \t]*(?:destroyForcibly|redefineClasses|retransformClasses|flushAll|flushDB|flushDb)[ \t]*\("
    r"|\.[ \t]*(?:downcallHandle|parseExpression|defineClass|defineHiddenClass|dropDatabase)[ \t]*\(|\bSymbolLookup\.libraryLookup[ \t]*\("
    # #12189: a forced thread stop (by the receiver's declared type or name), a world-writable mode, a runtime held in a variable
    r"|\bThread[ \t]+(?P<thread>\w{1,40})\b[^{}]{0,200}?(?<![\w.])(?P=thread)\.[ \t]*(?:stop|suspend)[ \t]*\([ \t]*\)"
    r"|(?<![\w.])(?:\w{1,30}Thread|thread)\.[ \t]*(?:stop|suspend)[ \t]*\([ \t]*\)|\bThread\.currentThread\(\)\.[ \t]*(?:stop|suspend)[ \t]*\("
    r"|\bPosixFilePermissions\.fromString[ \t]*\([ \t]*\"[r-][w-][xsS-][r-][w-][xsS-][r-]w[xtT-]\"|\.[ \t]*add[ \t]*\([ \t]*PosixFilePermission\.OTHERS_WRITE\b"
    r"|\.[ \t]*setWritable[ \t]*\([ \t]*true[ \t]*,[ \t]*false[ \t]*\)|(?<![\w.])[rR]untime\.[ \t]*(?:exec|halt|exit|load|loadLibrary)[ \t]*\("
    r"|\bgetSystemJavaCompiler[ \t]*\(|\bnew[ \t]+GroovyShell\b|\bSystem\.setSecurityManager[ \t]*\([ \t]*null\b"
    r"|(?:[eE]ngine|[cC]ompiledScript|[sS]hell)\w{0,20}(?:\([^()\n]{0,60}\))?\.[ \t]*eval(?:uate)?[ \t]*\(|(?<![\w.])(?:[pP]roc|[pP]rocess|\w{1,30}Process)\.[ \t]*destroy[ \t]*\("
    # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
    r"|(?:(?<=\.)|(?<![\w>\]][ \t])(?<!\w)|(?<=\breturn[ \t])|(?<=\belse[ \t]))(?:deleteDirectory|deleteRecursively|deleteRecursive|deleteDir|cleanDirectory|fullyDelete)[ \t]*\("
    r"|(?:[fF]s|FS|[fF]ile[sS]ystem)(?:\([^()\n]{0,60}\))?\.[ \t]*delete[ \t]*\(" + ARGS + r",[ \t]*true[ \t]*\)"
    r"|\"unix:mode\"[ \t]*,[ \t]*" + SETID_OCTAL
)

# Owner ruling 2026-12-29 (#12170): text to bytes and back. `getBytes` / `toString` need a charset (`getBytes()` alone is String's;
# `rs.getBytes("col")`, `buf.getBytes(0, dst)` read a field or a buffer). Shared with groovy, kotlin and scala.
_JVM_BYTES_TEXT = (
    r"\.[ \t]*getBytes[ \t]*\(\s*(?:\)|"
    + CHARSET
    + r")|\bnew[ \t]+(?:java\.lang\.)?String[ \t]*\(\s{0,80}(?![\s\")])|\.[ \t]*toString[ \t]*\([ \t]*"
    + CHARSET
    + r"|(?:\bUTF_(?:8|16(?:[BL]E)?)|\bUS_ASCII|\bISO_8859_1|[cC]harset|\bdefaultCharset\(\))\.(?:en|de)code[ \t]*\("
    r"|\.(?:copyFromUtf8|toStringUtf8)[ \t]*\("
)

# #12203 (owner ruling 2026-12-28: a conversion call is a cast): the reflective cast (`X.class.cast`, `asSubclass`), the static
# `Arrays/Objects/Boolean/Character.toString(x)`, the collection and array conversions, the BigDecimal / BigInteger conversions and
# their constructors, the methods also as method references. A declaration has no `.`, so it is not read. NOT read yet: the instance
# `toString()` and the `xValue()` unboxing family (#12203: two planted expected counts predate the ruling).
_JAVA_CONVERSION_METHODS = (
    r"(?:toList|toSet|toMap|toCollection|toConcurrentMap"
    r"|toUnmodifiable(?:List|Set|Map)|toArray|toCharArray|toByteArray|toLongArray|toBigInteger(?:Exact)?|toBigDecimal"
    r"|toPlainString|toEngineeringString)"
)
_JAVA_INSTANCE_CONVERSIONS = (
    r"\bclass[ \t]*(?:\.[ \t]*cast[ \t]*\(|::[ \t]*cast\b)|\.[ \t]*asSubclass[ \t]*\("
    r"|\b(?:Arrays|Objects|Boolean|Character)\.(?:toString|deepToString)[ \t]*\([ \t]*[^ \t)]"
    r"|\.[ \t]*" + _JAVA_CONVERSION_METHODS + r"[ \t]*\(|::[ \t]*" + _JAVA_CONVERSION_METHODS + r"\b"
    r"|\bnew[ \t]+(?:java\.math\.)?Big(?:Decimal|Integer)[ \t]*\((?![ \t]*\))"
)

# #12170: raw memory is `safety_bypasses`' alone (owner ruling 2026-12-26).
_JVM_UNSAFE_CALLS = r"\bUnsafe\.getUnsafe[ \t]*\(|\b(?:unsafe|UNSAFE|theUnsafe|U)\.[ \t]*(?:get|put|allocate|reallocate|free|copy|set)[A-Z]?\w{0,30}[ \t]*\("

_JVM_LISTENER_CALLS = (
    # #12170: shutdown and crash hooks (owner ruling 2026-12-26), queue consumers, a directory watch, a signal handler. Registering a
    # channel with a selector is `events`'.
    r"|\.[ \t]*(?:addShutdownHook|set(?:Default)?UncaughtExceptionHandler|basicConsume)[ \t]*[({]"
    r"|\.[ \t]*register[ \t]*\([^()\n]{0,200}\b(?:StandardWatchEventKinds\.|ENTRY_(?:CREATE|MODIFY|DELETE)\b)|\bSignal\.handle[ \t]*\("
)
_JVM_TEST_SKIPS = (
    # #12170: JUnit 5's conditional annotations, TestNG's switch, and the exceptions that skip a running test
    r"|@Enabled(?:If|On|For)\w{0,40}|@Test[ \t]*\([^()\n]{0,200}\benabled[ \t]*=[ \t]*false\b"
    r"|\bthrow[ \t]+(?:new[ \t]+)?(?:SkipException|TestAbortedException|AssumptionViolatedException)\b"
)


# #12190: IDE, Sonar and Checkstyle suppressions are comments, counted from the raw text; the other arms consume strings
# and comments.
_JAVA_RAW_SUPPRESSIONS = (
    r"(?P<hit>(?://|/\*)[ \t]*+(?:noinspection\b|NOSONAR\b|CHECKSTYLE[:.][ \t]?OFF\b))[^\n]*"
    r"|\"\"\"(?s:.*?)(?:\"\"\"|\Z)"
    r"|\"(?:\\.|[^\"\\\n])*+\"?|'(?:\\.|[^'\\\n])*+'?|/\*(?s:.*?)(?:\*/|\Z)|//[^\n]*"
)

DEFINITION: dict[str, Any] = {
    "raw_directive_rules": {"safety_bypasses": re.compile(_JAVA_RAW_SUPPRESSIONS)},
    "_meta": {
        "target_version": "Java 25 (Project Loom, Panama, Amber) / Spring Boot 3.4+",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard modern suffixes, server-side templates, and embedded scripting formats.
    "extensions": [".java", ".jav", ".jsp", ".jspf", ".jspx", ".jws", ".bsh"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Extensionless build/config scripts and tooling configs that are secretly pure code.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Sibling extensions, package manifests, and lockfiles to resolve ambiguous files.
    "discriminators": [
        ".java",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "settings.gradle",
        "build.xml",
        "mvnw",
        "gradlew",
        ".classpath",
        ".project",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1.
    "shebangs": ["java", "jshell"],
    # UPGRADED: Maps to Family 1 (Standard C)
    # Rationale: Uses '//' for line-level literature; multi-line literature
    # (/* */) is handled by the Section 2.3.C.3 Heuristic Pass.
    "lexical_family": "standard_block",
    # #3600: an import path is never a string literal here, so a `"""` block (a raw
    # string / text block -- test fixtures full of example source) is blanked before
    # `_dependency_capture` runs. Lazy with a fixed terminator: linear per block.
    "import_capture_blank": r'"""[\s\S]*?"""',
    # #10715: an `import` after a `;` inside a string is text. TOP LEVEL, never inside `rules` (#2806).
    # The closing quote is optional so an unclosed one is read once, not once per later quote.
    "import_skip_literal_spans": r"\"(?:[^\"\\\n]|\\.)*+\"?|'(?:[^'\\\n]|\\.)*+'?",
    # #3544: `import a.b.C` is .../a/b/C.java, so a candidate must end in a/b/C even when it
    # is the only C.java (network_risk_sensor.py).
    "import_path_mirrors_module_path": True,
    # #3554: `import static a.b.C.member` and a nested `a.b.Outer.Inner` name something inside a
    # class file; when the full name resolves to nothing the resolver retries the enclosing class.
    "imports_may_name_member": True,
    # #3497: JCICS (com.ibm.cics.server) calls become CICS call sites and resource
    # operations (core/jcics.py) via mainframe_boundary's `java` dialect -- the
    # #3200 boundary_extraction pattern; a file without the import costs one scan.
    "boundary_extraction": "java",
    "scarcity_bounds_dialect": "java",
    "temporal_verbs_dialect": "java",
    # #3835: record each callee's argument counts at its call sites, so the call
    # resolver can choose among same-named overloads (call_resolver.OVERLOAD_LANGS).
    "calls_out_arities": True,
    # #8161 (J1): with the counts, each call site's argument types and each method's declared parameter types
    # (core/java_arg_types.py), so the resolver can choose among overloads of one arity
    "calls_out_arg_types": True,
    # Receiver types for the call resolver's `typed` step: `Gson gson = ...` / a parameter
    # `JsonReader in` / a field types `gson.toJson()` / `in.peek()` (detector._java_receiver_types).
    "calls_out_receiver_types": True,
    # #9939 / #9940: the `doc` count of a Java file is read from the raw text by a scan that steps over what is not a doc comment -- a string, a text
    # block, a char literal, a `//` line, any plain block comment (comments do not nest, so a `/**` inside `/* ... */` is text) -- and yields one `hit` per
    # `/** ... */` block (not the `/**/`, `/***` banner and one-line `/*** t ***/` forms) and per bare doc tag outside any block (`@Operation`, `@Schema`,
    # a tag after `///`). The engine's `doc` rule below still answers the rule-level tests; the file and function counts come from this scan.
    "doc_block_scan": re.compile(
        r"(?P<hit>/\*\*(?!/|\*\*|\*[^\n]{0,200}\*\*/)(?:(?!\*/)[\s\S]){0,15000}\*/"
        r"|@param\b|@return\b|@throws\b|@deprecated\b|@see\b|@since\b|@apiNote\b|@implSpec\b|@Operation\b|@Schema\b)"
        r"|/\*[\s\S]*?(?:\*/|\Z)"
        r"|\"\"\"[\s\S]*?(?:\"\"\"|\Z)|\"(?:\\.|[^\"\\\n])*\"|'(?:\\[^'\n]{1,8}|[^'\\\n])'"
        r"|(?<!/)//(?!/)[^\n]*",
    ),
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        # #9938-#9950: a call whose meaning is the receiver's TYPE (`client.send(req, h)`, `t.start()`, `producer.send(rec)`) counts only on a receiver the
        # file declares as that type (detector `typed_receiver` filter, `_receiver_declared_as`): per rule, the regex group that captures the receiver name ->
        # the types (and, one level, their subclasses in the file). `socket.send(b)` and `task.start()` stay out.
        "_typed_receivers": {
            "io": {
                # #12184: `send` on a datagram or channel endpoint too; `receive` / `read` / `write` only on a type that is always a file or a socket
                # (`InputStream` / `Writer` may be a byte array or a string, so they are not named).
                "r_http": ("HttpClient", "DatagramSocket", "MulticastSocket", "DatagramChannel"),
                "r_call": ("Call",),
                "r_stream": (
                    "FileInputStream",
                    "FileOutputStream",
                    "FileReader",
                    "FileWriter",
                    "RandomAccessFile",
                    "FileChannel",
                    "AsynchronousFileChannel",
                    "SocketChannel",
                    "ServerSocketChannel",
                    "AsynchronousSocketChannel",
                    "DatagramChannel",
                    "DatagramSocket",
                    "MulticastSocket",
                ),
            },
            "concurrency": {"r_thread": ("Thread",)},
            # #12205: `plus`, `format`, `toMillis`... on a value the file declares as one of these
            "time_date_logic": {
                "r_time": (
                    "Instant",
                    "Duration",
                    "LocalDate",
                    "LocalDateTime",
                    "LocalTime",
                    "ZonedDateTime",
                    "OffsetDateTime",
                    "OffsetTime",
                    "YearMonth",
                    "Period",
                    "Clock",
                    "ChronoUnit",
                    "TimeUnit",
                    "DateTimeFormatter",
                    "SimpleDateFormat",
                    "DateFormat",
                    "Date",
                    "Calendar",
                    "GregorianCalendar",
                    "Timestamp",
                )
            },
            "high_risk_execution": {"r_thread": ("Thread",)},
            "events": {
                "r_producer": (
                    "Producer",
                    "KafkaProducer",
                    "KafkaTemplate",
                    "ReactiveKafkaProducerTemplate",
                    "RabbitTemplate",
                    "AmqpTemplate",
                    "JmsTemplate",
                    "JmsMessagingTemplate",
                    "JMSProducer",
                    "MessageProducer",
                    "MessageChannel",
                    "MessagingTemplate",
                    "StreamBridge",
                )
            },
        },
        # #9941 / #9945 / #9947: io, concurrency and events read a call on a receiver of a declared type (`_typed_receivers` above): the literal shield first, then the typed-receiver test.
        "_scope_filters": {
            "branch": "outside_literals",
            "short_circuit": "outside_literals",
            # #9784: a signature-shaped line inside a text block or string declares nothing.
            "args": "outside_literals",
            "io": "outside_literals+typed_receiver",
            "concurrency": "outside_literals+typed_receiver",
            "events": "outside_literals+typed_receiver",
            "time_date_logic": "outside_literals+typed_receiver",
            "high_risk_execution": "outside_literals+typed_receiver",
            # #11121: `assertX(` / `verify(` of a name the file declares as its own method is not a framework call
            "test": "outside_literals+java_test_declared",
            "panics_and_aborts": "outside_literals+imported_ending_call",  # #12185
        },
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_C_STYLE_GENERIC_NO_ANNOTATION,  # #3359 C1 annotation guard; #4124 `X<T>(`
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                "this",
                "synchronized",
                # #3361: statement keywords here (`assert(x)`, a constructor's
                # `super(x)`); they left the global set because C's assert macro
                # and Python's super() ARE calls.
                "assert",
                "super",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Includes modern switch expressions (yield) and pattern guards (when).
        # EXCLUDES: Exceptions (throw) - moved to Error Exits. A `catch` (and `try`/`finally`) is a
        # handler, not a decision (branch_rule_contract.md corollary 1; #8867): it stays out.
        # The short-circuit `&&` / `||` open a runtime choice and count, as in every sibling C-style rule (#8867).
        # A ternary is one decision, counted at its `?`. A `:` is never one: the
        # ternary's own `:`, a `case`/`default` label's (the keyword counts the
        # arm), a statement label, the enhanced-for and assert separators. A
        # generic wildcard (`<?>`, `<? extends T>`, `Map<?, V>`) is a type.
        # #9795: `default` is an arm only as a switch label (`default:` / `default ->`); an interface `default` method and an annotation element's
        # `default 5` are modifiers. #9796: `yield` ends a switch-expression arm and opens no choice; `when` is the Java 21 pattern guard only (a
        # `case T t when c ->` line), not a user method named `when`. Owner ruling: a `do ... while` loop counts ONCE, at its `do`: the closing
        # `} while (...)` tail is not counted.
        "branch": re.compile(
            r"\b(if|else|switch|case|default(?=[ \t\n]*(?::|->))|for|(?<!\})(?<!\}[ \t])(?<!\}[ \t][ \t])while|do"
            r"|when(?=[^;{}\n]*?(?:->|:(?!:))))\b|\?(?![ \t]*(?:[>,]|extends\b|super\b))"
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments)
        # Captures method/constructor params and lambdas. Bounded to prevent ReDoS.
        "args": re.compile(
            # =====================================================================
            # [ THE GHOST ARGS SHIELD (JAVA) ]
            # Same architectural fix as C#. Demands structural proof to separate
            # definitions from invocations.
            # Branch 1: Standard Methods MUST have a return type.
            # Branch 2: Constructors MUST be anchored to `{` or `throws`.
            # Branch 3: Standard lambdas (a `::` method reference declares nothing, #9786).
            # QUADRATIC BLOWUP FIX: Branch 3's bare-identifier lambda form
            # (`[a-zA-Z_$][\w_$]*` with no \b anchor, unlike Branches 1/2
            # which are `^`-anchored) got retried at every position in a
            # long `->`-less line, backtracking O(n) per position for
            # O(n^2) total (same bug found and fixed in javascript's args).
            # Bounded to {0,100}; real identifiers don't get that long.
            # RULE 11 FIX (epic #813/#816): Branch 1's generic-bound modifier
            # alternative was a flat `<[^>]*>`, truncating at the first `>` and
            # breaking any single-line one-level-nested generic bound (e.g.
            # `public static <T, U extends Comparable<U>> T Foo(T a, U b) {` --
            # the same Rule 11 shape already fixed elsewhere; see
            # how_to_add_a_language.md). Widened to the established
            # one-level-nesting idiom `<(?:[^<>]|<[^<>]*>)*>`.
            # =====================================================================
            # #1209: parameter-list span wrapped in its own capture group
            # in branches 1/2/3 (was only reachable via group(0), the
            # whole match including the annotation/modifier/return-type/
            # name prefix, or for lambdas nothing at all) so detector.py's
            # counter isolates just the real parameter text -- the
            # whole-match fallback overcounted every zero/one-arg
            # signature by +1 the same way Python's did (#1199). Name
            # groups added to branches 1/2 too, purely so existing
            # extraction tests keep passing. The bare `::` method-
            # reference alternative is left alone -- it has no name or
            # parameter list to capture at all.
            r"(?:"
            # 1. Standard Methods
            # #2091 (sibling gap to #1486/#1489): the modifier-repeat group
            # only allowed annotations at the very start (before any
            # modifier), not interleaved between a generic type parameter
            # and the return type -- but JSpecify/Checker Framework
            # return-type annotations (`private <T> @Nullable T foo(...)`,
            # common in modern Spring code) sit exactly there. func_start's
            # own equivalent modifier group already got this exact fix in
            # #1486/#1489 (`@[\w.]+(?:\(...\))?` as one of its repeated
            # alternatives); args' Branch 1 never got the matching fix, so
            # a signature
            # with an interleaved annotation failed this whole branch and
            # fell through to Branch 3, incidentally matching an unrelated
            # lambda inside the function's own BODY and misattributing its
            # tiny arg count as the function's real parameter count
            # (confirmed: `Binder.java`'s `handleBindResult`, 6 real params,
            # measured 1 -- borrowed from a `(dataObjectBinder) ->` lambda
            # three lines into the body).
            r"^[ \t]*(?:@[\w.]+(?:\([^)]*\))?[ \t\n]*){0,5}(?!(?:new|return|throw|if|else|while|for|switch|catch)\b)(?:(?:public|protected|private|static|final|abstract|synchronized|native|default|strictfp|<(?:[^<>]|<[^<>]*>)*>|@[\w.]+(?:\([^)]*\))?)[ \t\n]+){0,5}(?:"
            + _JAVA_RETURN_TYPE
            + r"[ \t\n]+)(["
            + ID_CONTINUE
            + r"]+)[ \t\n]*(\([^)]*\))|"
            # 2. Constructors
            r"^[ \t]*(?:@[\w.]+(?:\([^)]*\))?[ \t\n]*){0,5}(?!(?:new|return|throw|if|else|while|for|switch|catch)\b)(?:(?:public|protected|private|static)[ \t\n]+)?(["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*)[ \t\n]*(\([^)]*\))[ \t\n]*(?:throws[ \t\n]+[\w., \t\n]+)?[{]|"
            # 3. Lambdas & Method Refs
            # #9786: a method reference (`this::toString`) names an existing callable and declares nothing (args_rule_contract.md corollary 1): no `::` arm.
            r"(\([^)]*\)|[" + ID_START + r"$][" + ID_CONTINUE + r"$]{0,100})[ \t\n]*->"
            r")",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: Access modifiers (encapsulation) and final (Immutability).
        "structural_boundaries": re.compile(
            r"\b(void|return|break|continue|import|package|class|interface|enum|record|extends|implements|var|sealed|non-sealed|permits|new|throws|module|requires|exports|opens|provides|uses)\b"
        ),
        # 4. func_start (Executable Logic Anchors)
        # ONLY executable logic blocks. EXCLUDES classes/interfaces. Steps over annotations.
        "func_start": re.compile(
            r"^[ \t]*(?:@[\w.]+(?:\([^)]*\))?[ \t\n]*){0,10}"
            # =====================================================================
            # [THE EXECUTION SHIELD]: AST-FREE HALLUCINATION PREVENTION
            # Previously, the "Instantiation Shield" only stopped `new`. However,
            # execution verbs like `return TargetFunc();` or `throw TargetFunc();`
            # were being blindly swallowed by the return-type matcher, treating
            # 'return' as the data type and 'TargetFunc' as the function name!
            # FIX: Expanded the shield to explicitly abort on ALL control flow and
            # execution keywords at the start of the sequence.
            # =====================================================================
            r"(?!(?:new|return|throw|if|else|while|for|switch|catch)\b)"
            # RULE 11 FIX (epic #813/#816): the generic-bound modifier
            # alternative was a flat `<[^>]*>`, truncating at the first `>` and
            # breaking any single-line one-level-nested generic bound (e.g.
            # `public static <T, U extends Comparable<U>> T Foo(T a, U b) {`).
            # Widened to the established one-level-nesting idiom.
            r"(?:(?:public|protected|private|static|final|abstract|synchronized|native|default|<(?:[^<>]|<[^<>]*>)*>|@[\w.]+(?:\([^)]*\))?)[ \t\n]+){0,5}"
            # #1221: the return-type group used to be `{0,5}` (zero
            # allowed) with the trailing lookahead accepting EITHER `{`
            # OR `;` (the latter for abstract/interface method stubs,
            # `abstract Foo bar();`) -- but a bare call statement
            # (`next();`) has zero modifiers AND zero return-type
            # tokens too, and satisfies that same `;`-terminated shape,
            # so it false-positive-matched as a method. A real Java
            # method always has an explicit return type (even `void`)
            # UNLESS it's the constructor-shape branch this same regex
            # also intentionally matches (`public TargetFunc(int x) {`,
            # no return type but ends in `{`, never `;` -- constructors
            # can't be abstract/have no body). Split into two mutually
            # exclusive alternatives instead of making the return-type
            # group conditional on itself (a `(?(name)...)` conditional
            # would need to capture it, which shifts every downstream
            # group's number and breaks callers/tests indexing the
            # identifier capture positionally): return-type present
            # allows `;` (stub) or `{` (body); return-type absent (bare
            # call OR constructor shape) requires `{` only, since only
            # a constructor legitimately reaches this branch with no
            # return type, and constructors always have a body.
            r"(?:"
            r"(?:[a-zA-Z_$][\w<>$\[\]?.,]*[ \t\n]+){1,5}"
            r"(?!(?:if|for|while|switch|catch|synchronized|try|new|return|class|interface|enum|record)\b)(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)\s*\((?=[^)]*\)[ \t\n]*(?:throws[ \t\n]+[\w., \t\n]+)?[{;])"
            r"|"
            r"(?!(?:if|for|while|switch|catch|synchronized|try|new|return|class|interface|enum|record)\b)(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)\s*\((?=[^)]*\)[ \t\n]*\{)"
            r")",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # RULE 11 FIX (epic #813/#816): there was no generic-parameter
        # step-over between the class name and the extends/implements
        # check at all, so ANY generic class declaration (e.g.
        # `class Foo<T> extends Base<T> {`, `class Foo<T extends
        # Comparable<T>> implements Serializable {`) left the class's own
        # `<...>` unconsumed right before `extends`/`implements`, silently
        # losing the entire inheritance capture (group 2) even though the
        # class name (group 1) still matched fine.
        "class_start": re.compile(
            r"^[ \t]*(?:@[\w.]+(?:\([^)]*\))?[ \t]*){0,5}(?:(?:public|protected|private|static|final|sealed|non-sealed|abstract|strictfp)[ \t]+){0,5}(?:class|interface|enum|record)\s+(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?:\s*<(?:[^<>]|<[^<>]*>)*>)?(?:\s+(?:extends|implements)\s+([A-Za-z_$][\w_$, \t<>\?]*))?",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards, validation)
        # C1: Optional is a type name; @Immutable/@Transactional are not runtime validation.
        "safety": re.compile(
            # #9783 (owner ruling): the teardown forms -- the `try (...)` of a try-with-resources and `finally` -- are cleanup's, not safety's.
            # #9777 / #9779 / #9781: `Optional.orElse` / `orElseGet` (a fallback), the other validation calls (`Preconditions.check*`,
            # `Validate.*`, Spring's `Assert.notNull`...) and an installed uncaught-exception handler (a failure handler).
            r"\b(try\b(?![ \t\n]*\()|catch|assert|Objects\.requireNonNull|instanceof)\b|@(Valid|Validated|NotNull|NonNull|NotBlank)\b"
            r"|\.[ \t]*(?:orElse|orElseGet|getOrDefault|setDefaultUncaughtExceptionHandler|setUncaughtExceptionHandler)[ \t]*\("
            # #12186: the future's recovery arm, `orElseThrow(supplier)` (the no-argument one is safety_bypasses'), the
            # overflow-checked arithmetic and the non-finite checks.
            r"|\.[ \t]*exceptionally(?:Compose)?(?:Async)?[ \t]*\("
            r"|\.[ \t]*orElseThrow[ \t]*\((?![ \t\n]{0,40}\))"
            r"|\b(?:Strict)?Math\.(?:add|subtract|multiply|increment|decrement|negate|toInt|abs|divide|floorDiv|ceilDiv|pow)Exact[ \t]*\("
            r"|\b(?:Double|Float)(?:\.|::)(?:isNaN|isInfinite|isFinite)\b"
            # #9950: `java.util.Objects`' whole validation / fallback vocabulary beside `requireNonNull`: the fallback forms `requireNonNullElse(Get)` and the
            # bounds checks `checkIndex`, `checkFromToIndex`, `checkFromIndexSize`. `Map.getOrDefault` above is the Map's own fallback read.
            r"|\bObjects\.(?:requireNonNullElse(?:Get)?|check(?:Index|FromToIndex|FromIndexSize))[ \t]*\("
            r"|\b(?:Preconditions\.check\w+|Validate\.\w+|Assert\.(?:notNull|isTrue|isNull|hasText|hasLength|notEmpty|state|noNullElements))[ \t]*\("
        ),
        # 7. safety_bypasses (Unsafe Constructs: sprintf/strcpy/void*/any, unchecked casts)
        # #10796: a null comparison (`== null`, `!= null`, `null ==`) is the guard, not the bypass
        # #12190: also an empty `catch` of any type (first, so a broad one counts once), a cast to a generic type or a type
        # variable, `orElseThrow()` with no argument, `setAccessible(true)`, `@SafeVarargs` and `MemorySegment.reinterpret`.
        "safety_bypasses": re.compile(
            r"\bcatch\s*\([^()]{1,160}\)\s*\{\s*\}"
            r"|\([A-Z][\w.]{0,80}<(?![ \t]*\?[ \t]*>)(?:[^<>()\n;]|<[^<>()\n;]{0,80}>){1,120}>(?:\[\])*\)\s*(?!->)(?=[A-Za-z_$(])"
            r"|(?<!\bif )(?<!\bif)(?<!\bwhile )\([A-Z](?:\[\])*\)\s*(?=[A-Za-z_$])"
            r"|\.orElseThrow\s*\(\s*\)|\.setAccessible\s*\(\s*true\b|@SafeVarargs\b|\.reinterpret\s*\("
            r"|(?<![=!]=)(?<![=!]= )\bnull\b(?![ \t]*[=!]=)|return\s+null(?![ \t]*[=!]=)|\([A-Z]\w+\)\s*(?!->)[a-zA-Z_$]|catch\s*\(\s*(?:Exception|Throwable)\b|@SneakyThrows|\.get\(\)"
            # #10807: JDK, Android lint and SpotBugs suppressions, plain or qualified
            r"|@(?:\w{1,60}\.){0,8}Suppress(?:Warnings|Lint|FBWarnings)\b"
            r"|" + _JVM_UNSAFE_CALLS
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Process killers and raw memory/execution risks. EXCLUDES prints (Phase 5).
        # #2878 contract C2: `ProcessBuilder builder;` declares a variable; `new ProcessBuilder(`
        # is the site.
        # #12170: `Unsafe` moved to `safety_bypasses` (owner ruling 2026-12-26).
        "high_risk_execution": re.compile(
            _JVM_RISK_CALLS + r"|\bnew\s+(?:ProcessBuilder|URLClassLoader)\b"
            # #12189: a forced stop on any other name, counted when the file declares it a Thread (`_typed_receivers`).
            # Java only: the shared JVM arms keep to names and nearby declarations.
            r"|(?:(?<![\w.$])|(?<=\bthis\.))(?P<r_thread>[A-Za-z_$][\w$]{0,40})\.(?:stop|suspend)[ \t]*\([ \t]*\)"
        ),
        # 9. io (I/O & Network Boundaries)
        # The det port's runtime (cobolrt) is the I/O boundary of a translated COBOL program: its calls
        # stand where the COBOL had READ / WRITE / EXEC SQL, and the program itself names no File or
        # Connection. Mirrors cobol.py's io: the CICS file, browse, queue and counter operations on the
        # task (`task.write("F", () -> repo.save(e))` is a store's wiring, not an operation), the SQL
        # statements DetSql runs (close/closeAll/reset are cleanup, as COBOL's CLOSE is), and a batch
        # FD's operations on its constant-named handle, in the shapes det/gen.py writes (`ACCOUNT_FILE.open("I-O")`,
        # `.readNext()`, `.readKey(`, `.write(350)`: a COBOL open mode or a record length, so a serializer's
        # `SCHEMA.write(buf)` does not count; close is cleanup).
        "io": re.compile(
            # #8868: one hit is an operation, not a mention. The type names this rule once counted bare
            # (File, Path, Reader, Writer, Connection, Statement, Repository ...) fired on every field, parameter
            # and return type; the forms below are the calls that move the data (contract: io_rule_contract C1).
            r"\bFiles\.(?:read\w{0,24}|write\w{0,24}|copy|move|delete\w{0,12}|list|walk|lines|new[A-Z]\w{0,24}|create\w{0,24})[ \t]{0,4}\("
            r"|\bnew[ \t]{1,4}(?:Socket|ServerSocket|DatagramSocket|Scanner)[ \t]{0,4}\("
            r"|\.(?:openConnection|openStream|getInputStream|getOutputStream|sendAsync|readLine|readAllBytes|readAllLines)[ \t]{0,4}\("
            # #9941: `java.net.http.HttpClient.send(request, handler)` -- the blocking send; `send` alone is a socket's, a queue's, a producer's, so the
            # receiver must be declared an `HttpClient` (the typed-receiver filter), or be the client factory's own result.
            r"|(?:\bthis[ \t]*\.[ \t]*)?\b(?P<r_http>[A-Za-z_$][\w$]*)[ \t\n]*\.[ \t]*send[ \t]*\((?![^;\n]{0,200}?\bBodyHandlers\.)"
            # #12184: only `HttpClient.send` takes a `BodyHandlers` argument, declared receiver or not.
            r"|\.[ \t]*send(?:Async)?[ \t]*\((?=[^;\n]{0,200}?\bBodyHandlers\.)"
            # OkHttp: the call built from a request, run or queued.
            r"|\.newCall[ \t]*\((?:[^()\n]|\([^()\n]{0,100}\)){0,200}\)[ \t\n]*\.[ \t]*(?:execute|enqueue)[ \t]*\("
            r"|\bHttpClient[ \t]*\.[ \t]*new\w+[ \t]*\([^()]{0,200}\)(?:[ \t\n]*\.[ \t]*\w+[ \t]*\([^()]{0,200}\))*[ \t\n]*\.[ \t]*send[ \t]*\("
            r"|\.(?:executeQuery|executeUpdate|executeBatch|executeLargeUpdate|createNativeQuery|getResultList)[ \t]{0,4}\("
            r"|\b(?:DriverManager|dataSource)\.getConnection[ \t]{0,4}\("
            r"|\.(?:getForObject|getForEntity|postForObject|postForEntity|postForLocation|exchangeToMono|exchangeToFlux)[ \t]{0,4}\("
            r"|\bSystem\.in\.read[ \t]{0,4}\("
            r"|\btask\.(?:read|readForUpdate|rewrite|delete|deleteHeld|startbr|readnext|readprev|endbr"
            r"|readqTs|readqTsNext|writeqTs|rewriteqTs|writeqTd|getCounter)\("
            r"|\btask\.write\((?!\"[^\"\n]{0,64}\",[ \t]{0,4}\(\)[ \t]{0,4}->)"
            r"|\bDetSql\.(?:selectOne|update|updateCurrent|fetch|open)\("
            r"|\b[A-Z][A-Z0-9_]{1,63}\.(?:open\(\"(?:INPUT|OUTPUT|I-O|EXTEND)\"\)|readNext\(\)|readKey\(|(?:re)?write\(\d{1,9}\))"
            # #4191: the java.io classes that open a file are one token each (`FileInputStream` is not `File`);
            # the hit is the constructor that opens the resource. The decorators around it (BufferedReader,
            # InputStreamReader, BufferedWriter, OutputStreamWriter, PrintWriter over a writer) open nothing,
            # so `new BufferedReader(new InputStreamReader(new FileInputStream(p)))` is one hit, not three.
            r"|\bnew[ \t]{1,4}(?:FileInputStream|FileOutputStream|FileReader|FileWriter|RandomAccessFile)[ \t]{0,4}\("
            r"|\bnew[ \t]{1,4}(?:PrintWriter|PrintStream)[ \t]{0,4}\([ \t]{0,4}\""
            r"|\b(?:FileChannel|AsynchronousFileChannel)\.open\("
            # #12184: last, so every arm above wins at the same position; kept only on a declared receiver (`_typed_receivers`).
            r"|(?:\bthis[ \t]*\.[ \t]*)?\b(?!task\b)(?P<r_call>[a-z_$][\w$]*)[ \t\n]*\.[ \t]*(?:execute|enqueue)[ \t]*\("
            r"|(?:\bthis[ \t]*\.[ \t]*)?\b(?!task\b)(?P<r_stream>[a-z_$][\w$]*)[ \t\n]*\."
            r"[ \t]*(?:read|write|readFully|readNBytes|writeBytes|receive|accept|transferTo|transferFrom)[ \t]*\("
        ),
        # 10. api (Public / Exported Surface)
        # BUG FIX #2730 (api contract): a bare `\bpublic|protected\b` counted the
        # access modifier ANYWHERE in the code stream -- inside a string
        # literal, a `switch` case, a dotted name -- not only where it
        # declares something. The alternatives below anchor it to the
        # declaration it modifies, per docs/api_rule_contract.md ("a
        # declaration that makes a named function or type visible outside
        # this file"). Every quantifier is bounded (Rule 5) and the modifier
        # stepper is `{0,5}`, not `*`, so the `[ \t\n]+`-separated
        # alternation cannot nest unboundedly (the ReDoS shape swift's `open`
        # alternative was already written against).
        # Measured on the language-crucible corpus: 220 matches before, 220
        # after -- real Java writes `public` almost only in front of a
        # declaration, so this is a precision guard, not a recount.
        "api": re.compile(
            r"\b(?:public|protected)[ \t\n]+"
            r"(?:(?:static|final|abstract|synchronized|native|strictfp|default|sealed|non-sealed|transient|volatile|@[\w.]+(?:\([^)\n]{0,200}\))?)[ \t\n]+){0,5}"
            r"(?:<(?:[^<>]|<[^<>]*>){0,200}>[ \t\n]*)?"
            r"(?:class|interface|enum|record|@interface|void\b"
            r"|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$.]*(?:[ \t\n]*<(?:[^<>]|<[^<>]*>){0,200}>)?(?:\[[ \t\n]*\])*[ \t\n]+["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*[ \t\n]*[({=;,]"
            r"|[" + ID_START + r"$][" + ID_CONTINUE + r"$]*[ \t\n]*\()"
            r"|@(RestController|Controller|Service|Component|Bean|Produces|Consumes|RequestMapping|GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping|Endpoint|WebFilter)\b"
        ),
        # 11. flux (State Mutation)
        # Mutation of state. EXCLUDES final (Immutability).
        # BUG FIX (ReDoS): confirmed genuine O(n^2) scaling (0.045s/
        # 0.18s/0.71s/2.85s/11.2s for n=5k/10k/20k/40k/80k, ~4x per
        # doubling) against a long run of plain word characters with
        # no `.`/`(` anywhere: the unanchored `(?:\w+\.)?` before the
        # method-name keywords greedily consumes the whole remaining
        # run, fails to find the `.`, and backtracks one character at
        # a time -- O(n) work at each of the O(n) positions re.search
        # retries this unanchored alternative at. Bounded to
        # `\w{0,100}`, matching the fix shape used throughout this
        # sweep.
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `volatile` / `Atomic*` name mutable state and `@Setter`/`@Data` generate
            # accessors (corollary 2); the write is `x = v`, `x++`, `.set(`/`.add(`... A
            # mutator needs its receiver's dot so a setter DECLARATION (`void setX(`) is
            # not counted as a call.
            r"(?:^|[;{}])[ \t]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|\[[^\]\n]{0,80}\])*"
            r"[ \t]*(?:[-+*/%&|^]|<<|>>>?)?=(?![=>])(?![^\n(]{0,300},[ \t]*$)"
            r"|[\w)\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[A-Za-z_(*]"
            # #9789: `List.set(i, v)` / `AtomicX.set(v)` (the bare `set(`), and the Deque / putIfAbsent mutators.
            r"|\.(?:set[A-Z]\w*|set|lazySet|add|addAll|addFirst|addLast|put|putAll|putIfAbsent|remove|removeFirst|removeLast|pollFirst|pollLast"
            r"|offerFirst|offerLast|clear|replace|computeIfAbsent|merge|offer|poll|push|pop"
            r"|compareAndSet|getAndSet|incrementAndGet|decrementAndGet|addAndGet|getAndIncrement|getAndDecrement)\s*\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        "dead_code": re.compile(
            commented_keyword_statement(
                "public|private|protected|class|void|import",
                paren_keywords="if|for|while",
                semicolon_keywords="return",
            )
            + r"|"
            + COMMENTED_STATEMENT_C_FAMILY
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2672: `/\*\*` and its tags (`@param`, `@return`, ...) were
        # independent alternatives, so one javadoc block counted doc=2 (one
        # for the opener, one for each tag inside it). Match the whole block
        # as a single bounded (0,15000 chars) non-greedy span first, same
        # shape as #2658's docstring fix, so a block counts once. Bare tags
        # stay last so a tag outside any javadoc block (e.g. a real
        # `@Operation`/`@Schema` annotation) still counts.
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        # #9770: a `//` line comment is never a documentation form, so a `/** ... */` or an `@param` written after `//` on its line is text (a `///` Markdown doc comment, JDK 23, is left to its owner question): the match
        # may only start on a line before any `//` (the prefix is consumed, so a line holds one doc match). #9773: `/**/` is an empty plain block
        # comment, not the start of a doc block (the `(?!/)`), so it no longer swallows the next `*/`.
        "doc": re.compile(
            r"^(?:(?!(?<!/)//(?!/))[^\n])*?(?:/\*\*(?!/|\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|@param|@return|@throws|@deprecated|@see|@since|@apiNote|@implSpec|@Operation|@Schema)",
            re.M,
        ),
        # 14. test (Testing & Assertions)
        # #2853 contract C1: `assert[...]{1,40}\(` (was `*`) requires >=1 char after
        # `assert`, so a JUnit `assertEquals(`/`assertThat(` matches but the JLS
        # runtime `assert(cond)` statement -- a production guard, safety's -- does
        # not (the runtime `assert cond;` form was never matched here anyway). The
        # count is bounded (a real assertion name is short) so a long run of word
        # chars with no `(` can't catastrophically backtrack the `\w+\s*\(` tail.
        "test": re.compile(
            r"@(?:Test|ParameterizedTest|Before|After|BeforeEach|AfterEach|Mock|InjectMocks)|assert[A-Za-z0-9_]{1,40}\s*\(|\b(?:verify|expect|given|when)\s*\("
            # #11121: the rest of the JUnit 5 / JUnit 4 / Mockito vocabulary: the declaration and extension annotations, the
            # Mockito class named, and `mock(Foo.class)` / `spy(Foo.class)` (the class-literal argument is what keeps a user's own `mock(` out)
            r"|@(?:Nested|TestFactory|TestTemplate|RepeatedTest|DisplayName|ExtendWith|RunWith|TestInstance|Spy|Captor)\b"
            r"|\bMockito\b|\b(?:mock|spy)[ \t]{0,20}\((?=[^()\n]{0,100}\.class\b)"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(
            # #9762 / #9767: a site that hands work off in its own call form (`pool.submit(task)`, `ex.execute(r)`, `invokeAll`, `schedule*`,
            # `CompletableFuture.runAsync` / `supplyAsync`), not a type name in a signature (`ExecutorService`, `Runnable`, `Future`), `synchronized`
            # (sync_locks') or `Thread.sleep` (thread_sleeps'). `execute` / `submit` need a non-empty argument that is not a string literal, so a
            # user's own no-argument `job.execute()` and a JDBC `stmt.execute("...")` are not hand-offs. `new Thread(r).start()` is an owner question (one site or two).
            r"\b(?:VirtualThread|StructuredTaskScope|ScopedValue|Mono|Flux|Publisher)\b|@(?:Async|Scheduled)"
            r"|\.[ \t]*(?:execute|submit)[ \t]*\((?![ \t]*\))(?![ \t]*\")"
            r"|\.[ \t]*(?:invokeAll|invokeAny|schedule|scheduleAtFixedRate|scheduleWithFixedDelay)[ \t]*\("
            r"|\bCompletableFuture\.(?:run|supply)Async\b|\bThread\.(?:ofVirtual|ofPlatform|startVirtualThread)\b"
            # #9945: a thread constructed (`new Thread(r)`, package-qualified, or an anonymous subclass) and a thread started (`t.start()` on a receiver the file
            # declares a `Thread`, the typed-receiver filter). Each form alone is a site; `new Thread(r).start()` is one hand-off (the `.start()` has no named
            # receiver to type), as `producer.send(new ProducerRecord(..))` is one send. Owner Q16 (2026-12-02): awaiting a result (`future.join()` / `.get()`) is not a site. #10894 (2026-12-11 ruling): an untimed `t.join()` on a declared Thread is one (`join(ms)` is timed).
            r"|\bnew[ \t]+(?:[a-z]\w*\.)*Thread[ \t]*\("
            r"|(?:\bthis[ \t]*\.[ \t]*)?\b(?P<r_thread>[A-Za-z_$][\w$]*)[ \t\n]*\.[ \t]*(?:start|join)[ \t]*\([ \t]*\)"
            # #12170: parallel streams, and the async continuations of CompletableFuture
            + r"|\bCompletableFuture\.(?:allOf|anyOf)[ \t]*\(|\.[ \t]*parallelStream[ \t]*\(|\.[ \t]*parallel[ \t]*\([ \t]*\)|\.[ \t]*(?:then|when|handle)\w{0,20}Async[ \t]*\("
        ),
        # 16. ui_framework (UI / View Components)
        # BUG FIX: `@ModelAttribute` starts with `@` (non-word), so the
        # shared leading \b could only fire when a word char
        # immediately preceded it -- never true for how annotations are
        # actually written (preceded by whitespace or a line start).
        # Never matched at all.
        "ui_framework": re.compile(
            r"\b(?:SwingUtilities|JFrame|JPanel|javafx\.|ModelAndView|ModelMap|Model|VaadinSession|FacesContext|UIComponent)\b"
            r"|@ModelAttribute"
            # #12170: Swing / AWT components and layouts, built or subclassed (`JFrame` / `JPanel` count above).
            r"|\b(?:new|extends)[ \t]+(?:javax\.swing\.)?" + _SWING_WIDGETS + r"\b"
            r"|\bnew[ \t]+(?:BorderLayout|FlowLayout|GridLayout|GridBagLayout|GridBagConstraints|BoxLayout|CardLayout"
            r"|GroupLayout|SpringLayout)\b|\bJOptionPane\.show\w{1,40}[ \t]*\("
            r"|\.(?:setLayout|repaint|revalidate|setVisible|setContentPane|setDefaultCloseOperation|setJMenuBar)[ \t]*\("
            r"|\.add[ \t]*\([^;\n]{1,120}\b(?:BorderLayout\.[A-Z]|GridBagConstraints\b)"
            r"|(?:[pP]anel|[fF]rame|[pP]ane|[tT]oolBar|[mM]enu|[mM]enuBar|[dD]ialog|getContentPane\(\))\.add[ \t]*\("
            r"|(?:[lL]abel|[bB]utton|[bB]tn|[tT]extField|[tT]extArea|[tT]extPane|[tT]extView|[eE]ditText|[tT]itleView"
            r"|[mM]enuItem|\btv\w{0,40})\.set(?:Text|Icon|Hint)[ \t]*\("
            # #12170: JavaFX scene nodes (ASM's `new Label()` takes no argument) and scene-graph writes.
            r"|\bnew[ \t]+(?:Stage|Scene|VBox|HBox|BorderPane|GridPane|StackPane|AnchorPane|FlowPane|FXMLLoader)[ \t]*\("
            r"|\bnew[ \t]+(?:Button|Label|TextField|TextArea|CheckBox)[ \t]*\((?=[ \t]*[^ \t)])"
            r"|\.getChildren\(\)\.(?:add|addAll|setAll|remove|clear)[ \t]*\("
            # #12170: Android views.
            r"|(?<!void )\b(?:findViewById|setContentView)[ \t]*(?:<[\w.]{1,60}>[ \t]*)?\(|\.inflate[ \t]*\([ \t]*R\.layout\."
            r"|\bLayoutInflater\.from[ \t]*\(|\b(?:Toast\.makeText|Snackbar\.make)[ \t]*\("
        ),
        # 17. closures (Closures / Anonymous Functions)
        # #8863: an anonymous callable only -- a lambda `x ->` / `(a, b) ->` / `() ->`. A method reference (`Foo::bar`) names an
        # existing callable, a switch arm (`case A ->`, `default ->`) is a branch, and an annotation string (`@Contract("_ -> !null")`)
        # is text, so none counts. The arrow must follow `(`, `,`, `=`, `?`, `:`, `&&`, `||`, `->`, `return` or a line start, on a
        # line that is not a `case` / `default` label or an annotation (#9797: each lambda of a line counts, see the pattern).
        "closures": re.compile(
            # #9797: every lambda on a line counts, not one per line: a match ends at its arrow, and the next one starts right after it (`(?<=->)`), so
            # `x -> y -> z`, `a ? (p) -> 1 : (q) -> 2` and two statements on a line are each counted. #9798: a cast target `(Runnable) () -> {}` follows a `)`.
            # #9799: the line prefix steps over string and char literals as whole units, so a boundary character or arrow INSIDE a string
            # (`"usage: x -> y"`) is never taken for the lambda's own.
            r"(?:^(?![ \t]*(?:case\b|default\b|@))|(?<=->))"
            r"(?:\"(?:[^\"\\\n]|\\.)*\"|'(?:\\[^'\n]*|[^'\\\n])'|[^\n\"']){0,400}?"
            r"(?:[(,=?:)]|\breturn\b|&&|\|\||->|(?<=->)|^)[ \t]*(?:[" + ID_CONTINUE + r"]+|\([^()\n]{0,200}\))[ \t]*->",
            re.M,
        ),
        # 18. globals (Global / Shared State)
        # BUG FIX: the `public static final ... =` alternative ends on
        # `=` (non-word), so the shared trailing \b could never fire --
        # whatever follows the `=` in a real declaration (a space, then
        # the value) is never a word character. This extremely common
        # Java constant-declaration idiom never matched at all.
        # #2859 (contract C1: scope, not visibility or mutability): any class-static
        # FIELD is a program-lifetime binding, not just the `public … SCREAMING_CASE`
        # constant the #2858 rule saw. `private static final Logger LOG`,
        # `static int counter;` count; the `[=;]` terminator excludes `static`
        # methods (a `(` follows) and `static {}` initializer blocks (no name).
        "globals": re.compile(
            r"\b(?:System\.getProperty|System\.getenv|ThreadLocal|ScopedValue)\b"
            r"|\b(?:private|protected|public)?[ \t]*static[ \t]+(?:final[ \t]+)?[\w<>\[\].]+[ \t]+\w+[ \t]*[=;]"
            r"|@(?:Value|ConfigurationProperties)"
        ),
        # 19. decorators (Decorators / Annotations)
        # #9800 / #9801: every annotation counts, not only the first on a line: a second one after a space (`@Override @Deprecated`) and a method / constructor
        # parameter or record component (`put(@NonNull String key, @Nullable String value)`, after `(` or `,`). A `@` after a word character (an address in
        # text) or after `<` (a type-use annotation, an owner question) is not one.
        "decorators": re.compile(r"(?:^[ \t]*|(?<=[ \t(,]))@[\w.]+(?:\([^)]*\))?", re.M),
        # 20. generics (Generics / Type Parameters)
        # #12132: not a comparison (`x < MAX && y > 0`): a `<` with a blank on both sides, or a list holding an operator or a
        # statement mark. The diamond `new ArrayList<>()` is not counted: an empty list names no parameter (ruled 2026-12-26).
        "generics": re.compile(r"(?:(?<![ \t])<|<(?![ \t]))\s*+[A-Z?](?:[^<>&|;=(){}\"]|<|&(?!&)){0,500}+>"),
        # 21. comprehensions (Iterators / Comprehensions)
        "comprehensions": re.compile(
            r"\.(?:stream|parallelStream|map|filter|reduce|collect|flatMap|forEach|anyMatch|noneMatch|gather)\("
            # #12170: the typed maps, `allMatch`, `forEachOrdered`, `mapMulti`, and a stream's aggregates (ruling
            # 2026-12-28), which take no argument
            r"|\.(?:mapTo(?:Obj|Int|Long|Double)|flatMapTo(?:Int|Long|Double)|mapMulti|allMatch|forEachOrdered|takeWhile"
            r"|dropWhile)\(|\.(?:average|sum|summaryStatistics)\(\)"
            # #12207: the other multi-maps, `forEachRemaining`, a `peek` with an argument, `min` / `max` by a
            # comparator, a primitive stream's `min` / `max`, and `replaceAll` given a function (not a regex)
            r"|\.(?:mapMultiTo(?:Int|Long|Double)|forEachRemaining)\(|\.peek\([ \t]*(?=[^)\s])"
            r"|\.(?:min|max)\([ \t]*(?:Comparator\b|[\w.]{1,60}::)|\.(?:min|max)\(\)[ \t]*\.getAs(?:Int|Long|Double)\("
            r"|\.replaceAll\([ \t]*(?:[\w.]{1,60}::|(?:\w{1,40}|\([^()\n]{0,60}\))[ \t]*->)"
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # #12195 (owner rulings 2026-12-28): `Math` / `StrictMath` members but the utilities (abs, round, rint, min, max,
        # floor, ceil: sites in no language), the library number, random and Vector API types, and two dominant libraries:
        # Apache Commons Math (linear algebra, statistics) and ND4J (arrays). `_JVM_SCIENTIFIC_LIBS` is kotlin's too.
        "scientific": re.compile(
            r"(?:\bjava\.lang\.|(?<![\w.$]))(?:Math|StrictMath|FastMath)\.(?!(?:abs|absExact|round|rint|min|max|floor|ceil)\b)[A-Za-z_]"
            r"|\b(?:BigDecimal|BigInteger|Random|SecureRandom|ThreadLocalRandom|SplittableRandom|VectorSpecies"
            r"|(?:Float|Double|Int|Long|Short|Byte)Vector)\b|" + _JVM_SCIENTIFIC_LIBS
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Reflection and dynamic proxies. A bare `ClassLoader` type name is not a call (#8862).
        "reflection_metaprogramming": re.compile(
            # #9790 / #9791: reflection is done through instances (`m.invoke(o)`, `type.getDeclaredMethod(n)`, `f.setAccessible(true)`, `o.getClass()`,
            # `c.getAnnotation(X.class)`, `ctor.newInstance()`), each call one site; a `Field`'s `f.set(o, v)` is read off a field-named receiver (`f`,
            # `field`, `fooField`). The type name `MethodHandles` (a return type) is not a call. `getMethod(` needs an argument (`request.getMethod()`
            # is HTTP), and a `*Factory.newInstance()` is an XML / service factory, not `Constructor.newInstance`.
            # #11125: `native` and `Linker.nativeLinker` are foreign-function bridges (`ipc_rpc_bridges`, ruling 2026-12-29).
            r"\b(Class\.forName|Proxy\.newProxyInstance|ClassLoader\.|VarHandle)\b"
            r"|\bMethodHandles\.[a-z]\w*[ \t]*\(|\bArray\.(?:newInstance|getLength)[ \t]*\("
            r"|\.[ \t]*(?:getDeclared(?:Methods?|Fields?|Constructors?|Annotations?|Classes)|getMethods|getFields?|getConstructors?|getAnnotations"
            r"|isAnnotationPresent|setAccessible|invoke|invokeExact|getClassLoader|loadClass|defineClass"
            # #9949: the rest of `java.lang.Class`'s introspection of a type's own structure (its hierarchy, nesting, type parameters, record components and permitted
            # subclasses), each one call: `getInterfaces`, `getSuperclass`, `getGenericSuperclass`, `getGenericInterfaces`, `getEnclosingClass`, `getDeclaringClass`,
            # `getEnclosingMethod`, `getEnclosingConstructor`, `getNestHost`, `getNestMembers`, `getRecordComponents`, `getPermittedSubclasses`, `getTypeParameters`,
            # `getComponentType`, and the type tests `isAssignableFrom` / `isInstance`.
            r"|getInterfaces|getSuperclass|getGenericSuperclass|getGenericInterfaces|getEnclosingClass|getDeclaringClass|getEnclosingMethod"
            r"|getEnclosingConstructor|getNestHost|getNestMembers|getRecordComponents|getPermittedSubclasses|getTypeParameters|getComponentType"
            r"|isAssignableFrom|isInstance)[ \t]*\("
            r"|\.[ \t]*(?:getMethod|getAnnotation|getAnnotationsByType)[ \t]*\([ \t]*[^) \t]"
            r"|(?<!Factory)\.[ \t]*newInstance[ \t]*\(|\bgetClass[ \t]*\([ \t]*\)"
            r"|\b(?:f|fld|field|\w+Field)\.[ \t]*(?:set\w*|get\w*)[ \t]*\([ \t]*[^) \t]"
            r"|@SneakyThrows"
        ),
        # 24. import (Dependency Inclusions)
        "import": re.compile(r"^[ \t]*import\s+(?:static[ \t]+)?[\w.]+;", re.M),
        # #10715: a statement also starts after the `;` or `}` that ends the one before it on the same line.
        "_dependency_capture": re.compile(
            r"(?:^|(?<=[;}]))[ \t]*import[ \t\n]+(?:static[ \t\n]+)?([\w.*]+)[ \t\n]*;", re.M
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C1 keyed lines join @author
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        # A det port's untranslated statement is `if (true) throw new Hole("...")` (det/gen.py): named, open
        # work in the code stream, as a TODO is in the comments. Its runtime guards (`default -> throw new
        # Hole(`, `if (!...) throw new Hole(`) are not debt and do not match.
        "planned_debt": re.compile(GLOBAL_PLANNED_DEBT.pattern + r"|(?-i:\bif \(true\) throw new Hole\()", re.I),
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # BUG FIX (Rule 14, #713): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust, c,
        # cpp, csharp, groovy, shell, and sqlite earlier in this epic.
        # Bounded both quantifiers.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries (Server-Side Rendering)
        # BUG FIX: `@ResponseBody`/`@ResponseStatus` both start with `@`
        # (non-word) -- same leading-\b bug as ui_framework above.
        "ssr_boundaries": re.compile(
            r"\bnew[ \t]+(?:ModelAndView|FacesServlet|ThymeleafViewResolver)[ \t]*\("
            # #12170: not an import or a class literal, which render nothing; a JSP forward, Thymeleaf, FreeMarker, a named template file.
            r"|\.getRequestDispatcher[ \t]*\(|\b\w{0,40}[tT]emplateEngine\.process[ \t]*\(|\.getTemplate[ \t]*\([^()\n]{0,120}\)\.process[ \t]*\("
            r"|\.render[ \t]*\([ \t]*\"[^\"\n]{1,120}\.(?:html?|xhtml|jinja2?|j2|tera|hbs|mustache|ftlh?|kte|jte|stencil|leaf|tmpl|tpl)\""
            r"|@ResponseBody|@ResponseStatus"
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # BUG FIX: `@EventListener`/`@KafkaListener`/`@RabbitListener`/
        # `@JmsListener` all start with `@` -- same bug.
        "events": re.compile(
            # #9772 / #9774 / #9775: a publish call (`publisher.publishEvent(e)`, `bus.post(e)` on a bus-named receiver, `template.convertAndSend(...)`,
            # `kt.send("topic", v)` whose first argument is a topic literal, `fireEvent` / `dispatchEvent`) or a broker client construction
            # (`new KafkaProducer<>(props)`), not the type name `ApplicationEventPublisher` in a signature. `producer.send(new ProducerRecord(...))`
            # is an owner question (one site or two) and stays uncounted; a bare `.send(` / `.post(` is too common (HTTP, sockets) to be an event.
            # #9946: the JavaBeans / Swing event-source convention -- a `fire<Event>(..)` call (`support.firePropertyChange`, `fireIndexedPropertyChange`,
            # `fireVetoableChange`, `fireTableDataChanged`, an unqualified `fireStateChanged();` statement) publishes to the registered listeners; a method DECLARED
            # `fireX(` has a type or modifier before it and starts no statement. #9947: a bus or broker client CONSTRUCTED, package-qualified or not
            # (`new EventBus("main")`, `new AsyncEventBus(ex)`, `new org.apache.kafka...KafkaProducer<>(p)`): a type named `...EventBus` / `...MessageBus`, or one of the broker
            # clients (Kafka, Rabbit/AMQP, JMS, ActiveMQ, MQTT). Owner Q10 (2026-12-02): `producer.send(new ProducerRecord(..))` is ONE site, the send; the record is its payload.
            # The send is read on a receiver declared a producer / template / channel type (`_typed_receivers`), plus the topic-literal form on any receiver.
            r"\.[ \t]*(?:publishEvent|publishEvents|convertAndSend|dispatchEvent|fire[A-Z]\w*)[ \t]*\("
            r"|(?:(?m:^)|[;{}])[ \t]*fire[A-Z]\w*[ \t]*\("
            r"|\b\w*[Bb]us\.[ \t]*post[ \t]*\("
            r"|(?:\bthis[ \t]*\.[ \t]*)?\b(?P<r_producer>[A-Za-z_$][\w$]*)[ \t\n]*\.[ \t]*(?:send|sendDefault|sendAndReceive)[ \t]*\((?![ \t]*\"[^\"\n]*\"[ \t]*,)"
            r"|\.[ \t]*send[ \t]*\([ \t]*\"[^\"\n]*\"[ \t]*,"
            r"|\bnew[ \t]+(?:[a-z]\w*\.)*(?:\w*EventBus|\w*MessageBus|KafkaProducer|KafkaTemplate|RabbitTemplate|JmsTemplate|AmqpTemplate|ActiveMQConnectionFactory"
            r"|MqttClient|MqttAsyncClient)\b"
            r"|@EventListener|@KafkaListener|@RabbitListener|@JmsListener"
            # #12196: the other publish verbs (RabbitMQ, Redis / NATS `publish`, Reactor sinks, Android, Observable), a subject or sink fed by name.
            r"|\.[ \t]*(?:publish|basicPublish|sendBroadcast|sendOrderedBroadcast|postValue|notifyObservers|tryEmit\w{0,20}|emitNext|emitComplete|emitError)[ \t]*\("
            r"|\b(?:\w{0,40}(?:Subject|Processor|Emitter)|subject|processor|emitter)\.[ \t]*(?:onNext|emit|next)[ \t]*\("
            r"|\b(?:\w{0,40}Publisher|publisher)\.[ \t]*(?:submit|offer)[ \t]*\("
            r"|\bEventBus\.getDefault\(\)\.post(?:Sticky)?[ \t]*\("
            # in-process bus / pub-sub channel construction
            r"|\bnew[ \t]+(?:[a-z]\w*\.)*(?:SubmissionPublisher|PropertyChangeSupport|VetoableChangeSupport|KafkaConsumer)\b"
            r"|\bSinks\.(?:many|one|empty)[ \t]*\(|\b(?:Publish|Behavior|Replay|Async)(?:Subject|Processor)\.create\w{0,20}[ \t]*\("
            # broker clients
            r"|\bNats\.connect[ \t]*\(|\bPulsarClient\.builder[ \t]*\(|\bnew[ \t]+ConnectionFactory[ \t]*\("
            # readiness wait / registration (ruling 2026-12-26): a java.nio selector
            r"|\b(?:[a-z]\w{0,40}Selector|selector)\.[ \t]*select(?:Now)?[ \t]*\((?![ \t]*\")"
            r"|\.[ \t]*register[ \t]*\([^;{}()]{0,80}?(?:\bSelectionKey\.OP_|\b\w{0,40}[sS]elector[ \t]*,)"
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        # BUG FIX: 10 of the 12 alternatives are `@`-prefixed Spring/
        # Guice annotations -- same bug, at scale.
        "dependency_injection": re.compile(
            r"\b(?:ApplicationContext|BeanFactory)\b"
            r"|@Autowired|@Inject|@Qualifier|@Primary|@Component|@Service|@Repository|@Bean|@Configuration|@Provides"
        ),
        # 34. macros
        "macros": None,  # Java lacks preprocessor macros.
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # Project Panama (Java 22+) bridging to native memory.
        "pointers": re.compile(
            r"\b(?:MemorySegment|MemoryAddress|AddressLayout|SymbolLookup)\b"
            r"|\bValueLayout\.(?:ADDRESS(?:_UNALIGNED)?|OfAddress)\b"
            # #12170: a buffer's or segment's native address read out, and JNA's pointer types, declared or built
            r"|(?:[bB]uf(?:fer)?|[sS]egment|[sS]eg|[pP]tr|[pP]ointer|[mM]emory)\.address\(\)"
            r"|\bnew[ \t]+(?:com\.sun\.jna\.(?:ptr\.)?)?(?:Pointer|PointerByReference)[ \t]*\("
            r"|(?<![\w.] )(?<![\w.])(?:Pointer|PointerByReference)[ \t]+[a-z]\w{0,60}[ \t]*[=;]"
            r"|\b\w{0,30}(?:[Uu]nsafe|UNSAFE)(?:\(\))?\.(?:getAddress|putAddress)[ \t]*\("
        ),
        # 36. memory_alloc
        "memory_alloc": re.compile(_JVM_MEMORY_ALLOC),
        # 37. inline_asm
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(_JVM_TELEMETRY),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs)
        # BUG FIX: `\.printStackTrace\(\)` ends on `)` (non-word), so
        # the shared trailing \b could never fire. Never matched.
        "debug_prints": re.compile(
            # #9802: `System.out.format(...)` is `printf`'s alias.
            r"\b(?:System\.out\.(?:print|println|printf|format)|System\.err\.(?:print|println|printf|format))\b"
            r"|\.printStackTrace\(\)"
            # #12170 (ruling 2026-12-27): every write to the console streams, a dump addressed to one, and the stack dump
            r"|\bSystem\.(?:out|err)\.(?:write|writeBytes|append)[ \t]*\(|\bThread\.dumpStack[ \t]*\("
            r"|\.(?:list|store|dump|printStackTrace)[ \t]*\([ \t]*System\.(?:out|err)\b"
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            # #9780 / #9782: a cast whose operand is parenthesised (`(int) (a * b)`, `(Runnable) () -> {}`) and a cast to a generic, array, qualified or
            # intersection type (`(Map<String, Object>) o`, `(int[]) o`, `(a.B) o`, `(Runnable & Serializable) o`). The operand is looked at, not consumed,
            # so the inner cast of `(int) (long) x` is its own site.
            _not_after_keywords("if", "while", "for", "switch", "catch", "synchronized", "try")
            + r"\(\s*(?:"
            + _JAVA_CAST_TYPE
            + r")(?:\s*&\s*(?:"
            + _JAVA_CAST_TYPE
            + r"))*\s*\)\s*(?=[a-zA-Z_$(])"
            # Owner Q1 (2026-12-02): a conversion call is an explicit cast ("a cast expression, a conversion call or a cast keyword"). The whole static conversion family of
            # java.lang and java.time: `valueOf` on a type (`String.valueOf`, `Integer.valueOf`, `BigDecimal.valueOf`, an enum's `Color.valueOf`), `parse<X>` /
            # `decode` of the wrapper classes, the wrappers' value-to-text `toString` / `toHexString` / `toOctalString` / `toBinaryString` / `toUnsignedString`,
            # `Character`'s `forDigit` / `digit` / `getNumericValue` / `toChars`, and java.time's `parse` / `of*` / `from` factories.
            r"|\b[A-Z]\w*\.valueOf[ \t]*\("
            r"|\b(?:Byte|Short|Integer|Long|Float|Double|Boolean)\.(?:parse\w*|decode)[ \t]*\("
            r"|\b(?:Byte|Short|Integer|Long|Float|Double)\.(?:toString|toHexString|toOctalString|toBinaryString|toUnsignedString)[ \t]*\([ \t]*[^ \t)]"
            r"|\bCharacter\.(?:forDigit|digit|getNumericValue|toChars)[ \t]*\("
            r"|\b(?:Instant|Duration|Period|LocalDate(?:Time)?|LocalTime|ZonedDateTime|OffsetDateTime|OffsetTime|ZoneId|ZoneOffset|Year|YearMonth|MonthDay"
            r"|DayOfWeek|Month)\.(?:parse|of\w*|from)[ \t]*\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|"
            + _JVM_BYTES_TEXT
            # #12203: the conversions written on an instance, as a method reference or as a constructor
            + r"|"
            + _JAVA_INSTANCE_CONVERSIONS
        ),
        # 41. panics_and_aborts (Error Exits: throw/abort/System.exit/halt)
        # #9766 / #9768: `Runtime.getRuntime().exit(n)` / `.halt(n)` end the process as `System.exit` does. The bare words `halt` and `abort` are not anchored
        # (a method DECLARED `halt()` / `abort(...)`, or any unrelated call of that name, is not a process abort); the process-ending forms are named in full.
        "panics_and_aborts": re.compile(
            r"\b(throw|System\.exit)\b|\bRuntime[ \t]*\.[ \t]*getRuntime\(\)[ \t]*\.[ \t]*(?:exit|halt)\b"
            # #10894 (2026-12-11 ruling): a test framework's unconditional fail stops the running test (JUnit `Assert.fail`, `Assertions.fail`);
            # `assertX` checks stop only when they fail and stay out
            r"|\b(?:Assert|Assertions|Fail)[ \t]*\.[ \t]*fail\b"
            # #12185: Android's own-process kill, and the statically imported bare names (`imported_ending_call`
            # keeps one only when the file imports it and declares no method of that name)
            r"|\bProcess\.killProcess[ \t]*\([ \t]*(?:android\.os\.)?Process\.myPid\(\)"
            r"|(?<![\w.$])(?:fail|failBecauseExceptionWasNotThrown|shouldHaveThrown|exit)[ \t]*\("
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #9764: also a timed `wait(ms)` (a bare `wait()` waits without a timeout), `LockSupport.park*`, and a `ScheduledExecutorService.schedule*` deferral, a timed `Thread.join(ms)`.
        # `Future.get(timeout, unit)` is an owner question and stays uncounted.
        "thread_sleeps": re.compile(
            # #9942: the timed forms of the java.util.concurrent blocking API, read by the method (the receiver is a latch, condition, barrier, executor, TimeUnit...):
            # `await(n, unit)` (an `await` with an argument; a bare `await()` waits without a timeout, as a bare `wait()` does), `awaitNanos`, `awaitUntil`,
            # `awaitTermination`, `TimeUnit.timedJoin` / `timedWait`, and the timed `poll` / `offer` / `waitFor` / `exchange` / `tryTransfer` whose last argument is a TimeUnit.
            # #12170: `delay` counts as a call, not as the name of a field or variable; Guava's `sleepUninterruptibly`; a timed `tryLock` / `tryAcquire`.
            r"\b(?:Thread\.sleep|TimeUnit\.[A-Z_]+\.sleep)\b|(?<!void )\b(?:delay|sleepUninterruptibly)[ \t]*\("
            r"|\.[ \t]*(?:await[ \t]*\([ \t]*[^ \t)]|(?:awaitNanos|awaitUntil|awaitTermination|timedJoin|timedWait)[ \t]*\()"
            r"|\.[ \t]*(?:poll|offer|waitFor|exchange|tryTransfer|tryLock|tryAcquire)[ \t]*\((?:[^()\n;]|\([^()\n]{0,80}\)){0,200}?,[ \t]*(?:\w+\.)*(?:TimeUnit\.[A-Z_]+|unit)[ \t]*\)"
            r"|\b(?<!void )wait[ \t]*\([ \t]*[^ \t)]|\bLockSupport\.park\w*\b"
            r"|\.[ \t]*join[ \t]*\([ \t]*(?:\d[\d_]*[lL]?|\w+|\w+(?:\.\w+)*\([ \t]*\d[\d_]*[lL]?[ \t]*\))[ \t]*\)"
            r"|\.[ \t]*(?:schedule|scheduleAtFixedRate|scheduleWithFixedDelay)[ \t]*\("
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #8866: a ">>" closing a generic list is not a shift
        # #8863: `&` / `|` (and `&=` / `|=`) between value operands. `&&` / `||`, a multi-catch (`catch (A | B e)`) and a generic
        # bound (`<T extends A & B>`) are not bitwise: the right operand must not be followed by `|`, `>` or `{`, or be a catch parameter.
        "bitwise_ops": re.compile(
            # #9792: the operator may start a continuation line (`\n | b`), so the whitespace before it may hold a newline. #9793: the right operand
            # may itself be followed by `|` / `&` (a chain `a | b | c` counts every operator); the multi-catch union is excluded as a whole instead
            # (`catch (A | B | C e)`: types, then a parameter name, then `)`). #9794: the `&` of an intersection cast `(Runnable & Serializable) () -> {}`
            # joins two types (a capitalised operand, a `)`, then an operand), as the generic bound `<T extends A & B>` does.
            r"<<|(?:(?<=[\s)\]])>>>?|(?<=\w)>>>?(?=\w))|\^|~"
            r"|(?:[" + ID_CONTINUE + r".]|[)\]])\s+[&|]=?(?![&|=])(?=\s)"
            r"(?![ \t]*[" + ID_CONTINUE + r".$]+(?:<[^>\n]*>)?[ \t]*[>{])"
            r"(?![ \t]*(?:["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r".]*[ \t]*\|[ \t]*)*["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r".]*[ \t]+["
            + ID_CONTINUE
            + r"]+[ \t]*\))"
            r"(?![ \t]*["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r".]*(?:<[^>\n]*>)?[ \t]*\)[ \t]*(?:\(|(?!return\b|break\b|continue\b|throw\b)[A-Za-z_$]))"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            r"\bsynchronized\b|\.[ \t]*(?:get|set)(?:Acquire|Release|Volatile)[ \t]*\(|(?<!Awaitility)\.[ \t]*(?:release|await|arriveAndAwaitAdvance)[ \t]*\(|(?<![\w.])(?:this\.wait[ \t]*\(|wait[ \t]*\([ \t]*\))|(?:[lL]ock|[mM]onitor|[qQ]ueue|[mM]utex)\w{0,40}\.wait[ \t]*\(|"
            + _JVM_SYNC_CALLS
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        # #11125 C2: `final class` / `record` and a `final` method lock a hierarchy, not a binding or value.
        "immutability_locks": re.compile(
            r"\b(final\b(?![ \t]+(?:(?:static|synchronized|native|strictfp|abstract|public|protected|private)[ \t]+){0,4}"
            r"(?:class\b|record\b|(?:<[^;(){}=\n]{0,120}>[ \t]*)?[\w.$]+(?:<[^;(){}=\n]{0,120}>)?(?:\[\])*[ \t]+[\w$]+[ \t]*\())"
            # #12132: a name `immutable` is not a lock (C3), and `Object.freeze` is JavaScript.
            r"|unmodifiable[A-Z]\w*)\b"
        ),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            # #9785 (owner ruling): the opener of a guaranteed-teardown region -- the `try (` of a try-with-resources and `finally`.
            # #9788: removal of external state (`Files.delete`, `Files.deleteIfExists`, `file.delete()`, `deleteOnExit`).
            # #12170: taking an entry out of a live collection (`m.remove(k)`, `l.clear()`) is state_mutation's (contract C5b, owner 2026-12-02).
            r"\b(?<!void )(close|dispose|shutdown|free|(?<![sS]emaphore\.)(?<![sS]em\.)(?<![lL]ock\.)release|cleaner\.register)\b\s*\("
            r"|\btry[ \t\n]*\(|\bfinally\b"
            r"|\.[ \t]*(?:shutdownNow|shutdownInput|shutdownOutput|disconnect)[ \t]*\(|(?:[tT]imer|[sS]ubscription)\w{0,40}\??\.[ \t]*(?:cancel|unsubscribe)[ \t]*\("
            r"|\bFiles\.(?:delete|deleteIfExists)[ \t]*\(|\.[ \t]*delete[ \t]*\([ \t]*\)|\.[ \t]*deleteOnExit[ \t]*\("
            r"|[cC]leanable\w{0,40}\.clean[ \t]*\(|(?:[iI]n|[dD]e)flater\w{0,40}\.end[ \t]*\(|\bFileUtils\.(?:deleteDirectory|deleteQuietly|forceDelete)[ \t]*\("
            # #12188: the collector, the Commons / Netty / Guava release helpers, C6 session invalidation and observer
            # removal; `destroy` / `recycle` only on a receiver that holds a resource (`process.destroy()` only kills)
            r"|\bSystem\.gc[ \t]*\(|\bPathUtils\.delete\w{0,30}[ \t]*\("
            r"|\b(?<!void )(?:closeQuietly|releaseConnection|freeMemory|closeEntry|safeRelease|cleanDirectory|deleteRecursively)[ \t]*\("
            r"|[sS]ession\w{0,40}(?:\(\))?\.[ \t]*invalidate[ \t]*\(|[pP]ref\w{0,40}\.[ \t]*removeNode[ \t]*\("
            r"|\.[ \t]*(?:remove\w{0,40}Listener|removeObserver|deleteObservers?)[ \t]*\("
            r"|(?:[cC]ontext|\bctx|[sS]ource|[cC]ipher|[kK]ey|[pP]ool|[fF]actory|[aA]pplet)\w{0,40}\.[ \t]*destroy[ \t]*\("
            r"|[bB]itmap\w{0,40}\.[ \t]*recycle[ \t]*\("
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        # #2766: `internal` removed -- not a java keyword (matched prose/identifiers).
        # protected counts under the public-surface comparator: a protected member is
        # not public API even though it widens java's package default.
        "encapsulation": re.compile(r"\b(private|protected)\b"),
        # 48. listeners (Event Listeners / Observers)
        # BUG FIX: `@KafkaListener`/`@RabbitListener` start with `@` --
        # same leading-\b bug as dependency_injection above.
        # #9776 / #9778: an `add<Event>Listener(...)` registration (Swing / AWT / Beans) and a bus handler registration (`bus.register(this)`, `getDefault().register(this)`).
        "listeners": re.compile(
            # a handler method NAMED `onClick` / `onOrder` (declaration, `this::onClick` reference) registers nothing: only the `.onX(...)` call does
            # (`@EventListener` binds a handler by annotation, a listener family hit like `@KafkaListener`).
            # #10699: any `.onX(` call is NOT a registration (`.onOrAfter(`, `.onType(`, a verified handler call): only `.on("event", handler)`.
            r"\.[ \t]*on[ \t]*\([ \t]*\"|\b(?:addEventListener|subscribe)\b|@KafkaListener|@RabbitListener|@EventListener|@JmsListener"
            # #9948: the three registration shapes of the JDK and its UI toolkits: an `add<Event>Listener(..)` (Swing / AWT / Beans), a SETTER of a single listener
            # or handler (`setOnClickListener(..)`, `setActionListener(..)`, JavaFX `setOnAction(..)` / `setOnMouseClicked(..)`: `set<X>Listener` and `setOn<Event>`), and
            # `Observable.addObserver(..)`; plus a bus handler registration (`bus.register(this)`).
            r"|\.[ \t]*(?:add\w*Listener|set\w*Listener|setOn[A-Z]\w*|addObserver)[ \t]*\("
            r"|\b\w*[Bb]us\.[ \t]*register[ \t]*\(|\.[ \t]*register[ \t]*\([ \t]*this[ \t]*\)" + _JVM_LISTENER_CALLS
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # #11121: JUnit's assumptions abort (skip) the test when they fail: `Assumptions.assumeTrue(`, a static-imported `assumeFalse(`.
        "test_skip": re.compile(
            r"@(?:Ignore|Disabled)|test\.skip\("
            r"|\bAssumptions\.assume[A-Z]\w{0,40}[ \t]{0,20}\(|\bassume(?:True|False|That|NotNull|NoException)[ \t]{0,20}\("
            + _JVM_TEST_SKIPS
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Java Specifics) ---
        # auth_middleware (#3004): Spring Security's method-security annotations
        # and route authorization, JSR-250's @RolesAllowed, JAAS's LoginContext,
        # and the SecurityManager/Shiro permission check. The SpEL inside a
        # @PreAuthorize string (hasRole(...)) is NOT separately counted -- the
        # annotation is the one hit.
        "auth_middleware": re.compile(
            r"@(?:PreAuthorize|PostAuthorize|Secured|RolesAllowed)\("
            r"|\.authorizeHttpRequests\("
            r"|\bnew[ \t]+LoginContext\("
            r"|\.checkPermission\("
            # #12170: JAAS sign-on and sign-off and its privileged run, SASL and GSS-API verification, Spring Security's manager, password check
            # and filter registration, the servlet container's own login, and a GRANT / REVOKE statement run from code.
            r"|\b(?:\w{0,40}L|l)oginContext\.log(?:in|out)\(|\bSubject\.(?:doAs|doAsPrivileged|callAs)\("
            r"|\.evaluateResponse\(|\.(?:accept|init)SecContext\("
            r"|\b\w{0,40}[aA]uthentication(?:Manager|Provider)\.authenticate\(|\b\w{0,40}[eE]ncoder\.matches\("
            r"|\b(?:req|request|httpRequest|httpServletRequest)\.(?:login|logout|authenticate|isUserInRole)\("
            r"|\.addFilter(?:Before|After|At)?\([^;\n]{0,160}?Auth"
            r"|\b(?:execute|executeUpdate|prepareStatement|update)[ \t]*\([ \t]*[\"'`]{1,3}[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        "serialization_parsing": re.compile(_JVM_SERIALIZATION),
        # #8863: `Pattern.compile` / `Pattern.matches` and a `.matches(` called on a variable, call result, string literal or a chained line (`str.matches(re)`,
        # `matcher.matches()`, `"a".matches(re)`, `  .matches(re)`). A `.matches(` on a constant or type member (`ClassNameFilter.MISSING.matches(...)`) is a
        # predicate, not a regex site; `Pattern.quote` only escapes text, and `Matcher.find` never named a matcher variable.
        "regex_execution": re.compile(
            # #9763: `String.replaceAll` / `replaceFirst` / `split` each take a regular expression and evaluate it at the call.
            # Owner Q3 (2026-12-02): a regular expression counts where it is BUILT (`Pattern.compile`) and where it is RUN (a `Matcher`'s `find()` / `lookingAt()` /
            # `results()`, `Pattern.split` / `splitAsStream` / `asPredicate` / `asMatchPredicate`): two sites. `find(int)` and `find(a, b)` are other APIs'
            # (JPA's `em.find(Type, id)`); the Matcher's own `find()` takes no argument.
            r"\.[ \t]*(?:replaceAll|replaceFirst|split|splitAsStream|asPredicate|asMatchPredicate|lookingAt|results)[ \t]*\("
            r"|\.[ \t]*find[ \t]*\([ \t]*\)"
            # #12170: `java.util.Scanner` runs a pattern over its input too.
            r"|\.[ \t]*(?:findInLine|findWithinHorizon)[ \t]*\("
            r"|\bPattern\.(?:compile|matches)\b|(?:\b[a-z][" + ID_CONTINUE + r"]*|[)\"]|(?m:^)[ \t]*)\.matches\("
        ),
        "time_date_logic": re.compile(
            # #8863: a static clock / duration / formatter member, `new Date(` / `new SimpleDateFormat(`, and the tick counters, not a bare
            # `Duration` in a signature or a local declaration (`Duration timeout = cfg.getTimeout();` computes nothing).
            # #9944: a unit constant (`TimeUnit.SECONDS`, `ChronoUnit.DAYS`) names a unit and computes nothing: it counts only as the receiver of a call
            # (`TimeUnit.SECONDS.toMillis(2)`, `TimeUnit.SECONDS.sleep(1)`, `ChronoUnit.DAYS.between(a, b)`).
            # #9943: duration / date arithmetic on a value. A name only java.time (and Joda) has counts on any receiver (`d.plusDays(3)`,
            # `a.isBefore(b)`, `t.atZone(z)`). `plus`, `minus`, `until`, `format`, `toMillis`... are other types' methods too (#12205: fineract's
            # `Money.plus` / `.minus` was 9 in 10 of its hits): they count on a receiver the file declares as a clock, date or duration type
            # (`_typed_receivers`), right after `now()`, or, for `plus` / `minus`, with an argument that names a unit or duration type.
            r"\b(?:Instant|Duration|LocalDate(?:Time)?|LocalTime|ZonedDateTime|OffsetDateTime|OffsetTime|YearMonth|MonthDay|Year|Period|Clock"
            r"|DateTimeFormatter|DateFormat|Calendar|Date|ZoneId|ZoneOffset|TimeZone)\.(?!class\b)[A-Za-z]"
            r"|\b(?:TimeUnit|ChronoUnit)\.[A-Z_]+\.[a-z]"
            r"|\bTimeUnit\.(?:of|valueOf)[ \t]*\("
            r"|\.[ \t]*(?:(?:plus|minus)(?:Nanos|Millis|Seconds|Minutes|Hours|Days|Weeks|Months|Years)|truncatedTo|isBefore|isAfter|at(?:Zone|Offset|StartOfDay)"
            r"|with(?:ZoneSame(?:Instant|Local)|OffsetSame(?:Instant|Local)|DayOf(?:Month|Year)|Month|Year))[ \t]*\("
            r"|\b(?P<r_time>[a-z_]\w*)[ \t\n]*\.[ \t]*(?:until|multipliedBy|dividedBy|isEqual|format|parse|between|convert|instant|millis|before|after"
            r"|to(?:Nanos|Micros|Millis|Seconds|Minutes|Hours|Days)|(?:plus|minus)(?![ \t]*\([^()\n]{0,80}\b(?:Duration|Period|ChronoUnit|TimeUnit)\b))[ \t]*\("
            r"|\.[ \t]*(?:plus|minus)[ \t]*\((?=[^()\n]{0,80}\b(?:Duration|Period|ChronoUnit|TimeUnit)\b)"
            r"|(?<=now\(\))[ \t\n]*\.[ \t]*(?:plus|minus|until|format)[ \t]*\("
            r"|\bSystem\.(?:currentTimeMillis|nanoTime)\b|\bnew\s+(?:[a-z]\w*\.){0,4}(?:Date|SimpleDateFormat|GregorianCalendar|Timestamp)[ \t]*\("
        ),
        # The det port's CICS program control (cobol.py's EXEC CICS LINK / XCTL / RETURN). Not `task.start(`:
        # Kafka and Elasticsearch name their worker tasks `task` and start them.
        "ipc_rpc_bridges": re.compile(
            r"\b(ProcessBuilder|KafkaTemplate|RabbitTemplate|JmsTemplate|java\.rmi)\b"
            r"|\btask\.(?:link|xctl|returnTransid)\("
            r"|" + _JVM_SOCKET_CALLS + r"|" + _JVM_BRIDGE_CALLS
        ),
        # system_config_mutation (#3084): contract-level absence. no host-config
        # primitive; java.util.prefs writes the app's own preference tree
        # (state_mutation's territory, not shared infrastructure).
        "system_config_mutation": None,
        # #9890: a lambda is no unit, so its parameters are in no `functions[].args`; detector.py lists each as
        # `anonymous_literals`. Two forms, one group each: a parenthesised list (nested two deep for annotation
        # arguments and record patterns) and a bare name. `default ->` and `case ... ->` are switch arms; a list holds no
        # `->` of its own (a `when` guard's `any(e -> ..) ->`), and a blanked `case 'c' ->` leaves `case` before the arrow.
        "_anonymous_literals": {
            "pattern": re.compile(
                r"\(((?:[^()\-]|-(?!>)|\((?:[^()]|\([^()]*\))*\))*)\)(?=[ \t\r\n]*->)"
                r"|(?<![" + ID_CONTINUE + r"$.])(?!(?:case|default)(?![" + ID_CONTINUE + r"$]))"
                r"([" + ID_START + r"$][" + ID_CONTINUE + r"$]{0,100})(?=[ \t\r\n]*->)"
            ),
            "reject_before": re.compile(_JAVA_OPEN_CASE_LABEL),
            "angle": True,
        },
    },
}
