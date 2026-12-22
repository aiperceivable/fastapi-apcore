"""Tests for fastapi_apcore.extensions — Extension adapter layer."""

from __future__ import annotations

import os
from types import SimpleNamespace
from unittest import mock

from apcore_kit.core.registry import MAX_MODULE_ID_LENGTH, RESERVED_WORDS
from fastapi_apcore.engine.config import ApcoreSettings, get_apcore_settings
from fastapi_apcore.engine.extensions import (
    ExtensionSetup,
    FastAPIDiscoverer,
    FastAPIModuleValidator,
    _import_and_instantiate,
    setup_extensions,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _clean_env():
    """Return a copy of os.environ with all APCORE_ keys removed."""
    return {k: v for k, v in os.environ.items() if not k.startswith("APCORE_")}


def _default_settings(**overrides) -> ApcoreSettings:
    """Create an ApcoreSettings with defaults and optional overrides."""
    with mock.patch.dict(os.environ, _clean_env(), clear=True):
        s = get_apcore_settings()
    if overrides:
        # Frozen dataclass: rebuild with overrides
        import dataclasses

        return dataclasses.replace(s, **overrides)
    return s


def _make_module(module_id: str = "test.module") -> SimpleNamespace:
    """Create a minimal mock module object."""
    return SimpleNamespace(module_id=module_id)


# ---------------------------------------------------------------------------
# FastAPIModuleValidator
# ---------------------------------------------------------------------------


class TestFastAPIModuleValidator:
    """Tests for FastAPIModuleValidator."""

    def test_validator_valid_module(self):
        validator = FastAPIModuleValidator()
        mod = _make_module("my_app.greet")
        errors = validator.validate(mod)
        assert errors == []

    def test_validator_no_module_id(self):
        validator = FastAPIModuleValidator()
        mod = SimpleNamespace()  # no module_id attribute
        errors = validator.validate(mod)
        assert len(errors) == 1
        assert "no module_id" in errors[0]

    def test_validator_reserved_word(self):
        validator = FastAPIModuleValidator()
        # Pick the first reserved word for a deterministic test
        reserved = sorted(RESERVED_WORDS)[0]
        mod = _make_module(f"my_app.{reserved}")
        errors = validator.validate(mod)
        assert any("reserved word" in e for e in errors)
        assert any(reserved in e for e in errors)

    def test_validator_too_long(self):
        validator = FastAPIModuleValidator()
        long_id = "x" * (MAX_MODULE_ID_LENGTH + 1)
        mod = _make_module(long_id)
        errors = validator.validate(mod)
        assert any("exceeds max length" in e for e in errors)

    def test_validator_extra_validators(self):
        """Extra validators are called and their errors are aggregated."""

        class CustomValidator:
            def validate(self, module):
                return [f"custom error for {module.module_id}"]

        validator = FastAPIModuleValidator(extra_validators=[CustomValidator()])
        mod = _make_module("my_app.greet")
        errors = validator.validate(mod)
        assert len(errors) == 1
        assert "custom error" in errors[0]

    def test_validator_extra_validator_exception(self):
        """Extra validator that raises is handled gracefully."""

        class BrokenValidator:
            def validate(self, module):
                raise RuntimeError("boom")

        validator = FastAPIModuleValidator(extra_validators=[BrokenValidator()])
        mod = _make_module("my_app.greet")
        # Should not raise; the broken validator is skipped
        errors = validator.validate(mod)
        assert errors == []


# ---------------------------------------------------------------------------
# FastAPIDiscoverer
# ---------------------------------------------------------------------------


class TestFastAPIDiscoverer:
    """Tests for FastAPIDiscoverer."""

    def test_discoverer_no_dir(self, tmp_path):
        """Non-existent module dir skips bindings gracefully."""
        settings = _default_settings(module_dir=str(tmp_path / "does_not_exist"))
        discoverer = FastAPIDiscoverer(settings)
        result = discoverer.discover([])
        # No bindings found, no crash
        assert isinstance(result, list)

    def test_discoverer_empty_dir(self, tmp_path):
        """Empty module dir returns no bindings."""
        empty_dir = tmp_path / "modules"
        empty_dir.mkdir()
        settings = _default_settings(module_dir=str(empty_dir))
        discoverer = FastAPIDiscoverer(settings)
        result = discoverer.discover([])
        assert isinstance(result, list)


# ---------------------------------------------------------------------------
# setup_extensions
# ---------------------------------------------------------------------------


class TestSetupExtensions:
    """Tests for setup_extensions."""

    def test_setup_extensions_creates_setup(self):
        settings = _default_settings()
        setup = setup_extensions(settings)
        assert isinstance(setup, ExtensionSetup)

    def test_setup_extensions_registers_discoverer_and_validator(self):
        settings = _default_settings()
        setup = setup_extensions(settings)
        assert isinstance(setup.discoverer, FastAPIDiscoverer)
        assert isinstance(setup.module_validator, FastAPIModuleValidator)
        assert setup.acl is None
        assert setup.authorizer is None

    def test_setup_extensions_wires_acl_authorizer(self, tmp_path):
        from apcore_kit.config import ACLAuthorizer

        acl_file = tmp_path / "acl.yaml"
        acl_file.write_text("default_effect: deny\nrules: []\n")
        settings = _default_settings(acl_path=str(acl_file))
        setup = setup_extensions(settings)
        assert setup.acl is not None
        assert isinstance(setup.authorizer, ACLAuthorizer)


# ---------------------------------------------------------------------------
# _import_and_instantiate
# ---------------------------------------------------------------------------


class TestImportAndInstantiate:
    """Tests for _import_and_instantiate helper."""

    def test_import_and_instantiate_success(self):
        # Use a known stdlib class that takes no arguments
        obj = _import_and_instantiate("collections.OrderedDict")
        assert obj is not None
        from collections import OrderedDict

        assert isinstance(obj, OrderedDict)

    def test_import_and_instantiate_failure(self):
        result = _import_and_instantiate("nonexistent.module.ClassName")
        assert result is None

    def test_import_and_instantiate_bad_class(self):
        result = _import_and_instantiate("collections.NoSuchClass")
        assert result is None


# ---------------------------------------------------------------------------
# FastAPIDiscoverer._adapt_module — rebuild fidelity
# ---------------------------------------------------------------------------


class TestAdaptModuleResources:
    """Rebuilding a flattened module must keep its metadata and resources."""

    def test_resources_survive_pydantic_flattening(self):
        from apcore_kit.core import FunctionModule, ModuleExample
        from pydantic import BaseModel

        class Filters(BaseModel):
            q: str = ""

        def search(filters) -> str:
            return filters.q

        # Set the annotation to the class object so ``typing.get_type_hints``
        # can resolve it despite the nested definition.
        search.__annotations__["filters"] = Filters

        fm = FunctionModule(
            func=search,
            module_id="test.search",
            description="Search",
            documentation="Search docs",
            tags=["search"],
            annotations={"requires_approval": True},
            metadata={"source": "binding"},
            display={"alias": "search"},
            examples=[ModuleExample(title="demo", inputs={"q": "x"})],
            resources={"timeout": 1500},
        )
        adapted = FastAPIDiscoverer._adapt_module(fm, FunctionModule)

        assert adapted is not fm
        assert adapted.resources == {"timeout": 1500}
        assert adapted.documentation == "Search docs"
        assert adapted.annotations is not None
        assert adapted.annotations.requires_approval is True
        assert adapted.metadata == {"source": "binding"}
        assert adapted.display == {"alias": "search"}
        assert adapted.examples == [ModuleExample(title="demo", inputs={"q": "x"})]
