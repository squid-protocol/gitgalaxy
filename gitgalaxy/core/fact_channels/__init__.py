# ==============================================================================
# GitGalaxy Core: fact-channel registry (#3383)
#
# PURPOSE:
# Each fact channel lives in its own module under `gitgalaxy/core/fact_channels/`
# and declares its schema (DDL, `_ensure_columns` heals, indexes), insert columns
# and row builder, delta-scan restore query and payload mapper, `galaxy_ir` field,
# differential tag, and audit/LLM report sections. Adding a new channel adds its
# module and one line in `CHANNELS` below; the shared seams iterate this registry:
#   - `record_keeper` (table creation, per-file insert, resolved insert)
#   - `state_rehydrator` (delta-scan restore)
#   - `audit_recorder` (`AUDIT_SECTIONS` derived from `CHANNELS`)
#   - `llm_recorder` (`FACT_LINES` and `FACT_SUMMARIES` derived from `CHANNELS`)
# See gitgalaxy/core/how_to_add_a_fact_channel.md.
#
# SCOPE AND NON-SCOPE:
#   - Data only: must not import the recorders or state_rehydrator (import cycle).
#   - Order of `CHANNELS` is the forensic audit section order (preserving golden-
#     master JSON key order) followed by channels without an audit section.
# ==============================================================================
import sqlite3
from collections.abc import Callable

from gitgalaxy.core.fact_channels import (
    call_site,
    cics_resource,
    cics_task,
    compiler_options,
    copy_statement,
    csd_resource,
    data_move,
    dataset,
    dispatch_role,
    dli_call,
    entry_point,
    file_control,
    ims_gen,
    job_flow,
    job_submit,
    mq_call,
    record,
    scarcity_bound,
    screen_field,
    special_names,
    sql_statement,
    sql_table,
    temporal_verb,
    transaction,
    uow_handler,
    vsam_define,
    wait_site,
    web_service,
)
from gitgalaxy.core.fact_channels._base import AuditSection, FactChannel, FactLine, FactSummary
from gitgalaxy.core.fact_channels.web_service import _WEB_SERVICE_FIELDS

CHANNELS: tuple[FactChannel, ...] = (
    call_site.CHANNEL,
    dataset.CHANNEL,
    record.CHANNEL,
    sql_table.CHANNEL,
    sql_statement.CHANNEL,
    screen_field.CHANNEL,
    csd_resource.CHANNEL,
    cics_resource.CHANNEL,
    cics_task.CHANNEL,
    job_submit.CHANNEL,
    mq_call.CHANNEL,
    uow_handler.CHANNEL,
    file_control.CHANNEL,
    vsam_define.CHANNEL,
    job_flow.CHANNEL,
    entry_point.CHANNEL,
    dli_call.CHANNEL,
    ims_gen.CHANNEL,
    web_service.CHANNEL,
    special_names.CHANNEL,
    compiler_options.CHANNEL,
    data_move.CHANNEL,
    transaction.CHANNEL,
    copy_statement.CHANNEL,
    scarcity_bound.CHANNEL,
    temporal_verb.CHANNEL,
    dispatch_role.CHANNEL,
    wait_site.CHANNEL,
)

CHANNELS_BY_NAME: dict[str, FactChannel] = {c.name: c for c in CHANNELS}

CALL_SITE_CHANNEL = call_site.CHANNEL
TRANSACTION_CHANNEL = transaction.CHANNEL

# What a report may show: channels that did not fail a hand check (`FactChannel.validated`).
_REPORTED: tuple[FactChannel, ...] = tuple(c for c in CHANNELS if c.validated)

AUDIT_SECTIONS: tuple[AuditSection, ...] = tuple(c.audit_section for c in _REPORTED if c.audit_section is not None)

FACT_LINES: tuple[FactLine, ...] = tuple(
    line
    for _, _, line in sorted(
        ((c.llm_order, i, c.llm_line) for i, c in enumerate(_REPORTED) if c.llm_line is not None),
        key=lambda t: (t[0], t[1]),
    )
)

FACT_SUMMARIES: tuple[FactSummary, ...] = tuple(c.llm_summary for c in _REPORTED if c.llm_summary is not None)


def create_channel_table(cursor: sqlite3.Cursor, name: str, ensure_columns: Callable) -> None:
    """Create the named channel's table, heal an older one, and add its indexes.

    Statement order matches the hand-written blocks it replaced (table, column
    heals, indexes), so sqlite_master is identical. `ensure_columns` is injected
    (record_keeper's `_ensure_columns`) because this package cannot import it.
    """
    channel = CHANNELS_BY_NAME[name]
    cursor.execute(channel.ddl)
    for group in channel.extra_columns:
        ensure_columns(cursor, channel.table, list(group))
    for statement in channel.indexes:
        cursor.execute(statement)


__all__ = [
    "AUDIT_SECTIONS",
    "CALL_SITE_CHANNEL",
    "CHANNELS",
    "CHANNELS_BY_NAME",
    "FACT_LINES",
    "FACT_SUMMARIES",
    "TRANSACTION_CHANNEL",
    "_WEB_SERVICE_FIELDS",
    "AuditSection",
    "FactChannel",
    "FactLine",
    "FactSummary",
    "create_channel_table",
]
