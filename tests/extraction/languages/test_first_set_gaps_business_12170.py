"""#12170: forms the abap, apex, postgresql, sqlite, solidity and livecode rules missed or counted wrongly.

Each FOUND case is settled by its family's contract sentence or by a ruling in `gitgalaxy/standards/signal_contracts.py`; each
NOT_FOUND case is a neighbour that contract or a dated ruling keeps out. The snippets were written for this file.
"""

import pytest

from tests.tools.family_planted_runner import run_snippet

FOUND = [
    # --- abap ---
    ("abap", "calls_out", "METHOD run.\n  lv_net = zcl_tax=>strip( lv_gross ).\nENDMETHOD."),
    ("abap", "safety", "IF sy-subrc <> 0.\n  lv_failed = abap_true.\nENDIF."),
    ("abap", "io", "cl_gui_frontend_services=>gui_download( filename = lv_path )."),
    ("abap", "panics_and_aborts", "RAISE EXCEPTION TYPE zcx_order_locked."),
    ("abap", "memory_alloc", "CREATE DATA lr_row TYPE (lv_type)."),
    ("abap", "scientific", "lv_root = sqrt( lv_area )."),
    ("abap", "explicit_casts", "lo_child ?= lo_parent."),
    # --- apex ---
    ("apex", "calls_out", "Decimal due = InvoiceMath.totalDue(inv);"),
    ("apex", "cleanup", "delete staleLeads;"),
    ("apex", "cleanup", "try { run(); } finally { done = true; }"),
    ("apex", "io", "HttpResponse res = new Http().send(req);"),
    ("apex", "scientific", "Double r = Math.sqrt(area);"),
    # --- postgresql ---
    ("postgresql", "branch", "FOREACH v_tag IN ARRAY p_tags LOOP\n  v_n := v_n + 1;\nEND LOOP;"),
    ("postgresql", "safety", "INSERT INTO tag (name) VALUES (p_name) ON CONFLICT DO NOTHING;"),
    ("postgresql", "safety", "ASSERT v_total >= 0;"),
    ("postgresql", "safety", "SELECT id INTO STRICT v_id FROM shop WHERE code = p_code;"),
    ("postgresql", "safety", "SET LOCAL statement_timeout = '3s';"),
    ("postgresql", "safety_bypasses", "SET session_replication_role = replica;"),
    ("postgresql", "safety_bypasses", "EXCEPTION WHEN OTHERS THEN\n  NULL;\nEND;"),
    ("postgresql", "high_risk_execution", "EXECUTE v_sql INTO v_rows;"),
    ("postgresql", "high_risk_execution", "PERFORM pg_terminate_backend(v_pid);"),
    ("postgresql", "io", "v_text := pg_read_file('notes.txt');"),
    ("postgresql", "state_mutation", "v_rows := v_rows + 1;"),
    ("postgresql", "state_mutation", "SELECT count(*) INTO v_rows FROM shop;"),
    ("postgresql", "state_mutation", "PERFORM setval('shop_id_seq', 40);"),
    ("postgresql", "test", "SELECT is(shop_count(), 3, 'three shops');"),
    ("postgresql", "concurrency", "SELECT cron.schedule('purge', '0 3 * * *', 'CALL purge_old()');"),
    ("postgresql", "scientific", "SELECT stddev_samp(price) FROM item;"),
    ("postgresql", "reflection_metaprogramming", "SELECT pg_get_functiondef(v_oid);"),
    ("postgresql", "events", "PERFORM pg_logical_emit_message(true, 'shop', 'open');"),
    ("postgresql", "panics_and_aborts", "RAISE 'shop % is closed', v_id;"),
    ("postgresql", "bitwise_ops", "v_mask := ~v_flags;"),
    ("postgresql", "cleanup", "PERFORM lo_unlink(v_blob);"),
    # --- sqlite ---
    ("sqlite", "bitwise_ops", "SELECT id FROM shop WHERE flags & 4;"),
    ("sqlite", "cleanup", "DROP VIEW open_shops;"),
    ("sqlite", "cleanup", "PRAGMA shrink_memory;"),
    ("sqlite", "io", "VACUUM INTO 'shop-copy.db';"),
    ("sqlite", "reflection_metaprogramming", "SELECT name FROM pragma_table_info('shop');"),
    ("sqlite", "reflection_metaprogramming", "PRAGMA index_list('shop');"),
    ("sqlite", "reflection_metaprogramming", "SELECT typeof(price) FROM item;"),
    ("sqlite", "safety", "INSERT OR IGNORE INTO tag (name) VALUES ('new');"),
    ("sqlite", "safety", "SELECT json_valid(body) FROM note;"),
    ("sqlite", "safety", "PRAGMA integrity_check;"),
    ("sqlite", "safety_bypasses", "PRAGMA trusted_schema = ON;"),
    ("sqlite", "scientific", "SELECT atan2(dy, dx) FROM step;"),
    ("sqlite", "state_mutation", "PRAGMA user_version = 7;"),
    ("sqlite", "panics_and_aborts", "SELECT RAISE(ABORT, 'shop is closed');"),
    ("sqlite", "sync_locks", "BEGIN IMMEDIATE;"),
    # --- solidity ---
    ("solidity", "branch", "assembly { switch kind case 1 { out := 7 } }"),
    ("solidity", "events", "assembly { log1(0x00, 0x20, topic) }"),
    ("solidity", "events", "emit ShopOpened(id);"),
    ("solidity", "panics_and_aborts", "assembly { invalid() }"),
    ("solidity", "reflection_metaprogramming", "bytes4 id = type(IShop).interfaceId;"),
    ("solidity", "reflection_metaprogramming", "bool deployed = shop.code.length > 0;"),
    ("solidity", "safety", "try shop.open() { opened = true; } catch { opened = false; }"),
    ("solidity", "safety", "coin.safeTransferFrom(buyer, seller, price);"),
    ("solidity", "safety", "uint96 small = SafeCast.toUint96(price);"),
    ("solidity", "safety_bypasses", "try shop.open() { } catch { }"),
    ("solidity", "scientific", "uint256 side = Math.sqrt(area);"),
    ("solidity", "test", "vm.expectEmit(true, false, false, true);"),
    ("solidity", "test", "contract ShopTest is Test { }"),
    ("solidity", "debug_prints", 'console.log("opened", id);'),
    # --- livecode ---
    ("livecode", "cleanup", "close socket tShopSocket"),
    ("livecode", "cleanup", "try\n  put 1 into tN\nfinally\n  put 2 into tN\nend try"),
    ("livecode", "cleanup", "delete file tScratch"),
    ("livecode", "concurrency", "wait until sLoaded with messages"),
    ("livecode", "concurrency", 'load url tFeed with message "feedReady"'),
    ("livecode", "thread_sleeps", "wait 40 milliseconds with messages"),
    ("livecode", "thread_sleeps", 'send "tickClock" to me in 2 seconds'),
    ("livecode", "events", 'dispatch "shopOpened" to this card'),
    ("livecode", "debug_prints", 'put "shops:" && tCount'),
    ("livecode", "debug_prints", "write tLine & return to stderr"),
    ("livecode", "high_risk_execution", "put value(tRule) into tPrice"),
    ("livecode", "high_risk_execution", "open process tTool for read"),
    ("livecode", "io", "write tLine to file tLogPath"),
    ("livecode", "io", 'put tPage into url ("file:" & tPagePath)'),
    ("livecode", "reflection_metaprogramming", "dispatch tAction to me"),
    ("livecode", "reflection_metaprogramming", 'put the properties of button "Buy" into tProps'),
    ("livecode", "safety", "if the result is not empty then\n  put 1 into tBad\nend if"),
    ("livecode", "safety_bypasses", "try\n  put tA into tB\ncatch tProblem\nend try"),
    ("livecode", "scientific", "put median(tPrices) into tMid"),
    ("livecode", "scientific", "put the sqrt of tArea into tSide"),
    ("livecode", "state_mutation", "divide tTotal by 4"),
    ("livecode", "state_mutation", 'set the label of button "Buy" to "Sold"'),
    ("livecode", "state_mutation", "sort lines of tShops descending numeric"),
    ("livecode", "state_mutation", "delete variable tStock[tItem]"),
]

NOT_FOUND = [
    # --- abap ---
    ("abap", "memory_alloc", "CREATE OBJECT lo_shop TYPE zcl_shop."),  # 2026-12-27
    ("abap", "scientific", "lv_gap = abs( lv_diff )."),  # 2026-12-28
    # --- apex ---
    ("apex", "memory_alloc", "Shop s = new Shop();"),  # 2026-12-27
    ("apex", "scientific", "Integer gap = Math.abs(diff);"),  # 2026-12-28
    ("apex", "branch", "String city = shop?.city;"),
    # --- postgresql ---
    ("postgresql", "bitwise_ops", "SELECT bit_count(flags) FROM shop;"),  # 2026-12-28
    ("postgresql", "bitwise_ops", "SELECT id FROM shop WHERE name ~ '^a';"),
    ("postgresql", "branch", "EXCEPTION\n  WHEN unique_violation THEN\n    v_dup := true;"),
    ("postgresql", "high_risk_execution", "EXECUTE shop_plan (4);"),
    ("postgresql", "scientific", "SELECT ceil(price), floor(price) FROM item;"),  # 2026-12-28
    ("postgresql", "state_mutation", "CALL open_shop(p_id := 4);"),
    ("postgresql", "telemetry", "SELECT calls FROM pg_stat_statements;"),  # 2026-12-27 (#12194)
    ("postgresql", "panics_and_aborts", "RAISE NOTICE 'shop %', v_id;"),
    # --- sqlite ---
    ("sqlite", "concurrency", "BEGIN IMMEDIATE;"),  # 2026-12-29
    ("sqlite", "panics_and_aborts", "SELECT RAISE(IGNORE);"),
    ("sqlite", "scientific", "SELECT abs(diff) FROM step;"),  # 2026-12-28
    ("sqlite", "test", "PRAGMA foreign_key_check;"),
    ("sqlite", "thread_sleeps", "PRAGMA busy_timeout = 900;"),
    ("sqlite", "cleanup", "VACUUM INTO 'shop-copy.db';"),
    # --- solidity ---
    ("solidity", "events", "event ShopOpened(uint256 indexed id);"),
    ("solidity", "safety", "revert ShopClosed(id);"),  # safety contract C2
    ("solidity", "telemetry", 'console.log("opened", id);'),  # debug_prints, 2026-12-27
    # --- livecode ---
    ("livecode", "concurrency", 'dispatch "shopOpened" to this card'),
    ("livecode", "debug_prints", "put tCount into tShown"),
    ("livecode", "events", 'send "tickClock" to me in 2 seconds'),
    ("livecode", "scientific", "put round(tPrice) into tShown"),  # 2026-12-28
    ("livecode", "cleanup", "delete variable tStock[tItem]"),  # cleanup contract C5b
    ("livecode", "thread_sleeps", "wait until sLoaded with messages"),  # 2026-12-11
]


@pytest.mark.parametrize(("lang", "family", "code"), FOUND)
def test_settled_form_is_found(lang, family, code):
    assert run_snippet(lang, family, code) > run_snippet(lang, family, "")


@pytest.mark.parametrize(("lang", "family", "code"), NOT_FOUND)
def test_neighbour_is_left_alone(lang, family, code):
    assert run_snippet(lang, family, code) == run_snippet(lang, family, "")
