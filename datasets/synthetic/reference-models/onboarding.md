# Employee onboarding: the model behind `onboarding.json`

Written by hand from `_onboarding` in `apps/api/src/pulse/synthetic/scenarios.py`, in the format
of [ADR-0044](../../../docs/adr/0044-reference-models-are-declared-block-models.md). Each block
is listed with the lines of the code behind it.

**`Sign contract`, `Create employee record`**

```python
case.emit("Sign contract", "HR", department=department, location=location)
case.wait(1440)
case.emit("Create employee record", "HR", department=department, location=location)
```

**parallel, three branches**: each team has its own clock from the same moment, and the events
are merged by time.

```python
for team, activities in (
    ("IT Service Desk", ["Create accounts", "Grant access rights"]),
    ("Facilities", ["Prepare workplace"]),
    ("IT Logistics", ["Order equipment", "Deliver equipment"]),
):
    branch = CaseBuilder(case.case_id, start, rng)
    ...
merged = sorted((e for branch in branches for e in branch), key=lambda e: e.timestamp)
```

**repeat of `Grant access rights`**: once, and again while a permission is missing.

```python
branch.emit(activity, team, department=department, location=location)
if activity == "Grant access rights":
    while rng.random() < 0.15:  # missing permission requested again
        ...
        branch.emit(
            "Grant access rights", team, department=department, location=location
        )
```

**`First working day`**

```python
case.emit("First working day", "Manager", department=department, location=location)
```
