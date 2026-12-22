"""Observability auto-setup for fastapi-apcore.

Reads ApcoreSettings and builds Step 11 ``OutcomeObserver`` instances for the
governed APCore 0.35 executor. Middleware-based observability was retired in
0.35:

- ``MetricsMiddleware`` -> ``MetricsObserver`` (``apcore_kit.ops``)
- ``ObsLoggingMiddleware`` -> ``LoggingObserver`` (``apcore_kit.ops``)
- ``ErrorHistoryMiddleware`` -> ``ErrorHistoryObserver`` (``apcore_kit.core.perception``)
- ``UsageMiddleware`` -> ``UsageObserver`` (``apcore_kit.core.perception``)
- tracing middleware/exporters are retired with no replacement (use standard
  OpenTelemetry or remove).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi_apcore.engine.config import ApcoreSettings

logger = logging.getLogger("fastapi_apcore")


def setup_observability(settings: ApcoreSettings, ext_data: dict[str, Any]) -> None:
    """Configure observability observers from settings.

    Inspects settings.tracing, settings.metrics, and
    settings.observability_logging to create the corresponding observers.

    Results stored in ext_data:
    - ext_data["outcome_observers"]: list of Step 11 OutcomeObserver instances
    - ext_data["metrics_collector"]: MetricsCollector instance (or None)
    - ext_data["error_history"]: ErrorHistory instance (or absent)
    - ext_data["usage_collector"]: UsageCollector instance (or absent)
    """
    observers: list[Any] = []
    metrics_collector = None

    tracing = getattr(settings, "tracing", None)
    metrics = getattr(settings, "metrics", None)
    obs_logging = getattr(settings, "observability_logging", None)

    # Tracing middleware/exporters were retired in APCore 0.35.
    if tracing:
        logger.warning(
            "Tracing middleware/exporters were retired in APCore 0.35; configure "
            "OpenTelemetry in your application. Ignoring APCORE_TRACING."
        )

    # Metrics
    if metrics:
        from apcore_kit.ops import MetricsCollector, MetricsObserver

        if isinstance(metrics, dict) and "buckets" in metrics:
            metrics_collector = MetricsCollector(buckets=tuple(metrics["buckets"]))
        else:
            metrics_collector = MetricsCollector()

        observers.append(MetricsObserver(metrics_collector))
        logger.debug("Observability: metrics enabled")

    # Logging
    if obs_logging:
        from apcore_kit.ops import ContextLogger, LoggingObserver

        log_kwargs: dict[str, Any] = {"name": "apcore.obs_logging"}
        if isinstance(obs_logging, dict):
            if "format" in obs_logging:
                log_kwargs["output_format"] = obs_logging["format"]
            if "level" in obs_logging:
                log_kwargs["level"] = obs_logging["level"]

        obs_logger = ContextLogger(**log_kwargs)
        observers.append(LoggingObserver(logger=obs_logger))
        logger.debug("Observability: logging enabled")

    # Error History (if any observability is enabled)
    if tracing or metrics or obs_logging:
        from apcore_kit.core.perception import ErrorHistory, ErrorHistoryObserver

        error_history = ErrorHistory()
        observers.append(ErrorHistoryObserver(history=error_history))
        ext_data["error_history"] = error_history
        logger.debug("Observability: error history enabled")

    # Usage Tracking
    if metrics:
        from apcore_kit.core.perception import UsageCollector, UsageObserver

        usage_collector = UsageCollector()
        observers.append(UsageObserver(collector=usage_collector))
        ext_data["usage_collector"] = usage_collector
        logger.debug("Observability: usage tracking enabled")

    ext_data["outcome_observers"] = observers
    ext_data["metrics_collector"] = metrics_collector
