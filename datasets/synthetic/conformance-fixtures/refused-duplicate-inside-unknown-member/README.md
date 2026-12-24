# refused-duplicate-inside-unknown-member

The document breaks rule 3 (inside `Secret`) and rule 4 (`Secret` is no member of the top level).
Rule 3 comes first. "for anything inside the value of an unknown member, a duplicate found by rule 3
included, it is the object that holds that unknown member": the top level, whose JSON Pointer is the
empty string.
