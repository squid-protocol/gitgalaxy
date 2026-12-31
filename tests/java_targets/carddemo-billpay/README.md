# Target: CardDemo bill payment (COBIL00C), readable Java

[GitGalaxy](../../../README.md) / [tests](../../README.md) / [java_targets](../README.md) / **carddemo-billpay**

Transaction CB00 pays the whole balance of an account. It shows the balance, asks for a Y, then adds a transaction and
takes the amount off the account.
The Java was written from the COBOL and passed the same scenarios as the rule-based port. The reference side is
GnuCOBOL with a CICS stub, not z/OS.

| case | what `prove` printed |
|---|---|
| `carddemo-billpay` | PROVED (37 scenarios through runTask; 37 through the facade, 37 entered by a facade method) |
| `carddemo-billpay-generated` | PROVED (59 scenarios through runTask; 59 through the facade, 59 entered by a facade method) |
| `carddemo-billpay-linked` | PROVED (2 scenarios through runTask; 2 through the facade, 2 entered by a facade method) |

## Layout

| file | role | runtime use |
|---|---|---|
| `billpayment/BillPayment.java` | the rules: the checks, the payment, and what goes on after a failure | none |
| `billpayment/AccountBalance.java` | the balance inside an account record; the rest is left as read | none |
| `service/Cobil00cService.java` | the CICS side and the entry points | through `online` |

The rest comes from the shared package, [`carddemo-online`](../carddemo-online/README.md).

## Prove it again

With `JAVA_HOME` set to a JDK 17 and `GITGALAXY_MAINFRAME_CORPORA` to the corpora directory, and any scratch directory `W`:

```
python3 tests/tools/java_cleanup.py brief carddemo-billpay --work W
python3 tests/tools/java_cleanup.py prove carddemo-billpay --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-billpay/port
python3 tests/tools/java_cleanup.py prove carddemo-billpay-generated --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-billpay/port
python3 tests/tools/java_cleanup.py prove carddemo-billpay-linked --work W \
    --shared tests/java_targets/carddemo-online/port --clean tests/java_targets/carddemo-billpay/port
```

`prove` also says that `runProgram()` and `runBatch(..)` are missing. They are left out on purpose: this is a CICS program.

## Source behaviour kept

- Once the user has confirmed, no failure stops the payment. Each one is shown, and the next step runs. So the account is
  set to zero even when the transaction could not be written, and a payment with no card on file is written without a
  card number.
- When the last transaction cannot be read, the new one gets ID 1.
- A transaction holds nine digits before the point, a balance ten. Of a larger balance only the last nine are paid, and
  the rest stays on the account.
- The new transaction takes over the unused last 20 bytes of the transaction before it.
- The last screen is sent twice after a payment, and when the user comes with an account already picked.
- An account ID with a letter in it is looked up as account 0. Blanks in it are skipped.

## Left out, because the COBOL never gets there

- The sign-on screen as the place to return to when no program is named: every caller names one.
