"""organisational analyses and SLA evaluations

The one migration of Phase 07 (ADR-0050):

* ``organization_job``: one request, of either kind, with the lease columns of ``pulse.leasing``.
  At most one live (non-failed) job per cache key. It is mutable.
* ``organization_result``, ``organization_resource``, ``organization_pair``,
  ``organization_case`` and ``organization_handover``: one immutable analysis.
* ``sla_rule``: one imported rule, which belongs to no dataset.
* ``sla_result`` and ``sla_case``: one immutable evaluation. It refers to its rule with
  ``RESTRICT``.

Additive only: nine tables with their indexes, one function and eight triggers that refuse every
UPDATE. Nothing that exists is altered or dropped, and no data is moved. Everything but a rule
hangs from the dataset by ``ON DELETE CASCADE``. ``downgrade`` drops exactly what this revision
created.

Written by hand, as ``make migration`` cannot run in the sandbox of the agent that wrote it. The
drift test compares columns, keys and plain indexes with the models, not check constraints, the
condition of a partial index or triggers: the integration tests check those directly.

Revision ID: c9b4e2d7a1f5
Revises: a3d8f1c6b2e9
Create Date: 2026-12-29 12:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c9b4e2d7a1f5"
down_revision: str | None = "a3d8f1c6b2e9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

IMMUTABLE_TABLES = (
    "organization_result",
    "organization_resource",
    "organization_pair",
    "organization_case",
    "organization_handover",
    "sla_rule",
    "sla_result",
    "sla_case",
)


def _now(name: str = "created_at") -> sa.Column[object]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _moment(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def _jsonb(name: str, *, nullable: bool = False) -> sa.Column[object]:
    return sa.Column(name, postgresql.JSONB(astext_type=sa.Text()), nullable=nullable)


def _uuid(name: str, *, nullable: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.Uuid(), nullable=nullable)


def _integer(name: str, *, nullable: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.Integer(), nullable=nullable, autoincrement=False)


def _bigint(name: str, *, nullable: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.BigInteger(), nullable=nullable)


def _string(name: str, length: int, *, nullable: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.String(length=length), nullable=nullable)


def _case_id() -> sa.Column[object]:
    return sa.Column("case_id", sa.Text(collation="C"), nullable=False)


def _numbers(name: str) -> sa.Column[object]:
    return sa.Column(name, postgresql.ARRAY(sa.Integer()), nullable=False)


def _enum(name: str, type_name: str, *values: str) -> sa.Column[object]:
    kind = sa.Enum(*values, name=type_name, native_enum=False, create_constraint=False, length=16)
    return sa.Column(name, kind, nullable=False)


def _dataset_key(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["dataset_id"],
        ["dataset.id"],
        name=op.f(f"fk_{table}_dataset_id_dataset"),
        ondelete="CASCADE",
    )


def _result_key(table: str, parent: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["result_id"],
        [f"{parent}.id"],
        name=op.f(f"fk_{table}_result_id_{parent}"),
        ondelete="CASCADE",
    )


def _check(table: str, name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_{table}_{name}"))


def _identity_columns() -> list[sa.Column[object]]:
    """The columns that both results start with."""
    return [
        _uuid("id"),
        _uuid("dataset_id"),
        _string("cache_key", 64),
        _string("dataset_fingerprint", 64),
        _string("checksum", 64),
        _string("algorithm", 32),
        _string("algorithm_version", 32),
        _integer("schema_version"),
        _jsonb("config"),
    ]


def _create_job() -> None:
    table = "organization_job"
    op.create_table(
        table,
        _uuid("id"),
        _uuid("dataset_id"),
        _enum("kind", "organization_kind", "organization", "sla"),
        _uuid("rule_id", nullable=True),
        _string("rule_checksum", 64, nullable=True),
        _enum("status", "organization_status", "pending", "running", "completed", "failed"),
        _string("cache_key", 64),
        _string("dataset_fingerprint", 64),
        _string("algorithm", 32),
        _string("algorithm_version", 32),
        _jsonb("config"),
        _integer("attempts"),
        _string("lease_owner", 128, nullable=True),
        _moment("lease_expires_at"),
        _string("error_code", 64, nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        _jsonb("timings", nullable=True),
        _now(),
        _moment("enqueued_at"),
        _now("updated_at"),
        _moment("started_at"),
        _moment("finished_at"),
        _check(table, "organization_kind", "kind IN ('organization', 'sla')"),
        _check(
            table,
            "organization_status",
            "status IN ('pending', 'running', 'completed', 'failed')",
        ),
        _check(
            table,
            "rule_of_kind",
            "(kind = 'sla') = (rule_id IS NOT NULL)"
            " AND (kind = 'sla') = (rule_checksum IS NOT NULL)",
        ),
        _dataset_key(table),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
    )
    op.create_index(
        "uq_organization_job_live_cache_key",
        table,
        ["cache_key"],
        unique=True,
        postgresql_where=sa.text("status <> 'failed'"),
    )
    op.create_index("ix_organization_job_dataset_created", table, ["dataset_id", "created_at"])


def _create_analysis() -> None:
    table = "organization_result"
    op.create_table(
        table,
        *_identity_columns(),
        _bigint("events"),
        _bigint("steps"),
        _bigint("attributed_steps"),
        _jsonb("other_events"),
        _integer("cases"),
        _integer("cases_without_steps"),
        _integer("cases_with_other_events"),
        _integer("cases_without_resource"),
        _integer("cases_with_unattributed_step"),
        _integer("resources"),
        _integer("pairs"),
        _integer("handover_pairs"),
        _bigint("handovers"),
        _bigint("same_resource"),
        _bigint("resource_not_recorded"),
        _bigint("order_not_recorded"),
        _integer("cases_with_handover"),
        _integer("cases_with_same_resource"),
        _integer("cases_with_resource_not_recorded"),
        _integer("cases_with_order_not_recorded"),
        _integer("cases_returning"),
        _integer("cases_return_order_not_recorded"),
        _integer("cases_not_returning"),
        _jsonb("library_versions"),
        _now(),
        _check(
            table,
            "neighbouring_classes",
            "handovers + same_resource + resource_not_recorded + order_not_recorded"
            " = steps - (cases - cases_without_steps)",
        ),
        _check(
            table,
            "return_classes",
            "cases_returning + cases_return_order_not_recorded + cases_not_returning"
            " + cases_without_resource = cases - cases_without_steps",
        ),
        _check(table, "attributed_steps", "attributed_steps <= steps"),
        _check(
            table,
            "cases_of_classes",
            "greatest(cases_with_handover, cases_with_same_resource,"
            " cases_with_resource_not_recorded, cases_with_order_not_recorded)"
            " <= cases - cases_without_steps",
        ),
        _check(
            table,
            "classes_have_cases",
            "(handovers = 0 OR cases_with_handover > 0)"
            " AND (same_resource = 0 OR cases_with_same_resource > 0)"
            " AND (resource_not_recorded = 0 OR cases_with_resource_not_recorded > 0)"
            " AND (order_not_recorded = 0 OR cases_with_order_not_recorded > 0)",
        ),
        _dataset_key(table),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.UniqueConstraint("cache_key", name=op.f(f"uq_{table}_cache_key")),
    )
    op.create_index(
        "ix_organization_result_dataset_created", table, ["dataset_id", "created_at", "id"]
    )


def _create_analysis_tables() -> None:
    table = "organization_resource"
    op.create_table(
        table,
        _uuid("result_id"),
        _integer("number"),
        sa.Column("name", sa.Text(), nullable=False),
        _bigint("steps"),
        _integer("cases"),
        _bigint("handovers_out"),
        _bigint("handovers_in"),
        _integer("partners"),
        _integer("cases_returned_to"),
        _integer("cases_may_return_to"),
        _result_key(table, "organization_result"),
        sa.PrimaryKeyConstraint("result_id", "number", name=op.f(f"pk_{table}")),
    )

    table = "organization_pair"
    op.create_table(
        table,
        _uuid("result_id"),
        _integer("a"),
        _integer("b"),
        _bigint("handovers_ab"),
        _bigint("handovers_ba"),
        _bigint("handovers"),
        _integer("cases"),
        _check(table, "smaller_first", "a < b"),
        _check(table, "common_case", "cases >= 1"),
        _result_key(table, "organization_result"),
        sa.PrimaryKeyConstraint("result_id", "a", "b", name=op.f(f"pk_{table}")),
    )
    op.create_index(
        "ix_organization_pair_list",
        table,
        ["result_id", sa.text("handovers DESC"), sa.text("cases DESC"), "a", "b"],
    )

    table = "organization_case"
    op.create_table(
        table,
        _uuid("result_id"),
        _case_id(),
        _integer("steps"),
        _integer("attributed_steps"),
        _integer("other_events"),
        _numbers("resources"),
        _integer("handovers"),
        _integer("same_resource"),
        _integer("resource_not_recorded"),
        _integer("order_not_recorded"),
        _string("returns", 20, nullable=True),
        _numbers("returned_to"),
        _numbers("may_return_to"),
        _check(
            table,
            "neighbouring_classes",
            "handovers + same_resource + resource_not_recorded + order_not_recorded"
            " = greatest(steps - 1, 0)",
        ),
        _check(
            table,
            "returns",
            "returns IN ('returns', 'order_not_recorded', 'none', 'no_resource')",
        ),
        _check(table, "returns_of_steps", "(returns IS NULL) = (steps = 0)"),
        _check(
            table,
            "returned_to",
            "(cardinality(returned_to) > 0) = (returns IS NOT DISTINCT FROM 'returns')",
        ),
        _result_key(table, "organization_result"),
        sa.PrimaryKeyConstraint("result_id", "case_id", name=op.f(f"pk_{table}")),
    )

    table = "organization_handover"
    op.create_table(
        table,
        _uuid("result_id"),
        _case_id(),
        _integer("place"),
        _integer("from_number"),
        _integer("to_number"),
        _integer("from_record"),
        _integer("to_record"),
        _check(table, "two_resources", "from_number <> to_number"),
        sa.ForeignKeyConstraint(
            ["result_id", "case_id"],
            ["organization_case.result_id", "organization_case.case_id"],
            name=op.f(f"fk_{table}_result_id_organization_case"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("result_id", "case_id", "place", name=op.f(f"pk_{table}")),
    )
    op.create_index(
        "ix_organization_handover_pair",
        table,
        ["result_id", "from_number", "to_number", "case_id", "place"],
    )


def _create_rule() -> None:
    table = "sla_rule"
    op.create_table(
        table,
        _uuid("id"),
        sa.Column("name", sa.Text(), nullable=False),
        _integer("format_version"),
        sa.Column("document", sa.Text(), nullable=False),
        _string("checksum", 64),
        _string("submitted_sha256", 64),
        _integer("conditions"),
        _integer("within_seconds"),
        _now(),
        _check(table, "format_version", "format_version = 1"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.UniqueConstraint("checksum", name=op.f(f"uq_{table}_checksum")),
    )
    op.create_index("ix_sla_rule_created", table, ["created_at", "id"])


def _create_evaluation() -> None:
    table = "sla_result"
    op.create_table(
        table,
        *_identity_columns(),
        _uuid("rule_id"),
        _string("rule_checksum", 64),
        _bigint("events"),
        _bigint("steps"),
        _integer("cases"),
        _integer("no_start"),
        _integer("not_applicable_other_value"),
        _integer("not_applicable_not_recorded"),
        _integer("met"),
        _integer("breached_end_recorded"),
        _integer("breached_end_not_recorded"),
        _integer("open"),
        _integer("undetermined_order"),
        _integer("undetermined_attribute"),
        _integer("changed_applicable"),
        _integer("changed_not_applicable"),
        _jsonb("library_versions"),
        _now(),
        _check(
            table,
            "outcomes",
            "no_start + not_applicable_other_value + not_applicable_not_recorded + met"
            " + breached_end_recorded + breached_end_not_recorded + open + undetermined_order"
            " + undetermined_attribute = cases",
        ),
        _check(
            table,
            "changed_applicable",
            "changed_applicable <= met + breached_end_recorded + breached_end_not_recorded"
            " + open + undetermined_order",
        ),
        _check(
            table,
            "changed_not_applicable",
            "changed_not_applicable <= not_applicable_other_value + not_applicable_not_recorded",
        ),
        _dataset_key(table),
        sa.ForeignKeyConstraint(
            ["rule_id"],
            ["sla_rule.id"],
            name=op.f(f"fk_{table}_rule_id_sla_rule"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.UniqueConstraint("cache_key", name=op.f(f"uq_{table}_cache_key")),
    )
    op.create_index("ix_sla_result_dataset_created", table, ["dataset_id", "created_at", "id"])
    op.create_index("ix_sla_result_rule", table, ["rule_id"])

    table = "sla_case"
    op.create_table(
        table,
        _uuid("result_id"),
        _case_id(),
        _string("verdict", 16),
        _string("detail", 24, nullable=True),
        _integer("start_record", nullable=True),
        _bigint("start_us", nullable=True),
        _integer("end_record", nullable=True),
        _bigint("end_us", nullable=True),
        _bigint("elapsed_us", nullable=True),
        _integer("last_record", nullable=True),
        sa.Column("end_at_start_instant", sa.Boolean(), nullable=False),
        sa.Column("attribute_changed", sa.Boolean(), nullable=False),
        _check(
            table,
            "verdict",
            "verdict IN ('met', 'breached', 'open', 'undetermined', 'not_applicable', 'no_start')",
        ),
        _check(
            table,
            "detail",
            "CASE verdict"
            " WHEN 'breached' THEN coalesce(detail IN ('end_recorded', 'end_not_recorded'), false)"
            " WHEN 'undetermined' THEN coalesce(detail IN ('order', 'attribute'), false)"
            " WHEN 'not_applicable'"
            " THEN coalesce(detail IN ('other_value', 'attribute_not_recorded'), false)"
            " ELSE detail IS NULL END",
        ),
        _check(
            table,
            "start",
            "(start_record IS NULL) = (verdict = 'no_start')"
            " AND (start_us IS NULL) = (verdict = 'no_start')",
        ),
        _check(
            table,
            "end",
            "num_nulls(end_record, end_us, elapsed_us) IN (0, 3)"
            " AND (end_record IS NOT NULL) = (detail IS NOT DISTINCT FROM 'end_recorded'"
            " OR (verdict = 'met' AND NOT end_at_start_instant))",
        ),
        _check(
            table,
            "last_record",
            "(last_record IS NOT NULL) = (detail IS NOT DISTINCT FROM 'end_not_recorded')",
        ),
        _check(table, "shared_instant", "NOT (verdict = 'no_start' AND end_at_start_instant)"),
        _check(
            table,
            "attribute_changed",
            "NOT attribute_changed OR verdict IN ('met', 'breached', 'open', 'not_applicable')"
            " OR detail IS NOT DISTINCT FROM 'order'",
        ),
        _result_key(table, "sla_result"),
        sa.PrimaryKeyConstraint("result_id", "case_id", name=op.f(f"pk_{table}")),
    )
    op.create_index("ix_sla_case_verdict", table, ["result_id", "verdict", "case_id"])


def upgrade() -> None:
    _create_job()
    _create_analysis()
    _create_analysis_tables()
    _create_rule()
    _create_evaluation()
    op.execute(
        """
        CREATE FUNCTION pulse_reject_organization_update() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'organization and SLA rows are immutable'
                USING ERRCODE = 'restrict_violation';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    for table in IMMUTABLE_TABLES:
        op.execute(
            f"CREATE TRIGGER {table}_immutable BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION pulse_reject_organization_update()"
        )


def downgrade() -> None:
    for table in IMMUTABLE_TABLES:
        op.execute(f"DROP TRIGGER {table}_immutable ON {table}")
    op.execute("DROP FUNCTION pulse_reject_organization_update()")
    op.drop_index("ix_sla_case_verdict", table_name="sla_case")
    op.drop_table("sla_case")
    op.drop_index("ix_sla_result_rule", table_name="sla_result")
    op.drop_index("ix_sla_result_dataset_created", table_name="sla_result")
    op.drop_table("sla_result")
    op.drop_index("ix_sla_rule_created", table_name="sla_rule")
    op.drop_table("sla_rule")
    op.drop_index("ix_organization_handover_pair", table_name="organization_handover")
    op.drop_table("organization_handover")
    op.drop_table("organization_case")
    op.drop_index("ix_organization_pair_list", table_name="organization_pair")
    op.drop_table("organization_pair")
    op.drop_table("organization_resource")
    op.drop_index("ix_organization_result_dataset_created", table_name="organization_result")
    op.drop_table("organization_result")
    op.drop_index("ix_organization_job_dataset_created", table_name="organization_job")
    op.drop_index("uq_organization_job_live_cache_key", table_name="organization_job")
    op.drop_table("organization_job")
