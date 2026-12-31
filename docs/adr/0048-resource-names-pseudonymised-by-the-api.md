# ADR-0048: Resource names are pseudonymised by the API, for the whole deployment, with a keyed code per dataset

- Status: Accepted (owner, G2 of Phase 07, 2026-12-31)
- Date: 2026-12-29
- Approved by the owner at the design gate (2026-12-29) as the basis of Phase 07, with three guardrails that this
  text carries: pseudonymisation is told apart from anonymisation, the key is protected, and the data of the public
  demonstration stay synthetic ([record](../engineering/ai-engineering/phase-07/g1-decision.md)). Accepted
  with the phase at G2 ([record](../engineering/ai-engineering/phase-07/g2-decision.md)).

## Context

The `resource` of an event often names a person. The threat model has listed "pseudonymised resource views" as the
one control of its boundary B5 that is not built, and the roadmap makes it an exit criterion of Phase 07: "resource
names can be pseudonymised in every view".

A resource name leaves the API today through four schemas of three modules, in five operations, and three
components of the web application show it
([design package](../engineering/ai-engineering/phase-07/design-package.md), section 4). Phase
07 adds lists that are about resources and nothing else. Pulse has no accounts (ADR-0013), so no answer can depend
on who asks.

Three things can go wrong with a pseudonym, and each shaped the decision:

- **It is applied in the page.** Then the names still leave the API, and any client reads them.
- **It can be reversed with a list of names.** A plain hash of a name is found by hashing every candidate.
- **Something beside it gives the name away:** a number that follows the alphabet, the order of a list, an address.

## Decision

### One function, in the platform

`pulse.pseudonyms` holds one function that takes a dataset's ID and a recorded resource name and returns the
**label** that is sent. It is platform code and imports no module. Every schema of every module that sends a
resource calls it where the schema is built from a row. No other code decides how a resource is shown.

The function needs the dataset. Of the five existing operations only the events of a dataset carry it. The rows
behind the other four carry none, because they are addressed by a model or by a result: the events of an activity
and the pairs of a transition in `discovery`, the executions of an activity and the pairs of a transition in
`analytics`. Their handlers read the dataset's ID once more per request. They do so only when the setting is
`pseudonymised`, so the default costs nothing.

### The setting

`PULSE_RESOURCE_NAMES` has two values.

| Value | The label of a resource |
| --- | --- |
| `recorded`, the default | Its name, as imported. Every existing answer is unchanged, byte for byte |
| `pseudonymised` | Its code. **No `resource` member, and no resource label, of any `GET` answer holds the name.** Other members are not covered, nor is the preview of an import ("What it does not protect against") |

- It is read once, at startup, for the whole deployment. **No request, visitor or page can change it,** and no
  resource member can show a name while it is `pseudonymised`.
- With `pseudonymised`, the API refuses to start unless `PULSE_RESOURCE_PSEUDONYM_KEY` has at least 32 characters.
  The error names the variable and never a value. The key is a secret: it is never logged, never sent and never
  stored in the database.
- **The key is never committed** (owner, design gate). The example environment file holds the variable's name with
  an empty value. The line of `compose.yaml` passes the value of the environment through and has no default. No
  fixture, recorded answer, report or benchmark output holds a key, real or made up; a test builds its own when it
  runs. A test captures the log while the API starts and while it answers a pseudonymised request, and finds no
  key in it.
- **Only the API process reads the key.** The check stands where the API application is created, not in the
  settings that every process loads: the worker, the scheduler and the migration never present a resource, start
  without the key, and are not given it. In `compose.yaml` the key's line belongs to the `api` service alone, not
  to the shared environment of the four services.
- `GET /api/v1/presentation` answers which value is in force. Every page that shows a resource reads it and, for
  `pseudonymised`, says: "Resource names are replaced by pseudonyms in this deployment. A pseudonym is the same on
  every page of one dataset. Pseudonyms are not anonymity: other fields of a log can still hold names, and a
  resource can still be recognised by what it did."
- **This is pseudonymisation and never anonymisation** (owner, design gate). The words "anonymous", "anonymised"
  and "anonymisation" are used for this feature nowhere, in no page, comment, message or document, except to say
  what it is not.
- Which value the public demo runs with is decided with its deployment, in Phase 10. **Whichever it is, the data
  of the public demonstration stay synthetic** (owner, design gate; ADR-0013): the demo holds the committed
  synthetic scenarios, whose resources are invented team names, and nothing else. Pseudonymisation is no ground
  for putting other data into it.

### The code

The first 60 bits of HMAC-SHA-256, under the UTF-8 bytes of the key, over these bytes in this order: the ASCII
text `pulse-resource-pseudonym/1`, one zero byte, the 16 bytes of the dataset's ID, and the UTF-8 bytes of the
name. It is written as 12 characters of Crockford's Base32 alphabet (`0123456789ABCDEFGHJKMNPQRSTVWXYZ`) in three
groups of four, after `R-`: for example `R-7K2M-9QXA-4TDP`. The text at the front says what the code is for and
which derivation made it, so that the same key used for anything else, or a later derivation, cannot give the same
bytes.

- **Stable.** One resource of one dataset has one code, in every answer of every module, in every session, as long
  as the key stays.
- **Scoped to the dataset.** The same name in two datasets, also in two versions of one log, has two codes, so
  that two logs cannot be joined through their pseudonyms.
- **A missing resource stays missing.** It is never given a code, so "not recorded" never looks like a resource.
- **Not stored.** A code is computed when an answer is built. Stored results hold names and resource numbers, and
  no identity or checksum depends on the key. A changed key changes every code and nothing else.
- **Two names with one code.** For *n* resources of one dataset the chance is at most *n*² ÷ 2⁶¹: about 10⁻¹¹ for
  5,000 resources, and 4 × 10⁻⁷ for a million. Two such resources would look like one on the event pages; an
  organisational result still keeps them apart by number.

### Nothing beside the code gives the name away

- **A resource is addressed by its number in a result, never by its name:** no name stands in a path, a query, a
  cursor or a link, with either value of the setting.
- **The number follows first appearance, not the alphabet** (ADR-0047), and no list is ordered by name. Lists of
  resources are ordered by counts and then by number. **One exception, stated there:** resources that first appear
  at one instant of one case are numbered among themselves by name, so for those few the numbers give the order of
  their names.
- No error, failure text or log line of Pulse's own holds a resource name (ADR-0009), and the table of resources
  has no index and no constraint on the name, so that no constraint error can quote one.

### "Every view", and its proof

"Every view" is the `resource` member and the resource label of every `GET` answer of the API, and so of every page,
since a page shows what the API sends. One integration test reads the OpenAPI document and requests every `GET`
operation under `/api/v1` against seeded synthetic datasets that have results of every module. With
`pseudonymised`, no text value in any answer equals a recorded resource name of the dataset. With `recorded`, the
names are found in the operations that are known to carry them, so that the test cannot pass on empty answers. An
operation without an entry in the test's table fails it: a route added later cannot be forgotten.

**What the test does not show.** It compares whole text values: a name inside a longer text, such as an attribute
or an activity that quotes it, passes. It does not read the names of members, the bodies of errors, or the answers
of `POST` and `DELETE` operations. It sends one request per operation, with one set of parameters, against
synthetic data in which no attribute, activity or case ID equals a resource name. The rule that errors and job
texts hold no value of a log (ADR-0009) is tested where each of them is raised.

### What it does not protect against

The threat model says this in full, in the entry of this phase, and the notice on every page says the first of
it: other fields can still hold names.

- **Anyone with the database, a backup of it, or the key.** The tables hold the names.
- **Other fields of a log.** An attribute can hold a name, and so can a case ID, an activity name, the name of a
  dataset and the name of an imported file. Only the `resource` field is replaced, and the events list sends an
  event's attributes whole.
- **A rule document.** The name of an SLA rule and the values of its conditions are sent back as they were
  imported (ADR-0049). A rule on an attribute that holds names would show them.
- **The preview of an import,** which shows the first records of a file to the person who chose it. It is exempt.
- **What was sent before the switch.** Answers, screenshots, exports of a browser and anything a cache or a proxy
  kept from the time when the setting was `recorded` still hold names.
- **Re-identification by behaviour.** A code is stable on purpose, so everything a resource did stays linked. A
  reader who knows who works at night, who alone performs an activity or how large each team is can name a code.
- **The database's own log.** An error text of PostgreSQL can quote a row (release blocker RB-10).
- **A legal duty.** Pseudonymised personal data are still personal data.

## Alternatives considered

- **A switch on the page, per request or per visitor.** It suits sharing a screen. Rejected as the control: the
  names leave the API whenever a client asks, so it hides and does not protect. It could be added on top, only to
  ask for pseudonyms where the deployment shows names; it would add a parameter to every operation with a resource.
- **Replacing the name in the page.** The same weakness, and three components today that each have to remember.
- **A plain hash of the name.** Reversed by hashing a list of candidate names. A key that only the deployment
  holds prevents that for anyone who sees answers only.
- **Labels by number, "Resource 12", from a table per dataset.** Short and readable. It needs a table of resources
  for every dataset, also for those imported before this phase, owned by Event Log Management and filled at import:
  a change of an existing module's schema and a backfill. The number of ADR-0047 exists inside a result only.
- **The key generated in the database** by a migration, instead of an environment secret. Nothing to configure and
  no secret to leak through configuration. It makes a migration write a random value, and a downgrade and upgrade
  silently change every code. Not chosen; it is the alternative that the owner may prefer.
- **One code per name across the deployment.** A resource could be followed from one dataset to the next, which is
  what a reader of two logs should not be able to do with pseudonyms.
- **Pseudonymising at import,** so that names never reach the database. A stronger measure, and another feature: it
  changes what a stored event is (ADR-0014) and cannot be undone for a log. The roadmap asks for views.

## Consequences

- The exit criterion is a test over the contract, not a list that someone keeps by hand.
- A new secret has to be set, kept and not lost. Losing it changes every code; no result is lost.
- Operators have to know that this is pseudonymisation, not anonymisation. The notice on every page, the comment
  beside the setting in `.env.example` and the threat model say it; no page of its own documents the setting.
- The key's line in `compose.yaml` is given to the `api` service alone, while the other settings of this phase go
  into the environment that the API, the worker, the scheduler and the migration share.
- A later export of any list has to take its labels from the same function.
- If `previous_completion.resource` is ever filled (TB-21), it goes through the function, and the test covers it.
- The threat model's row on personal data in logs (B5) and its row on resource names in provenance (B10) change
  when this is built.
