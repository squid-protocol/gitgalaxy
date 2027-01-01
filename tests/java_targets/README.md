# Java-like targets, written by hand

[GitGalaxy](../../README.md) / [tests](../README.md) / **java_targets**

Each folder holds the Java we would like the deterministic translator (`gitgalaxy/tools/cobol_to_java/det/`) to
produce for one equivalence case: domain records and plain rules with no `cobolrt`, and bytes only at the boundary
(COMMAREA, files, CICS, Db2). They are the goal for the Java-likeness work (#10822), not shipped code: no build
compiles them. Each one was proved against the same equivalence case as the rule-based port, and its README says how
to prove it again (lay its `port/` over a det port of the case, then run `tests/tools/equivalence.py`).

`proof.json` in each folder says which cases passed, on which day, for which Java. `tests/tools/java_target_proofs.py` lists
the targets whose case or Java has changed since; a nightly issue shows the same list. The counts below are from the day each
target was written.

| Folder | Case | Proof |
|---|---|---|
| [`cbsa-inqcust/`](cbsa-inqcust/README.md) | CBSA INQCUST, a CICS customer inquiry | 30/30 scenarios, and 30/30 through the REST facade |
| [`cbsa-updcust/`](cbsa-updcust/README.md) | CBSA UPDCUST, update a customer (VSAM) | 59/59 scenarios, and 59/59 through the facade |
| [`cbsa-delacc/`](cbsa-delacc/README.md) | CBSA DELACC, delete an account (Db2) | 54/54 scenarios over 2 cases, and 54/54 through the facade |
| [`cbsa-bnk1dac/`](cbsa-bnk1dac/README.md) | CBSA BNK1DAC, display and delete account screen | 82/82 scenarios over 2 cases, and 82/82 through the facade |
| [`genapp-lgucus01/`](genapp-lgucus01/README.md) | GenApp update customer: LGUCUS01, LGUCDB01, LGUCVS01, LGSTSQ | 56/56 scenarios over four cases, and 56/56 through the facade |
| [`genapp-lgacvs01/`](genapp-lgacvs01/README.md) | GenApp add customer to the file: LGACVS01, on the shared domain records | 9/9 scenarios, and 9/9 through the facade |
| [`genapp-lgapvs01/`](genapp-lgapvs01/README.md) | GenApp add policy to the file: LGAPVS01, the policy record and its four views as shared domain records | 14/14 scenarios, and 14/14 through the facade |
| [`genapp-lgupvs01/`](genapp-lgupvs01/README.md) | GenApp update policy in the file: LGUPVS01, read for update and rewrite on the same shared records | 13/13 scenarios, and 13/13 through the facade |
| [`genapp-lgdpvs01/`](genapp-lgdpvs01/README.md) | GenApp delete policy from the file: LGDPVS01, delete by the same shared policy key | 9/9 scenarios, and 9/9 through the facade |
| [`genapp-lgdpol01/`](genapp-lgdpol01/README.md) | GenApp delete policy: LGDPOL01 and LGDPDB01 (Db2), which lead to LGDPVS01 | 43/43 scenarios over three cases, and 43/43 through the facade |
| [`genapp-lgicvs01/`](genapp-lgicvs01/README.md) | GenApp customer inquiry from the file: LGICVS01, a number drawn within the control queue's range, from a terminal or by LINK | 18/18 scenarios over two cases, and 18/18 through the facade |
| [`genapp-lgipvs01/`](genapp-lgipvs01/README.md) | GenApp policy key inquiry from the file: LGIPVS01, a generic read by type and customer on the shared policy key, from a terminal or by LINK | 12/12 scenarios over two cases, and 12/12 through the facade |
| [`genapp-lgicus01/`](genapp-lgicus01/README.md) | GenApp inquire customer: LGICUS01 and LGICDB01 (Db2) | 68/68 scenarios over four cases, and 68/68 through the facade |
| [`genapp-lgacus01/`](genapp-lgacus01/README.md) | GenApp add customer: LGACUS01, LGACDB01 and LGACDB02 (counter, Db2) | 105/105 scenarios over six cases, and 105/105 through the facade |
| [`genapp-lgipol01/`](genapp-lgipol01/README.md) | GenApp inquire policy: LGIPOL01 and LGIPDB01 (Db2, two cursors) | 175/175 scenarios over four cases, and 175/175 through the facade |
| [`genapp-lgupol01/`](genapp-lgupol01/README.md) | GenApp update policy: LGUPOL01 and LGUPDB01 (Db2, a `FOR UPDATE` cursor) | 102/102 scenarios over four cases, and 102/102 through the facade |
| [`genapp-lgapol01/`](genapp-lgapol01/README.md) | GenApp add policy: LGAPOL01 and LGAPDB01 (Db2 inserts, an identity key, a VARCHAR) | 102/102 scenarios over four cases, and 102/102 through the facade |
| [`genapp-lgastat1/`](genapp-lgastat1/README.md) | GenApp transaction statistics: LGASTAT1 (channel, TS queue, named counter) | 8/8 scenarios, and 8/8 through the facade; the counter name is not compared |
| [`genapp-lgsetup/`](genapp-lgsetup/README.md) | GenApp application reset: LGSETUP (terminal input, TS queues, named counters) | 2/2 scenarios, and 2/2 through the facade; the counter commands are not compared |
| [`genapp-lgtestc1/`](genapp-lgtestp1/README.md) | GenApp customer menu: LGTESTC1 (BMS, TS queue) | 18/18 scenarios, and 18/18 through the facade; ENQ and DEQ are not compared |
| [`genapp-lgtestp1/`](genapp-lgtestp1/README.md) | GenApp motor policy menu: LGTESTP1 (BMS) | 25/25 scenarios, and 25/25 through the facade |
| [`genapp-lgtestp2/`](genapp-lgtestp1/README.md) | GenApp life policy menu: LGTESTP2 (BMS) | 25/25 scenarios, and 25/25 through the facade |
| [`genapp-lgtestp3/`](genapp-lgtestp1/README.md) | GenApp house policy menu: LGTESTP3 (BMS) | 25/25 scenarios, and 25/25 through the facade |
| [`genapp-lgtestp4/`](genapp-lgtestp1/README.md) | GenApp commercial policy menu: LGTESTP4 (BMS) | 25/25 scenarios, and 25/25 through the facade; one fault run the oracle refuses |
| [`genapp-lgwebst5/`](genapp-lgwebst5/README.md) | GenApp statistics collector: LGWEBST5 (named counters, TS queues, START) | 4/4 scenarios, and 4/4 through the facade; counter queries are not compared |
| [`carddemo-sort-sorttest/`](carddemo-sort-sorttest/README.md) | CardDemo SORTTEST STEP05R (DFSORTST), a DFSORT include-and-sort step | 2/2 runs (SORTOUT 20/20 records, and the `sortin-eof` fault run) |
| [`carddemo-job-trantype/`](carddemo-job-trantype/README.md) | CardDemo job TRANTYPE, three IDCAMS steps (delete, define, load a KSDS) | compared with the IDCAMS model, 12 cases over four same-shape jobs (no compiler oracle: GnuCOBOL has no IDCAMS) |
| [`carddemo-codate01/`](carddemo-codate01/README.md) | CardDemo CODATE01, a triggered MQ service under CICS | 17/17 scenarios, and 17/17 through the facade |
| [`carddemo-signon/`](carddemo-signon/README.md) | CardDemo COSGN00C, sign-on screen | 92/92 scenarios over 3 cases, and 92/92 through the facade |
| [`carddemo-menu/`](carddemo-menu/README.md) | CardDemo COMEN01C, main menu | 61/61 scenarios over 2 cases, and 61/61 through the facade; 2 more not judged |
| [`carddemo-adminmenu/`](carddemo-adminmenu/README.md) | CardDemo COADM01C, administrators' menu | 102/102 scenarios over 3 cases, and 102/102 through the facade |
| [`carddemo-userlist/`](carddemo-userlist/README.md) | CardDemo COUSR00C, user list | 88/88 scenarios over 2 cases, and 88/88 through the facade |
| [`carddemo-useradd/`](carddemo-useradd/README.md) | CardDemo COUSR01C, add a user | 64/64 scenarios over 3 cases, and 64/64 through the facade |
| [`carddemo-userupd/`](carddemo-userupd/README.md) | CardDemo COUSR02C, change a user | 77/77 scenarios over 3 cases, and 77/77 through the facade |
| [`carddemo-userdel/`](carddemo-userdel/README.md) | CardDemo COUSR03C, delete a user | 77/77 scenarios over 3 cases, and 77/77 through the facade |
| [`carddemo-acctview/`](carddemo-acctview/README.md) | CardDemo COACTVWC, account view | 107/107 scenarios over 2 cases, and 107/107 through the facade |
| [`carddemo-cardlist/`](carddemo-cardlist/README.md) | CardDemo COCRDLIC, card list | 62/62 scenarios, and 62/62 through the facade; 16 more not judged |
| [`carddemo-cardview/`](carddemo-cardview/README.md) | CardDemo COCRDSLC, card view | 65/65 scenarios over 2 cases, and 65/65 through the facade |
| [`carddemo-acctupdate/`](carddemo-acctupdate/README.md) | CardDemo COACTUPC, account update | 529/529 scenarios, and 529/529 through the facade |
| [`carddemo-cardupdate/`](carddemo-cardupdate/README.md) | CardDemo COCRDUPC, card update | 59/59 scenarios, and 59/59 through the facade |
| [`carddemo-tranlist/`](carddemo-tranlist/README.md) | CardDemo COTRN00C, transaction list | 42/42 scenarios over 2 cases, and 42/42 through the facade |
| [`carddemo-tranview/`](carddemo-tranview/README.md) | CardDemo COTRN01C, transaction view | 70/70 scenarios over 3 cases, and 70/70 through the facade |
| [`carddemo-tranadd/`](carddemo-tranadd/README.md) | CardDemo COTRN02C, add a transaction | 80/80 scenarios, and 80/80 through the facade |
| [`carddemo-billpay/`](carddemo-billpay/README.md) | CardDemo COBIL00C, bill payment | 98/98 scenarios over 3 cases, and 98/98 through the facade |
| [`carddemo-report/`](carddemo-report/README.md) | CardDemo CORPT00C, report request | 83/83 scenarios over 2 cases, and 83/83 through the facade |
| [`carddemo-posttran/`](carddemo-posttran/README.md) | CardDemo CBTRN02C, daily transaction posting | 36/36 runs over 2 cases |
| [`carddemo-intcalc/`](carddemo-intcalc/README.md) | CardDemo CBACT04C, interest calculation | 27/27 runs over 2 cases |
| [`carddemo-trnrpt/`](carddemo-trnrpt/README.md) | CardDemo CBTRN03C, transaction report | 33/33 runs |
| [`carddemo-cbstm03a/`](carddemo-cbstm03a/README.md) | CardDemo CBSTM03A, account statements (text and HTML) | 25/25 runs |
| [`carddemo-cbstm03b/`](carddemo-cbstm03b/README.md) | CardDemo CBSTM03B, file access for the statements | 99/99 calls |
| [`carddemo-readacct/`](carddemo-readacct/README.md) | CardDemo CBACT01C, account extract | 17/17 runs |
| [`carddemo-readcard/`](carddemo-readcard/README.md) | CardDemo CBACT02C, card listing | 8/8 runs over 2 cases |
| [`carddemo-readxref/`](carddemo-readxref/README.md) | CardDemo CBACT03C, card cross-reference listing | 8/8 runs over 2 cases |
| [`carddemo-readcust/`](carddemo-readcust/README.md) | CardDemo CBCUS01C, customer listing | 8/8 runs over 2 cases |

The CardDemo screens share [`carddemo-online/`](carddemo-online/README.md) and the batch jobs
[`carddemo-batch/`](carddemo-batch/README.md): classes written once and laid down first with `prove --shared`, for example
`--shared tests/java_targets/carddemo-online/port`. The CBSA programs share
[`cbsa-common/`](cbsa-common/README.md): [what CBSA showed](../../docs/java_like/cbsa.md). Sizes and what they show: [CardDemo in readable
Java](../../docs/java_like/carddemo.md).
