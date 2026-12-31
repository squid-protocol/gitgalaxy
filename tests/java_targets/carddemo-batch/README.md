# Shared classes of the CardDemo batch jobs

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-batch**

What CardDemo's batch programs have in common, written once. It is no target of its own: `java_cleanup.py prove` lays it
down first (`--shared`), then a target's own files.

| file | role | runtime use |
|---|---|---|
| `batchjob/BatchStep.java` | one run of a step: its files, its listing, and how it stops when a file operation fails | boundary |
| `batchjob/BatchFile.java` | one file, its records as text, and the status of its last operation | boundary |
| `batchjob/Master.java`, `batchjob/Masters.java` | the keyed files over their repositories | boundary |
| `batchjob/MasterListing.java` | prints every record of a keyed file | none |
| `batchjob/Account.java`, `Transaction.java`, `CrossReference.java`, `CategoryBalance.java` | records several programs read | none |
| `batchjob/Money.java`, `Text.java`, `Timestamp.java` | amounts, fixed-width text and times, as the records hold them | none |
