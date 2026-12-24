# refused-nesting-at-the-count-limit

Seven levels are not "deeper than twice the depth limit plus one" (2 × 3 + 1 = 7). The body is one
JSON value, and its top level is an array: rule 4, position the empty string. It holds no block, so
rule 8 is never reached.
