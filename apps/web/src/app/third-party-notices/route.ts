import { readFileSync } from "node:fs";
import path from "node:path";

// Read once, at build time: the notices of the code this app sends to browsers, whose
// minified bundles no longer carry the libraries' own license comments.
export const dynamic = "force-static";

export function GET() {
  const notices = readFileSync(path.join(process.cwd(), "../../THIRD_PARTY_NOTICES.md"), "utf8");
  return new Response(notices, { headers: { "content-type": "text/plain; charset=utf-8" } });
}
