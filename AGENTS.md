# Repository instructions

This is the standalone public KataGo node project. Start with `docs/design.md`,
`docs/implementation-plan.md`, and `docs/acceptance.md`.

When implementation is requested, read `docs/development-handoff.md` for the selected execution
scope and already confirmed decisions. The node-first architecture and MIT license are settled;
resolve technical details within the design instead of restarting product discovery.

## Ownership

- Keep the agent independent of application frameworks, private source trees, account models,
  provider selection, and application database credentials.
- The coordinator owns user authorization and queues. The node owns local execution resources,
  process lifecycle, targeted cancellation, and its watchdog.
- Maintain one process/protocol implementation for CPU and GPU deployments.
- Resource limits may reduce a requested budget, but must preserve request semantics and report
  requested, accepted, and observed work separately.
- Cancellation acknowledgement is not proof that the engine has stopped the request.
- Fence stale sessions and attempts; do not accept a late result as current work.

## Development

- Check Git status before editing; preserve unrelated changes.
- Read focused files and use `rg` before broad searches. Keep command output concise.
- Implement one vertical task at a time with a focused failing test and corresponding passing test.
- Default tests must work without a GPU, real models, production credentials, or network downloads.
- `check --smoke` is synthetic and works without KataGo; real engine checks require the explicit
  `check --real-engine --config local/node.toml` mode and actual operator configuration.
- Real CPU/GPU and SSH checks are explicit opt-in checks. The reference coordinator binds to
  loopback by default and contains no application business rules.
- Keep process, transport, protocol, and resource policy modules focused and independently testable.
- Record acceptance evidence and unresolved decisions truthfully; plans are not runtime evidence.

## Public boundary

- Do not copy private repository history, internal documents, credentials, real endpoints,
  user game records, or application modules into this repository.
- Use synthetic fixtures. Do not log credentials or full request contents by default.
- Review source, configuration, test artifacts, and image contents before publication.
- Package publication and remote operations require the appropriate task authorization; a local
  origin configuration is not itself authorization to publish.
