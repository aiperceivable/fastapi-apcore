"""Singleton APCore Registry/Executor wiring for FastAPI.

Provides process-level singletons for Registry, extensions, and Executor, all
lazily created on first access. Thread-safe via module-level locks protecting
singleton creation.

APCore 0.35 removed ``ExtensionManager`` and made governance explicit: the
Executor receives its ``Authorizer`` (Kit ``ACLAuthorizer``), approval handler,
audit policy, and Step 11 ``OutcomeObserver`` instances in its constructor.
"""

from __future__ import annotations

import contextlib
import dataclasses
import importlib
import logging
import threading
from typing import Any

from apcore_kit.core import Registry

logger = logging.getLogger("fastapi_apcore")

_registry: Registry | None = None
_lock = threading.Lock()

_extensions: Any = None
_extensions_lock = threading.Lock()

_executor: Any = None
_executor_lock = threading.Lock()

_context_factory: Any = None
_context_factory_lock = threading.Lock()

_metrics_collector: Any = None
_metrics_collector_lock = threading.Lock()

_observability_data: dict[str, Any] | None = None
_observability_lock = threading.Lock()

_embedded_server: Any = None
_embedded_server_lock = threading.Lock()


def get_registry() -> Registry:
    """Return the singleton APCore Registry for this process."""
    global _registry
    if _registry is None:
        with _lock:
            if _registry is None:
                logger.debug("Creating new apcore.Registry instance")
                _registry = Registry()
    return _registry


def get_extensions() -> Any:
    """Return the singleton explicit extension assembly for this process."""
    global _extensions
    if _extensions is None:
        with _extensions_lock:
            if _extensions is None:
                from fastapi_apcore.engine.config import get_apcore_settings
                from fastapi_apcore.engine.extensions import setup_extensions

                settings = get_apcore_settings()
                _extensions = setup_extensions(settings)
                logger.debug("Created extension setup via setup_extensions()")
    return _extensions


def _get_observability_data() -> dict[str, Any]:
    """Return the cached observability assembly (observers + collectors)."""
    global _observability_data
    if _observability_data is None:
        with _observability_lock:
            if _observability_data is None:
                from fastapi_apcore.engine.config import get_apcore_settings
                from fastapi_apcore.engine.observability import setup_observability

                settings = get_apcore_settings()
                data: dict[str, Any] = {}
                setup_observability(settings, data)
                _observability_data = data
    return _observability_data


def get_executor() -> Any:
    """Return the singleton governed APCore Executor for this process."""
    global _executor
    if _executor is None:
        with _executor_lock:
            if _executor is None:
                from apcore_kit.core import Executor

                from fastapi_apcore.engine.config import get_apcore_settings

                settings = get_apcore_settings()
                registry = get_registry()
                extensions = get_extensions()
                if getattr(extensions, "module_validator", None) is not None:
                    registry.set_validator(extensions.module_validator)

                observability = _get_observability_data()
                authorizer = getattr(extensions, "authorizer", None)
                executor_settings = _resolve_executor_settings(settings.executor_config)
                _executor = Executor(
                    registry,
                    authorizer=authorizer,
                    settings=executor_settings,
                    outcome_observers=list(observability.get("outcome_observers", [])),
                    # ApcoreSettings has no audit sink configuration, so audit is
                    # disabled explicitly. A pure local executor (no ACL) also
                    # opts into zero-config local assembly.
                    audit_disabled=True,
                    local_zero_config=authorizer is None,
                )
                logger.debug("Created governed apcore.Executor with explicit wiring")
    return _executor


def _resolve_executor_settings(data: dict[str, Any] | None) -> Any:
    """Create Core ``ExecutorSettings`` from the ``APCORE_EXECUTOR_CONFIG`` dict."""
    if data is None:
        return None
    from apcore_kit.core import ExecutorSettings

    field_names = {field.name for field in dataclasses.fields(ExecutorSettings)}
    known = {key: value for key, value in data.items() if key in field_names}
    unknown = sorted(set(data) - field_names)
    if unknown:
        logger.warning("Ignoring unsupported APCORE_EXECUTOR_CONFIG keys: %s", unknown)
    if not known:
        return None
    return ExecutorSettings(**known)


def build_jwt_authenticator(settings: Any) -> Any | None:
    """Build a JWT authenticator from settings, or None when no secret is set."""
    secret = getattr(settings, "jwt_secret", None)
    if not isinstance(secret, str) or not secret:
        return None
    try:
        from apcore_kit.mcp import JWTAuthenticator
    except ImportError:
        logger.warning("apcore-kit[mcp] required for JWT; ignoring")
        return None
    return JWTAuthenticator(
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
    )


def compile_network_entry(
    registry: Any | None = None,
    *,
    authenticator: Any,
    approval_handler: Any | None = None,
) -> Any:
    """Compile a remote-governance-ready Core BoundEntry for HTTP/SSE MCP.

    APCore Kit 0.3 rejects network MCP serving with a plain Registry/Executor:
    it requires a live Authorized remote BoundEntry, an authenticator, and a
    real fail-closed AuditSink.
    """
    if authenticator is None or not callable(getattr(authenticator, "authenticate", None)):
        raise ValueError(
            "Network MCP transports require JWT authentication "
            "(set APCORE_JWT_SECRET or pass --jwt-secret)."
        )
    extensions = get_extensions()
    if getattr(extensions, "acl", None) is None or getattr(extensions, "authorizer", None) is None:
        raise ValueError(
            "Network MCP transports require an ACL policy "
            "(set APCORE_ACL_PATH to a valid ACL YAML file)."
        )

    from apcore_kit.core import EntrySpec, InMemoryAuditSink
    from apcore_kit.core.entry import compile_bound_entry

    from fastapi_apcore.engine.config import get_apcore_settings

    settings = get_apcore_settings()
    observability = _get_observability_data()
    executor_settings = _resolve_executor_settings(settings.executor_config)
    spec = EntrySpec(
        mode="authorized",
        remote=True,
        audit="required",
    )
    kwargs: dict[str, Any] = {
        "authorizer": extensions.authorizer,
        "audit_sink": InMemoryAuditSink(),
        "identity_source": authenticator,
        "approval_handler": approval_handler,
        "outcome_observers": list(observability.get("outcome_observers", [])),
    }
    if executor_settings is not None:
        kwargs["settings_provider"] = lambda: executor_settings
    return compile_bound_entry(
        registry if registry is not None else get_registry(),
        spec,
        **kwargs,
    )


def compile_network_entry_for(
    registry: Any,
    *,
    authorizer: Any,
    audit_sink: Any,
    authenticator: Any,
    approval_handler: Any | None = None,
    outcome_observers: Any | None = None,
) -> Any:
    """Compile a BoundEntry from explicit authorizer/audit/auth components."""
    if authenticator is None or not callable(getattr(authenticator, "authenticate", None)):
        raise ValueError(
            "Network MCP transports require an authenticator and mandatory authentication."
        )
    if authorizer is None:
        raise ValueError(
            "Network MCP transports require an authorizer (ACL or governance)."
        )
    from apcore_kit.core import EntrySpec, InMemoryAuditSink
    from apcore_kit.core.entry import compile_bound_entry

    spec = EntrySpec(mode="authorized", remote=True, audit="required")
    return compile_bound_entry(
        registry,
        spec,
        authorizer=authorizer,
        audit_sink=audit_sink if audit_sink is not None else InMemoryAuditSink(),
        identity_source=authenticator,
        approval_handler=approval_handler,
        outcome_observers=list(outcome_observers or []),
    )


def get_context_factory() -> Any:
    """Return the singleton ContextFactory for this process."""
    global _context_factory
    if _context_factory is None:
        with _context_factory_lock:
            if _context_factory is None:
                from fastapi_apcore.engine.config import get_apcore_settings

                settings = get_apcore_settings()
                if settings.context_factory is not None:
                    module_path, class_name = settings.context_factory.rsplit(".", 1)
                    mod = importlib.import_module(module_path)
                    cls = getattr(mod, class_name)
                    _context_factory = cls()
                else:
                    from fastapi_apcore.engine.context import FastAPIContextFactory

                    _context_factory = FastAPIContextFactory()
                logger.debug("Created ContextFactory: %s", type(_context_factory).__name__)
    return _context_factory


def get_metrics_collector() -> Any | None:
    """Return the singleton MetricsCollector, or None if disabled."""
    global _metrics_collector
    if _metrics_collector is None:
        with _metrics_collector_lock:
            if _metrics_collector is None:
                _metrics_collector = _get_observability_data().get("metrics_collector")
    return _metrics_collector


def start_embedded_server() -> Any | None:
    """Start the embedded MCP server if configured."""
    global _embedded_server
    if _embedded_server is not None:
        return _embedded_server
    with _embedded_server_lock:
        if _embedded_server is not None:
            return _embedded_server
        from fastapi_apcore.engine.config import get_apcore_settings

        settings = get_apcore_settings()
        if not settings.embedded_server:
            return None
        try:
            from apcore_kit.mcp import MCPServer
        except ImportError:
            logger.warning("apcore-kit[mcp] is not installed; cannot start embedded MCP server")
            return None
        config = settings.embedded_server if isinstance(settings.embedded_server, dict) else {}
        transport = config.get("transport", settings.serve_transport)
        host = config.get("host", settings.serve_host)
        port = config.get("port", settings.serve_port)
        name = config.get("name", settings.server_name)
        version = config.get("version", settings.server_version)
        use_executor = bool(
            settings.middlewares
            or settings.acl_path
            or settings.executor_config
            or settings.observability_logging
            or settings.tracing
            or settings.metrics
        )
        registry_or_executor = get_executor() if use_executor else get_registry()
        kwargs: dict[str, Any] = {
            "transport": transport,
            "host": host,
            "port": port,
            "name": name,
        }
        if version is not None:
            kwargs["version"] = version
        metrics_collector = get_metrics_collector()
        if metrics_collector is not None:
            kwargs["metrics_collector"] = metrics_collector
        if settings.serve_validate_inputs:
            kwargs["validate_inputs"] = settings.serve_validate_inputs
        if settings.serve_tags:
            kwargs["tags"] = settings.serve_tags
        if settings.serve_prefix:
            kwargs["prefix"] = settings.serve_prefix
        authenticator = build_jwt_authenticator(settings)
        if authenticator is not None:
            kwargs["authenticator"] = authenticator
        if transport in ("streamable-http", "sse"):
            if authenticator is None:
                raise ValueError(
                    "Embedded MCP over HTTP/SSE requires JWT authentication "
                    "(set APCORE_JWT_SECRET)."
                )
            registry_or_executor = compile_network_entry(
                get_registry(),
                authenticator=authenticator,
            )
        if settings.output_formatter is not None:
            formatter = _resolve_dotted_callable(settings.output_formatter)
            if formatter is not None:
                kwargs["output_formatter"] = formatter
        server = MCPServer(registry_or_executor, **kwargs)
        server.start()
        _embedded_server = server
        logger.info("Embedded MCP server started (%s on %s:%d)", transport, host, port)
        return _embedded_server


def stop_embedded_server() -> None:
    """Stop the embedded MCP server if running."""
    global _embedded_server
    with _embedded_server_lock:
        if _embedded_server is not None:
            try:
                _embedded_server.stop()
            except Exception:
                logger.warning("Error stopping embedded MCP server", exc_info=True)
            _embedded_server = None


def _resolve_dotted_callable(dotted_path: str) -> Any | None:
    """Resolve a dotted path to a callable, translating legacy formatter paths."""
    try:
        from apcore_kit.toolkit import resolve_formatter_target

        return resolve_formatter_target(dotted_path)
    except (ImportError, AttributeError, ValueError):
        return None


# -- Reset functions (for testing) --


def _reset_registry() -> None:
    global _registry
    with _lock:
        _registry = None
    _reset_extensions()
    _reset_executor()
    _reset_context_factory()
    _reset_metrics_collector()
    _reset_observability()
    _reset_embedded_server()


def _reset_extensions() -> None:
    global _extensions
    with _extensions_lock:
        _extensions = None


def _reset_executor() -> None:
    global _executor
    with _executor_lock:
        _executor = None


def _reset_context_factory() -> None:
    global _context_factory
    with _context_factory_lock:
        _context_factory = None


def _reset_metrics_collector() -> None:
    global _metrics_collector
    with _metrics_collector_lock:
        _metrics_collector = None


def _reset_observability() -> None:
    global _observability_data
    with _observability_lock:
        _observability_data = None


def _reset_embedded_server() -> None:
    global _embedded_server
    with _embedded_server_lock:
        if _embedded_server is not None:
            with contextlib.suppress(Exception):
                _embedded_server.stop()
        _embedded_server = None
