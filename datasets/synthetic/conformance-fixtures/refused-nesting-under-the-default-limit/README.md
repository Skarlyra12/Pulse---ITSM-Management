# refused-nesting-under-the-default-limit

The default depth limit is 32, so the early check refuses more than 2 × 32 + 1 = 65 levels. The body
is 66 open brackets (67 bytes with the line feed): `too_deep`, limit 32, no position.
