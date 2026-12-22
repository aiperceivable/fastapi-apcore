"""FastAPI integration for the apcore AI-Perceivable Core ecosystem.

Exposes FastAPI routes as apcore modules via automatic scanning,
with full execution, context mapping, and MCP serving support.
"""

from __future__ import annotations

try:
    from importlib.metadata import version as _get_version

    __version__ = _get_version("fastapi-apcore")
except Exception:
    __version__ = "unknown"

from fastapi_apcore.client import FastAPIApcore
from fastapi_apcore.engine.config import ApcoreSettings, get_apcore_settings
from fastapi_apcore.engine.context import FastAPIContextFactory
from fastapi_apcore.scanners import get_scanner
from fastapi_apcore.scanners.base import BaseScanner, ScannedModule

# Re-export apcore core types for convenience (APCore Kit 0.3 / APCore 0.35)
from apcore_kit.config import ACL, ACLAuthorizer, Config
from apcore_kit.core import (
    ACLDeniedError,
    ApprovalHandler,
    CancelToken,
    Context,
    ExecutionCancelledError,
    Executor,
    FunctionModule,
    Identity,
    InMemoryApprovalHandler,
    InvalidInputError,
    ModuleAnnotations,
    ModuleDisabledError,
    ModuleError,
    ModuleExample,
    ModuleNotFoundError,
    PreflightResult,
    Registry,
    SchemaValidationError,
)
from apcore_kit.runtime import (
    ApCoreEvent,
    EventEmitter,
    EventSubscriber,
)

# Convenience re-exports
from apcore_kit.core.decorator import module  # noqa: F401 — @module decorator


def __getattr__(name: str) -> object:
    """Lazy imports for optional-dependency types."""
    if name == "HTTPProxyRegistryWriter":
        from apcore_kit.toolkit.output.http_proxy_writer import HTTPProxyRegistryWriter

        return HTTPProxyRegistryWriter
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    # Main entry point
    "FastAPIApcore",
    # Configuration
    "ApcoreSettings",
    "get_apcore_settings",
    # Context
    "FastAPIContextFactory",
    # Scanners
    "BaseScanner",
    "ScannedModule",
    "get_scanner",
    # apcore re-exports
    "ACL",
    "ACLAuthorizer",
    "Config",
    "Context",
    "Executor",
    "Identity",
    "Registry",
    "ModuleAnnotations",
    "FunctionModule",
    "ModuleExample",
    "ApprovalHandler",
    "InMemoryApprovalHandler",
    "EventEmitter",
    "EventSubscriber",
    "ApCoreEvent",
    "CancelToken",
    "PreflightResult",
    "ExecutionCancelledError",
    "ModuleError",
    "ModuleNotFoundError",
    "ModuleDisabledError",
    "ACLDeniedError",
    "SchemaValidationError",
    "InvalidInputError",
    "module",
    # Output writers (lazy)
    "HTTPProxyRegistryWriter",
]
