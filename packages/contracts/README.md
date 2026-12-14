# @pulse/contracts

The API contract between `apps/api` and `apps/web`.

| File | Origin | Edit by hand? |
| --- | --- | --- |
| `openapi.json` | Generated from the FastAPI app by `scripts/export_openapi.py` | No |
| `src/schema.d.ts` | Generated from `openapi.json` by `openapi-typescript` | No |

Regenerate both after changing an API route or response model:

```sh
make contracts
```

CI regenerates both files and fails if they differ from the committed copies, so the
web app cannot compile against a contract the API no longer serves.

Usage from TypeScript:

```ts
import type { components } from "@pulse/contracts";

type ReadinessReport = components["schemas"]["ReadinessReport"];
```

See [ADR-0008](../../docs/adr/0008-api-contract-openapi-generated-types.md).
