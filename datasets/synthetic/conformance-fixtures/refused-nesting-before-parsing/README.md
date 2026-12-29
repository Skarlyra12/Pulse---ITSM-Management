# refused-nesting-before-parsing

"**One check runs out of its turn**": after the length and the UTF-8 check, "Nesting deeper than
twice the depth limit plus one ... is rule 8, at once and without a position." The limit is 3, so
more than 7 levels. The body opens 8. It is also no JSON value (rule 2), but it is never parsed.
