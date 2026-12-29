# Mutants per file

- `unaccounted` counts survivors with no accounting verdict (the L5 measure). It is not a mutation kill rate.
- `mutants` is the port's whole mutant space; a run judges the `sampled` ones.
- Every number is re-read from the latest reports and can grow (a translator change, a wider corpus).
- A `stale` row carries its last measured numbers, and the totals include them.
- LOC is counted in the local corpus checkouts; 0 of 359 programs have none.

## Estates

| estate | programs | current | drifted | stale | not-measured | out-of-scope | statements | LOC | mutants | sampled | killed | survived | accounted | unaccounted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| aws-mainframe-modernization-carddemo | 44 | 34 | 7 | 1 | 2 | 0 | 10193 | 30175 | 89181 | 15942 | 8438 | 7074 | 5915 | 1159 |
| cics-async-api-credit-card-application-example | 10 | 10 | 0 | 0 | 0 | 0 | 144 | 1445 | 5342 | 5342 | 3432 | 1880 | 1086 | 794 |
| cics-banking-sample-application-cbsa | 31 | 6 | 9 | 8 | 8 | 0 | 6562 | 26036 | 47096 | 8192 | 3342 | 4631 | 3790 | 841 |
| cics-crucible | 139 | 68 | 1 | 0 | 70 | 0 | 4347 | 11900 | 34420 | 19598 | 7012 | 12249 | 8056 | 4193 |
| cics-genapp | 31 | 11 | 0 | 0 | 20 | 0 | 2340 | 8982 | 10234 | 10234 | 2640 | 7433 | 1699 | 5734 |
| dbb-mortgage-application | 6 | 2 | 0 | 0 | 4 | 0 | 263 | 4925 | 577 | 574 | 404 | 162 | 42 | 120 |
| estate-crucible | 62 | 0 | 0 | 0 | 0 | 62 | 1541 | 4073 |  |  |  |  |  |  |
| example-health-apis | 29 | 0 | 0 | 0 | 29 | 0 | 1603 | 6185 |  |  |  |  |  |  |
| zecs | 7 | 3 | 1 | 0 | 3 | 0 | 1504 | 4757 | 2749 | 2650 | 1202 | 1374 | 968 | 406 |
| all | 359 | 134 | 18 | 9 | 136 | 62 | 28497 | 98478 | 189599 | 62532 | 26470 | 34803 | 21556 | 13247 |

## Programs

| estate | program | state | statements | LOC | mutants | sampled | killed | survived | accounted | unaccounted |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cics-genapp | `base/src/lgwebst5.cbl` | current | 278 | 802 | 2048 | 2048 | 649 | 1391 | 311 | 1080 |
| cics-genapp | `base/src/lgupvs01.cbl` | current | 55 | 206 | 1125 | 1125 | 333 | 776 | 148 | 628 |
| cics-genapp | `base/src/lgapvs01.cbl` | current | 47 | 188 | 1072 | 1072 | 305 | 751 | 149 | 602 |
| cics-genapp | `base/src/lgsetup.cbl` | current | 91 | 533 | 1103 | 1103 | 161 | 899 | 317 | 582 |
| cics-genapp | `base/src/lgdpvs01.cbl` | current | 28 | 132 | 945 | 945 | 223 | 706 | 142 | 564 |
| cics-genapp | `base/src/lgucvs01.cbl` | current | 32 | 136 | 938 | 938 | 227 | 695 | 149 | 546 |
| cics-genapp | `base/src/lgacvs01.cbl` | current | 25 | 121 | 889 | 889 | 206 | 667 | 149 | 518 |
| cics-async-api-credit-card-application-example | `src/ASYNCPNT.cbl` | current | 52 | 415 | 2007 | 2007 | 1307 | 690 | 260 | 430 |
| aws-mainframe-modernization-carddemo | `app/cbl/CBSTM03A.CBL` | current | 424 | 924 | 4163 | 4163 | 1603 | 2319 | 1907 | 412 |
| cics-genapp | `base/src/lgicvs01.cbl` | current | 51 | 230 | 654 | 654 | 180 | 465 | 103 | 362 |
| cics-genapp | `base/src/lgastat1.cbl` | current | 30 | 140 | 541 | 541 | 118 | 417 | 71 | 346 |
| cics-async-api-credit-card-application-example | `src/SEQPNT.cbl` | current | 47 | 344 | 1732 | 1732 | 1164 | 558 | 235 | 323 |
| cics-genapp | `base/src/lgipvs01.cbl` | current | 31 | 149 | 537 | 537 | 149 | 379 | 79 | 300 |
| cics-crucible | `cases/pseudo-conversational/pc-wizard/src/PCCONF.cbl` | current | 47 | 110 | 1011 | 1011 | 379 | 620 | 337 | 283 |
| cics-crucible | `cases/pseudo-conversational/pc-return-channel/src/PCRCA.cbl` | current | 23 | 66 | 772 | 772 | 187 | 572 | 323 | 249 |
| cics-crucible | `cases/pseudo-conversational/pc-aid-menu/src/PCMENU.cbl` | current | 32 | 75 | 661 | 661 | 253 | 393 | 157 | 236 |
| cics-crucible | `cases/pseudo-conversational/pc-wizard/src/PCWIZ.cbl` | current | 39 | 83 | 668 | 668 | 276 | 383 | 174 | 209 |
| cics-genapp | `base/src/lgstsq.cbl` | current | 26 | 126 | 382 | 382 | 89 | 287 | 81 | 206 |
| zecs | `Source/ZECS003.cbl` | current | 73 | 463 | 1110 | 1110 | 471 | 607 | 408 | 199 |
| cics-crucible | `cases/pseudo-conversational/pc-return-channel/src/PCRCB.cbl` | current | 45 | 98 | 550 | 550 | 199 | 341 | 191 | 150 |
| cics-crucible | `cases/pseudo-conversational/pc-return-immediate/src/PCIMMA.cbl` | current | 34 | 87 | 600 | 600 | 221 | 365 | 216 | 149 |
| cics-crucible | `cases/condition-handling/hc-handle-aid/src/HCAID.cbl` | current | 46 | 114 | 542 | 542 | 238 | 291 | 157 | 134 |
| cics-crucible | `cases/ghost-tasks/gt-assign-startcode/src/GTASGN.cbl` | current | 27 | 93 | 548 | 548 | 220 | 316 | 186 | 130 |
| cics-crucible | `cases/ghost-tasks/gt-web-server-receive/src/GTWRECV.cbl` | current | 21 | 108 | 482 | 404 | 158 | 242 | 123 | 119 |
| cics-crucible | `cases/pseudo-conversational/pc-return-channel/src/PCRCL.cbl` | current | 12 | 35 | 327 | 327 | 58 | 264 | 154 | 110 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/DELCUS.cbl` | stale | 140 | 761 | 7277 | 150 | 35 | 114 | 6 | 108 |
| cics-crucible | `cases/ghost-tasks/gt-web-parse-url/src/GTWPARS.cbl` | drifted | 72 | 154 | 578 | 510 | 227 | 277 | 169 | 108 |
| zecs | `Source/ECS001.cbl` | current | 105 | 422 | 771 | 771 | 415 | 339 | 235 | 104 |
| cics-crucible | `cases/condition-handling/hc-ignore-error/src/HCIGN.cbl` | current | 33 | 89 | 430 | 430 | 176 | 246 | 148 | 98 |
| cics-crucible | `cases/ghost-tasks/gt-post-wait-event/src/GTPOST.cbl` | current | 36 | 110 | 492 | 492 | 210 | 274 | 177 | 97 |
| cics-crucible | `cases/ghost-tasks/gt-start-options/src/GTOPTS.cbl` | current | 31 | 115 | 630 | 630 | 210 | 406 | 309 | 97 |
| cics-crucible | `cases/ghost-tasks/gt-urimap-browse/src/GTUBROW.cbl` | current | 35 | 131 | 531 | 458 | 173 | 277 | 182 | 95 |
| aws-mainframe-modernization-carddemo | `app/app-authorization-ims-db2-mq/cbl/PAUDBLOD.CBL` | current | 88 | 369 | 581 | 401 | 234 | 159 | 73 | 86 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/CREACC.cbl` | stale | 292 | 1247 | 6268 | 132 | 40 | 91 | 5 | 86 |
| cics-crucible | `cases/commarea-mismatch/ca-address-eib-commarea/src/CAEBCA.cbl` | current | 40 | 148 | 927 | 151 | 42 | 108 | 24 | 84 |
| aws-mainframe-modernization-carddemo | `app/app-authorization-ims-db2-mq/cbl/PAUDBUNL.CBL` | current | 73 | 317 | 515 | 351 | 163 | 178 | 95 | 83 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/INQACCCU.cbl` | drifted | 186 | 882 | 3665 | 128 | 39 | 88 | 6 | 82 |
| cics-crucible | `cases/ghost-tasks/gt-web-server-send/src/GTWSEND.cbl` | current | 22 | 84 | 342 | 323 | 107 | 212 | 133 | 79 |
| cics-crucible | `cases/commarea-mismatch/ca-address-commarea/src/CAADDR.cbl` | current | 34 | 119 | 847 | 139 | 40 | 98 | 22 | 76 |
| cics-crucible | `cases/ghost-tasks/gt-assign-startcode/src/GTASNT.cbl` | current | 14 | 56 | 328 | 328 | 107 | 217 | 143 | 74 |
| cics-crucible | `cases/commarea-mismatch/ca-address-commarea/src/CAADSB.cbl` | current | 12 | 51 | 268 | 137 | 34 | 100 | 28 | 72 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/DELACC.cbl` | drifted | 134 | 649 | 1385 | 144 | 66 | 77 | 8 | 69 |
| cics-crucible | `cases/ghost-tasks/gt-web-client/src/GTWCLI.cbl` | current | 15 | 73 | 358 | 353 | 124 | 225 | 156 | 69 |
| cics-crucible | `cases/commarea-mismatch/ca-address-eib-commarea/src/CAEBSB.cbl` | current | 16 | 68 | 316 | 131 | 38 | 91 | 25 | 66 |
| zecs | `Source/ZECSNC.asm` | drifted | 54 | 300 | 544 | 445 | 185 | 249 | 183 | 66 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/XFRFUN.cbl` | stale | 426 | 1924 | 3436 | 150 | 80 | 69 | 6 | 63 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/INQCUST.cbl` | current | 162 | 711 | 2144 | 132 | 63 | 68 | 6 | 62 |
| cics-crucible | `cases/commarea-mismatch/ca-channel-containers/src/CACHAN.cbl` | current | 40 | 84 | 1441 | 142 | 49 | 92 | 31 | 61 |
| cics-crucible | `cases/commarea-mismatch/ca-channel-containers/src/CACHSUB.cbl` | current | 54 | 96 | 540 | 159 | 67 | 90 | 29 | 61 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/BNKMENU.cbl` | current | 366 | 1311 | 4003 | 145 | 81 | 61 | 1 | 60 |
| dbb-mortgage-application | `zBuilder/MortgageApplication/cobol/epsmpmt.cbl` | current | 27 | 154 | 271 | 271 | 188 | 78 | 18 | 60 |
| dbb-mortgage-application | `zBuilder/MortgageApplication/cobol/epsnbrvl.cbl` | current | 52 | 186 | 306 | 303 | 216 | 84 | 24 | 60 |
| cics-crucible | `cases/ghost-tasks/gt-start-options/src/GTREAD.cbl` | current | 10 | 48 | 313 | 313 | 108 | 201 | 142 | 59 |
| cics-crucible | `cases/commarea-mismatch/ca-channel-containers/src/CACHXB.cbl` | current | 25 | 53 | 400 | 155 | 47 | 106 | 50 | 56 |
| cics-crucible | `cases/ghost-tasks/gt-terminal-coalesce/src/GTTERM.cbl` | current | 18 | 66 | 411 | 406 | 131 | 268 | 212 | 56 |
| cics-crucible | `cases/ghost-tasks/gt-send-text-terminal/src/GTSTXT.cbl` | current | 8 | 46 | 352 | 347 | 85 | 255 | 200 | 55 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/CRECUST.cbl` | drifted | 321 | 1440 | 5352 | 119 | 56 | 61 | 8 | 53 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/DBCRFUN.cbl` | drifted | 148 | 861 | 1621 | 150 | 81 | 64 | 12 | 52 |
| cics-crucible | `cases/ghost-tasks/gt-start-retrieve/src/GTSTART.cbl` | current | 13 | 62 | 433 | 426 | 139 | 280 | 228 | 52 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/INQACC.cbl` | stale | 227 | 1004 | 2260 | 127 | 62 | 64 | 13 | 51 |
| aws-mainframe-modernization-carddemo | `app/cbl/COACTUPC.cbl` | current | 1415 | 4236 | 14088 | 135 | 84 | 50 | 0 | 50 |
| cics-crucible | `cases/pseudo-conversational/pc-aid-menu/src/PCDETL.cbl` | current | 11 | 35 | 295 | 225 | 94 | 126 | 78 | 48 |
| cics-crucible | `cases/commarea-mismatch/ca-channel-browse/src/CABROW.cbl` | current | 108 | 192 | 691 | 151 | 68 | 81 | 34 | 47 |
| cics-crucible | `cases/commarea-mismatch/ca-channel-browse/src/CABRERR.cbl` | current | 10 | 28 | 316 | 135 | 31 | 101 | 55 | 46 |
| cics-crucible | `cases/condition-handling/hc-named-counters/src/HCCNTR.cbl` | current | 90 | 199 | 838 | 141 | 51 | 88 | 42 | 46 |
| cics-crucible | `cases/commarea-mismatch/ca-channel-containers/src/CACHERR.cbl` | current | 10 | 30 | 333 | 140 | 34 | 105 | 60 | 45 |
| aws-mainframe-modernization-carddemo | `app/cbl/COCRDLIC.cbl` | current | 500 | 1459 | 4066 | 148 | 91 | 56 | 12 | 44 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/CRDTAGY5.cbl` | drifted | 44 | 276 | 1182 | 130 | 50 | 76 | 32 | 44 |
| cics-crucible | `cases/commarea-mismatch/ca-address-twa-tctua/src/CATWSB.cbl` | current | 10 | 43 | 251 | 132 | 24 | 106 | 64 | 42 |
| cics-crucible | `cases/commarea-mismatch/ca-address-cwa/src/CACWSB.cbl` | current | 8 | 38 | 249 | 127 | 22 | 103 | 62 | 41 |
| cics-crucible | `cases/condition-handling/hc-inquire-deleteq/src/HCINQD.cbl` | current | 55 | 159 | 772 | 169 | 60 | 106 | 65 | 41 |
| cics-crucible | `cases/commarea-mismatch/ca-address-cwa/src/CACWAD.cbl` | current | 34 | 91 | 688 | 151 | 45 | 102 | 62 | 40 |
| cics-crucible | `cases/commarea-mismatch/ca-container-ccsid/src/CACCBIT.cbl` | current | 25 | 64 | 399 | 147 | 47 | 98 | 58 | 40 |
| aws-mainframe-modernization-carddemo | `app/cbl/CBTRN01C.cbl` | current | 216 | 494 | 992 | 133 | 86 | 45 | 6 | 39 |
| aws-mainframe-modernization-carddemo | `app/cbl/COCRDUPC.cbl` | current | 488 | 1560 | 4286 | 150 | 105 | 44 | 7 | 37 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/UPDCUST.cbl` | current | 64 | 365 | 650 | 650 | 344 | 287 | 250 | 37 |
| cics-crucible | `cases/condition-handling/hc-file-unlock/src/HCUNLK.cbl` | current | 70 | 152 | 605 | 155 | 60 | 92 | 55 | 37 |
| cics-crucible | `cases/condition-handling/hc-map-not-in-mapset/src/HCMAB.cbl` | current | 17 | 66 | 381 | 151 | 45 | 105 | 68 | 37 |
| zecs | `Source/ZECSPLT.cbl` | current | 27 | 169 | 324 | 324 | 131 | 179 | 142 | 37 |
| aws-mainframe-modernization-carddemo | `app/cbl/COACTVWC.cbl` | drifted | 275 | 941 | 3173 | 150 | 94 | 53 | 18 | 35 |
| cics-crucible | `cases/commarea-mismatch/ca-address-twa-tctua/src/CATWAD.cbl` | current | 43 | 113 | 744 | 148 | 45 | 100 | 65 | 35 |
| cics-crucible | `cases/ghost-tasks/gt-start-retrieve/src/GTWORK.cbl` | current | 13 | 45 | 249 | 249 | 69 | 176 | 141 | 35 |
| aws-mainframe-modernization-carddemo | `app/cbl/CBACT04C.cbl` | current | 294 | 652 | 1391 | 136 | 96 | 38 | 4 | 34 |
| cics-crucible | `cases/ghost-tasks/gt-http-inbound/src/GTHECHO.cbl` | current | 5 | 37 | 248 | 248 | 65 | 179 | 145 | 34 |
| aws-mainframe-modernization-carddemo | `app/cbl/CBCUS01C.cbl` | current | 64 | 178 | 377 | 125 | 70 | 53 | 20 | 33 |
| cics-crucible | `cases/condition-handling/hc-terminal-receive/src/HCTERM.cbl` | current | 37 | 110 | 473 | 139 | 48 | 89 | 56 | 33 |
| cics-crucible | `cases/ghost-tasks/gt-terminal-coalesce/src/GTSHOW.cbl` | current | 11 | 38 | 265 | 258 | 84 | 170 | 137 | 33 |
| aws-mainframe-modernization-carddemo | `app/cbl/CBTRN02C.cbl` | current | 339 | 731 | 1615 | 150 | 105 | 42 | 10 | 32 |
| cics-crucible | `cases/condition-handling/hc-perform-range/src/HCQREAD.cbl` | current | 30 | 92 | 423 | 154 | 59 | 93 | 61 | 32 |
| cics-crucible | `cases/condition-handling/hc-readq-td/src/HCRQTD.cbl` | current | 35 | 109 | 504 | 143 | 43 | 95 | 63 | 32 |
| cics-crucible | `cases/ghost-tasks/gt-send-text-terminal/src/GTSTXS.cbl` | current | 6 | 36 | 257 | 253 | 65 | 184 | 152 | 32 |
| aws-mainframe-modernization-carddemo | `app/cbl/CBACT02C.cbl` | current | 63 | 178 | 295 | 127 | 80 | 42 | 13 | 29 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/ABNDPROC.cbl` | current | 13 | 177 | 400 | 400 | 199 | 188 | 159 | 29 |
| cics-crucible | `cases/ghost-tasks/gt-assign-startcode/src/GTASAB.cbl` | current | 4 | 25 | 245 | 245 | 52 | 189 | 162 | 27 |
| cics-crucible | `cases/ghost-tasks/gt-start-options/src/GTRTRN.cbl` | current | 10 | 37 | 228 | 228 | 56 | 168 | 141 | 27 |
| aws-mainframe-modernization-carddemo | `app/cbl/CBACT01C.cbl` | current | 190 | 430 | 963 | 132 | 98 | 31 | 6 | 25 |
| aws-mainframe-modernization-carddemo | `app/cbl/CBACT03C.cbl` | current | 64 | 178 | 276 | 127 | 79 | 43 | 18 | 25 |
| cics-async-api-credit-card-application-example | `src/CSSTATUS.cbl` | current | 8 | 103 | 438 | 438 | 330 | 105 | 80 | 25 |
| aws-mainframe-modernization-carddemo | `app/app-vsam-mq/cbl/CODATE01.cbl` | drifted | 182 | 524 | 1635 | 126 | 69 | 56 | 32 | 24 |
| aws-mainframe-modernization-carddemo | `app/cbl/CBTRN03C.cbl` | current | 315 | 649 | 1408 | 150 | 118 | 30 | 8 | 22 |
| cics-crucible | `cases/ghost-tasks/gt-urimap-browse/src/GTUNEXT.cbl` | current | 3 | 22 | 207 | 207 | 37 | 166 | 145 | 21 |
| aws-mainframe-modernization-carddemo | `app/cbl/COTRN02C.cbl` | current | 300 | 783 | 2756 | 166 | 115 | 50 | 30 | 20 |
| cics-crucible | `cases/condition-handling/hc-eoc-error/src/HCEOE.cbl` | current | 15 | 44 | 290 | 126 | 46 | 76 | 56 | 20 |
| aws-mainframe-modernization-carddemo | `app/cbl/COBIL00C.cbl` | current | 190 | 572 | 1928 | 157 | 97 | 57 | 39 | 18 |
| cics-crucible | `cases/condition-handling/hc-abend-link/src/HCSUB.cbl` | current | 18 | 50 | 266 | 112 | 56 | 54 | 37 | 17 |
| aws-mainframe-modernization-carddemo | `app/app-authorization-ims-db2-mq/cbl/COPAUS0C.cbl` | current | 370 | 1032 | 3889 | 160 | 111 | 46 | 30 | 16 |
| cics-crucible | `cases/condition-handling/hc-resp-options/src/HCOPT.cbl` | current | 53 | 149 | 705 | 194 | 92 | 98 | 82 | 16 |
| aws-mainframe-modernization-carddemo | `app/cbl/COCRDSLC.cbl` | current | 263 | 887 | 2607 | 134 | 77 | 55 | 41 | 14 |
| aws-mainframe-modernization-carddemo | `app/cbl/CORPT00C.cbl` | current | 220 | 649 | 2515 | 165 | 99 | 65 | 51 | 14 |
| aws-mainframe-modernization-carddemo | `app/cbl/COTRN01C.cbl` | current | 95 | 330 | 1630 | 145 | 97 | 46 | 32 | 14 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/CRDTAGY1.cbl` | stale | 44 | 274 | 930 | 930 | 306 | 599 | 586 | 13 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/CRDTAGY3.cbl` | stale | 44 | 273 | 930 | 930 | 306 | 599 | 586 | 13 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/CRDTAGY4.cbl` | stale | 44 | 277 | 930 | 930 | 306 | 599 | 586 | 13 |
| cics-crucible | `cases/ghost-tasks/gt-start-options/src/GTCHLD.cbl` | current | 2 | 17 | 187 | 187 | 30 | 153 | 141 | 12 |
| cics-crucible | `cases/pseudo-conversational/pc-return-immediate/src/PCIMMB.cbl` | current | 12 | 42 | 184 | 184 | 86 | 92 | 80 | 12 |
| aws-mainframe-modernization-carddemo | `app/cbl/CSUTLDTC.cbl` | current | 27 | 157 | 330 | 129 | 60 | 67 | 56 | 11 |
| cics-crucible | `cases/commarea-mismatch/ca-bll-cells/src/CABLL.cbl` | current | 28 | 77 | 367 | 107 | 46 | 60 | 49 | 11 |
| aws-mainframe-modernization-carddemo | `app/cbl/COADM01C.cbl` | current | 80 | 288 | 1444 | 153 | 89 | 62 | 52 | 10 |
| cics-crucible | `cases/condition-handling/hc-counter-increment-wrap/src/HCCWRP.cbl` | current | 98 | 200 | 764 | 141 | 67 | 72 | 62 | 10 |
| cics-crucible | `cases/condition-handling/hc-counter-shared-namespace/src/HCCNSP.cbl` | current | 118 | 235 | 920 | 151 | 74 | 75 | 65 | 10 |
| aws-mainframe-modernization-carddemo | `app/cbl/COMEN01C.cbl` | current | 91 | 308 | 1488 | 168 | 108 | 58 | 49 | 9 |
| aws-mainframe-modernization-carddemo | `app/cbl/COTRN00C.cbl` | current | 294 | 699 | 2996 | 156 | 116 | 38 | 29 | 9 |
| cics-crucible | `cases/condition-handling/hc-file-read-set/src/HCRDST.cbl` | current | 77 | 169 | 642 | 158 | 82 | 67 | 58 | 9 |
| cics-crucible | `cases/condition-handling/hc-deedit-uctranst/src/HCDEED.cbl` | current | 75 | 174 | 864 | 174 | 84 | 88 | 80 | 8 |
| cics-crucible | `cases/hex-attributes/hx-attr-bytes/src/HXATTR.cbl` | current | 35 | 91 | 605 | 605 | 313 | 284 | 276 | 8 |
| aws-mainframe-modernization-carddemo | `app/cbl/COUSR00C.cbl` | current | 288 | 695 | 2957 | 134 | 99 | 35 | 28 | 7 |
| cics-crucible | `cases/hex-attributes/hx-extended-cursor/src/HXEXT.cbl` | current | 26 | 70 | 479 | 479 | 231 | 241 | 234 | 7 |
| cics-crucible | `cases/condition-handling/hc-dcounters/src/HCDCNT.cbl` | current | 98 | 221 | 876 | 122 | 60 | 61 | 55 | 6 |
| cics-crucible | `cases/condition-handling/hc-abend-link/src/HCMAIN.cbl` | current | 24 | 71 | 803 | 143 | 61 | 79 | 74 | 5 |
| cics-async-api-credit-card-application-example | `src/CRDTCHK.cbl` | current | 7 | 93 | 186 | 186 | 133 | 52 | 48 | 4 |
| cics-async-api-credit-card-application-example | `src/CSSTATS2.cbl` | current | 8 | 108 | 219 | 219 | 157 | 61 | 57 | 4 |
| cics-async-api-credit-card-application-example | `src/GETADDR.cbl` | current | 10 | 105 | 205 | 205 | 64 | 140 | 136 | 4 |
| cics-async-api-credit-card-application-example | `src/GETNAME.cbl` | current | 6 | 94 | 164 | 164 | 120 | 43 | 39 | 4 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/BANKDATA.cbl` | drifted | 464 | 1463 | 1968 | 150 | 128 | 21 | 17 | 4 |
| aws-mainframe-modernization-carddemo | `app/app-vsam-mq/cbl/COACCT01.cbl` | current | 205 | 620 | 1903 | 162 | 87 | 71 | 68 | 3 |
| aws-mainframe-modernization-carddemo | `app/cbl/COUSR03C.cbl` | stale | 115 | 359 | 1461 | 1461 | 780 | 663 | 660 | 3 |
| cics-crucible | `cases/pseudo-conversational/pc-return-immediate/src/PCIMMS.cbl` | current | 5 | 29 | 214 | 214 | 51 | 159 | 156 | 3 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/CRDTAGY2.cbl` | stale | 44 | 274 | 914 | 914 | 306 | 583 | 581 | 2 |
| cics-crucible | `cases/condition-handling/hc-terminal-eoc/src/HCEOC.cbl` | current | 19 | 61 | 322 | 119 | 45 | 71 | 69 | 2 |
| cics-crucible | `cases/pseudo-conversational/pc-return-immediate/src/PCIMML.cbl` | current | 7 | 39 | 173 | 173 | 81 | 87 | 85 | 2 |
| aws-mainframe-modernization-carddemo | `app/app-authorization-ims-db2-mq/cbl/COPAUA0C.cbl` | current | 344 | 1026 | 2556 | 180 | 121 | 55 | 54 | 1 |
| aws-mainframe-modernization-carddemo | `app/app-authorization-ims-db2-mq/cbl/CBPAUP0C.cbl` | current | 110 | 386 | 627 | 150 | 96 | 48 | 48 | 0 |
| aws-mainframe-modernization-carddemo | `app/app-authorization-ims-db2-mq/cbl/COPAUS1C.cbl` | drifted | 193 | 604 | 3390 | 161 | 92 | 66 | 66 | 0 |
| aws-mainframe-modernization-carddemo | `app/app-authorization-ims-db2-mq/cbl/COPAUS2C.cbl` | drifted | 56 | 244 | 1089 | 150 | 99 | 50 | 50 | 0 |
| aws-mainframe-modernization-carddemo | `app/app-authorization-ims-db2-mq/cbl/DBUNLDGS.CBL` | current | 67 | 366 | 526 | 167 | 83 | 81 | 81 | 0 |
| aws-mainframe-modernization-carddemo | `app/app-transaction-type-db2/cbl/COBTUPDT.cbl` | drifted | 58 | 237 | 258 | 150 | 115 | 29 | 29 | 0 |
| aws-mainframe-modernization-carddemo | `app/app-transaction-type-db2/cbl/COTRTLIC.cbl` | drifted | 632 | 2098 | 5140 | 150 | 111 | 37 | 37 | 0 |
| aws-mainframe-modernization-carddemo | `app/app-transaction-type-db2/cbl/COTRTUPC.cbl` | drifted | 436 | 1702 | 3177 | 150 | 95 | 54 | 54 | 0 |
| aws-mainframe-modernization-carddemo | `app/cbl/CBSTM03B.CBL` | current | 53 | 230 | 444 | 444 | 302 | 121 | 121 | 0 |
| aws-mainframe-modernization-carddemo | `app/cbl/COBSWAIT.cbl` | current | 4 | 41 | 45 | 45 | 21 | 20 | 20 | 0 |
| aws-mainframe-modernization-carddemo | `app/cbl/COSGN00C.cbl` | current | 71 | 260 | 1296 | 1296 | 620 | 663 | 663 | 0 |
| aws-mainframe-modernization-carddemo | `app/cbl/COUSR01C.cbl` | current | 94 | 299 | 1339 | 1339 | 671 | 652 | 652 | 0 |
| aws-mainframe-modernization-carddemo | `app/cbl/COUSR02C.cbl` | current | 148 | 414 | 1566 | 1566 | 902 | 646 | 646 | 0 |
| cics-async-api-credit-card-application-example | `src/GETPOL.cbl` | current | 2 | 59 | 124 | 124 | 28 | 95 | 95 | 0 |
| cics-async-api-credit-card-application-example | `src/GETSPND.cbl` | current | 2 | 55 | 124 | 124 | 95 | 28 | 28 | 0 |
| cics-async-api-credit-card-application-example | `src/UPDCSDB.cbl` | current | 2 | 69 | 143 | 143 | 34 | 108 | 108 | 0 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/ACCTCTRL.cbl` | drifted | 18 | 213 | 403 | 403 | 154 | 232 | 232 | 0 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/CUSTCTRL.cbl` | drifted | 21 | 233 | 479 | 479 | 180 | 280 | 280 | 0 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/GETCOMPY.cbl` | current | 3 | 43 | 112 | 112 | 32 | 74 | 74 | 0 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/GETSCODE.cbl` | current | 3 | 47 | 115 | 115 | 36 | 73 | 73 | 0 |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/UPDACC.cbl` | drifted | 58 | 408 | 672 | 672 | 392 | 263 | 263 | 0 |
| aws-mainframe-modernization-carddemo | `app/cbl/CBEXPORT.cbl` | not-measured | 224 | 582 |  |  |  |  |  |  |
| aws-mainframe-modernization-carddemo | `app/cbl/CBIMPORT.cbl` | not-measured | 175 | 487 |  |  |  |  |  |  |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/BNK1CAC.cbl` | not-measured | 389 | 1299 |  |  |  |  |  |  |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/BNK1CCA.cbl` | not-measured | 234 | 952 |  |  |  |  |  |  |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/BNK1CCS.cbl` | not-measured | 573 | 1659 |  |  |  |  |  |  |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/BNK1CRA.cbl` | not-measured | 317 | 1168 |  |  |  |  |  |  |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/BNK1DAC.cbl` | not-measured | 345 | 1158 |  |  |  |  |  |  |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/BNK1DCS.cbl` | not-measured | 648 | 2054 |  |  |  |  |  |  |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/BNK1TFN.cbl` | not-measured | 349 | 1226 |  |  |  |  |  |  |
| cics-banking-sample-application-cbsa | `src/base/cobol_src/BNK1UAC.cbl` | not-measured | 441 | 1407 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-container-byteoffset/src/CABOFF.cbl` | not-measured | 52 | 97 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-container-byteoffset/src/CABOFFX.cbl` | not-measured | 34 | 70 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-container-ccsid/src/CACCSID.cbl` | not-measured | 50 | 117 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-get-container-set/src/CAGCST.cbl` | not-measured | 37 | 85 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-get-container-set/src/CAGCSX.cbl` | not-measured | 22 | 63 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-getmain-pointer/src/CAGMPT.cbl` | not-measured | 46 | 94 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-getmain-pointer/src/CAGMZ.cbl` | not-measured | 43 | 91 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-link-lengths/src/CALINK.cbl` | not-measured | 17 | 66 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-link-lengths/src/CASUB.cbl` | not-measured | 11 | 36 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-load-set/src/CALDST.cbl` | not-measured | 23 | 55 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-load-set/src/CALDSX.cbl` | not-measured | 27 | 60 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-load-set/src/CALDTG.cbl` | not-measured | 1 | 11 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-receive-retrieve-set/src/CARCST.cbl` | not-measured | 14 | 49 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-receive-retrieve-set/src/CARTWK.cbl` | not-measured | 14 | 43 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-xctl-versions/src/CAXA.cbl` | not-measured | 11 | 64 |  |  |  |  |  |  |
| cics-crucible | `cases/commarea-mismatch/ca-xctl-versions/src/CAXB.cbl` | not-measured | 17 | 55 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-abend-cancel/src/HCABCN.cbl` | not-measured | 16 | 49 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-assign-identity/src/HCIDA.cbl` | not-measured | 15 | 52 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-assign-identity/src/HCIDB.cbl` | not-measured | 12 | 45 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-assign-prinsysid/src/HCPSA.cbl` | not-measured | 12 | 53 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-assign-prinsysid/src/HCPSB.cbl` | not-measured | 10 | 48 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-assign-region/src/HCASGA.cbl` | not-measured | 14 | 51 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-assign-region/src/HCASGB.cbl` | not-measured | 6 | 36 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-counter-rewind-update/src/HCCRWU.cbl` | not-measured | 148 | 292 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-delay-range/src/HCDLRG.cbl` | not-measured | 57 | 128 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-delay/src/HCDLAY.cbl` | not-measured | 22 | 59 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-document-dataonly/src/HCDOCD.cbl` | not-measured | 33 | 103 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-document/src/HCDOCU.cbl` | not-measured | 27 | 84 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-enq-deq/src/HCENQD.cbl` | not-measured | 34 | 83 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-enq-scope/src/HCENQS.cbl` | not-measured | 35 | 87 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-fetch-child/src/HCFCHA.cbl` | not-measured | 1 | 14 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-fetch-child/src/HCFCHD.cbl` | not-measured | 2 | 17 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-fetch-child/src/HCFPAR.cbl` | not-measured | 47 | 139 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-fetch-nosuspend/src/HCNSCH.cbl` | not-measured | 3 | 17 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-fetch-nosuspend/src/HCNSPR.cbl` | not-measured | 41 | 106 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-file-dataset-synonym/src/HCDSET.cbl` | not-measured | 69 | 144 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-file-delete/src/HCDELF.cbl` | not-measured | 73 | 150 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-file-into-browse/src/HCRDIN.cbl` | not-measured | 65 | 150 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-file-read-gteq/src/HCRGTQ.cbl` | not-measured | 77 | 177 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-file-token/src/HCTOKN.cbl` | not-measured | 50 | 119 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-file-write-keylength/src/HCWKLN.cbl` | not-measured | 47 | 108 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-file-write/src/HCWRIT.cbl` | not-measured | 46 | 100 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-formattime-forms/src/HCFMTF.cbl` | not-measured | 92 | 178 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-freemain-datapointer/src/HCFMIV.cbl` | not-measured | 27 | 66 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-freemain-datapointer/src/HCFMRL.cbl` | not-measured | 34 | 76 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-handle-aid-pf-keys/src/HCAIDK.cbl` | not-measured | 17 | 57 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-handle-mapfail/src/HCMAPF.cbl` | not-measured | 21 | 70 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-handle-pgmiderr/src/HCPGMI.cbl` | not-measured | 17 | 46 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-handle-pgmiderr/src/HCPGMT.cbl` | not-measured | 1 | 9 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-inquire-program/src/HCINQP.cbl` | not-measured | 17 | 50 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-run-channel/src/HCRCHD.cbl` | not-measured | 14 | 38 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-run-channel/src/HCRPAR.cbl` | not-measured | 26 | 90 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-send-map-freekb/src/HCFKB.cbl` | not-measured | 15 | 60 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-syncpoint-rollback/src/HCSYNB.cbl` | not-measured | 8 | 30 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-syncpoint-rollback/src/HCSYNC.cbl` | not-measured | 58 | 120 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-tdqueue-enable/src/HCTDEN.cbl` | not-measured | 52 | 157 |  |  |  |  |  |  |
| cics-crucible | `cases/condition-handling/hc-writeq-ts-forms/src/HCWQTS.cbl` | not-measured | 41 | 98 |  |  |  |  |  |  |
| cics-crucible | `cases/ghost-tasks/gt-web-converse-status/src/GTWCVS.cbl` | not-measured | 19 | 90 |  |  |  |  |  |  |
| cics-crucible | `cases/ghost-tasks/gt-web-extract-scheme-type/src/GTWEXT.cbl` | not-measured | 26 | 110 |  |  |  |  |  |  |
| cics-crucible | `cases/ghost-tasks/gt-web-header-browse/src/GTWHBR.cbl` | not-measured | 44 | 159 |  |  |  |  |  |  |
| cics-crucible | `cases/ghost-tasks/gt-web-open-port/src/GTWPRT.cbl` | not-measured | 13 | 75 |  |  |  |  |  |  |
| cics-crucible | `cases/ghost-tasks/gt-web-query-form/src/GTWFRM.cbl` | not-measured | 44 | 161 |  |  |  |  |  |  |
| cics-crucible | `cases/ghost-tasks/gt-web-query-form/src/GTWQRY.cbl` | not-measured | 44 | 156 |  |  |  |  |  |  |
| cics-crucible | `cases/ghost-tasks/gt-web-receive-set/src/GTWRSET.cbl` | not-measured | 11 | 61 |  |  |  |  |  |  |
| cics-crucible | `cases/ghost-tasks/gt-web-send-doctoken/src/GTWDOCS.cbl` | not-measured | 22 | 106 |  |  |  |  |  |  |
| cics-crucible | `cases/ghost-tasks/gt-web-send-notfnd/src/GTWNFS.cbl` | not-measured | 16 | 81 |  |  |  |  |  |  |
| cics-crucible | `cases/ghost-tasks/gt-web-write-header/src/GTWWHL.cbl` | not-measured | 14 | 79 |  |  |  |  |  |  |
| cics-crucible | `cases/hex-attributes/hx-cursor-offset/src/HXCUR.cbl` | not-measured | 20 | 59 |  |  |  |  |  |  |
| cics-crucible | `cases/hex-attributes/hx-ext-precedence/src/HXPRC.cbl` | not-measured | 19 | 56 |  |  |  |  |  |  |
| cics-crucible | `cases/hex-attributes/hx-mdt-reset/src/HXRST.cbl` | not-measured | 25 | 73 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgacdb01.cbl` | not-measured | 61 | 328 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgacdb02.cbl` | not-measured | 39 | 225 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgacus01.cbl` | not-measured | 34 | 179 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgapdb01.cbl` | not-measured | 124 | 595 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgapol01.cbl` | not-measured | 30 | 169 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgdpdb01.cbl` | not-measured | 45 | 245 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgdpol01.cbl` | not-measured | 36 | 186 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgicdb01.cbl` | not-measured | 44 | 245 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgicus01.cbl` | not-measured | 34 | 166 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgipdb01.cbl` | not-measured | 238 | 1030 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgipol01.cbl` | not-measured | 26 | 139 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgtestc1.cbl` | not-measured | 130 | 347 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgtestp1.cbl` | not-measured | 152 | 318 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgtestp2.cbl` | not-measured | 140 | 300 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgtestp3.cbl` | not-measured | 137 | 299 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgtestp4.cbl` | not-measured | 144 | 318 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgucdb01.cbl` | not-measured | 39 | 222 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgucus01.cbl` | not-measured | 32 | 172 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgupdb01.cbl` | not-measured | 116 | 535 |  |  |  |  |  |  |
| cics-genapp | `base/src/lgupol01.cbl` | not-measured | 45 | 201 |  |  |  |  |  |  |
| dbb-mortgage-application | `zBuilder/MortgageApplication/cobol/epscmort.cbl` | not-measured | 61 | 250 |  |  |  |  |  |  |
| dbb-mortgage-application | `zBuilder/MortgageApplication/cobol/epscsmrd.cbl` | not-measured | 59 | 4052 |  |  |  |  |  |  |
| dbb-mortgage-application | `zBuilder/MortgageApplication/cobol/epscsmrt.cbl` | not-measured | 13 | 59 |  |  |  |  |  |  |
| dbb-mortgage-application | `zBuilder/MortgageApplication/cobol/epsmlist.cbl` | not-measured | 51 | 224 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXACIC.cbl` | out-of-scope | 11 | 44 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAESD.cbl` | out-of-scope | 16 | 49 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAESU.cbl` | out-of-scope | 13 | 47 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAFLK.cbl` | out-of-scope | 32 | 87 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAFOP.cbl` | out-of-scope | 22 | 84 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAFSQ.cbl` | out-of-scope | 35 | 77 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAKS2.cbl` | out-of-scope | 30 | 67 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAKS3.cbl` | out-of-scope | 17 | 52 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAKSD.cbl` | out-of-scope | 44 | 94 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAMOD.cbl` | out-of-scope | 39 | 88 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXARRD.cbl` | out-of-scope | 14 | 45 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXARRS.cbl` | out-of-scope | 25 | 79 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAUXF.cbl` | out-of-scope | 7 | 36 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAUXR.cbl` | out-of-scope | 12 | 41 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAVAR.cbl` | out-of-scope | 24 | 64 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAVKW.cbl` | out-of-scope | 12 | 46 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/AIXA/cobol/AIXAVRW.cbl` | out-of-scope | 12 | 46 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/BDLD/cobol/BDLDCKP.cbl` | out-of-scope | 10 | 42 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/BDLD/cobol/BDLDDB2.cbl` | out-of-scope | 16 | 53 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/BDLD/cobol/BDLDRPT.cbl` | out-of-scope | 8 | 36 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/HKEP/cobol/HKEPADD.cbl` | out-of-scope | 9 | 43 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/HKEP/cobol/HKEPFIND.cbl` | out-of-scope | 4 | 33 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/HKEP/cobol/HKEPUPD.cbl` | out-of-scope | 10 | 44 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/HKEP/cobol/HKEPWALK.cbl` | out-of-scope | 10 | 37 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAAVL.cbl` | out-of-scope | 60 | 121 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSABKO.cbl` | out-of-scope | 24 | 60 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSABRW.cbl` | out-of-scope | 38 | 90 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSACB2.cbl` | out-of-scope | 8 | 34 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSACB3.cbl` | out-of-scope | 8 | 34 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSACBF.cbl` | out-of-scope | 34 | 83 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSACBK.cbl` | out-of-scope | 33 | 82 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSACNX.cbl` | out-of-scope | 17 | 48 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSACOP.cbl` | out-of-scope | 29 | 70 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSADLQ.cbl` | out-of-scope | 27 | 69 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSADYN.cbl` | out-of-scope | 22 | 64 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAFLR.cbl` | out-of-scope | 54 | 111 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAGCM.cbl` | out-of-scope | 24 | 62 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAGET.cbl` | out-of-scope | 32 | 78 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAGLO.cbl` | out-of-scope | 29 | 72 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAGRP.cbl` | out-of-scope | 36 | 77 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAGST.cbl` | out-of-scope | 48 | 104 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAINQ.cbl` | out-of-scope | 18 | 60 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSALCK.cbl` | out-of-scope | 34 | 79 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAMDL.cbl` | out-of-scope | 30 | 76 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAMHB.cbl` | out-of-scope | 39 | 95 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAMHG.cbl` | out-of-scope | 34 | 87 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAMRK.cbl` | out-of-scope | 34 | 79 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAP1G.cbl` | out-of-scope | 29 | 68 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAPMH.cbl` | out-of-scope | 39 | 92 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAPRP.cbl` | out-of-scope | 28 | 72 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAPUT.cbl` | out-of-scope | 31 | 71 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAREP.cbl` | out-of-scope | 12 | 42 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSARRS.cbl` | out-of-scope | 21 | 59 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSASEG.cbl` | out-of-scope | 45 | 89 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSASET.cbl` | out-of-scope | 18 | 58 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSASGB.cbl` | out-of-scope | 35 | 77 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSASRQ.cbl` | out-of-scope | 29 | 78 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSASTA.cbl` | out-of-scope | 14 | 43 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSASUB.cbl` | out-of-scope | 24 | 65 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSATMC.cbl` | out-of-scope | 17 | 53 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSATRG.cbl` | out-of-scope | 25 | 65 |  |  |  |  |  |  |
| estate-crucible | `estate/apps/MQSA/cobol/MQSAUCR.cbl` | out-of-scope | 30 | 72 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCAPDB01.cbl` | not-measured | 42 | 204 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCAPDB02.cbl` | not-measured | 39 | 178 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCATDB01.cbl` | not-measured | 40 | 172 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCAVDB01.cbl` | not-measured | 52 | 209 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCAZERRS.cbl` | not-measured | 23 | 141 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCAZMENU.cbl` | not-measured | 29 | 165 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCIMDB01.cbl` | not-measured | 69 | 263 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCIPDB01.cbl` | not-measured | 41 | 197 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCITDB01.cbl` | not-measured | 45 | 186 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCIVDB01.cbl` | not-measured | 57 | 216 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCM1BI01.cbl` | not-measured | 42 | 144 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCM1PL01.cbl` | not-measured | 75 | 251 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCMABA01.cbl` | not-measured | 37 | 155 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCMADB01.cbl` | not-measured | 44 | 205 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCMADB02.cbl` | not-measured | 88 | 292 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCMAPL01.cbl` | not-measured | 68 | 215 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCMRESTW.cbl` | not-measured | 120 | 411 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCP1BA01.cbl` | not-measured | 37 | 148 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCP1BI01.cbl` | not-measured | 33 | 125 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCP1BU01.cbl` | not-measured | 33 | 207 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCP1PL01.cbl` | not-measured | 92 | 262 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCPRESTW.cbl` | not-measured | 110 | 388 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCT1BA01.cbl` | not-measured | 34 | 138 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCT1BI01.cbl` | not-measured | 33 | 123 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCT1PL01.cbl` | not-measured | 78 | 249 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCTRESTW.cbl` | not-measured | 93 | 368 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCV1BA01.cbl` | not-measured | 34 | 139 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCV1BI01.cbl` | not-measured | 33 | 129 |  |  |  |  |  |  |
| example-health-apis | `HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCV1PL01.cbl` | not-measured | 82 | 305 |  |  |  |  |  |  |
| zecs | `Source/ZECS000.cbl` | not-measured | 173 | 838 |  |  |  |  |  |  |
| zecs | `Source/ZECS001.cbl` | not-measured | 561 | 2164 |  |  |  |  |  |  |
| zecs | `Source/ZECS002.asm` | not-measured | 511 | 401 |  |  |  |  |  |  |
