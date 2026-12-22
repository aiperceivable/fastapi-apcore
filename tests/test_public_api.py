"""Tests for public API exports."""

from __future__ import annotations


class TestPublicAPI:
    def test_version(self) -> None:
        import fastapi_apcore

        assert isinstance(fastapi_apcore.__version__, str)
        assert len(fastapi_apcore.__version__) > 0

    def test_fastapi_apcore_exported(self) -> None:
        from fastapi_apcore import FastAPIApcore

        assert FastAPIApcore is not None

    def test_settings_exported(self) -> None:
        from fastapi_apcore import ApcoreSettings, get_apcore_settings

        assert ApcoreSettings is not None
        assert callable(get_apcore_settings)

    def test_context_factory_exported(self) -> None:
        from fastapi_apcore import FastAPIContextFactory

        assert FastAPIContextFactory is not None

    def test_scanner_exports(self) -> None:
        from fastapi_apcore import BaseScanner, ScannedModule, get_scanner

        assert BaseScanner is not None
        assert ScannedModule is not None
        assert callable(get_scanner)

    def test_apcore_re_exports(self) -> None:
        from fastapi_apcore import (
            ACL,
            ACLAuthorizer,
            ApprovalHandler,
            CancelToken,
            Config,
            Context,
            EventEmitter,
            ExecutionCancelledError,
            Executor,
            FunctionModule,
            Identity,
            InMemoryApprovalHandler,
            ModuleAnnotations,
            ModuleDisabledError,
            ModuleError,
            ModuleExample,
            ModuleNotFoundError,
            PreflightResult,
            Registry,
        )

        # All should be importable
        assert all(
            [
                ACL,
                ACLAuthorizer,
                ApprovalHandler,
                CancelToken,
                Config,
                Context,
                EventEmitter,
                ExecutionCancelledError,
                Executor,
                FunctionModule,
                Identity,
                InMemoryApprovalHandler,
                ModuleAnnotations,
                ModuleDisabledError,
                ModuleError,
                ModuleExample,
                ModuleNotFoundError,
                PreflightResult,
                Registry,
            ]
        )

    def test_re_exports_use_kit_identities(self) -> None:
        import fastapi_apcore
        from apcore_kit import config as kit_config
        from apcore_kit import core as kit_core
        from apcore_kit import runtime as kit_runtime

        assert fastapi_apcore.ACL is kit_config.ACL
        assert fastapi_apcore.Config is kit_config.Config
        assert fastapi_apcore.Executor is kit_core.Executor
        assert fastapi_apcore.Registry is kit_core.Registry
        assert fastapi_apcore.EventEmitter is kit_runtime.EventEmitter
        from apcore_kit.core.decorator import module as kit_module

        assert fastapi_apcore.module is kit_module

    def test_removed_symbols_are_not_re_exported(self) -> None:
        import fastapi_apcore

        for name in ("Middleware", "AutoApproveHandler", "AlwaysDenyHandler"):
            assert not hasattr(fastapi_apcore, name)

    def test_module_decorator_exported(self) -> None:
        from fastapi_apcore import module

        assert callable(module)

    def test_http_proxy_writer_lazy_export(self) -> None:
        from fastapi_apcore import HTTPProxyRegistryWriter

        assert HTTPProxyRegistryWriter is not None

    def test_lazy_getattr_unknown_raises(self) -> None:
        import pytest

        import fastapi_apcore

        with pytest.raises(AttributeError):
            _ = fastapi_apcore.NoSuchThing  # type: ignore[attr-defined]
