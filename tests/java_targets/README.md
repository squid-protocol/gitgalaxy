# Java-like targets, written by hand

[GitGalaxy](../../README.md) / [tests](../README.md) / **java_targets**

Each folder holds the Java we would like the deterministic translator (`gitgalaxy/tools/cobol_to_java/det/`) to
produce for one equivalence case: domain records and plain rules with no `cobolrt`, and bytes only at the boundary
(COMMAREA, files, CICS, Db2). They are the goal for the Java-likeness work (#10822), not shipped code: no build
compiles them. Each one was proved against the same equivalence case as the rule-based port, and its README says how
to prove it again (lay its `port/` over a det port of the case, then run `tests/tools/equivalence.py`).

| Folder | Case | Proof |
|---|---|---|
| [`cbsa-inqcust/`](cbsa-inqcust/README.md) | CBSA INQCUST, a CICS customer inquiry | 30/30 scenarios, and 30/30 through the REST facade |
| [`carddemo-readacct/`](carddemo-readacct/README.md) | CardDemo READACCT (CBACT01C), a batch account extract | 16/16 runs (main run and 15 fault runs) |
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
| [`carddemo-acctupdate/`](carddemo-acctupdate/README.md) | CardDemo COACTUPC, a CICS account-update screen (BMS) | 249/249 scenarios, and 249/249 through the REST facade |
| [`carddemo-codate01/`](carddemo-codate01/README.md) | CardDemo CODATE01, a triggered MQ service under CICS | 17/17 scenarios, and 17/17 through the facade |
