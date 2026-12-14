# License compliance

What Pulse distributes, under which licenses, and what each license asks of whoever
redistributes it. Facts below were verified on 2026-12-14 against the lockfiles and the
images built from this repository. This is an engineering record, not legal advice.

Pulse itself is licensed under Apache-2.0 ([ADR-0004](../adr/0004-licensing-and-process-mining-engine.md)).
The per-package list is [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md), generated
from the lockfiles.

## What is distributed today

| Artifact | Distributed? | Contents |
| --- | --- | --- |
| Source repository (GitHub) | Yes | Pulse's own code, docs, synthetic datasets and lockfiles. No third-party code is vendored: dependencies are named in lockfiles, not copied |
| API image (`pulse-api`) | **No**, built locally by `make up` | `python:3.12-slim` (Debian 13), the 49 Python runtime packages in `/opt/venv`, `LICENSE`, `THIRD_PARTY_NOTICES.md` |
| Web image (`pulse-web`) | **No**, built locally | `node:24-alpine` (Alpine 3.25, with npm), the Next.js standalone server and the 9 npm packages it needs, `LICENSE`, `THIRD_PARTY_NOTICES.md` |
| Browser bundles (served by the web app) | **Yes, to every visitor** of a running web app | Minified JavaScript chunks with parts of React, the Next.js client, React Flow (`@xyflow/react`, `@xyflow/system`, d3 modules, `zustand`, `classcat`) and, in the layout worker's own chunk, `elkjs`. The minifier drops the libraries' license comments, so the app serves `THIRD_PARTY_NOTICES.md` at `/third-party-notices`, linked from every page's footer |
| PostgreSQL 18, Redis 8 | **No** | Pulled unmodified by Compose from the official images. Pulse never rebuilds or redistributes them |

The obligations below concern binaries. They apply in full as soon as anyone publishes
the images, or any other bundle that contains installed dependencies. Until then, they
describe what must be done first ([release blocker RB-7](exceptions-and-release-blockers.md)).

## Obligations by license

### Permissive licenses: MIT, BSD, ISC, 0BSD, Apache-2.0, PSF-2.0

Every copy must keep the copyright notice and license text. Apache-2.0 also asks that
the package's `NOTICE` file, if any, travel with it.

- **API image:** each Python package keeps its license files in
  `*.dist-info/licenses/`.
- **Web image:** Next.js's standalone output drops the license files of the packages it
  copies. `apps/web/scripts/restore-licenses.mjs` copies them back during the image build.
  One package, `client-only` 0.0.1, publishes no license file. Its `package.json`
  declares MIT, which `THIRD_PARTY_NOTICES.md` records.

### LGPL-3.0: psycopg (API image)

`psycopg` and `psycopg-binary` 3.3.10 are LGPL-3.0-only. Pulse calls psycopg through its
public API, does not modify it, and installs it as a separate package that a user can
replace with their own build. That covers how the combined work must be built
(LGPL-3.0 §4(d)). **It is not everything the license asks.** Conveying the library in
object form, which publishing the image does, also requires:

1. **A notice** that the library is used and is covered by the LGPL. `THIRD_PARTY_NOTICES.md`
   does this.
2. **Copies of both the LGPL-3.0 and the GPL-3.0 texts** (§4(b)). psycopg ships only the
   LGPL-3.0 text, so the GPL-3.0 text must be added to the image.
3. **The Corresponding Source** of the conveyed object code (§4(d)(0) or (1), with GPL-3.0
   §6). A pointer to the exact upstream release (`psycopg` 3.3.10 on PyPI, tag `3.3.10` in
   the psycopg repository) satisfies this only while it stays available. Keeping a copy
   alongside the published image is safer.

### Native libraries bundled in psycopg-binary (API image)

The `psycopg-binary` wheel carries its own compiled libraries in
`site-packages/psycopg_binary.libs/`:

| Library | Files | License |
| --- | --- | --- |
| libpq (PostgreSQL) | `libpq` | PostgreSQL License |
| OpenSSL 3 | `libssl`, `libcrypto` | Apache-2.0 |
| MIT Kerberos | `libkrb5`, `libgssapi_krb5`, `libk5crypto`, `libkrb5support`, `libcom_err` (`.so.3`) | MIT, with further permissive notices |
| e2fsprogs com_err | `libcom_err` (`.so.2`) | MIT-style |
| OpenLDAP | `libldap`, `liblber` | OpenLDAP Public License 2.8 |
| Cyrus SASL | `libsasl2` | BSD-style, with a Carnegie Mellon attribution clause |
| libxcrypt | `libcrypt` | LGPL-2.1-or-later |
| keyutils | `libkeyutils` | LGPL-2.1-or-later (the library) |

The wheel includes **none of these license texts**, only psycopg's own. Its
auditwheel SBOM (`*.dist-info/sboms/auditwheel.cdx.json`) records the AlmaLinux 8 source
packages for libxcrypt, keyutils, libcom_err and cyrus-sasl. Before the image is
published, two things are needed. These libraries' license texts must be added. The two
LGPL-2.1 libraries need a source offer (LGPL-2.1 §6), which can point to those exact
source packages.

The simpler alternative is to stop using the binary wheel. psycopg's C implementation
(`psycopg[c]`) can be built against Debian's `libpq5`. Debian packages carry their
copyright files and are mirrored with their sources. It needs a compiler in the build
stage, and it should be measured against the current baseline before switching.

### LGPL-3.0: sharp's libvips (web)

`sharp` and its `@img/sharp-libvips-*` binaries (LGPL-3.0-or-later) are in Next.js's
production tree, so `THIRD_PARTY_NOTICES.md` lists them. **They are not in the web
image.** Pulse serves no raster images, so `images.unoptimized` is set and
`/_next/image` answers 404 before Next.js would load sharp. The image build then deletes
`sharp` and `@img/*` from the standalone output. Turbopack's trace keeps them even with
`outputFileTracingExcludes`, so the deletion is explicit in `web.Dockerfile`. If a future
feature needs image optimisation, these obligations return with it.

### EPL-2.0: elkjs (browser bundle)

`elkjs` 0.12.2 is licensed EPL-2.0 OR GPL-3.0-or-later. Pulse uses it under **EPL-2.0**, as
an unmodified, separately loaded file: the layout worker's chunk, 1.49 MB, 441 KB gzipped
([ADR-0024](../adr/0024-graph-layout-elk-in-a-worker.md)). Pulse's own code calls its
public API and is not a derivative work of it. Serving the web app distributes it in object
form, which EPL-2.0 §3.1 allows if recipients are told how to obtain the source code. The
source is release `0.12.2` of `kieler/elkjs`, built from the Eclipse Layout Kernel
(`eclipse-elk/elk`).

`THIRD_PARTY_NOTICES.md` states this in its *Code delivered to browsers* section, generated
from the locked version. The app serves that file at `/third-party-notices`. A modified
copy of ELK would have to be published under EPL-2.0. None is planned.

### MPL-2.0

No Python or npm runtime package is MPL-2.0. The development tools that are, `hypothesis`
and `pathspec` (Python), and `axe-core` with `@axe-core/playwright` (npm, end-to-end
tests), are named in lockfiles but never vendored or shipped. MPL-2.0 is file-level
copyleft. Anyone distributing those files, modified or
not, must make the source of those files available under the MPL.

The Alpine base image contains `ca-certificates-bundle` (MPL-2.0 AND MIT). It comes with
the base image, described below.

### CC-BY-4.0: caniuse-lite

`caniuse-lite` (browser support data) is in Next.js's production tree and is used during
the build. It is not in the web image. Its license file stays in the package wherever
`node_modules` is distributed, and `THIRD_PARTY_NOTICES.md` attributes it.

### Container base images

Publishing an image also conveys everything in its base image.

| Base | Contents | Licenses inside | Where the notices are |
| --- | --- | --- | --- |
| `python:3.12-slim` | Debian 13, 87 packages, CPython 3.12 | Mostly GPL, LGPL and permissive (glibc, bash, coreutils, and others); CPython under PSF-2.0 | `/usr/share/doc/<package>/copyright` for each Debian package; `/usr/local/lib/python3.12/LICENSE.txt` |
| `node:24-alpine` | Alpine 3.25, 19 packages, Node.js 24, npm | GPL-2.0-only (BusyBox, apk-tools, alpine-baselayout, scanelf, ssl_client); GPL-2.0-or-later AND LGPL-2.1-or-later (libgcc, libstdc++, libatomic); MIT (musl); MPL-2.0 AND MIT (CA certificates); Apache-2.0 (OpenSSL); Zlib | License identifiers in `/lib/apk/db/installed`; npm's dependencies keep their license files. Node.js's own `LICENSE` file is **not** in the image |

For the GPL and LGPL components, the publisher must be able to provide the Corresponding
Source for the exact versions shipped. Debian publishes it on snapshot.debian.org, and
Alpine in its aports repository by release tag. Recording the image digest and package
versions at publication makes that possible later.

### Services that are not distributed

- **PostgreSQL:** PostgreSQL License.
- **Redis 8:** RSALv2, SSPLv1 or AGPLv3, at the user's choice. Compose runs it unmodified
  from the official image. A deployer who bundles Redis takes on its terms. Valkey
  (BSD-3-Clause) is a drop-in alternative.

## AGPL history

Commits `a0a40de` to `930113b` were published under AGPL-3.0-or-later before the
relicensing to Apache-2.0. Anyone who obtained them keeps that grant. The record is in
[ADR-0004](../adr/0004-licensing-and-process-mining-engine.md#history), and nothing here
changes it.

## Keeping this current

| Command | What it does |
| --- | --- |
| `make notices` | Regenerates `THIRD_PARTY_NOTICES.md` from `apps/api/uv.lock` and `package-lock.json`. For packages without a `License-Expression`, the script holds a reviewed SPDX value pinned to a version, so an upgrade fails until the license file is read again |
| `make notices-check` | Part of `make check`. Fails when a dependency changed and the notices were not regenerated |
| `make sbom` | Writes CycloneDX 1.5 SBOMs to `dist/sbom/` (git-ignored): `uv export --format cyclonedx1.5` for the API and `npm sbom` for the web app |

Limitations of the SBOMs:

- uv's CycloneDX export is a preview feature and carries no license fields.
- `npm sbom` lists only the packages installed on the machine that runs it, so
  platform variants differ between macOS and the Linux images.
- Neither describes an image's base layer. An image SBOM has to be generated from the
  built image at publication. The tool for that has not been chosen.
