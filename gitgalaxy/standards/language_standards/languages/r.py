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
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE

from .._shared_patterns import CALLS_OUT_R, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT
from .._tree_and_bytes import ARGS

# An R name: a letter, or a `.` not followed by a digit, then word characters and `.`.
_NAME = r"(?:[^\W\d_]|\.(?![0-9]))[" + ID_CONTINUE + r".]*"
# An assignment operator that binds a name to a function: `<-`, `<<-` or `=` (not `==`).
_ASSIGN = r"(?:<<-|<-|=(?!=))"
# `obj$method <- function`, `self@slot = function`: the receiver chain before the bound name.
_RECEIVER = r"(?:" + _NAME + r"[$@])*"
# A call's parameter list: may span lines and nest two levels of parentheses (`function(a,\n b = g(h()))`, #8925).
# The three alternatives start on disjoint characters, so it backtracks linearly.
_PARAMS = r"(?:[^()]|\((?:[^()]|\([^()]*\))*\))*"
# A package attach call: `library(x)`, `require(x)`, `requireNamespace("x")`, `loadNamespace("x")`.
_ATTACH = r"(?:library|require|requireNamespace|loadNamespace)"

# #12170: a lintr suppression is a comment, counted from the raw text; the other arms consume strings and comments.
_R_RAW_SUPPRESSIONS = r"(?P<hit>#[ \t]*+nolint\b)[^\n]*|\"(?:\\.|[^\"\\\n])*+\"?|'(?:\\.|[^'\\\n])*+'?|#[^\n]*"

DEFINITION: dict[str, Any] = {
    "raw_directive_rules": {"safety_bypasses": re.compile(_R_RAW_SUPPRESSIONS)},
    "_meta": {
        "target_version": "R 4.x (functions, S3 / S4 / R5 / R6 classes, packages, tidyverse, Shiny, testthat)",
        "last_updated": "2026-11-11",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # The language lens lowercases an extension, so `.r` also routes `analysis.R`.
    "extensions": [".r"],
    "exact_matches": [],
    "discriminators": [],
    "shebangs": ["Rscript"],
    # `#` line comments (roxygen `#'` lines are comments too); R has no block comment.
    "lexical_family": "line_exclusive",
    # #6572: a `#` comment, and a "..." or '...' string (R strings may span lines), hold no imports. The pattern
    # walks the one-line strings too, so a quote inside one never shifts the pairing, and only a string spanning
    # lines is blanked: a one-line `library("dplyr")` keeps its quoted package name. A `#` comment is consumed
    # first so a stray quote in it cannot pair with a later one. Capped, so linear.
    # #10715: `open` is an escaped quote outside a literal: it never opens one, so an unclosed quote is read once.
    "import_capture_blank": r"#[^\n]*"
    + r'|"(?:[^"\\]|\\[\s\S]){0,20000}"'
    + r"|'(?:[^'\\]|\\[\s\S]){0,20000}'"
    + r"""|(?P<open>\\["'])""",
    "import_capture_multiline_only": True,
    "rules": {
        # A call-graph extractor is not built yet (#6572 sibling): declare it unsupported rather than guess.
        # #10705: `name(` and `pkg::name(`; `function(`, `if (` and the other keywords are no call.
        "calls_out": CALLS_OUT_R,
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # #12170: `x %||% default` chooses at run time, as `??` does in php, ts and c# (safety's too)
        "branch": re.compile(r"(?<![\w.$@])(?:if|else|for|while|repeat|switch|ifelse)\b(?![\w.])|%\|\|%"),
        "short_circuit": re.compile(r"&&|\|\|"),
        # args: group 1 is the parameter list of a `function(...)` header.
        # #8925: the capture is the bare list (no signature prefix), so a call in a default (`b = g()`)
        # must not be read as the list's own wrapper parentheses.
        "_args_bare_body_groups": {1},
        "args": re.compile(r"\bfunction[ \t]*\((" + _PARAMS + r")\)"),
        "structural_boundaries": re.compile(
            r"(?<![\w.$@])(?:function|setClass|setRefClass|setClassUnion|R6Class|setGeneric|setMethod|library|require)\b"
        ),
        # func_start: `name <- function(`, `name <<- function(`, `name = function(`, `` `my name` <- function( ``
        # and the R 4.1 lambda `name <- \(x)`. Group 1 is the name, group 2 a backticked name.
        "func_start": re.compile(
            r"^[ \t]*"
            + _RECEIVER
            + r"(?:("
            + _NAME
            + r")|`([^`\n]+)`)[ \t]*"
            + _ASSIGN
            + r"[ \t]*(?:function[ \t]*\(|\\\()",
            re.M,
        ),
        # class_start: `setClass("X"`, `setRefClass("X"`, `setClassUnion("X"` (group 1) or `X <- R6Class(` /
        # `X <- setClass(` (group 2).
        "class_start": re.compile(
            r"^[ \t]*(?:(?:setClass|setRefClass|setClassUnion)\([ \t]*[\"'](" + _NAME + r")[\"']"
            r"|(" + _NAME + r")[ \t]*" + _ASSIGN + r"[ \t]*(?:R6::)?(?:R6Class|setRefClass|setClass)\()",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # #12170: `on.exit(` runs a teardown, which is cleanup's alone (safety contract C3, as haskell's `finally`).
        "safety": re.compile(
            r"(?<![\w.])(?:tryCatch|try|stopifnot|withCallingHandlers|inherits)\(|\bis\.(?:null|na|nan|finite)\("
            r"|(?<![\w.$@])(?:match\.arg|missing|setTimeLimit|setSessionTimeLimit)\(|%\|\|%"
            r"|(?<![\w.$@])options\([^()\n]{0,120}\b(?:error[ \t]*=(?![ \t]*NULL)|warn[ \t]*=[ \t]*[12]\b)"
        ),
        "safety_bypasses": re.compile(
            r"(?<![\w.])(?:suppressWarnings|suppressMessages|suppressPackageStartupMessages|unlockBinding"
            r"|assignInNamespace)\(|\b\w+:::\w+|\.Internal\("
            # #12170: an error swallowed or replaced by NULL, warnings switched off for the session
            r"|(?<![\w.$@])try\([^\n]{0,200}?\bsilent[ \t]*=[ \t]*T(?:RUE)?\b"
            r"|\berror[ \t]*=[ \t]*(?:function[ \t]*|\\)\([^()\n]{0,40}\)[ \t]*(?:NULL\b|invisible\((?:NULL)?\)|\{\s{0,40}(?:NULL\s{0,40})?\})"
            r"|(?<![\w.$@])options\([^()\n]{0,120}\bwarn[ \t]*=[ \t]*-1\b"
        ),
        "high_risk_execution": re.compile(
            r"(?<![\w.$@])(?:eval|evalq|system|system2|shell|shell\.exec|source|sys\.source|do\.call"
            r"|pipe|q|quit|dyn\.load)\("  # #12170, contract C1: a command pipe, the end of the process, a native library
            r"|\bprocessx::(?:run\(|process\$new\()"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<![\w.$@])unlink[ \t]*\("
            + ARGS
            + r"\brecursive[ \t]*=[ \t]*T(?:RUE)?\b|(?<![\w.$@])dir_delete[ \t]*\("
            r"|\bSys\.chmod[ \t]*\(" + ARGS + r"[\"']0?[2-7][0-7]{3}[\"']"
        ),
        "io": re.compile(
            r"(?<![\w.$@])(?:read\.(?:csv|csv2|table|delim|fwf)|write\.(?:csv|csv2|table)|readRDS|saveRDS|readLines"
            r"|writeLines|file|readr::\w+|read_(?:csv|tsv|delim|excel|rds|file)|write_(?:csv|tsv|delim|rds|file)"
            r"|fread|fwrite|load|save|scan|download\.file|dir\.create|file\.(?:remove|copy|rename|create|exists)"
            r"|unlink|list\.files|dbConnect|dbGetQuery|dbExecute|dbWriteTable|dbReadTable"
            # #12170: binary and compressed connections, a named pipe, console input, an HTTP request
            r"|readBin|writeBin|readChar|writeChar|gzfile|bzfile|xzfile|fifo|readline|GET|POST|PUT|DELETE|PATCH|req_perform)\("
        ),
        "api": re.compile(r"(?<![\w.])(?:plumb|pr_get|pr_post|pr_put|pr_delete|pr_handle)\(|\bRestRserve::\w+"),
        # #11125: super-assignment, `assign()`, a write into a field, slot, element or replacement function
        # (`names(x) <-`), and a re-binding whose value reads the name (`x <- c(x, v)`). A plain `x <- v`, `x = v` or
        # `v -> x` (group `rebind` / `rebind_right`) counts only when its function already bound `x`: the
        # `r_first_binding` scope filter decides that, and the arm leaves the self-referencing forms to the arms above.
        # #12170: that value may be the name itself (`x <- x + 1`). data.table's `:=` and `set*(` write in place.
        "state_mutation": re.compile(
            r"(?<![\w.$@])([A-Za-z.][\w.]{0,60})[ \t]*<-[ \t]*\1(?![\w.(:$@\[])|\bdata\.table::set\w{0,20}\("
            r"|(?<![\w.$@])set(?:order|orderv|key|keyv|names|colorder|DT|DF|attr)\("
            r"|\[[^\]\n]{0,80},[ \t]*(?:`[^`\n]{1,60}`|[\w.]{1,60}|c?\([^()\n]{1,80}\))[ \t]*:=|<<-|->>|(?<![\w.$@])assign\(|[$@][A-Za-z.][\w.]*[ \t]*<-|\[\[?[^\]\n]*\]\]?[ \t]*<-"
            r"|(?<![^\n])[ \t]*[A-Za-z.][\w.]{0,60}(?:(?:[$@][A-Za-z.][\w.]{0,60}|\[\[?[^\]\n]{0,80}\]\]?){1,6}[ \t]*=(?!=)"
            r"|\([^()\n]{0,80}\)[ \t]*<-)"
            r"|(?<![\w.$@])([A-Za-z.][\w.]{0,60})[ \t]*<-(?!-)[^\n#\"']{0,80}?[(,][ \t]*\2(?![\w.(:$@\[])(?![ \t]*=(?!=))"
            r"|(?:(?<![^\n])|(?<=[;{)])|(?<=\belse))[ \t]*(?P<rebind>[A-Za-z.][\w.]{0,60})[ \t]*(?:<-(?!-)|=(?!=))"
            r"(?![ \t]*(?P=rebind)(?![\w.(:$@\[]))"
            r"(?![^\n#\"']{0,80}?[(,][ \t]*(?P=rebind)(?![\w.(:$@\[])(?![ \t]*=(?!=)))"
            r"|(?<![-<])->[ \t]*(?P<rebind_right>[A-Za-z.][\w.]{0,60})(?![\w.(\[$@])"
        ),
        "_scope_filters": {"state_mutation": "outside_literals+r_first_binding"},
        "dead_code": re.compile(r"^[ \t]*#[ \t]*(?:library|require|function|print|cat|source|browser)[ \t(]", re.M),
        "doc": re.compile(r"^[ \t]*#'", re.M),
        "test": re.compile(
            r"(?<![\w.$@])(?:test_that|expect_[a-z_]+|context|describe|test_check|test_dir|test_file)\("
            r"|\blibrary\([ \t]*testthat[ \t]*\)"
            # #12170: a fixture and the test doubles (ruling 2026-12-28)
            r"|(?<![\w.$@])(?:teardown|teardown_env|local_mocked_bindings|with_mocked_bindings|local_mocked_s3_method)\("
            r"|\bmockery::(?:mock|stub|expect_\w{1,30})\("
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        "concurrency": re.compile(
            r"(?<![\w.$@])(?:mclapply|parLapply|parSapply|parApply|clusterApply|clusterExport|clusterEvalQ|makeCluster"
            r"|stopCluster|mcparallel|mccollect|foreach|future|future_map|future_lapply|plan|registerDoParallel)\("
            # #12170: a query (`detectCores`) starts nothing; a `later` timer is a site (ruling 2026-12-11)
            r"|%dopar%|%dofuture%|\b(?:parallel|future|furrr|promises|doParallel|mirai|callr)::"
            r"(?!(?:detectCores|availableCores|availableWorkers|nbrOfWorkers)\b)\w+|\blater::later\("
        ),
        "ui_framework": re.compile(
            r"(?<![\w.$@])(?:shinyApp|fluidPage|navbarPage|dashboardPage|bootstrapPage|renderPlot|renderTable|renderUI"
            r"|renderText|plotOutput|tableOutput|uiOutput|textOutput|ggplot|plot_ly|leaflet)\(|\bshiny::\w+"
            r"|\blibrary\([ \t]*(?:shiny|shinydashboard|bslib|ggplot2|plotly|leaflet)[ \t]*\)"
        ),
        # #8925: an anonymous function passed as a value, also as a named argument (`error = function(e) 1`).
        "closures": re.compile(
            r"\\\([^)\n]*\)|~[ \t]*\.|[(,][ \t\n]*(?:[A-Za-z.][\w.]*[ \t]*=(?!=)[ \t]*)?function[ \t]*\("
        ),
        "globals": re.compile(r"<<-|\bglobalenv\(|\.GlobalEnv\b|(?<![\w.$@])(?:Sys\.getenv|options|getOption)\("),
        "decorators": re.compile(
            r"^[ \t]*#'[ \t]*@(?:export|param|return|importFrom|import|examples|rdname|inheritParams|keywords"
            r"|exportMethod|exportClass|describeIn)\b",
            re.M,
        ),
        "generics": None,  # #12095: `setGeneric` / `UseMethod` dispatch a method on class; R has no type parameters. Stated absence.
        "comprehensions": re.compile(
            r"(?<![\w.$@])(?:lapply|sapply|vapply|mapply|Map|Filter|Reduce|Position|Find|apply|tapply|rapply|outer"
            r"|map|map_[a-z]+|walk|keep|discard|reduce)\("
        ),
        # #12170, ruling 2026-12-28: by function -- powers, logs, trigonometry, special functions -- plus the base stats, linear
        # algebra, array and plotting calls the contract names. `abs`, `round`, `min`, `max`, `floor` are sites in no language.
        "scientific": re.compile(
            r"(?<![\w.$@])(?:sqrt|exp|expm1|log|log2|log10|log1p|a?(?:sin|cos|tan)h?|atan2|l?gamma|l?beta|l?choose|factorial"
            r"|mean|median|sd|var|quantile|cov|eigen|svd|solve|qr|chol|det|crossprod|tcrossprod|outer|matrix|array|diag"
            r"|fft|sample|rexp|rpois|rgamma|rbeta|plot|hist|barplot|boxplot|matplot|curve|ggplot)\("
            r"|\blibrary\([ \t]*(?:ggplot2|lattice)[ \t]*\)|(?<![\w.$@])(?:lm|glm|nls|anova|t\.test|wilcox\.test|chisq\.test|cor|rnorm|runif|rbinom|set\.seed|optim"
            r"|predict|aov|prcomp|kmeans|hclust)\(|\b(?:dplyr|tidyr|data\.table|caret|Matrix|survival|lme4|MASS|mgcv"
            r"|glmnet|xgboost|randomForest|tidymodels|forecast|Seurat|DESeq2|limma|edgeR|BiocManager)\b"
        ),
        "reflection_metaprogramming": re.compile(
            r"(?<![\w.$@])(?:substitute|quote|bquote|deparse|body|formals|match\.call|sys\.call|sys\.function"
            r"|environment|get|mget|exists|getAnywhere|match\.arg|expression|as\.name|as\.call|Recall|eval|parse"
            r"|getMethod|slotNames|getSlots|attributes"
            # #12170: a call or a binding made by name, and rlang's quoting
            r"|do\.call|assign|enquos?|enexprs?|ensyms?|quos?|syms?|eval_tidy|inject)\("
        ),
        "import": re.compile(r"^[ \t]*" + _ATTACH + r"[ \t]*\(", re.M),
        # Group 1 is the package: `library(dplyr)`, `library("dplyr")`, `require(x, quietly = TRUE)` and
        # `library(package = "x")` name it; `requireNamespace("x")` inside a condition names nothing.
        "_dependency_capture": re.compile(
            r"^[ \t]*" + _ATTACH + r"[ \t]*\([ \t]*(?:package[ \t]*=[ \t]*)?[\"']?(" + _NAME + r")"
            # #10705: `source("util.R")` / `source(file = "lib/util.R")` names a script file (group 2).
            r"|^[ \t]*(?:sys\.)?source[ \t]*\([ \t]*(?:file[ \t]*=[ \t]*)?[\"']([^\"'\n]{1,256}\.[Rr])[\"']",
            re.M,
        ),
        "ownership": re.compile(
            r"^[ \t]*#+[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        "ssr_boundaries": re.compile(r"(?<![\w.$@])(?:shinyApp|shinyServer|htmlTemplate|runApp)\(|\bshiny::\w+"),
        "events": re.compile(
            r"(?<![\w.$@])(?:observe|observeEvent|eventReactive|reactive|isolate|invalidateLater|reactiveVal"
            r"|reactiveValues|updateSelectInput|showNotification)\("
            # #12170: Redis PUBLISH, the AWS queue and topic clients, Google Pub/Sub
            r"|\$(?:PUBLISH|publish|publish_batch|send_message)\(|\bpaws(?:\.\w{1,30})?::(?:sns|sqs|eventbridge)\("
            r"|(?<![\w.$@])topics_publish\("
        ),
        "dependency_injection": re.compile(
            r"(?<![\w.$@])(?:with_options|with_envvar|local_options|local_mocked_bindings|with_mocked_bindings"
            r"|with_dir|local_dir|stub|mock)\("
        ),
        "macros": None,  # #12095: `{{ }}`, `enquo` and `bquote` quote expressions at run time; R has no compile-time expansion. Stated absence.
        # #11125: `.Call` / `.C` are foreign calls, not addresses; an R value holds one only as an `externalptr`
        "pointers": re.compile(r"(?<![\w.])externalptr(?![\w.])(?![ \t]*=(?!=))"),
        "memory_alloc": re.compile(
            r"(?<![\w.$@])(?:vector|numeric|integer|character|logical|double)\([ \t]*(?:\d|length\(|[\"']"
            r"|mode)|(?<![\w.$@])(?:object\.size|tracemem|mem_used)\("
        ),
        "inline_asm": None,  # #12095: `cppFunction(` compiles C++, it embeds no machine code. Stated absence.
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # Ruling 2026-12-27 (#12170): `message` / `warning` / `packageStartupMessage` write to the diagnostic stream, which is
        # debug_prints' alone.
        "telemetry": re.compile(
            r"(?<![\w.$@])(?:log_(?:info|warn|error|debug|trace|fatal|success|level)"
            r"|flog\.\w+|loginfo|logwarn|logerror)\("
        ),
        "debug_prints": re.compile(
            r"(?<![\w.$@])(?:print|cat|str|browser|debug|debugonce|dput|View"
            # #12170: the diagnostic stream, S4's console display, tibble's dump, the stack trace
            r"|message|warning|packageStartupMessage|show|glimpse|traceback)\("
            r"|(?<![\w.$@])writeLines\([^\n]{1,200}?\b(?:stderr|stdout)\(\)"
        ),
        "explicit_casts": re.compile(
            r"(?<![\w$@])as\.[A-Za-z]\w*\(|(?<![\w.$@])(?:as_(?:tibble|date|datetime|integer|numeric|character"
            r"|factor|double|logical|vector|string|list|label)"
            r"|storage\.mode|type\.convert|parse_(?:number|integer|double|logical|date|datetime|factor|time)"
            # #12203: `as(x, "T")`, flattening, text and number forms, and lubridate's parsers
            r"|as|unlist|toString|strtoi|strptime|factor|numeric_version|data\.matrix"
            r"|(?:ymd|ydm|mdy|myd|dmy|dym)(?:_h(?:ms?)?)?)\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<![\w.$@])(?:charToRaw|rawToChar|utf8ToInt|intToUtf8|iconv|enc2utf8|enc2native|stri_encode)[ \t]*\("
        ),
        # `stopifnot` checks; a check is safety's, not an abort (owner ruling 2026-11-24, #8863).
        "panics_and_aborts": re.compile(r"(?<![\w.$@])(?:stop|q|quit|abort|cli_abort|stop_custom)\("),
        # #12170: any delay, not only a literal one, and the event loop's timers
        "thread_sleeps": re.compile(r"\bSys\.sleep\([ \t]*[^\s)]|\blater::later\(|(?<![\w.$@])invalidateLater\("),
        "bitwise_ops": re.compile(r"\b(?:bitw(?:And|Or|Xor|Not|ShiftL|ShiftR)|rawShift)\(|\bbitops::\w+"),
        "sync_locks": re.compile(r"(?<![\w.$@])(?:lock|unlock|trylock|mutex)\(|\b(?:filelock|synchronicity|ipc)::\w+"),
        # The runtime lock calls, base and rlang. `makeActiveBinding` is not one (#11125): it binds a name to a function,
        # which may or may not reject a write.
        "immutability_locks": re.compile(r"(?<![\w.$@])(?:lockBinding|lockEnvironment|env_lock|env_binding_lock)\("),
        "cleanup": re.compile(
            r"\bon\.exit\(|(?<![\w.$@])(?:close|unlink|rm|gc|dbDisconnect|sink|stopCluster|closeAllConnections"
            r"|dev\.off|file\.remove|defer|local_defer)\("  # #12170: withr::defer, as on.exit
            r"|\bfinally[ \t]*=(?!=)"
        ),
        # #12132 (C3): R6's `public` list never counts, and neither does `active`, whose bindings are public fields.
        "encapsulation": re.compile(r"^[ \t]*private[ \t]*=[ \t]*list\(", re.M),
        "listeners": re.compile(
            r"(?<![\w.$@])(?:serverSocket|socketAccept|startServer|runServer|runApp|later|run_now)\(|\bhttpuv::\w+"
        ),
        "test_skip": re.compile(
            r"(?<![\w.$@])skip(?:_if|_if_not|_on_cran|_on_os|_on_ci|_if_offline|_on_bioc|_if_not_installed)?\("
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (R specifics) ---
        "auth_middleware": re.compile(
            r"\b(?:oauth_app|oauth_endpoint|oauth_token|jwt_claim|jwt_encode_\w+|jwt_decode_\w+|shinymanager"
            r"|shinyauthr|auth_basic|authenticate|authorize|keyring::\w+)\b"
        ),
        "serialization_parsing": re.compile(
            r"(?<![\w.$@])(?:fromJSON|toJSON|read_json|write_json|stream_in|stream_out|read_xml|read_html|xmlParse"
            r"|read_yaml|write_yaml|serialize|unserialize|read_parquet|write_parquet|read_feather|write_feather"
            r"|read_sas|read_spss|read_dta)\(|\b(?:jsonlite|xml2|arrow|haven)::\w+"
        ),
        "regex_execution": re.compile(
            r"(?<![\w.$@])(?:grepl|regexpr|gregexpr|regexec|gregexec|sub|gsub|grep|regmatches|str_detect|str_extract"
            r"|str_extract_all|str_replace|str_replace_all|str_match|str_match_all|str_split)\("
        ),
        "time_date_logic": re.compile(
            r"(?<![\w.$@])(?:Sys\.(?:time|Date|timezone)|as\.(?:Date|POSIXct|POSIXlt)|strptime|strftime|difftime"
            r"|ISOdate|ISOdatetime|ymd|mdy|dmy|ymd_hms|today|now|system\.time|proc\.time|weekdays|months)\("
        ),
        "ipc_rpc_bridges": re.compile(
            r"\b(?:reticulate|rJava|httr2?|curl|RCurl|processx|rzmq|mirai|crew)::\w+"
            r"|(?<![\w.$@])(?:\.jcall|\.jnew|socketConnection|py_run_string|py_run_file|GET|POST|PUT|DELETE|PATCH"
            # #12131: Rcpp / inline compile C or C++ source and bind its functions: a foreign-function bridge
            r"|cppFunction|sourceCpp|evalCpp|cfunction"
            r"|system2?)\("
        ),
        "system_config_mutation": re.compile(
            r"(?<![\w.$@])(?:Sys\.setenv|Sys\.unsetenv|Sys\.setlocale|Sys\.chmod|Sys\.umask|setwd|options|file\.chmod)\("
        ),
    },
}
