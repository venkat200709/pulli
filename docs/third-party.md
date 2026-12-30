# Other people's work in Pulli

Pulli itself is under the [Apache License 2.0](../LICENSE). `scripts/licences.py` writes this list from the packages that are installed, and stops at a licence that nobody has read yet. `scripts/scan.sh` lists every part of an image with its version.

Packages under the LGPL, MPL and EPL are used as they are, and nothing in them was changed.

## Tools, models, fonts and data

| Part | Licence | How |
|---|---|---|
| Terraform | BUSL-1.1 | Its extra grant allows this use, because Pulli is not sold |
| AWS provider for Terraform | MPL-2.0 | Unchanged, in the sandbox |
| Checkov | Apache-2.0 | Unchanged, in the sandbox, with its own packages |
| Conftest | Apache-2.0 | Unchanged, in the sandbox |
| AWS Emulator | CC0-1.0 | As its package says. Unchanged, in the emulator |
| Docker command line | Apache-2.0 | Unchanged, in the runner |
| PostgreSQL | PostgreSQL | Its own image |
| Ollama | MIT | Its own image |
| Prometheus, Alertmanager, Jaeger, Caddy | Apache-2.0 | Their own images, only when they are switched on |
| Qwen2.5-Coder 7B | Apache-2.0 | Downloaded at the first start |
| all-MiniLM-L6-v2 | Apache-2.0 | The embedding model, in the image of the API |
| Anek Latin, Anek Tamil, Martian Mono | OFL-1.1 | Fonts of the pages, the comment picture and the PDF report |
| IaC-Eval | CC-BY-4.0 | 20 of its requests, unchanged, in `benchmark/iac-eval.yaml` |
| Numbers of the CIS benchmark | Not licensed to us | Only numbers, our own words and a link. No text of CIS |

## Python packages

| Licence | Packages |
|---|---|
| Apache-2.0 | aiosignal, bcrypt, chromadb, distro, flatbuffers, frozenlist, googleapis-common-protos, grpcio, hf-xet, huggingface-hub, importlib-resources, kubernetes, multidict, opentelemetry-api, opentelemetry-exporter-http-transport, opentelemetry-exporter-otlp-common, opentelemetry-exporter-otlp-proto-common, opentelemetry-exporter-otlp-proto-grpc, opentelemetry-exporter-otlp-proto-http, opentelemetry-proto, opentelemetry-sdk, opentelemetry-semantic-conventions, overrides, propcache, pypika, python-multipart, requests, requests-toolbelt, tenacity, tokenizers, typst, tzdata, websocket-client, yarl |
| Apache-2.0 AND CNRI-Python | regex |
| Apache-2.0 AND MIT | aiohttp, uvloop |
| Apache-2.0 OR BSD-2-Clause | packaging |
| Apache-2.0 OR BSD-3-Clause | cryptography |
| Apache-2.0 OR MIT | ormsgpack |
| BSD-2-Clause | pybase64, pygments, xxhash |
| BSD-3-Clause | asgiref, click, fsspec, httpcore, httpcore2, httpx, idna, jsonpatch, jsonpointer, markupsafe, oauthlib, protobuf, pycparser, python-dateutil, python-dotenv, requests-oauthlib, sse-starlette, starlette, uuid-utils, uvicorn, websockets, zstandard |
| BSD-3-Clause AND 0BSD AND MIT AND CC0-1.0 | numpy |
| BSD-3-Clause AND MIT | httpx2 |
| ISC | mini-racer, shellingham |
| LGPL-3.0-only | psycopg, psycopg-binary, psycopg-pool |
| MIT | aiohttp-retry, alembic, annotated-doc, annotated-types, anyio, attrs, build, charset-normalizer, croniter, durationpy, fastapi, filelock, h11, httptools, jsonschema, jsonschema-specifications, langchain-core, langchain-protocol, langgraph, langgraph-checkpoint, langgraph-prebuilt, langgraph-sdk, langsmith, lark, mako, markdown-it-py, mcp, mcp-types, mdurl, mmh3, onnxruntime, procrastinate, pydantic, pydantic-core, pydantic-settings, pyjwt, pyproject-hooks, python-hcl2, pyyaml, referencing, rich, rpds-py, sqlalchemy, truststore, typer, typing-inspection, urllib3, watchfiles |
| MIT AND Apache-2.0 | sniffio |
| MIT AND PSF-2.0 | greenlet |
| MIT-0 | cffi |
| MPL-2.0 | certifi |
| MPL-2.0 AND (Apache-2.0 OR MIT) | meteorjson, orjson |
| MPL-2.0 AND MIT | tqdm |
| PSF-2.0 | aiohappyeyeballs, typing-extensions |

## Packages of the web pages

| Licence | Packages |
|---|---|
| Apache-2.0 | @img/sharp-linux-x64, @img/sharp-linuxmusl-x64, @playwright/test, @swc/helpers, baseline-browser-mapping, detect-libc, playwright, playwright-core, sharp |
| BSD-3-Clause | d3-ease, source-map-js |
| CC-BY-4.0 | caniuse-lite |
| EPL-2.0 OR GPL-3.0-or-later | elkjs |
| ISC | d3-color, d3-dispatch, d3-drag, d3-interpolate, d3-selection, d3-timer, d3-transition, d3-zoom, picocolors, semver |
| LGPL-3.0-or-later | @img/sharp-libvips-linux-x64, @img/sharp-libvips-linuxmusl-x64 |
| MIT | @babel/runtime, @base-ui/react, @base-ui/utils, @codemirror/language, @codemirror/merge, @codemirror/state, @codemirror/streamparser, @codemirror/view, @floating-ui/core, @floating-ui/dom, @floating-ui/react-dom, @floating-ui/utils, @img/colour, @lezer/common, @lezer/highlight, @lezer/lr, @marijn/find-cluster-break, @next/env, @next/safe-image-optimization, @next/safe-image-optimization-linux-x64-gnu, @next/safe-image-optimization-linux-x64-musl, @next/swc-linux-x64-gnu, @next/swc-linux-x64-musl, @tanstack/query-core, @tanstack/react-query, @types/d3-color, @types/d3-drag, @types/d3-interpolate, @types/d3-selection, @types/d3-transition, @types/d3-zoom, @types/node, @types/react, @types/react-dom, @xyflow/react, @xyflow/system, classcat, client-only, crelt, csstype, framer-motion, motion, motion-dom, motion-utils, nanoid, next, postcss, react, react-compiler-runtime, react-dom, reselect, scheduler, style-mod, styled-jsx, undici-types, use-sync-external-store, w3c-keyname, zustand |
| OFL-1.1 | @fontsource-variable/anek-latin, @fontsource-variable/anek-tamil, @fontsource-variable/martian-mono |
