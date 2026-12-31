# ==============================================================================
# GitGalaxy Core: fact-channel registry primitives (#3383)
#
# Shared dataclasses and pure-Python report helpers for per-channel modules.
# Data only: must not import the recorders or state_rehydrator (import cycle).
# ==============================================================================
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple


class AuditSection(NamedTuple):
    """One mainframe fact section of the forensic audit JSON report (#3383)."""

    key: str
    label: str
    columns: tuple
    where: Callable | None = None  # keeps only the rows it accepts
    render: Callable | None = None  # a whole-row renderer instead of columns


class FactLine(NamedTuple):
    """One per-file bullet renderer for the LLM brief's section 13 (#3383)."""

    key: str
    render: Callable[[dict[str, Any]], list[str]]
    volume: bool = True


class FactSummary(NamedTuple):
    """One repo-wide summary bullet renderer for the LLM brief's section 13 (#3383)."""

    key: str
    render: Callable[[list[dict[str, Any]]], str | None]


def _when(pairs: tuple, test: Callable[[Any], bool]) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Columns `(key, label)` added only for a row whose value passes `test`."""
    return lambda r: {label: r[key] for key, label in pairs if test(r.get(key))}


def _set(value: Any) -> bool:
    return bool(value)


def _not_none(value: Any) -> bool:
    return value is not None


_LINE = ("Line", "line", 0)


def _more(shown: list, cap: int, suffix: str = "") -> str:
    return f" … (+{len(shown) - cap}{suffix})" if len(shown) > cap else ""


def _ticks(items: list, cap: int) -> str:
    return ", ".join(f"`{x}`" for x in items[:cap])


def _count_by(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        out[r.get(key) or "?"] = out.get(r.get(key) or "?", 0) + 1
    return out


def _with_record_cell(cursor, has_column, table, alias, head, tail):
    # #5119: `record_cell` (the BLL cell a SET(cell) row names) is NULL on a baseline written before it existed.
    cell = f"{alias}.record_cell" if has_column(cursor, table, "record_cell") else "NULL AS record_cell"
    return f"{head}, {cell} {tail}"


@dataclass(frozen=True)
class FactChannel:
    """One per-file (or resolved) fact channel.

    `columns` names the table columns AFTER the three standard ones (repo_name,
    commit_hash, file_id); `to_row(item)` builds them from one payload item.
    `restore_select` is the baseline query (aliasing the file path AS `_fp` and
    every other column to the extractor's payload key), or a callable
    `(cursor, has_table, has_column) -> str` when it depends on which columns
    the baseline DB has. `to_payload(row)` maps a restored row back to the item.
    """

    name: str
    table: str
    payload_key: str
    columns: tuple
    to_row: Callable[..., tuple]
    restore_select: "str | Callable[[sqlite3.Cursor, Callable, Callable], str]"
    to_payload: Callable[[Any], dict]
    # Schema: the CREATE TABLE text, the `_ensure_columns` groups that heal an older
    # table (one ALTER group per tuple, in order), and the CREATE INDEX statements.
    ddl: str = ""
    extra_columns: tuple = ()
    indexes: tuple = ()
    # galaxy_ir reader (#3383): the `EngineFile` field its loader fills from this table. Checked
    # against the real dataclass and the loader's `_has_table` guard by test_fact_channels.py.
    ir_field: str = ""
    # A resolved channel (#3383) is inserted from the engine's repo-wide list, not a per-file
    # payload: `to_row(site, path_to_file_id)` also fills the resolved destination, and the
    # source column is `src_column`. Restore reads it per file like the others (destinations
    # are re-resolved every scan).
    resolved: bool = False
    # The column holding the owning file's id: `file_id` for a per-file channel, but a resolved
    # channel names its own (`src_file_id` on call_site_data, `file_id` on transaction_data).
    src_column: str = "file_id"
    # The refraction differential's `SetChannel.language` that compares this channel (#3383), or ""
    # when none does. test_fact_channels.py checks each names a real SetChannel and that every
    # SetChannel is claimed by a channel, so a compared channel is declared here, not in a test.
    differential: str = ""
    # Report sections derived into audit_recorder.AUDIT_SECTIONS and
    # llm_recorder.FACT_LINES / FACT_SUMMARIES (#3383).
    audit_section: AuditSection | None = None
    llm_line: FactLine | None = None
    llm_summary: FactSummary | None = None
    # Tie-breaker for llm_recorder.FACT_LINES order; new channels keep the default (100).
    llm_order: int = 100
    # False keeps the channel out of the audit JSON and the AI brief: its rows failed a hand check. They are still stored
    # in the databases. Set back to True only with a passed check on repositories the rules were not fixed against (#11526).
    validated: bool = True

    def select_sql(self, cursor: sqlite3.Cursor, has_table: Callable, has_column: Callable) -> str:
        if callable(self.restore_select):
            return self.restore_select(cursor, has_table, has_column)
        return self.restore_select
