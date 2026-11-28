# Source and artifact distribution

Project source and documentation use the root MIT LICENSE. No private application checkout,
history, models, engines, credentials or real game records are needed for build or default tests.

Direct runtime dependencies are pinned in `pyproject.toml`; the full development environment is
pinned in `requirements.lock`. jsonschema uses MIT; websockets and psutil use BSD-3-Clause. Their
wheel metadata/licenses must remain in redistributed environments. Development dependencies carry
their own notices; the runtime wheel does not vendor them. Check installed distribution metadata
when updating pins. The [KataGo v1.16.5 license](https://github.com/lightvector/KataGo/blob/v1.16.5/LICENSE)
also requires reviewing its listed external components. No KataGo binary or model is bundled.
Model selection, upstream integrity, runtime/CUDA libraries and model redistribution permissions
remain operator/release decisions (NODE-D08). A local file hash is not proof of redistribution rights.

`python -m build --no-isolation` produces a source archive and pure-Python wheel. The source archive
contains the host bootstrap, deployment recipes, public schema/corpus, tests and tools. The wheel
contains the same pinned schema, catalogue and corpus with the reusable agent. `tools/review_artifacts.py`
checks forbidden paths and prints artifact hashes; a release still needs source/license/security
review, a committed source identity and published package/image digests. Initial verification used
an uncommitted source snapshot; the owner subsequently authorized a local commit for integration
handoff. Push/publication remains unauthorized. A fresh extracted source archive is tested;
a literal fresh Git clone was not part of that initial verification.

The Dockerfile is a runtime-only build recipe with an explicit copy allowlist. It includes neither
an engine nor a model. Container build/run and a reviewed base-image digest remain pending because
Docker is unavailable here. Do not publish an unmeasured CPU/GPU image as validated. Select a
compatible CUDA runtime only after measuring the target driver and checking upstream notices.

Consumers pin node 0.2.0, compute protocol 1.0.0 and the SHA-256 entries in `protocol/v1/pins.json`, plus the
released artifact digest when one exists. `tools/generate_protocol.py --check` detects schema,
catalogue and fixture drift in public and packaged copies. Protocol 1.0.0 accepts exact-version
peers; unknown semantic fields fail explicitly and opaque extensions cannot change execution.
New incompatible semantics need a protocol revision and corpus update, not a private schema fork.
NODE-18 stays a later consumer-side integration: authorization, supersession, routing, fallback,
durable queues and application lifecycle cannot be proved by this reference coordinator.

Node 0.2.0 additionally packages pairing 1.0.0 schemas/fixtures/pins from `protocol/pairing/v1/`.
The first-install catalogue pins upstream KataGo/model downloads; artifacts remain on the operator's
disk and are not bundled. `Dockerfile.gpu` is a CUDA/cuDNN runtime recipe only, unmeasured here.
The source archive includes one deliberately public localhost test TLS key/certificate; it is
excluded from the runtime wheel/container COPY surface and must never be used as a runtime identity.
`.gitattributes` enforces LF contract bytes across platforms. Both generators have CI drift checks.
