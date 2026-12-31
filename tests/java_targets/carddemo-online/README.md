# Shared classes of the CardDemo screens

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-online**

What CardDemo's screen programs have in common, written once. It is no target of its own: `java_cleanup.py prove` lays it
down first (`--shared`), then a target's own files.

| file | role | runtime use |
|---|---|---|
| `online/Session.java` | what the screens hand to each other (copybook COCOM01Y) | none |
| `online/Screen.java` | the fields of a screen, its cursor and colours, and the two title lines | none |
| `online/Text.java`, `online/Messages.java` | fixed-width text; the shared messages | none |
| `online/FileAnswer.java` | what a file command answers | none |
| `online/User.java`, `Account.java`, `Card.java`, `Customer.java`, `CrossReference.java`, `Transaction.java` | one class per record layout | none |
| `online/FieldCheck.java` | what is wrong with a field the user typed | none |
| `online/Menu.java`, `online/MenuScreen.java` | the two menus: how an option is read and opened, and their screen | none; through `OnlineTask` |
| `online/UserEditor.java`, `online/UserScreen.java`, `online/RequiredField.java` | what the user add, update and delete screens share | none; through `OnlineTask` |
| `online/Pager.java`, `online/PagePosition.java`, `online/UserListPosition.java`, `online/ListPosition.java` | a file shown in pages of ten, and where the list stands | none |
| `online/Conversation.java`, `online/ConversationScreen.java`, `online/Rejection.java` | the turns of a screen program, its screen, and a refusal that ends a turn | none; through `OnlineTask` |
| `online/LastTransaction.java` | the transaction with the highest ID, which decides the next one | through `OnlineTask` |
| `online/Decimal.java` | signed amounts, as records hold them and as screens show them | none |
| `online/EnteredNumber.java` | numbers and amounts as a user may type them (NUMVAL, NUMVAL-C) | boundary |
| `online/ScreenMap.java` | one BMS map: its name, fields and class | boundary |
| `online/OnlineTask.java` | the CICS commands the screens give, over plain text | boundary |
| `online/SessionLayout.java` | the session between a COMMAREA object and text | boundary |
| `online/CardDemoFile.java`, `online/CardDemoFiles.java` | the files over their repositories | boundary |
| `online/Entry.java` | runs a program for a caller without a CICS task | boundary |
