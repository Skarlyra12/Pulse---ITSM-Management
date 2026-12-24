# Incident management: the model behind `itsm.json`

Written by hand from `_itsm` in `apps/api/src/pulse/synthetic/scenarios.py`, in the format of
[ADR-0044](../../../docs/adr/0044-reference-models-are-declared-block-models.md), where this
document is written out. Each block is listed with the lines of the code behind it. A model
says which orders are allowed; it says nothing about probabilities, times or resources.

**`Register incident`, `Categorise`** (in sequence)

```python
case.emit(
    "Register incident",
...
if not automated:
    case.wait(4)
case.emit(
    "Categorise", ...
```

For an incident created by monitoring (`automated = rng.random() < 0.3`) the two share a
second. The code still emits them in this order, and the model allows only this order.

**`Assign to group`**

```python
case.emit("Assign to group", _SERVICE_DESK[0], priority=priority, category=category)
```

**optional repeat of `Reassign`**: a `while` loop runs no, one or several times.

```python
while rng.random() < 0.25:  # wrong group: reassignment loop ("ping-pong")
    ...
    case.emit("Reassign", group, priority=priority, category=category)
```

**optional `Escalate`**: the condition on the priority is a rule on data, so the block is optional.

```python
if priority in {"P1", "P2"} and rng.random() < 0.4:
    case.wait(20)
    case.emit("Escalate", group, priority=priority, category=category)
```

**`Resolve`**

```python
case.emit("Resolve", group, priority=priority, category=category)
```

**optional sequence `Reopen`, `Resolve`**: at most one reopening.

```python
if rng.random() < 0.12:  # user reopens: rework
    case.wait(300)
    case.emit("Reopen", None, priority=priority, category=category)
    case.wait(90)
    case.emit("Resolve", group, priority=priority, category=category)
```

**`Close`**

```python
case.emit("Close", None, priority=priority, category=category)
```
