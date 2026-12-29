# Order to cash: the model behind `o2c.json`

Written by hand from `_o2c` in `apps/api/src/pulse/synthetic/scenarios.py`, in the format of
[ADR-0044](../../../docs/adr/0044-reference-models-are-declared-block-models.md). Each block is
listed with the lines of the code behind it. The amount above which credit is checked is a
rule on data, so the model holds it as a choice and an optional block.

**`Create order`**

```python
case.emit("Create order", "Sales", amount=amount, region=region)
```

**choice, first branch: `Check credit`, `Reject order`**: a rejected order ends there.

```python
if float(amount) > 1500:
    case.emit("Check credit", "Credit Control", amount=amount, region=region)
    case.wait(240)
    if rng.random() < 0.1:
        case.emit("Reject order", "Credit Control", amount=amount, region=region)
        return
```

**choice, second branch: optional `Check credit`**: the same `if float(amount) > 1500:`, for an
order that is not rejected.

**`Approve order`**

```python
case.emit("Approve order", "Sales Manager", amount=amount, region=region)
```

**`Pick goods`**: recorded with a start and a complete. Only the completion is a step
([ADR-0039](../../../docs/adr/0039-variant-semantics-completed-activities-in-source-order.md)).

```python
case.execute("Pick goods", "Warehouse", 90, amount=amount, region=region)
```

**`Ship goods`, `Send invoice`**

```python
case.emit("Ship goods", "Logistics", amount=amount, region=region)
case.wait(20)
case.emit("Send invoice", None, amount=amount, region=region)  # automated
```

**optional repeat of `Send payment reminder`**

```python
while rng.random() < 0.2:  # dunning loop
    case.emit("Send payment reminder", None, amount=amount, region=region)
```

**`Receive payment`**

```python
case.emit("Receive payment", "Accounts Receivable", amount=amount, region=region)
```
