"""What each scenario's code *permits*, declared by reading ``scenarios.py``.

This is generating-model truth, kept apart from observed-log truth (the manifests'
expected properties and the discovered graphs). A finite log samples the model: every
observed directly-follows pair must be permitted here, but a permitted pair need not
appear in a given log. Tests check containment, never equality.

Nodes are ``(activity, lifecycle)`` pairs, as the default projection keys them.
"""

from dataclasses import dataclass
from itertools import product

Node = tuple[str, str]
COMPLETE = "complete"


def _c(*activities: str) -> list[Node]:
    return [(activity, COMPLETE) for activity in activities]


@dataclass(frozen=True)
class GeneratingModel:
    starts: frozenset[Node]
    ends: frozenset[Node]
    transitions: frozenset[tuple[Node, Node]]

    @property
    def activities(self) -> frozenset[Node]:
        return (
            frozenset(node for pair in self.transitions for node in pair) | self.starts | self.ends
        )


def _pairs(*chains: list[Node]) -> set[tuple[Node, Node]]:
    return {(chain[i], chain[i + 1]) for chain in chains for i in range(len(chain) - 1)}


# --- IT Service Management -------------------------------------------------------------------
# Register -> Categorise -> Assign -> Reassign* -> Escalate? -> Resolve -> (Reopen -> Resolve)?
# -> Close.
_REGISTER, _CATEGORISE, _ASSIGN, _REASSIGN, _ESCALATE, _RESOLVE, _REOPEN, _CLOSE = _c(
    "Register incident",
    "Categorise",
    "Assign to group",
    "Reassign",
    "Escalate",
    "Resolve",
    "Reopen",
    "Close",
)
_ITSM = GeneratingModel(
    starts=frozenset({_REGISTER}),
    ends=frozenset({_CLOSE}),
    transitions=frozenset(
        _pairs([_REGISTER, _CATEGORISE, _ASSIGN], [_RESOLVE, _REOPEN, _RESOLVE, _CLOSE])
        | {(_ASSIGN, _REASSIGN), (_REASSIGN, _REASSIGN)}
        | {(before, after) for before in (_ASSIGN, _REASSIGN) for after in (_ESCALATE, _RESOLVE)}
        | {(_ESCALATE, _RESOLVE)}
    ),
)

# --- Order-to-Cash ---------------------------------------------------------------------------
# Create -> (Check credit -> (Reject | Approve)) | Approve -> Pick (start) -> Pick (complete)
# -> Ship -> Invoice -> Reminder* -> Payment.
_CREATE, _CHECK, _REJECT, _APPROVE, _SHIP, _INVOICE, _REMINDER, _PAYMENT = _c(
    "Create order",
    "Check credit",
    "Reject order",
    "Approve order",
    "Ship goods",
    "Send invoice",
    "Send payment reminder",
    "Receive payment",
)
_PICK_START, _PICK_DONE = ("Pick goods", "start"), ("Pick goods", COMPLETE)
_O2C = GeneratingModel(
    starts=frozenset({_CREATE}),
    ends=frozenset({_REJECT, _PAYMENT}),
    transitions=frozenset(
        _pairs(
            [_CREATE, _CHECK, _REJECT],
            [_CREATE, _APPROVE],
            [_CHECK, _APPROVE, _PICK_START, _PICK_DONE, _SHIP, _INVOICE, _PAYMENT],
            [_INVOICE, _REMINDER, _REMINDER, _PAYMENT],
        )
    ),
)

# --- Employee Onboarding ---------------------------------------------------------------------
# Sign -> Record -> three branches in parallel -> First working day. Branch events
# interleave freely, so any event may follow any event of another branch.
_SIGN, _RECORD, _FIRST_DAY = _c("Sign contract", "Create employee record", "First working day")
_BRANCHES = (
    _c("Create accounts", "Grant access rights"),
    _c("Prepare workplace"),
    _c("Order equipment", "Deliver equipment"),
)
_GRANT = _BRANCHES[0][1]
_ONBOARDING = GeneratingModel(
    starts=frozenset({_SIGN}),
    ends=frozenset({_FIRST_DAY}),
    transitions=frozenset(
        _pairs([_SIGN, _RECORD], *_BRANCHES)
        | {(_GRANT, _GRANT)}  # access requested again
        | {(_RECORD, branch[0]) for branch in _BRANCHES}
        | {(branch[-1], _FIRST_DAY) for branch in _BRANCHES}
        | {
            pair
            for one, other in product(_BRANCHES, repeat=2)
            if one is not other
            for pair in product(one, other)
        }
    ),
)

GENERATING_MODELS: dict[str, GeneratingModel] = {
    "itsm": _ITSM,
    "o2c": _O2C,
    "onboarding": _ONBOARDING,
}
