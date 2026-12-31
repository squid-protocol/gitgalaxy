---
title: What a change could affect
description: List the known callers of a function, and the files that the rest of the code relies on most.
---
Before you change a function, you want to know what calls it. Two commands answer that from a finished scan. These examples use hiredis, a small C library.

First, scan the repository and keep the database:

```bash
gitgalaxy scan hiredis --db-only --output reports/
```

## Who calls this function?

```bash
gitgalaxy calls reports/hiredis_galaxy_master.db redisReconnect
```

The callers in the answer:

```text
1  test.c:272  do_reconnect  [import]
2  test.c:1528  test_blocking_connection_timeouts  [file, through do_reconnect]
```

`do_reconnect` calls the function directly. `test_blocking_connection_timeouts` calls `do_reconnect`, so a change could reach it too. The rest of the output lists what `redisReconnect` itself calls.

The word in brackets says how the scan made the link. `import` means the caller includes the file that declares the function, directly or through another header.

If several files define a function with that name, add `--file` with the path of the one you mean.

## Which files matter most?

```bash
gitgalaxy reach reports/hiredis_galaxy_master.db --top 3
```

```text
Files the most other files call into:
  async.c              27 caller files    68 caller functions    96 one hop out
  hiredis.c             7 caller files    64 caller functions   116 one hop out
  sockcompat.c          6 caller files    23 caller functions    67 one hop out
```

A change to `async.c` needs the most care, because 27 other files call into it.

## An empty list is not proof

Both commands show known callers only. The scan misses calls made through a function pointer, and calls it could not match to one function. If the list is empty, search for the name before you delete the function. [Compared with compilers and parsers](page:compared-with-compilers) shows how much is missed in each language.
