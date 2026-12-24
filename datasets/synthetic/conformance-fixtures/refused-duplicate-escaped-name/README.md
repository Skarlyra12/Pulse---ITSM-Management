# refused-duplicate-escaped-name

Rule 3: "An object has two members of the same name". "Rule 3 compares member names after their
escapes are resolved (RFC 8259)" (ADR-0044, "Made exact during implementation"): `activ\u0069ty` is
`activity`, so the block has two members of the same name. The position is the object that holds
them.
