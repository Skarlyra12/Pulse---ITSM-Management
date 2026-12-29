"""Native engines of the organisational analysis and of SLA rules (ADR-0047, ADR-0049).

Pure computation: no database, HTTP, queue, settings object or other Pulse module is imported
here. ``network`` analyses an event log, ``sla`` evaluates one under a rule that ``rule`` has
read, and neither of the two imports the other. ``invariants`` holds a result of either against
what the records guarantee, and nothing is stored while it answers a line.
"""

from pulse.modules.organization.engine.canonical import (
    SCHEMA_VERSION,
    canonical_json,
    table_digest,
)
from pulse.modules.organization.engine.invariants import (
    evaluation_violations,
    network_violations,
)
from pulse.modules.organization.engine.network import (
    HANDOVER_SCHEMA,
    NETWORK_ALGORITHM,
    NETWORK_ALGORITHM_VERSION,
    NETWORK_CASE_SCHEMA,
    NETWORK_CONFIG,
    PAIR_SCHEMA,
    RESOURCE_SCHEMA,
    Network,
    NetworkLimits,
    NetworkTotals,
    TooManyResourcePairs,
    TooManyResources,
    analyse,
)
from pulse.modules.organization.engine.rule import (
    FORMAT,
    FORMAT_VERSION,
    Condition,
    Rule,
    RuleLimits,
    RuleRefused,
    read_canonical,
    read_rule,
)
from pulse.modules.organization.engine.sla import (
    SLA_ALGORITHM,
    SLA_ALGORITHM_VERSION,
    SLA_CASE_SCHEMA,
    SLA_CONFIG,
    Evaluation,
    EvaluationTotals,
    evaluate,
)

__all__ = [
    "FORMAT",
    "FORMAT_VERSION",
    "HANDOVER_SCHEMA",
    "NETWORK_ALGORITHM",
    "NETWORK_ALGORITHM_VERSION",
    "NETWORK_CASE_SCHEMA",
    "NETWORK_CONFIG",
    "PAIR_SCHEMA",
    "RESOURCE_SCHEMA",
    "SCHEMA_VERSION",
    "SLA_ALGORITHM",
    "SLA_ALGORITHM_VERSION",
    "SLA_CASE_SCHEMA",
    "SLA_CONFIG",
    "Condition",
    "Evaluation",
    "EvaluationTotals",
    "Network",
    "NetworkLimits",
    "NetworkTotals",
    "Rule",
    "RuleLimits",
    "RuleRefused",
    "TooManyResourcePairs",
    "TooManyResources",
    "analyse",
    "canonical_json",
    "evaluate",
    "evaluation_violations",
    "network_violations",
    "read_canonical",
    "read_rule",
    "table_digest",
]
