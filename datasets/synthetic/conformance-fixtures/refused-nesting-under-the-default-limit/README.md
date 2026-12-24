# refused-nesting-under-the-default-limit

Rule 8, found before parsing: "Nesting deeper than twice the depth limit plus one (65) is rule 8, at
once and without a position." The default depth limit is 32. The body is 66 open brackets (67 bytes
with the line feed). "Rule 8 found before parsing gives the depth limit as its limit, not the nesting
threshold": `too_deep`, limit 32, no position.
