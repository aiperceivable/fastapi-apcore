"""FastAPIApcore: Unified entry point for fastapi-apcore.

Consolidates Registry, Executor, ContextFactory, TaskManager, and MCP
serving into a single class with a FastAPI-aware API.

Usage::

    from fastapi_apcore import FastAPIApcore

    app = FastAPIApcore()

    # Call a module
    result = app.call("users.list", {"page": 1}, request=request)

    # Async call
    result = await app.call_async("users.list", {"page": 1}, request=request)

    # Register a module
    @app.module(id="math.add")
    def add(a: int, b: int) -> int:
        return a + b

    # Scan endpoints
    modules = app.scan(fastapi_app)

    # Start MCP server
    app.serve(transport="streamable-http", port=9090, explorer=True)
"""

from __future__ import annotations

import logging
import sys
import threading
import warnings
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from fastapi import FastAPI

logger = logging.getLogger("fastapi_apcore")

_instance: FastAPIApcore | None = None
_instance_lock = threading.Lock()


class FastAPIApcore:
    """Unified entry point for fastapi-apcore.

    Provides a single object to access all fastapi-apcore functionality:
    Registry, Executor, context mapping, task management, scanning,
    MCP serving, and OpenAI export.

    All singletons are lazily accessed via properties, so this class
    integrates seamlessly with FastAPI's app lifecycle.
    """

    def __init__(self) -> None:
        """Create a FastAPIApcore instance."""

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def init_app(
        self,
        app: FastAPI,
        *,
        scan: bool = True,
        scan_source: str = "openapi",
        simplify_ids: bool = False,
        include: str | None = None,
        exclude: str | None = None,
        policy_path: str | None = None,
    ) -> None:
        """Initialize fastapi-apcore with a FastAPI application.

        Performs route scanning, auto-discovery, and optionally starts
        the embedded MCP server.  Should be called during application
        startup (e.g., in a lifespan context manager).

        Args:
            app: The FastAPI application instance.
            scan: Whether to auto-scan FastAPI routes and register them
                as apcore modules.  Defaults to True.
            scan_source: Scanner backend to use ('openapi' or 'native').
            simplify_ids: Use simplified module IDs (function names only).
            include: Regex pattern — only register matching module IDs.
            exclude: Regex pattern — skip matching module IDs.
        """
        from fastapi_apcore.engine.config import get_apcore_settings
        from fastapi_apcore.engine.registry import get_extensions, get_registry

        settings = get_apcore_settings()
        registry = get_registry()

        # 1. Auto-discover modules from YAML bindings / module_packages
        if settings.auto_discover:
            extensions = get_extensions()
            discoverer = extensions.get("discoverer")
            if discoverer is not None:
                discovered = discoverer.discover([settings.module_dir])
                for entry in discovered:
                    try:
                        registry.register(entry["module_id"], entry["module"])
                    except Exception:
                        logger.warning(
                            "Failed to register %s",
                            entry["module_id"],
                            exc_info=True,
                        )
                logger.info("Auto-discovered %d modules", len(discovered))

        # 2. Scan FastAPI routes and register as apcore modules
        if scan:
            from fastapi_apcore.output import get_writer

            scanned = self.scan(app, source=scan_source, simplify_ids=simplify_ids, include=include, exclude=exclude)
            # Apply external governance policy (marks requires_approval /
            # destructive) before registration so approval gating reflects the
            # operator's decision — without modifying the target app's source.
            effective_policy = policy_path or getattr(settings, "policy_path", None)
            if scanned and effective_policy:
                from fastapi_apcore.governance import apply_policy, load_policy

                scanned = apply_policy(scanned, load_policy(effective_policy))
            if scanned:
                writer = get_writer(None)  # RegistryWriter
                writer.write(scanned, registry)
                logger.info("Scanned and registered %d FastAPI routes", len(scanned))

        # 3. Hot-reload (OS file-watch auto-reload was retired in APCore 0.35)
        if settings.hot_reload:
            logger.warning(
                "APCORE_HOT_RELOAD is not supported by APCore 0.35: OS file-watch auto-reload "
                "was retired. Use apcore_kit.runtime.ManagedReloader with an explicit candidate "
                "loader for tested reloads."
            )

        # 4. Start embedded server if configured
        if settings.embedded_server:
            from fastapi_apcore.engine.registry import start_embedded_server

            start_embedded_server()

    # ------------------------------------------------------------------
    # Properties -- lazy access to singletons
    # ------------------------------------------------------------------

    @property
    def registry(self) -> Any:
        """The apcore Registry singleton."""
        from fastapi_apcore.engine.registry import get_registry

        return get_registry()

    @property
    def executor(self) -> Any:
        """The apcore Executor singleton (with extensions applied)."""
        from fastapi_apcore.engine.registry import get_executor

        return get_executor()

    @property
    def extensions(self) -> Any:
        """The explicit extension assembly (discoverer, validator, ACL, authorizer)."""
        from fastapi_apcore.engine.registry import get_extensions

        return get_extensions()

    @property
    def extension_manager(self) -> Any:
        """Deprecated alias for :attr:`extensions` (ExtensionManager was removed in APCore 0.35)."""
        return self.extensions

    @property
    def context_factory(self) -> Any:
        """The ContextFactory singleton."""
        from fastapi_apcore.engine.registry import get_context_factory

        return get_context_factory()

    @property
    def metrics_collector(self) -> Any | None:
        """The MetricsCollector singleton, or None if disabled."""
        from fastapi_apcore.engine.registry import get_metrics_collector

        return get_metrics_collector()

    @property
    def task_manager(self) -> Any:
        """The AsyncTaskManager singleton."""
        from fastapi_apcore.engine.tasks import get_task_manager

        return get_task_manager()

    @property
    def settings(self) -> Any:
        """The validated ApcoreSettings dataclass."""
        from fastapi_apcore.engine.config import get_apcore_settings

        return get_apcore_settings()

    # ------------------------------------------------------------------
    # Context helpers
    # ------------------------------------------------------------------

    def _resolve_context(
        self,
        request: Any = None,
        context: Any = None,
    ) -> Any:
        """Build an apcore Context from a FastAPI request or explicit context."""
        if context is not None:
            return context
        if request is not None:
            return self.context_factory.create_context(request)
        return None

    # ------------------------------------------------------------------
    # Module execution
    # ------------------------------------------------------------------

    def call(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        request: Any = None,
        context: Any = None,
    ) -> dict[str, Any]:
        """Execute a module synchronously."""
        ctx = self._resolve_context(request, context)
        return self.executor.call(module_id, inputs or {}, context=ctx)

    async def call_async(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        request: Any = None,
        context: Any = None,
    ) -> dict[str, Any]:
        """Execute a module asynchronously."""
        ctx = self._resolve_context(request, context)
        return await self.executor.call_async(module_id, inputs or {}, context=ctx)

    async def stream(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        request: Any = None,
        context: Any = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream a module's output asynchronously."""
        ctx = self._resolve_context(request, context)
        async for chunk in self.executor.stream(module_id, inputs or {}, context=ctx):
            yield chunk

    def cancellable_call(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        request: Any = None,
        context: Any = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Execute a module with cooperative cancellation."""
        from fastapi_apcore.engine.shortcuts import cancellable_call

        return cancellable_call(
            module_id,
            inputs,
            request=request,
            context=context,
            timeout=timeout,
        )

    async def cancellable_call_async(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        request: Any = None,
        context: Any = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Execute a module asynchronously with cooperative cancellation."""
        from fastapi_apcore.engine.shortcuts import cancellable_call_async

        return await cancellable_call_async(
            module_id,
            inputs,
            request=request,
            context=context,
            timeout=timeout,
        )

    # ------------------------------------------------------------------
    # Module registration
    # ------------------------------------------------------------------

    def module(
        self,
        id: str | None = None,
        description: str | None = None,
        tags: list[str] | None = None,
        version: str = "1.0.0",
        **kwargs: Any,
    ) -> Callable:
        """Decorator to register a function as an apcore module."""
        from apcore_kit.core.decorator import module as apcore_module

        def decorator(func: Callable) -> Callable:
            inner = apcore_module(
                id=id,
                description=description,
                tags=tags,
                version=version,
                registry=self.registry,
                **kwargs,
            )
            return inner(func)

        return decorator

    def register(self, module_id: str, module_obj: Any) -> None:
        """Register a module object directly."""
        self.registry.register(module_id, module_obj)

    def list_modules(
        self,
        tags: list[str] | None = None,
        prefix: str | None = None,
    ) -> list[str]:
        """List registered module IDs, optionally filtered."""
        return self.registry.list(tags=tags, prefix=prefix)

    def describe(self, module_id: str) -> str:
        """Get a module's description."""
        return self.registry.describe(module_id)

    # ------------------------------------------------------------------
    # Task management
    # ------------------------------------------------------------------

    async def submit_task(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        context: Any = None,
    ) -> str:
        """Submit an async task."""
        return await self.task_manager.submit(module_id, inputs or {}, context=context)

    def get_task_status(self, task_id: str) -> Any:
        """Query task status."""
        return self.task_manager.get_status(task_id)

    async def cancel_task(self, task_id: str) -> bool:
        """Cancel a running task."""
        return await self.task_manager.cancel(task_id)

    # ------------------------------------------------------------------
    # Scanning
    # ------------------------------------------------------------------

    def scan(
        self,
        app: FastAPI,
        source: str = "openapi",
        *,
        simplify_ids: bool = False,
        include: str | None = None,
        exclude: str | None = None,
    ) -> list[Any]:
        """Scan FastAPI endpoints and return ScannedModule instances."""
        from fastapi_apcore.scanners import get_scanner

        scanner = get_scanner(source, simplify_ids=simplify_ids)
        return scanner.scan(app, include=include, exclude=exclude)

    # ------------------------------------------------------------------
    # MCP serving
    # ------------------------------------------------------------------

    def serve(
        self,
        *,
        transport: str | None = None,
        host: str | None = None,
        port: int | None = None,
        name: str | None = None,
        explorer: bool | None = None,
        explorer_prefix: str | None = None,
        allow_execute: bool | None = None,
        **kwargs: Any,
    ) -> None:
        """Start an MCP server with registered modules."""
        try:
            from apcore_kit.mcp import serve
        except ImportError:
            raise ImportError(
                "apcore-kit[mcp] is required for serve(). " "Install with: pip install fastapi-apcore[mcp]"
            ) from None

        s = self.settings
        resolved_transport = transport or s.serve_transport
        authenticator = kwargs.get("authenticator")
        if authenticator is None and s.jwt_secret is not None:
            from fastapi_apcore.engine.registry import build_jwt_authenticator

            authenticator = build_jwt_authenticator(s)
            if authenticator is not None:
                kwargs["authenticator"] = authenticator
        if resolved_transport in ("streamable-http", "sse"):
            from fastapi_apcore.engine.registry import compile_network_entry

            approval_handler = kwargs.get("approval_handler")
            entry = compile_network_entry(
                self.registry,
                authenticator=authenticator,
                approval_handler=approval_handler,
            )
            backend: Any = entry
        else:
            backend = self.executor
        serve(
            backend,
            transport=resolved_transport,
            host=host or s.serve_host,
            port=port if port is not None else s.serve_port,
            name=name or s.server_name,
            explorer=explorer if explorer is not None else s.explorer_enabled,
            explorer_prefix=(explorer_prefix if explorer_prefix is not None else s.explorer_prefix),
            allow_execute=(allow_execute if allow_execute is not None else s.explorer_allow_execute),
            **kwargs,
        )

    @staticmethod
    def _apply_convention_modules(commands_dir: str, registry: Any) -> None:
        """Scan a commands directory and register convention modules into registry (§5.14).

        Args:
            commands_dir: Path to a directory of plain Python function files.
                Must be a trusted, developer-controlled path — files are imported
                and executed during scanning.
            registry: The apcore Registry to register discovered modules into.
        """
        try:
            from apcore_kit.toolkit import ConventionScanner, RegistryWriter

            conv_modules = ConventionScanner().scan(commands_dir)
            if conv_modules:
                RegistryWriter().write(conv_modules, registry)
                logger.info(
                    "Convention scanner: registered %d modules from %s",
                    len(conv_modules),
                    commands_dir,
                )
        except ImportError:
            logger.warning("apcore-kit toolkit not installed — convention module scanning unavailable")
        except Exception as e:
            logger.warning("Convention module scanning failed: %s", e)

    def create_mcp_server(
        self,
        app: FastAPI | None = None,
        *,
        extensions_dir: str | None = None,
        scan: bool = True,
        scan_source: str = "openapi",
        simplify_ids: bool = False,
        include: str | None = None,
        exclude: str | None = None,
        binding_path: str | None = None,
        commands_dir: str | None = None,
        **serve_kwargs: Any,
    ) -> None:
        """Scan routes or discover modules, then start an MCP server.

        Supports two modes:

        **Full scan** (default): scan all FastAPI routes and expose as MCP tools::

            apcore.create_mcp_server(app, transport="streamable-http", port=9090)

        **Custom modules**: discover from a specific directory only::

            apcore.create_mcp_server(
                extensions_dir="./mcp/modules",
                scan=False,
                transport="streamable-http",
                port=9090,
                authenticator=my_authenticator,
            )

        Args:
            app: FastAPI application instance (required when ``scan=True``).
            extensions_dir: Directory containing hand-written apcore modules.
                When set, modules are auto-discovered from this directory.
            scan: Whether to scan FastAPI routes. Defaults to True.
                Set to False when using ``extensions_dir`` for custom modules.
            scan_source: Scanner backend ('openapi' or 'native').
            simplify_ids: Use simplified module IDs (function names only).
            include: Regex pattern — only include matching module IDs.
            exclude: Regex pattern — skip matching module IDs.
            binding_path: Path to a ``.binding.yaml`` file or directory of
                binding files. When provided, ``DisplayResolver`` applies
                the ``display`` overlay (alias, description, guidance) to
                scanned modules before they are registered (§5.13).
            commands_dir: Path to a directory of plain Python function files.
                When set, ``ConventionScanner`` from ``apcore-kit`` scans
                for public functions and registers them as additional modules
                alongside the scanned API routes (§5.14). Must be a trusted,
                developer-controlled path — files are imported and executed.
            **serve_kwargs: Passed directly to ``apcore_kit.mcp.serve()``.
                Common options: ``transport``, ``host``, ``port``, ``name``,
                ``authenticator``, ``require_auth``, ``approval_handler``,
                ``explorer``, ``allow_execute``, ``output_formatter``.
        """
        try:
            from apcore_kit.mcp import serve as mcp_serve
        except ImportError:
            raise ImportError(
                "apcore-kit[mcp] is required for create_mcp_server(). "
                "Install with: pip install fastapi-apcore[mcp]"
            ) from None

        from apcore_kit.core import Executor, Registry

        from fastapi_apcore.engine.registry import build_jwt_authenticator

        if simplify_ids:
            warnings.warn(
                "simplify_ids=True is deprecated. Use binding_path with display.mcp.alias "
                "in binding.yaml instead (§5.13 of the apcore PROTOCOL_SPEC).",
                DeprecationWarning,
                stacklevel=2,
            )

        registry = Registry()

        # Discover modules from extensions_dir (explicit toolkit discovery)
        if extensions_dir:
            from apcore_kit.toolkit import DefaultDiscoverer

            count = DefaultDiscoverer([extensions_dir]).register_into(registry)
            logger.info("Discovered %d module(s) from %s", count, extensions_dir)

        # Scan FastAPI routes
        if scan:
            if app is None:
                raise ValueError("app is required when scan=True")
            from fastapi_apcore.output import get_writer
            from fastapi_apcore.scanners import get_scanner

            scanner = get_scanner(scan_source, simplify_ids=simplify_ids)
            scanned = scanner.scan(app, include=include, exclude=exclude)
            if scanned:
                if binding_path is not None:
                    from apcore_kit.toolkit.display import DisplayResolver

                    scanned = DisplayResolver().resolve(scanned, binding_path=binding_path)
                writer = get_writer(None)  # FastAPIRegistryWriter
                writer.write(scanned, registry)
                logger.info("Scanned and registered %d routes as MCP tools", len(scanned))

        # Convention module discovery (§5.14)
        if commands_dir is not None:
            self._apply_convention_modules(commands_dir, registry)

        if not scan and not extensions_dir and not commands_dir:
            logger.warning(
                "create_mcp_server called with scan=False and no extensions_dir — "
                "MCP server will have no tools registered"
            )

        # Resolve serve defaults from settings
        s = self.settings
        serve_defaults: dict[str, Any] = {
            "transport": s.serve_transport,
            "host": s.serve_host,
            "port": s.serve_port,
            "name": s.server_name,
            "explorer": s.explorer_enabled,
            "explorer_prefix": s.explorer_prefix,
            "allow_execute": s.explorer_allow_execute,
        }
        # User kwargs override defaults
        for key, default in serve_defaults.items():
            serve_kwargs.setdefault(key, default)

        approval_handler = serve_kwargs.pop("approval_handler", None)
        governance = serve_kwargs.pop("governance", None)
        acl = serve_kwargs.pop("acl", None)

        executor_kwargs: dict[str, Any] = {}
        if approval_handler is not None:
            executor_kwargs["approval_handler"] = approval_handler

        authorizer = None
        audit_sink = None
        if governance is not None:
            authorizer = getattr(governance, "authorizer", None)
            audit_sink = getattr(governance, "audit_sink", None)
        elif acl is not None:
            from apcore_kit.config import ACL, ACLAuthorizer

            if isinstance(acl, (str, Path)):
                acl = ACL.load(str(acl))
            authorizer = ACLAuthorizer(acl)

        transport = serve_kwargs.get("transport", "stdio")
        if transport in ("streamable-http", "sse"):
            authenticator = serve_kwargs.get("authenticator")
            if authenticator is None:
                authenticator = build_jwt_authenticator(s)
                if authenticator is not None:
                    serve_kwargs["authenticator"] = authenticator
            if authorizer is None and s.acl_path is not None:
                from fastapi_apcore.engine.registry import get_extensions

                extensions = get_extensions()
                authorizer = getattr(extensions, "authorizer", None)
            from fastapi_apcore.engine.registry import compile_network_entry_for

            bound_entry = compile_network_entry_for(
                registry,
                authorizer=authorizer,
                audit_sink=audit_sink,
                authenticator=authenticator,
                approval_handler=approval_handler,
            )
            logger.info(
                "Starting MCP server on %s:%s",
                serve_kwargs.get("host"),
                serve_kwargs.get("port"),
            )
            mcp_serve(bound_entry, **serve_kwargs)
            return

        if authorizer is not None:
            executor_kwargs["authorizer"] = authorizer
            if audit_sink is not None:
                executor_kwargs["audit_sink"] = audit_sink
                executor_kwargs["audit_disabled"] = False
            else:
                executor_kwargs["audit_disabled"] = True
            executor_kwargs["local_zero_config"] = False
        else:
            executor_kwargs["local_zero_config"] = True
            executor_kwargs["audit_disabled"] = True

        executor = Executor(registry, **executor_kwargs)

        logger.info(
            "Starting MCP server on %s:%s",
            serve_kwargs.get("host"),
            serve_kwargs.get("port"),
        )
        mcp_serve(executor, **serve_kwargs)

    # ------------------------------------------------------------------
    # CLI generation
    # ------------------------------------------------------------------

    def create_cli(
        self,
        app: FastAPI,
        *,
        prog_name: str = "apcore-cli",
        base_url: str = "http://localhost:8000",
        auth_header_factory: Callable[[], dict[str, str]] | None = None,
        timeout: float = 60.0,
        simplify_ids: bool = False,
        scan_source: str = "openapi",
        include: str | None = None,
        exclude: str | None = None,
        binding_path: str | None = None,
        commands_dir: str | None = None,
        help_text_max_length: int = 1000,
        max_content_width: int | None = None,
        docs_url: str | None = None,
        verbose_help: bool = False,
        validate_proxy: bool = True,
    ) -> Any:
        """Create an apcore_kit.cli Click group with all API routes as commands.

        Scans FastAPI routes, registers them as HTTP proxy modules, and
        returns a Click group ready to be invoked. Each CLI command
        forwards requests to the running REST API.

        Args:
            app: The FastAPI application instance.
            prog_name: CLI program name shown in help text.
            base_url: Base URL of the running API server.
            auth_header_factory: Optional callable returning auth headers
                (e.g. ``{"Authorization": "Bearer xxx"}``).
            timeout: HTTP request timeout in seconds.
            simplify_ids: Use simplified module IDs (function names only).
            scan_source: Scanner backend ('openapi' or 'native').
            include: Regex pattern — only include matching module IDs.
            exclude: Regex pattern — skip matching module IDs.
            binding_path: Path to a ``.binding.yaml`` file or directory of
                binding files. When provided, ``DisplayResolver`` applies
                the ``display`` overlay (alias, description, guidance) to
                scanned modules before CLI commands are built (§5.13).
            commands_dir: Path to a directory of plain Python function files.
                When set, ``ConventionScanner`` from ``apcore-kit`` scans
                for public functions and registers them as additional modules
                alongside the scanned API routes (§5.14). Must be a trusted,
                developer-controlled path — files are imported and executed.
            help_text_max_length: Max characters for CLI help text per
                command. Defaults to 1000.
            max_content_width: Maximum width for CLI help output. When set,
                overrides Click's default (terminal width, max 80). Useful
                when command names are long and truncate descriptions.
            docs_url: Base URL for online documentation (e.g.
                ``"https://docs.example.com/cli"``). When set, the URL is
                embedded in ``--help`` output and man pages generated via
                ``--help --man``.
            verbose_help: When ``True``, show built-in apcore options
                (``--input``, ``--yes``, ``--large-input``, ``--format``) in
                ``--help`` output. Defaults to ``False`` (hidden). Users can
                also toggle this at runtime with the ``--verbose`` flag.
            validate_proxy: When ``True`` (default) and ``scan_source="openapi"``,
                resolve inherited OpenAPI parameters through apcore-kit's
                effective-parameter scanner and refuse to register operations
                that cannot be forwarded losslessly (for example a query
                parameter on a JSON-body method). Set ``False`` to keep the
                legacy best-effort proxy. Native scanning skips this check
                because it has no OpenAPI document to resolve against.

        Returns:
            A Click Group that can be invoked with ``cli(standalone_mode=True)``.

        Example::

            from fastapi_apcore import FastAPIApcore
            from myapp.main import app

            apcore = FastAPIApcore()
            cli = apcore.create_cli(
                app,
                prog_name="myapp-cli",
                base_url="http://localhost:8000",
                docs_url="https://docs.example.com/cli",
            )
            cli(standalone_mode=True)
        """
        try:
            import click
            from apcore_kit.cli.cli import GroupedModuleGroup, set_docs_url, set_verbose_help
            from apcore_kit.cli.discovery import register_discovery_commands
            from apcore_kit.cli.shell import configure_man_help, register_completion_command
        except ImportError:
            raise ImportError(
                "apcore-kit[cli] is required for create_cli(). " "Install with: pip install fastapi-apcore[cli]"
            ) from None

        from apcore_kit.core import Executor, Registry
        from apcore_kit.toolkit.output.http_proxy_writer import HTTPProxyRegistryWriter
        from fastapi_apcore.scanners import get_scanner

        # Apply apcore-kit CLI module-level settings before commands are built.
        # Pre-parse sys.argv so --verbose also takes effect when passed alongside
        # --help (Click processes --help before the group callback fires).
        # Note: set_verbose_help / set_docs_url mutate apcore_kit.cli module-level
        # globals — each create_cli() call resets them to the supplied values.
        # This is intentional: the last CLI created wins, matching
        # apcore_kit.cli.create_cli() behaviour.
        effective_verbose = verbose_help or "--verbose" in sys.argv[1:]
        set_verbose_help(effective_verbose)
        set_docs_url(docs_url)  # Always set (None clears stale value from a prior call)

        if simplify_ids:
            warnings.warn(
                "simplify_ids=True is deprecated. Use binding_path with display.cli.alias "
                "in binding.yaml instead (§5.13 of the apcore PROTOCOL_SPEC).",
                DeprecationWarning,
                stacklevel=2,
            )

        # 1. Scan routes
        scanner = get_scanner(scan_source, simplify_ids=simplify_ids)
        modules = scanner.scan(app, include=include, exclude=exclude)
        logger.info("Scanned %d API routes", len(modules))

        # 1b. Apply display overlay from binding.yaml (§5.13)
        if binding_path is not None:
            from apcore_kit.toolkit.display import DisplayResolver

            modules = DisplayResolver().resolve(modules, binding_path=binding_path)

        # 1c. Resolve effective OpenAPI inputs and reject operations the HTTP
        # proxy cannot forward losslessly. The writer switches to effective
        # forwarding only when ``proxy_inputs`` metadata is present.
        if validate_proxy and scan_source == "openapi" and modules:
            from apcore_kit.toolkit import validate_effective_proxy_modules

            from fastapi_apcore.scanners.openapi import apply_effective_proxy_inputs

            spec = app.openapi()
            if not isinstance(spec, dict):
                logger.warning(
                    "create_cli: app.openapi() did not return an OpenAPI document; "
                    "skipping proxy preflight"
                )
            else:
                modules = apply_effective_proxy_inputs(modules, spec)
                try:
                    validate_effective_proxy_modules(modules)
                except ValueError as exc:
                    raise ValueError(f"create_cli() proxy preflight failed: {exc}") from exc

        # 2. Register as HTTP proxy modules
        registry = Registry()
        writer = HTTPProxyRegistryWriter(
            base_url=base_url,
            auth_header_factory=auth_header_factory,
            timeout=timeout,
        )
        results = writer.write(modules, registry)

        registered = sum(1 for r in results if r.verified)
        skipped = sum(1 for r in results if not r.verified)
        if skipped:
            logger.info("Registered %d modules (%d skipped)", registered, skipped)
        else:
            logger.info("Registered %d modules", registered)

        # 2b. Convention module discovery (§5.14)
        if commands_dir is not None:
            self._apply_convention_modules(commands_dir, registry)

        executor = Executor(registry, local_zero_config=True, audit_disabled=True)

        # 3. Build Click group
        ctx_settings: dict[str, Any] = {}
        if max_content_width is not None:
            ctx_settings["max_content_width"] = max_content_width

        effective_width = max_content_width
        _cli_description = (
            f"{prog_name} — CLI for {app.title or 'FastAPI'} API.\n\n"
            "Tips:\n"
            f"  {prog_name} --help --verbose   Show all options including built-in apcore flags\n"
            f"  {prog_name} --help --man        Generate a full roff man page for all commands\n"
            f"  {prog_name} list                List all available commands\n"
            f"  {prog_name} describe MODULE_ID  Show schema and annotations for a command"
        )

        @click.group(
            cls=GroupedModuleGroup,
            registry=registry,
            executor=executor,
            help_text_max_length=help_text_max_length,
            name=prog_name,
            help=_cli_description,
            context_settings=ctx_settings,
        )
        @click.version_option(
            version=app.version or "0.0.0",
            prog_name=prog_name,
        )
        @click.option(
            "--log-level",
            default=None,
            type=click.Choice(
                ["DEBUG", "INFO", "WARNING", "ERROR"],
                case_sensitive=False,
            ),
            help="Log verbosity.",
        )
        @click.option(
            "--verbose",
            "verbose_flag",
            is_flag=True,
            default=False,
            is_eager=True,  # Process before non-eager params so subcommand --help sees it
            help="Show all options in help output (including built-in apcore options).",
        )
        def cli(log_level: str | None = None, verbose_flag: bool = False) -> None:
            if log_level is not None:
                level = getattr(logging, log_level.upper(), logging.WARNING)
                logging.getLogger().setLevel(level)
            if verbose_flag:
                set_verbose_help(True)

        register_discovery_commands(cli, registry)
        register_completion_command(cli, prog_name=prog_name)

        # Enable --help --man to generate a full roff man page covering all commands.
        configure_man_help(
            cli,
            prog_name=prog_name,
            version=app.version or "0.0.0",
            description=_cli_description,
            docs_url=docs_url,
        )

        # Override format_commands to use effective_width so descriptions
        # are not truncated when the terminal is narrower than the content.
        if effective_width is not None:
            _original_format_commands = cli.format_commands

            def _wide_format_commands(ctx: Any, formatter: Any) -> None:
                original_width = formatter.width
                formatter.width = max(formatter.width, effective_width)
                _original_format_commands(ctx, formatter)
                formatter.width = original_width

            cli.format_commands = _wide_format_commands  # type: ignore[method-assign]

        return cli

    def to_openai_tools(
        self,
        *,
        tags: list[str] | None = None,
        prefix: str | None = None,
        embed_annotations: bool = False,
        strict: bool = False,
    ) -> list[dict[str, Any]]:
        """Export modules as OpenAI-compatible tool definitions."""
        try:
            from apcore_kit.mcp import to_openai_tools
        except ImportError:
            raise ImportError(
                "apcore-kit[mcp] is required for to_openai_tools(). "
                "Install with: pip install fastapi-apcore[mcp]"
            ) from None

        return to_openai_tools(
            self.registry,
            tags=tags,
            prefix=prefix,
            embed_annotations=embed_annotations,
            strict=strict,
        )

    # ------------------------------------------------------------------
    # MCP helpers
    # ------------------------------------------------------------------

    @staticmethod
    async def report_progress(
        context: Any,
        progress: float,
        total: float | None = None,
        message: str | None = None,
    ) -> None:
        """Report execution progress to an MCP client."""
        from fastapi_apcore.engine.shortcuts import report_progress

        await report_progress(context, progress, total=total, message=message)

    @staticmethod
    async def elicit(
        context: Any,
        message: str,
        requested_schema: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Ask the MCP client for user input via elicitation."""
        from fastapi_apcore.engine.shortcuts import elicit

        return await elicit(context, message, requested_schema=requested_schema)

    # ------------------------------------------------------------------
    # Singleton access
    # ------------------------------------------------------------------

    @classmethod
    def get_instance(cls) -> FastAPIApcore:
        """Return the process-wide singleton FastAPIApcore instance."""
        global _instance
        if _instance is None:
            with _instance_lock:
                if _instance is None:
                    _instance = cls()
        return _instance

    @classmethod
    def _reset_instance(cls) -> None:
        """Reset the singleton. For testing only."""
        global _instance
        with _instance_lock:
            _instance = None
