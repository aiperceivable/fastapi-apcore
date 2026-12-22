# Changelog

All notable changes to this project will be documented in this file.

## [0.7.0] - 2026-12-21

### Changed

- **Migrate to APCore 0.35 / APCore Kit 0.3 (unified SDK).** Dependencies now
  target `apcore-kit[toolkit]>=0.3.0` (with `apcore-kit[mcp]>=0.3.0` and
  `apcore-kit[cli]>=0.3.0` extras) instead of the retired split distributions
  `apcore`, `apcore-toolkit`, `apcore-mcp`, and `apcore-cli`. Imports move to
  `apcore_kit.core` (including submodules such as
  `apcore_kit.core.registry.types`), `apcore_kit.config` (`ACL`,
  `ACLAuthorizer`, `Config`), `apcore_kit.runtime` (`AsyncTaskManager`,
  `EventEmitter`, `EventSubscriber`, `ApCoreEvent`, `TaskStatus`),
  `apcore_kit.ops` (`MetricsCollector`, `MetricsObserver`, `ContextLogger`,
  `LoggingObserver`, exporters), `apcore_kit.core.perception`
  (`ErrorHistory`, `ErrorHistoryObserver`, `UsageCollector`, `UsageObserver`),
  `apcore_kit.toolkit`, `apcore_kit.mcp`, and `apcore_kit.cli`. The `@module`
  decorator is `apcore_kit.core.decorator.module`.
- **Dependency floors raised to latest third-party releases:** `fastapi>=0.168.3`,
  `pydantic>=2.14.4`, `starlette>=1.11.2`, `click>=8.5.1`, `typer>=0.29.5`
  (newly declared for the Typer-based `fastapi-apcore` CLI), and dev tools
  `apdev[dev]>=0.2.11`, `pytest>=9.2.0`, `pytest-asyncio>=1.5.0`,
  `httpx>=0.29.0`, `ruff>=0.17.8`, `mypy>=2.5.0`, `coverage>=7.18.0`. CI adds a
  `minimum-versions` job pinning `apcore==0.35.0` and `apcore-kit==0.3.0`.
- **Explicit governance wiring replaces `ExtensionManager`.** `get_executor()`
  builds a governed Core `Executor` with `authorizer=ACLAuthorizer(ACL.load(...))`
  (when `APCORE_ACL_PATH` is set), `audit_disabled=True`, and
  `local_zero_config=True` for the ungoverned local default. The registry
  validator is attached with `Registry.set_validator()`. `setup_extensions()`
  now returns an `ExtensionSetup` dataclass (discoverer, validator, ACL,
  authorizer) with a `.get()` compatibility accessor.
- **Observability migrated from Middleware to Step 11 `OutcomeObserver`s.**
  `setup_observability()` returns `outcome_observers` (`MetricsObserver`,
  `LoggingObserver`, `ErrorHistoryObserver`, `UsageObserver`) and is now wired
  into the singleton executor; `get_metrics_collector()` shares the same
  collector. Tracing middleware/exporters are retired with no replacement —
  configure standard OpenTelemetry in the host application.
- **Discovery, scanning, CLI, and MCP adapters moved to Kit APIs.** Binding
  discovery and `extensions_dir` use `apcore_kit.toolkit` (`BindingLoader`,
  `DefaultDiscoverer`, `RegistryWriter`, `DisplayResolver`, `ConventionScanner`);
  `ACL`/`Config` re-exports come from `apcore_kit.config`. `create_mcp_server()`
  maps `acl`/`governance` kwargs to `ACLAuthorizer`/`RegistryGovernance` executor wiring.
  `create_cli()` and the `serve` command use `apcore_kit.cli` and
  `apcore_kit.mcp`. The CLI `--approval auto-approve` / `always-deny` modes use
  `InMemoryApprovalHandler(default_decision=...)`.
- `FastAPIApcore.extensions` exposes the explicit extension setup;
  `FastAPIApcore.extension_manager` remains as a deprecated alias. README,
  examples, and tests were updated for the new SDK.

### Removed

- Removed re-exports of deleted SDK symbols: `Middleware`,
  `AutoApproveHandler`, and `AlwaysDenyHandler` (use `InMemoryApprovalHandler`).
  `ACL` and `Config` remain exported, now from `apcore_kit.config`;
  `ACLAuthorizer` and `InMemoryApprovalHandler` are newly exported.
- Removed `Registry.watch()` hot-reload wiring (`APCORE_HOT_RELOAD` now logs
  that OS file-watch auto-reload was retired) and the `apcore.observability` /
  `apcore.middleware` tracing-exporter helpers. `APCORE_MIDDLEWARES` and
  `APCORE_TRACING` are still parsed for configuration compatibility but
  ignored with a warning.

### Notes

- All 206 tests pass against `apcore==0.35.0` / `apcore-kit==0.3.1` (and the
  declared floors) with `ruff check src/ tests/ examples/` clean.
- Retired `middleware`, `mcp.middleware`, `pipeline`, and `mcp.pipeline` keys
  declared in APCore config files fail startup with `CONFIG_INVALID`; this
  adapter no longer registers middleware of any kind.

### Fixed

- **Network MCP serving** (`serve`, `FastAPIApcore.serve()`, `create_mcp_server()`, and the embedded server) now compiles a remote-governance-ready `BoundEntry` for HTTP/SSE transports and returns a clear error when JWT authentication or `APCORE_ACL_PATH` is missing.
- Legacy `apcore_toolkit.*` output-formatter paths (for example `apcore_toolkit.to_markdown`) resolve again through `apcore_kit.toolkit.resolve_formatter_target`.


---

## [0.6.0] - 2026-11-23

Dependency uplift to the aligned apcore 0.33.0 / apcore-toolkit 0.15.0 /
apcore-mcp 0.23.4 / apcore-cli 0.14.1 release train, plus HTTP proxy preflight
for generated CLIs. All 196 tests pass.

### Added

- **`create_cli()` proxy preflight (`validate_proxy=True` by default).** The
  CLI generator now runs the OpenAPI document through apcore-toolkit 0.15.0's
  effective-parameter scanner, copies the matching operation's
  `input_schema` and `metadata.openapi.proxy_inputs` onto the scanned module,
  and calls `validate_effective_proxy_modules()` before registering anything.
  Operations that cannot be forwarded losslessly — a query parameter on a
  JSON-body method, body properties on a query method, a path-template
  mismatch, conflicting path/query/body names, or an unsupported request body
  — raise `ValueError` naming every offending module. Inherited Path Item
  parameters and same-document parameter `$ref`s now reach the CLI input
  schema instead of being silently ignored. Pass `validate_proxy=False` to
  keep the legacy best-effort proxy. Native scanning skips the check because
  it has no OpenAPI document to resolve against.

### Changed

- Dependency floors raised: `apcore >= 0.33.0` (was `>= 0.32.2`),
  `apcore-toolkit >= 0.15.0` (was `>= 0.14.1`), `apcore-mcp >= 0.23.4`
  (was `>= 0.23.3`), and `apcore-cli >= 0.14.1` (was `>= 0.12.6`). The README
  requirements list now names the same versions.
- **Binding-declared `resources` survive Pydantic flattening during discovery.**
  apcore 0.33.0 added a first-class `resources` block (including the per-module
  `timeout` budget), and binding files accept it. `FastAPIDiscoverer` rebuilds
  a discovered `FunctionModule` when a module has Pydantic model parameters;
  the rebuilt module now forwards `resources` instead of silently dropping the
  declared budget and falling back to `executor.default_timeout`. The rebuild
  also preserves `documentation`, `annotations`, `metadata`, `display` and
  `examples`, which it previously dropped — notably annotations such as
  `requires_approval`.

### Notes

- The effective scan is a sidecar used only by `create_cli()`; `scan()`,
  `serve()`, `export` and the scanners themselves keep their existing
  framework-specific OpenAPI path and schema output. apcore-cli 0.14.x's
  embedded-host error hooks and apcore-mcp 0.23.4's standalone backend changes
  do not alter the APIs this integration calls.

## [0.5.1] - 2026-11-03

Dependency uplift to the aligned apcore 0.32.2 / apcore-toolkit 0.14.1 / apcore-mcp 0.23.3 / apcore-cli 0.12.6 release train, plus adoption of the toolkit's Canonical module-ID rules in the FastAPI scanners. All 191 tests pass.

### Changed

- Dependency floors raised: `apcore >= 0.32.2` (was `>= 0.26.0`), `apcore-toolkit >= 0.14.1` (was `>= 0.10.0`), `apcore-mcp >= 0.23.3` (was `>= 0.17.2`), `apcore-cli >= 0.12.6` (was `>= 0.10.3`). `apcore-toolkit` 0.14.x requires apcore 0.32, so the core floor moved with it.
- **Both scanners now emit Canonical module IDs** (`NativeFastAPIScanner`, `OpenAPIScanner`). apcore-toolkit 0.13.0 established the ecosystem-wide rule that OpenAPI-derived IDs must match apcore's Canonical ID alphabet (`^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$`, PROTOCOL_SPEC §2.7). The FastAPI scanners build IDs from tags, function names and path segments, so a camelCase function (`getUser` -> `users.getUser_users.get`) or a hyphenated tag produced an ID the registry rejected with `INVALID_MODULE_ID` at registration time. IDs are now normalised through the same word-boundary/case rules the toolkit uses (`users.get_user_users.get`). **Migration:** only IDs containing uppercase letters change meaning; an ID apcore already accepted — including FastAPI's `__` runs such as `items.get_item_items__item_id_.get` — is returned unchanged. `include` / `exclude` patterns match the emitted, normalised ID.
- A segment that is still illegal after normalisation (`POST /v1/2fa` -> `v1.2fa.post`) is not repaired, because that would invent a name; it is emitted with a pinned warning in `ScannedModule.warnings`.
- `ScannedModule.suggested_alias` (the canonical top-level field) is now populated alongside the legacy `metadata["suggested_alias"]` when `simplify_ids=True`, so `DisplayResolver` uses the preferred source.
- `BaseScanner.deduplicate_ids` now delegates to `apcore-toolkit`'s canonical implementation: generated suffixes never collide with an existing ID, and a rename is recorded in `warnings`.
- **CI: the ruff rule set is pinned explicitly** (`[tool.ruff.lint] select = ["E4", "E7", "E9", "F"]`), matching the other apcore Python SDKs. Ruff 0.16+ widened its implicit default selection, so an unpinned `ruff>=0.1` in CI began reporting isort/bugbear/simplify/bleach findings on code an older local ruff had passed.

### Notes

- `apcore-a2a` 0.8.5 is not a dependency of this integration (no A2A serving surface is exposed here), so no change was needed for it.
- No code change was needed for apcore-mcp's stdio stdout-isolation rework, the stricter apcore-toolkit 0.14.0 binding validation, or the apcore 0.27-0.32 execution/ACL/redaction changes — the existing integration already uses the compatible public surfaces.

## [0.5.0] - 2026-07-15

Dependency uplift to the aligned apcore 0.26.0 / apcore-toolkit 0.10.0 / apcore-mcp 0.17.2 / apcore-cli 0.10.3 release train and the source fixes for that range — plus reachable approval/ACL governance for scanned routes and an external, source-free governance policy. All 186 tests pass.

### Added

- **ACL demo (`examples/acl_demo/`)** — runnable FastAPI app showing apcore Access Control List enforcement on module calls: an `acl.yaml` (admins may call anything; `orders.list` public; else denied), a route that maps `ACLDeniedError` to HTTP 403, and a demo auth dependency that populates `request.state.user`. Covered end-to-end by `tests/test_acl_demo.py` (4 tests: admin allowed, anonymous/non-admin denied, public read). A companion "Access control (ACL)" subsection was added to the README.
- **External governance policy (`--policy` / `init_app(policy_path=...)`)** — a YAML file
  (`require_approval` / `mark_destructive` glob patterns matched against `module_id`)
  applied to scanned modules before registration, setting `requires_approval` /
  `destructive` **without modifying the target application's source**. HTTP-method
  inference cannot know that a `POST /refund` moves money; this is where an operator
  says so. New module `fastapi_apcore.governance` (`load_policy`, `apply_policy`); each
  change is logged for audit. Covered by `tests/test_governance.py`.

### Changed

- Dependency floor raised: `apcore >= 0.26.0` (was `>= 0.15.1`) — picks up config-driven ACL discovery, public registry-id constants, per-instance `ToggleState`, the unified `Context.create()` / async `AsyncTaskManager` surface, and the 0.26.0 execution-time governance layer (Execution Policy §7.9, governance events, no-handler fail-loud).
- Dependency floor raised: `apcore-toolkit >= 0.10.0` (was `>= 0.4.1`) — centralizes `RegistryWriter` field mapping behind narrow hooks and ships the shared annotation-preservation conformance verifier; the hardened OpenAPI parser (integer status-code keys, explicit `null`) improves `OpenAPIScanner` output; `format_*` surface formatters and `ConventionScanner` are available.
- Dependency floor raised: `apcore-mcp >= 0.17.2` (was `>= 0.12.0`) — async approval Phase B (`approval_store` / `approval_notify`), `output_format`, and `observability` flow through `create_mcp_server(**serve_kwargs)` with no new code; 0.17.2 adds the elicitation approval fix (sends a non-empty renderable boolean schema so form-rendering clients like Claude Code render the approve/deny control instead of failing closed).
- Dependency floor raised: `apcore-cli >= 0.10.3` (was `>= 0.5.0`) — the apcore-toolkit 0.10.0-compatible patch.
- **`FastAPIRegistryWriter` no longer overrides `_to_function_module`** (that override was
  how annotations got dropped). It now overrides only the toolkit base writer's narrow
  hooks — `_build_input_schema` / `_build_output_schema` (explicit OpenAPI-derived
  Pydantic models) — and inherits the centralized, all-fields `_build_function_module`, so
  annotations can never be silently dropped again. `write` also now accepts and threads
  `allowed_prefixes`. Covered by `tests/test_writers.py` (`TestAnnotationPreservation`,
  `TestSharedConformance` — the latter runs the shared `apcore_toolkit.conformance` verifier).
- **`ScannedModule` now extends the canonical `apcore_toolkit.types.ScannedModule`** instead
  of being a standalone fork (apcore-toolkit-python#7, item 3). The fork had drifted — it
  lacked `examples` / `display` / `suggested_alias`, which crashed the toolkit's own
  `RegistryWriter` (`'ScannedModule' object has no attribute 'examples'`) when handed
  FastAPI-scanned modules. It now inherits every shared field and can never re-drift;
  `http_method` / `url_path` remain FastAPI-specific top-level extensions (now defaulting to
  `""`). Regression test in `tests/test_scanner.py::TestScannedModuleCanonical`.

### Fixed

- **`serve` corrupted the stdio MCP stream** — the startup diagnostics (`[fastapi-apcore] Starting MCP server ...` / `... modules registered`) were written to stdout via `typer.echo`, but under the `stdio` transport stdout **is** the MCP JSON-RPC stream. Strict clients (e.g. Claude Desktop) rejected the whole connection with `Unexpected token 's', "[fastapi-apco"... is not valid JSON`. These diagnostics now go to stderr.
- **Behavioral annotations were dropped during registration** — `FastAPIRegistryWriter` built its `FunctionModule` without passing `annotations` (also `documentation` / `metadata` / `display`), so every `registry.get_definition(...).annotations` came back `None`. Approval/ACL gating keys on `requires_approval` (e.g. `serve --approval elicit`), so gating **silently never fired for scanned FastAPI routes**.
- **`create_cli()` broke against apcore-cli >= 0.9** — `register_shell_commands` was removed from `apcore_cli.shell` (dead-code cleanup). `create_cli()` raised `ImportError` at runtime and aborted before returning a Click group. Switched to `register_completion_command` (the surviving public helper); `configure_man_help` — already called separately — continues to provide `--help --man`.
- **`fastapi-apcore tasks cleanup` never cleaned up against apcore >= 0.22** — `AsyncTaskManager.cleanup()` became a coroutine, but the CLI called it synchronously and echoed the un-awaited coroutine object as the count. Now driven via `asyncio.run(tm.cleanup(...))`.

### Changed (SDK feature adoption)

- **`cancellable_call()` / `cancellable_call_async()` use the first-class `cancel_token` parameter** — apcore 0.22 promoted `cancel_token` to a `Context.create()` argument and flagged the post-hoc `context.cancel_token = token` mutation as an anti-pattern. The `Context.create()` branches now pass `Context.create(cancel_token=token)`; request-derived contexts still bind the token on the reused context.

### Notes

- No change needed for `DisplayResolver`/`ConventionScanner` (§5.13/§5.14), the public `MAX_MODULE_ID_LENGTH`/`RESERVED_WORDS` constants (now exported from the `apcore` root in 0.25), or observability middleware assembly — the existing integration already matches the current SDK surface.

## [0.4.0] - 2026-03-30

### Added

- **`docs_url` parameter on `create_cli()`** — base URL for online documentation (e.g. `"https://docs.example.com/cli"`). When set, the URL is embedded in man pages generated via `--help --man` and passed to `set_docs_url()` from apcore-cli so it appears in per-command help footers.
- **`verbose_help` parameter on `create_cli()`** — when `True`, built-in apcore options (`--input`, `--yes`, `--large-input`, `--format`) are shown in `--help` output. Defaults to `False` (hidden). Calls `set_verbose_help()` from apcore-cli 0.4.0; also pre-parses `sys.argv` so `--verbose` on the command line takes effect before Click renders `--help`.
- **`--verbose` flag on the generated CLI group** — runtime toggle for the verbose help behaviour. Equivalent to passing `verbose_help=True` to `create_cli()`, but can be used by end-users without changing application code.
- **Man page support via `configure_man_help()`** — after all commands are registered, `configure_man_help()` from apcore-cli 0.4.0 is called automatically. Users can run `mycli --help --man | man -` to view a full roff man page covering all registered commands.
- **`commands_dir` parameter on `create_cli()` and `create_mcp_server()`** — path to a directory of plain Python function files. When set, `ConventionScanner` from `apcore-toolkit` scans for public functions and registers them as additional modules alongside scanned API routes (§5.14).
- **`GroupedModuleGroup` in `create_cli()`** — CLI commands are now auto-grouped by namespace prefix (e.g., `myapp-cli product list` instead of `myapp-cli product.list`). Uses `GroupedModuleGroup` from `apcore-cli >= 0.3.0`.
- **`binding_path` parameter on `create_cli()` and `create_mcp_server()`** — wires `DisplayResolver` (§5.13) into the scan pipeline. Accepts a path to a single `.binding.yaml` file or a directory of `*.binding.yaml` files. When provided, `DisplayResolver().resolve(modules, binding_path=binding_path)` is called between scan and write, populating `metadata["display"]` on all scanned modules before they are registered.
  ```python
  cli = apcore.create_cli(app, binding_path="bindings/")
  mcp = apcore.create_mcp_server(app, binding_path="bindings/")
  ```
- **`DeprecationWarning` for `simplify_ids=True`** — emitted in `create_cli()` and `create_mcp_server()` when `simplify_ids=True`. Migrate to `binding_path` with `display.cli.alias` / `display.mcp.alias` in `binding.yaml` (§5.13).

### Changed

- Dependency floor raised: `apcore >= 0.15.1` (required by apcore-cli 0.5.0 and apcore-mcp 0.12.0 for Config Bus support).
- Dependency floor raised: `apcore-cli >= 0.5.0` (Config Bus unified configuration, enhanced man page rendering with pager, help footer hints for `--verbose`/`--man`).
- Dependency floor raised: `apcore-mcp >= 0.12.0` (Config Bus namespace registration, new error formatter registry).
- Dependency floor raised: `apcore-toolkit >= 0.4.1`.
- `create_cli()` now uses `GroupedModuleGroup` instead of `LazyModuleGroup` as the Click group class.

### Fixed

- **False-positive "no tools registered" warning** — `create_mcp_server(scan=False, commands_dir="./cmds/")` no longer emits a misleading warning when modules are provided via `commands_dir` only.
- **Convention scanner code duplication** — extracted `_apply_convention_modules()` helper shared by both `create_cli()` and `create_mcp_server()`.
- **Security docstring** — `commands_dir` docstrings now note that the path must be trusted and developer-controlled, as files are imported and executed during scanning.

### Tests

- `TestCreateCliApCoreCliFeatures` (10 tests): verifies `set_verbose_help` and `set_docs_url` are called with correct values (including `None` to clear stale state); confirms `sys.argv` pre-parse elevates `--verbose` before Click renders `--help`; confirms `--verbose` and `--man` options are present on the generated CLI group; integration check that the real `configure_man_help` mutates `cli.params`; `test_configure_man_help_receives_cli_group` verifies the CLI group is passed as the first positional argument. Tests use `monkeypatch` to isolate `sys.argv` so a pytest `--verbose` invocation does not bleed into assertions.
- `TestDisplayOverlayIntegration` (4 tests): `DisplayResolver` called when `binding_path` is set, skipped when not set, called in both `create_cli` and `create_mcp_server`, `DeprecationWarning` emitted for `simplify_ids=True`.
- `test_simplify_ids_emits_deprecation_warning`: verifies `DeprecationWarning` in `OpenAPIScanner.__init__`.
- `test_simplify_ids_sets_suggested_alias_in_metadata`: verifies scanner sets `metadata["suggested_alias"]` used by `DisplayResolver`.

---

## [0.3.1] - 2026-03-20

### Added
- **`max_content_width` parameter on `create_cli()`** -- overrides Click's default terminal-width-based help formatting. When the terminal is narrow, Click calculates description column width from the longest command name, often leaving zero space for descriptions (shown as `...`). This parameter forces a wider layout so descriptions are always visible.

### Improved
- **`simplify_ids` prefix optimization** -- when `simplify_ids=True`, module ID prefix now uses only the first path segment instead of all segments. This produces shorter, cleaner command names while maintaining uniqueness via function name differentiation and `deduplicate_ids()` safety net.
  - Before: `credit_purchase.purchase.status.get_purchase_status_by_payment_intent.get` (73 chars)
  - After: `credit_purchase.get_purchase_status_by_payment_intent.get` (57 chars)
- Default (`simplify_ids=False`) behavior unchanged -- all path segments preserved for backward compatibility.

## [0.3.0] - 2026-03-20

### Added
- **`create_mcp_server()` method** -- standalone MCP server creation with two modes: full FastAPI route scan, or custom modules from an `extensions_dir`. Creates a fresh Registry/Executor (independent of the singleton), resolves serve defaults from settings, and supports `approval_handler` pass-through.
- **`create_cli()` method** -- generate an apcore-cli Click group from FastAPI routes. Scans routes, registers them as HTTP proxy modules via `HTTPProxyRegistryWriter`, and builds a Click group with `list`, `describe`, `completion`, and `man` subcommands. Supports `help_text_max_length` for configurable help text truncation.
- **`HTTPProxyRegistryWriter` re-export** -- available as a lazy import from `fastapi_apcore` via PEP 562 `__getattr__`. Does not break import when `apcore-toolkit` is not installed.
- **`get_writer("http-proxy")` format** -- `output.get_writer()` now supports `"http-proxy"` format, creating an `HTTPProxyRegistryWriter` with `base_url`, `auth_header_factory`, and `timeout` kwargs.
- **`simplify_ids` parameter on `init_app()` and `scan()`** -- consistent with `create_mcp_server()` and `create_cli()`, allowing simplified module IDs across all scanning entry points.
- **New apcore re-exports** -- `ExecutionCancelledError` and `ModuleDisabledError` from apcore 0.13.1.
- **10 new tests** -- covering `create_mcp_server` (ValueError guard, empty registry warning, scan+serve pipeline), `create_cli` (ImportError guard, Click group return), `scan(simplify_ids=)`, `get_writer("http-proxy")`, `get_writer` unknown format, lazy `__getattr__` import, and `__getattr__` error path.

### Fixed
- **`registry.watch(paths=...)` call in `init_app()`** -- removed invalid `paths` keyword argument. `Registry.watch()` takes no arguments; it watches the directories already configured via the constructor.
- **`create_mcp_server(scan=False)` silent misconfiguration** -- now logs a warning when called with `scan=False` and no `extensions_dir`, since the MCP server would have zero tools.
- **Top-level `HTTPProxyRegistryWriter` import** -- was an eager import that broke the entire package when `apcore-toolkit` lacked `http_proxy_writer`. Replaced with PEP 562 lazy `__getattr__`.

### Changed
- **Dependency versions bumped** -- `apcore>=0.13.1`, `apcore-toolkit>=0.3.0`, `apcore-cli>=0.2.1`.
- **`typer>=0.9` replaced with `click>=8.0`** in `[cli]` optional dependency -- apcore-cli uses click directly.
- **Package version bumped to 0.3.0**.

## [0.2.0] - 2026-03-18

### Added
- **`simplify_ids` option for `OpenAPIScanner`** -- when enabled, generates clean module IDs using only the function name instead of the full FastAPI operationId. For example, `product.get_product_product__product_id_.get` becomes `product.get_product.get`. Defaults to `False` for backward compatibility.
- **`_extract_func_name()` static method** -- reverses FastAPI's `generate_unique_id()` transformation to recover the original Python function name from an operationId. Handles path parameters, nested paths, and hyphens correctly.
- **`_strip_method_suffix()` static method** -- minimal default simplification that removes only the trailing `_{method}` from operationIds.
- **`get_scanner()` now accepts `**kwargs`** -- keyword arguments are forwarded to the scanner constructor, enabling `get_scanner("openapi", simplify_ids=True)`.
- **5 new tests** for `simplify_ids` behavior -- covers shortened IDs, function name extraction, no duplicates, default mode preserving path info, and factory kwarg passthrough.

### Changed
- `_generate_module_id()` refactored -- uses `_extract_func_name()` when `simplify_ids=True`, or `_strip_method_suffix()` when `False`. Extracted common prefix logic to reduce duplication.
- Module docstring in `openapi.py` updated to document both ID generation modes.

## [0.1.0] - 2026-03-18

### Added
- Initial release of `fastapi-apcore`.
- **`FastAPIApcore` unified entry point** -- single class consolidating Registry, Executor, ContextFactory, TaskManager, scanning, MCP serving, and OpenAI export. Thread-safe singleton via `get_instance()`.
- **`init_app(app)`** -- one-call initialization: auto-discovers YAML bindings, scans FastAPI routes, registers modules, enables hot-reload, and starts embedded MCP server.
- **`ApcoreSettings` configuration system** -- frozen dataclass with 40 settings, read from `APCORE_*` environment variables with full validation.
- **`FastAPIContextFactory`** -- maps FastAPI `Request` to apcore `Context` with `Identity` extraction from `request.state.user` (supports id/pk/sub fallback, roles/groups/scopes, W3C TraceContext).
- **Registry/Executor singleton management** -- thread-safe lazy singletons with double-checked locking for Registry, Executor, ExtensionManager, ContextFactory, MetricsCollector, and embedded MCP server.
- **Extension system** -- `FastAPIDiscoverer` (YAML bindings + module package scanning) and `FastAPIModuleValidator` (reserved words, length checks) implementing apcore protocols. `setup_extensions()` factory.
- **Observability auto-setup** -- `setup_observability()` creates TracingMiddleware, MetricsMiddleware, ObsLoggingMiddleware, ErrorHistoryMiddleware, UsageMiddleware, and PlatformNotifyMiddleware from settings.
- **Output writers** -- `FastAPIRegistryWriter` (direct registry registration with Pydantic flattening and schema-based FunctionModule creation) and `YAMLWriter` (YAML binding file generation).
- **Convenience shortcuts** -- `executor_call`, `executor_call_async`, `executor_stream`, `cancellable_call`, `cancellable_call_async`, `submit_task`, `get_task_status`, `cancel_task`, `report_progress`, `elicit`.
- **AsyncTaskManager integration** -- singleton task manager with configurable concurrency and cleanup.
- **Typer CLI** with four command groups:
  - `scan` -- scan FastAPI routes with `--source`, `--output`, `--include`, `--exclude`, `--ai-enhance`, `--verify`, `--dry-run`.
  - `serve` -- start MCP server with auto `init_app`, `--transport`, `--explorer`, `--jwt-secret`, `--approval`, `--tags`, `--output-formatter`.
  - `export` -- export modules as OpenAI-compatible tools with `--strict`, `--embed-annotations`.
  - `tasks` -- manage async tasks: `list`, `cancel`, `cleanup`.
- **Two scanner backends** -- `NativeFastAPIScanner` (direct route inspection) and `OpenAPIScanner` (OpenAPI spec-based).
- **Serialization helpers** -- `module_to_dict()` and `modules_to_dicts()` for ScannedModule conversion.
- **Complete `__init__.py` exports** -- `FastAPIApcore`, `ApcoreSettings`, `get_apcore_settings`, `FastAPIContextFactory`, scanners, and all apcore type re-exports.
- **PEP 561 `py.typed` marker** for type checker support.
- **Comprehensive test suite** -- 129 tests across 14 test files.
- **Project structure** -- public API (`__init__.py`, `client.py`, `cli.py`) at top level; internal engine files in `engine/` subdirectory; scanners in `scanners/`; output writers in `output/`.
