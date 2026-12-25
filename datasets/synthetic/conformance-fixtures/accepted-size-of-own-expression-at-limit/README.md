# accepted-size-of-own-expression-at-limit

Four repetitions directly inside one another around A, with `MAX_BLOCKS` 8. The model's own
expression has exactly the size limit, and no other expression is as large. With the activity B
added in a choice it is one larger and is refused (`refused-size-of-own-expression`). Quotes are
from ADR-0044.

**The limit.** "The **limit** is twice the block limit": 2 × 8 = 16. The document has 5 blocks.

**The expression.** "`repeat` of *r* is *r*·*r*\*". With the rule "(*r*·*s*)·*t* is written
*r*·(*s*·*t*)":

- e1 = A·A\*
- e2 = e1·e1\* = A·A\*·e1\*
- e3 = e2·e2\* = A·A\*·e1\*·e2\*
- e4 = e3·e3\* = A·A\*·e1\*·e2\*·e3\*

**Its size** (amendment of 2026-12-25; "a repetition *r*\* has the size of *r*"): 1 for A, 1 for
A\*, 2 for e1\*, 4 for e2\*, 8 for e3\*, together **16**. The import refuses "an expression larger
than twice the block limit"; 16 is not larger than 16.

**Reading A from e4** (built state 0). "from *r*·*s*, (*r* after *a*)·*s*, and also *s* after *a*
as an alternative when *r* may be empty". The first part A may not be empty, and A after A is ε,
which a sequence drops. So it gives d4 = A\*·e1\*·e2\*·e3\*, of size 15.

**Reading A from d4** (built state 1). "from *r*\*, (*r* after *a*)·*r*\*", and a repetition "may
be empty", so every later part of the sequence is read too. Each of the four parts gives one
alternative:

- from A\*: ε·A\*, followed by e1\*·e2\*·e3\*, which is d4;
- from e1\*: e1 after A is A\*, so A\*·e1\*, followed by e2\*·e3\*, which is d4;
- from e2\*: e2 after A is A\*·e1\*, so A\*·e1\*·e2\*, followed by e3\*, which is d4;
- from e3\*: e3 after A is A\*·e1\*·e2\*, so A\*·e1\*·e2\*·e3\*, which is d4.

"equal alternatives count once" and "one left is that expression itself": the result is d4, of
size 15.

**Built states and transitions.** e4 and d4: 2 built states, 2 transitions.

**States.** The runs are one or more A. The empty beginning may not end. After A the model may
end, and it may go on with any number of A, as after every longer beginning. So there are 2
states, and the shortest run is A, of 1 step.
