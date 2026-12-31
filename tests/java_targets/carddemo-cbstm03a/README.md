# Target: CardDemo account statements (CBSTM03A), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-cbstm03a**

The batch step that writes a statement for every card, once as plain text and once as a web page. The Java was written from
the COBOL and passed the same runs as the rule-based port. The reference side is GnuCOBOL, not z/OS.

| case | runs passed |
|---|---|
| `carddemo-cbstm03a` | 25 (the main run, 23 runs with a file status or end of file set by the test, and one with other DD names) |

## Layout

| file | role | runtime use |
|---|---|---|
| `statement/Statement.java` | what a statement says, and its total | none |
| `statement/Customer.java`, `CardTransaction.java` | the parts of the records a statement needs | none |
| `statement/CardTransactions.java` | the transactions by card, and the limits | none |
| `statement/TextLayout.java` | a statement as 80-character lines | none |
| `statement/HtmlLayout.java` | a statement as a web page | none |
| `statement/PrintedAmount.java`, `Excerpt.java` | how amounts are printed; text up to a delimiter | none |
| `service/Cbstm03aService.java` | the step: the order of the files, and the errors that stop it | boundary |
| `service/RunningStep.java` | the job, step and DD names the listing starts with | boundary |

The COBOL calls CBSTM03B for every file operation. Here the step uses that program's `StatementFiles` directly, so the
request block between the two is gone. That class comes from [`carddemo-cbstm03b`](../carddemo-cbstm03b/README.md), which
is why the proof takes two `--shared` directories. The rest comes from the shared package,
[`carddemo-batch`](../carddemo-batch/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-cbstm03a --work W
python3 tests/tools/java_cleanup.py prove carddemo-cbstm03a --work W \
    --shared tests/java_targets/carddemo-batch/port --shared tests/java_targets/carddemo-cbstm03b/port \
    --clean tests/java_targets/carddemo-cbstm03a/port
```

## Source behaviour kept

- Only the first word of each name, of the city line and of the zip code is printed: "New York" becomes "New".
- The web page cuts the name and the address at the first two spaces in a row, so a customer without a middle name appears
  there without a last name. It also cuts a transaction's id and description at the first asterisk. The text statement
  does neither.
- Every statement is a complete web page, so the HTML file holds one page after another.
- A transaction's description is cut to 49 characters in both, and a name to 50 on the web page.
- The printed balance and the total drop every digit above nine places before the point, and give no error.
- A card without transactions gets a statement with a total of zero. A transaction whose card is not in the
  cross-reference file appears on no statement.
- An empty transaction file is an error and stops the step. File status 04 is accepted when a file is opened or closed and
  on the first transaction, and nowhere else.
- An abend has code U0000: the program calls `CEE3ABD` without an abend code.
- The last DD name in the listing is spaced differently from the others when it has no device.

## Different from the source: past the table limits

The COBOL holds 51 cards and 10 transactions for each, and does not check. The case has 51 cards, and cards with exactly 10
transactions, and both pass. Past a limit there is no reference to compare with, because the GnuCOBOL side runs with
subscript checks and stops. The COBOL without those checks, and the rule-based Java, put an eleventh transaction where
the next card's data goes, so its line would be wrong. A fifty-second card is past the end of the table. This Java stops the step with a message instead.

## Left out

- The `ALTER` and `GO TO` chain that opens the files one after another: here it is four calls in a row.
- The walk through the system's control blocks (PSA, TCB, TIOT). The step's names come from the property
  `gitgalaxy.mvs.step`, which the rule-based Java reads too.
