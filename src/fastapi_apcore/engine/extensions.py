"""Extension adapter layer for apcore.

Implements FastAPI-specific discovery and module validation on top of the
APCore Kit toolkit, and provides ``setup_extensions()`` to build the explicit
extension/governance assembly used by the adapter.

APCore 0.35 removed ``ExtensionManager``: governance (authorizer, approval
handler, audit) is wired in the ``Executor`` constructor instead. This module
therefore returns a plain ``ExtensionSetup`` dataclass rather than a mutable
manager.
"""

from __future__ import annotations

import importlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from apcore_kit.core.registry import MAX_MODULE_ID_LENGTH, RESERVED_WORDS

if TYPE_CHECKING:
    from fastapi_apcore.engine.config import ApcoreSettings

logger = logging.getLogger("fastapi_apcore")


class FastAPIDiscoverer:
    """Discovers apcore modules from FastAPI project structure.

    Discovery sources:
    1. YAML binding files from APCORE_MODULE_DIR matching APCORE_BINDING_PATTERN
    2. @module-decorated functions from module_packages
    """

    def __init__(self, settings: ApcoreSettings) -> None:
        self._settings = settings

    def discover(self, roots: list[str]) -> list[dict[str, Any]]:  # noqa: ARG002
        discovered: list[dict[str, Any]] = []
        module_dir = Path(self._settings.module_dir)
        if module_dir.exists() and module_dir.is_dir():
            discovered.extend(self._load_bindings(module_dir))
        discovered.extend(self._scan_module_packages())
        return discovered

    def _load_bindings(self, module_dir: Path) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        try:
            from apcore_kit.core import FunctionModule, Registry
            from apcore_kit.toolkit import BindingLoader

            temp_registry = Registry()
            loader = BindingLoader()
            modules = loader.load_binding_dir(
                str(module_dir),
                temp_registry,
                pattern=self._settings.binding_pattern,
            )
            if modules:
                for fm in modules:
                    fm = self._adapt_module(fm, FunctionModule)
                    results.append({"module_id": fm.module_id, "module": fm})
            logger.info("Discovered %d binding modules from %s", len(results), module_dir)
        except ImportError:
            logger.warning("apcore_kit.toolkit.BindingLoader not available; skipping binding files")
        except Exception:
            logger.exception("Error loading binding files from %s", module_dir)
        return results

    @staticmethod
    def _adapt_module(fm: Any, function_module_cls: type) -> Any:
        """Apply Pydantic flattening to discovered modules."""
        try:
            from apcore_kit.toolkit import flatten_pydantic_params

            func = fm._func
            flattened = flatten_pydantic_params(func)
            if flattened is not func:
                return function_module_cls(
                    func=flattened,
                    module_id=fm.module_id,
                    description=fm.description,
                    documentation=getattr(fm, "documentation", None),
                    tags=fm.tags,
                    version=fm.version,
                    annotations=getattr(fm, "annotations", None),
                    metadata=getattr(fm, "metadata", None),
                    display=getattr(fm, "display", None),
                    examples=getattr(fm, "examples", None),
                    input_schema=fm.input_schema,
                    output_schema=fm.output_schema,
                    # Preserve declared resources (e.g. a per-module timeout).
                    resources=getattr(fm, "resources", None),
                )
        except (ImportError, AttributeError):
            pass
        return fm

    def _scan_module_packages(self) -> list[dict[str, Any]]:
        """Scan configured module packages for @module-decorated functions."""
        results: list[dict[str, Any]] = []
        for pkg_path in self._settings.module_packages:
            try:
                module = importlib.import_module(pkg_path)
                for attr_name in dir(module):
                    obj = getattr(module, attr_name)
                    if callable(obj) and hasattr(obj, "apcore_module"):
                        fm = obj.apcore_module
                        results.append({"module_id": fm.module_id, "module": fm})
            except ImportError:
                continue
            except Exception:
                logger.warning("Error scanning %s", pkg_path, exc_info=True)
        return results


class FastAPIModuleValidator:
    """Validates modules against FastAPI-specific rules.

    Implements the apcore ModuleValidator protocol (attached to the Registry
    with ``registry.set_validator()``).
    """

    def __init__(self, extra_validators: list[Any] | None = None) -> None:
        self._extra = extra_validators or []

    def validate(self, module: Any) -> list[str]:
        errors: list[str] = []
        module_id = getattr(module, "module_id", None)
        if module_id is None:
            errors.append("Module has no module_id attribute")
            return errors
        parts = module_id.split(".")
        for part in parts:
            if part in RESERVED_WORDS:
                errors.append(f"Module ID '{module_id}' contains reserved word '{part}'")
        if len(module_id) > MAX_MODULE_ID_LENGTH:
            errors.append(f"Module ID '{module_id}' exceeds max length " f"({len(module_id)} > {MAX_MODULE_ID_LENGTH})")
        for validator in self._extra:
            try:
                extra_errors = validator.validate(module)
                errors.extend(extra_errors)
            except Exception:
                logger.warning("Extra validator %s raised an error", type(validator).__name__, exc_info=True)
        return errors


@dataclass
class ExtensionSetup:
    """Explicit extension and governance assembly for the FastAPI adapter.

    Replaces the removed ``ExtensionManager``. ``get_executor()`` consumes the
    discoverer/validator and wires ``authorizer`` (built from the Kit ``ACL``)
    into the governed Core ``Executor`` constructor.
    """

    discoverer: FastAPIDiscoverer
    module_validator: FastAPIModuleValidator
    acl: Any | None = None
    authorizer: Any | None = None

    def get(self, name: str) -> Any | None:
        """Compatibility accessor for the previous manager's named lookups."""
        return {
            "discoverer": self.discoverer,
            "module_validator": self.module_validator,
            "acl": self.acl,
            "authorizer": self.authorizer,
        }.get(name)


def setup_extensions(settings: ApcoreSettings) -> ExtensionSetup:
    """Build the explicit extension/governance assembly from settings."""
    discoverer = FastAPIDiscoverer(settings)
    extra_validators = _resolve_extra_validators(settings.module_validators)
    module_validator = FastAPIModuleValidator(extra_validators)

    if settings.middlewares:
        logger.warning(
            "APCORE_MIDDLEWARES=%s is retired in APCore 0.35; Middleware classes were removed. "
            "Use typed extensions (admission_guards / outcome_observers) instead; ignoring.",
            settings.middlewares,
        )
    if settings.tracing:
        logger.warning(
            "APCORE_TRACING is retired in APCore 0.35; tracing middleware/exporters were removed. "
            "Configure OpenTelemetry in your application instead; ignoring."
        )

    acl = None
    authorizer = None
    if settings.acl_path:
        try:
            from apcore_kit.config import ACL, ACLAuthorizer

            acl = ACL.load(settings.acl_path)
            authorizer = ACLAuthorizer(acl)
        except Exception:
            logger.exception("Failed to load ACL from %s", settings.acl_path)

    return ExtensionSetup(
        discoverer=discoverer,
        module_validator=module_validator,
        acl=acl,
        authorizer=authorizer,
    )


def _resolve_extra_validators(paths: list[str]) -> list[Any]:
    validators = []
    for path in paths:
        v = _import_and_instantiate(path)
        if v is not None:
            validators.append(v)
    return validators


def _import_and_instantiate(dotted_path: str) -> Any | None:
    try:
        module_path, class_name = dotted_path.rsplit(".", 1)
        mod = importlib.import_module(module_path)
        cls = getattr(mod, class_name)
        return cls()
    except Exception:
        logger.warning("Failed to import %s", dotted_path, exc_info=True)
        return None
