# Target: CardDemo card list (COCRDLIC), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-cardlist**

The card list screen, transaction CCLI: seven cards a page, narrowed by account or card number. S in front of a card
shows it and U updates it. The Java was written from the COBOL and passed the same scenarios as the rule-based port. The
reference side is GnuCOBOL with a CICS stub, not z/OS.

What `prove` printed for the case:

```
carddemo-cardlist: PROVED (62 scenarios through runTask; 62 through the facade, 62 entered by a facade method; 16 not judged)
```

The 16 scenarios not judged are those where ENTER is pressed, or stands in for another key, and nothing is chosen. They
include opening the list from the menu. The COBOL then reads entry 0 of a table that starts at 1, and GnuCOBOL's bounds
check stops it, so there is no reference to compare with. The Java for them is written from the COBOL and was not
checked.

## Layout

| file | role | runtime use |
|---|---|---|
| `cardlist/CardList.java` | the rules: filters, choices, paging and messages | none |
| `cardlist/CardPage.java` | the page shown and the way to its neighbours, kept between two turns | none |
| `cardlist/Row.java` | one card of the page | none |
| `cardlist/Listing.java` | what the screen shows | none |
| `service/CocrdlicService.java` | the CICS side: the screen, the browse of the card file, the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-cardlist --work W
python3 tests/tools/java_cleanup.py prove carddemo-cardlist --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-cardlist/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- With no choice made, ENTER tests entry 0 of the seven choices. Storage there never holds S or U, so the list is
  shown; the Java does the same.
- After a wrong choice the first cards of the file come back, under the page number the user was on.
- Going back from page 2 to page 1 says "NO PREVIOUS PAGES TO DISPLAY", although it did go back.
- The page number has one digit, so the tenth page is page 1.
- The card after a full page counts as another page, even when the filters exclude it.
- A filter looks from the current page on, so earlier cards that match are not found.
- Going back with too few cards before the page ends in a file error, with the page partly filled.
- A wrong choice in the top row does not get the cursor.
- The last page can be asked for twice before the screen says there are no more.
- PF3 always sets the user type to user, for an administrator too.
- Dead code left out: `SEND-PLAIN-TEXT` and `SEND-LONG-TEXT`.
