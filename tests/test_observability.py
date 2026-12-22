"""Tests for observability auto-setup (Step 11 OutcomeObservers)."""

from __future__ import annotations

from types import SimpleNamespace

from apcore_kit.core.perception import ErrorHistoryObserver, UsageObserver
from apcore_kit.ops import LoggingObserver, MetricsCollector, MetricsObserver

from fastapi_apcore.engine.observability import setup_observability


def _make_settings(**overrides):
    """Create a mock settings object."""
    defaults = {
        "tracing": None,
        "metrics": None,
        "observability_logging": None,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


class TestSetupObservability:
    def test_all_disabled(self):
        settings = _make_settings()
        ext_data: dict = {}
        setup_observability(settings, ext_data)
        assert ext_data["outcome_observers"] == []
        assert ext_data["metrics_collector"] is None

    def test_tracing_is_retired(self, caplog):
        settings = _make_settings(tracing=True)
        ext_data: dict = {}
        with caplog.at_level("WARNING", logger="fastapi_apcore"):
            setup_observability(settings, ext_data)
        assert any("retired" in record.message.lower() for record in caplog.records)
        # Tracing produces no observer, but error history still tracks errors.
        observers = ext_data["outcome_observers"]
        assert len(observers) == 1
        assert isinstance(observers[0], ErrorHistoryObserver)
        assert "error_history" in ext_data

    def test_metrics_enabled_true(self):
        settings = _make_settings(metrics=True)
        ext_data: dict = {}
        setup_observability(settings, ext_data)
        assert isinstance(ext_data["metrics_collector"], MetricsCollector)
        observers = ext_data["outcome_observers"]
        assert any(isinstance(o, MetricsObserver) for o in observers)
        assert any(isinstance(o, UsageObserver) for o in observers)
        assert any(isinstance(o, ErrorHistoryObserver) for o in observers)
        assert "usage_collector" in ext_data

    def test_metrics_enabled_dict_buckets(self):
        settings = _make_settings(metrics={"buckets": [0.1, 1.0]})
        ext_data: dict = {}
        setup_observability(settings, ext_data)
        assert isinstance(ext_data["metrics_collector"], MetricsCollector)

    def test_logging_enabled_true(self):
        settings = _make_settings(observability_logging=True)
        ext_data: dict = {}
        setup_observability(settings, ext_data)
        observers = ext_data["outcome_observers"]
        assert any(isinstance(o, LoggingObserver) for o in observers)
        assert any(isinstance(o, ErrorHistoryObserver) for o in observers)

    def test_logging_enabled_dict(self):
        settings = _make_settings(observability_logging={"level": "debug", "format": "text"})
        ext_data: dict = {}
        setup_observability(settings, ext_data)
        observers = ext_data["outcome_observers"]
        assert any(isinstance(o, LoggingObserver) for o in observers)
