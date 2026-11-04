# Third-party notices

UpTru 2.0 builds on the following upstream components. Nothing upstream is
copied into this repository; all UpTru scoring, templates, and UI are original.

## OpenStreetMap (+ Overpass API)

- Data © OpenStreetMap contributors, available under the Open Database
  License (ODbL). https://www.openstreetmap.org/copyright
- Used for free live business search (Nominatim + Overpass mirrors).
- Attributed in-app in the console footer.

## Reflex

- UI framework for the alternative `dashboard/` console.
- License: Apache-2.0. https://github.com/reflex-dev/reflex

## Starlette (+ Granian server)

- ASGI toolkit and server behind `server.py`.
- Starlette license: BSD-3-Clause. https://github.com/encode/starlette
- Granian license: BSD-3-Clause. https://github.com/emmett-framework/granian

## Penthera

- Project: Penthera — offline cyber security agent
- Upstream: https://github.com/danoszz/penthera
- Homepage: https://penthera.org
- Version tested: 2.x (`npx penthera --version`)
- License: MIT
- Copyright: Copyright (c) 2026 daan

MIT permission notice (from upstream LICENSE):

> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all
> copies or substantial portions of the Software.

UpTru integration files (`core/penthera_adapter.py`, `core/trust_engine.py`)
are original UpTru code that invoke the published Penthera CLI and map its
output into UpTru's trust schema. They contain no Penthera source code.
