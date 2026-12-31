---
title: "EBCDIC to Java: Picking the Right Code Page"
description: "Read and write mainframe EBCDIC data in Java with the right code page (cp037, cp1047, cp273, cp277 and more), declared once for a COBOL migration."
---
# EBCDIC to Java: Picking the Right Code Page

## The problem

Mainframe text is EBCDIC, not ASCII. There is no single EBCDIC: each country page puts some characters in different places. The US page (cp037) and the Danish and Norwegian page (cp277) are the same 256 characters in a different order, so `# @ $` in one are `Æ Ø Å` in the other. Decode a German file as cp037 and its umlauts come out as other letters, with no error raised.

The code page affects more than text. In a signed zoned-decimal number (`PIC S9(5)V99` without `COMP`), the last byte carries the sign, and the character that shows on screen for that byte depends on the page. Comparisons and sorts depend on it too: EBCDIC orders lower case before upper case and letters before digits, the opposite of ASCII.

So the code page is a fact about the estate and the data transfer. It should be declared once, not guessed per program.

## Where GitGalaxy takes the code page

There are three separate settings, because there are three separate questions.

| Question | Setting | Default |
|---|---|---|
| What page is the COBOL **source** in? | `gitgalaxy scan --source-encoding CODEC` (also `gitgalaxy cobol refractor --scan --source-encoding CODEC`) | detected: BOM, UTF-16, UTF-8, then cp1252 / Latin-1 guesses |
| What page is the estate's EBCDIC (zoned signs, generated decoders, `CobolCompare`)? | `data.code_page` in the `gitgalaxy cobol to-java` config | `cp037` |
| What page are the **record bytes** the Java reads and writes in? | `data.record_charset` in the same config | `latin-1` (what an ASCII transfer gives); `cp037` if the files stay EBCDIC |

Python ships only some EBCDIC pages. GitGalaxy registers the rest itself in [`gitgalaxy/core/ebcdic_codecs.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/core/ebcdic_codecs.py): cp277, cp278, cp280, cp284, cp285, cp297, cp1047 and cp420, beside Python's own cp037, cp273, cp500 and cp1140. A page name it does not know is refused (`data.code_page 'klingon': not a known EBCDIC or ASCII code page`), not replaced with a default.

## The commands

```bash
# 1. Scan; name the source page if the source itself is EBCDIC-derived (here: Danish / Norwegian)
gitgalaxy cobol refractor /path/to/estate --scan --source-encoding cp277

# 2. Write an annotated default config, then set the data pages in it
gitgalaxy cobol to-java --init-config modernize.yaml
```

The `data` block of `modernize.yaml`, as `--init-config` writes it:

```yaml
data:
  code_page: cp037                      # the EBCDIC code page for zoned-decimal sign overpunch
  record_charset: latin-1               # the code page the migrated record bytes are in (datasets, files,
                                        #   COMMAREAs): latin-1 after an ASCII transfer, cp037 if kept EBCDIC
```

Change both to your estate's page if the files will stay in EBCDIC, then generate:

```bash
gitgalaxy cobol to-java estate_gitgalaxy_clean_<TIMESTAMP> --config modernize.yaml
```

## What the output looks like

**One place for the record charset.** The generated `CobolRecords.charset()` returns the declared page by its Java name (`cp037` becomes `IBM037`). It can be overridden at deploy time with the `gitgalaxy.data.charset` system property. Every translated program reads it once:

```java
private static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
```

Every porting ticket tells a human or model porter to use `CobolRecords.charset()` and never call `Charset.forName` itself (`tests/cobol_mainframe/test_record_charset.py` holds this). The test exists because a model once guessed IBM037 for data that was Latin-1.

**A decoder for raw EBCDIC.** The project also gets `util/EbcdicDecoderUtil.java`, built for the declared `data.code_page`:

```java
// The estate's EBCDIC code page (data.code_page: cp037); national letters and [ ] ! ^ | move per page
private static final Charset EBCDIC_CHARSET = Charset.forName("IBM037");
```

`decodeEbcdicString(byte[])` decodes text with that charset, and `unpackComp3(byte[], int)` reads packed decimals (see [COBOL COMP-3 to Java BigDecimal](cobol-comp-3-to-java-bigdecimal.md)). The generated `CobolCompare` compares text in the same page, so `IF NAME > 'M'` orders as EBCDIC does. The rule-based translator uses its own comparison, which works in the record character set. That is Latin-1 unless you change it, so by default its programs order text as ASCII does.

**Without Java.** To turn an EBCDIC file into CSV directly, `gitgalaxy cobol etl-unpacker <binary_file> <schema_file> --code-page cp273` uses the same page names ([Unpacking ETL from CBL files](unpacking-etl-from-cbl-files.md)).

## Evidence level

These settings are covered by unit tests, not by the program evidence ladder (L1 to L5). Be clear about the difference:

- **Unit tests.** `tests/cobol_mainframe/test_record_charset.py` checks that the record charset is declared, validated and generated into `CobolRecords.charset()`. `tests/cobol_mainframe/test_cobol_etl_unpacker.py` decodes cp273 German and cp277 Nordic text, shows that cp037 misreads the German file, and decodes negative zoned numbers under cp037, cp277, cp273 and cp297.
- **The comparison runs use Latin-1.** The equivalence harness runs the COBOL under GnuCOBOL and the Java on the JVM with ISO-8859-1 data on both sides. Text comparisons and key order in those runs are therefore ASCII order, not EBCDIC. This is register entry [D1](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/register/D1.md), marked DIFFERS. CardDemo's keys sort the same either way; keys that mix letters and digits would not.

So the L4 results on CardDemo show the translated logic matches the COBOL. They do not show that an EBCDIC file read on the JVM gives the same result as on z/OS. For that, test with your own EBCDIC data, and read the [oracle-assumptions register](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md) for the other known differences.

## Related

- [COBOL COMP-3 to Java BigDecimal](cobol-comp-3-to-java-bigdecimal.md)
- [COBOL to Java data serialization](cobol-to-java-mainframe-data-serialization-forge.md)
- [Unpacking ETL from CBL files](unpacking-etl-from-cbl-files.md)
- [GalaxyScope CLI reference](../01-02-galaxyscope-cli-reference.md)
- [The equivalence harness](../05-20-equivalence-harness.md)
- See a scanned estate in 3D at [gitgalaxy.io](https://gitgalaxy.io/)
