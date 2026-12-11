"""Conservative adapter for temporal and forecasting experiments."""

from __future__ import annotations

from ..models import PaperDoc, RepoScan
from .base import DomainAdapter, ExperimentProfile


class TimeSeriesAdapter(DomainAdapter):
    name = "time_series"
    DEFAULT_TASK = "time_series_forecasting"

    DOMAIN_CUES = (
        "time series",
        "time-series",
        "temporal forecasting",
        "forecasting",
        "forecast",
        "rolling window",
        "autocorrelation",
        "seasonality",
        "seasonal",
        "stationarity",
        "informer",
        "autoformer",
        "etth1",
        "ettm1",
        "sensor readings",
        "electricity consumption",
    )
    DEPENDENCY_CUES = (
        "statsmodels",
        "tsfresh",
        "gluonts",
        "darts",
        "pmdarima",
        "prophet",
        "sktime",
        "tslearn",
    )
    PATH_CUES = (
        "time_series/",
        "timeseries/",
        "/ts/",
        "ts/",
        "forecast/",
        "temporal/",
        "etth",
        "ettm",
    )
    EXTRA_DATASETS = {
        "etth1": ("etth1",),
        "ettm1": ("ettm1",),
        "electricity": ("electricity consumption",),
    }
    TASK_RULES = (
        ("anomaly_detection", ("anomaly detection", "outlier detection")),
        (
            "time_series_forecasting",
            ("forecast", "time series", "time-series", "informer", "autoformer"),
        ),
        ("time_series_regression", ("temporal", "rolling window")),
    )

    RESULT_METRICS = {
        "mae": "mae",
        "rmse": "rmse",
        "mse": "mse",
        "r2": "r2",
        "mape": "mape",
        "smape": "smape",
        "accuracy": "accuracy",
    }
    RESULT_FILES = (
        "forecast_metrics.json",
        "ts_metrics.json",
        "results_*.json",
        "eval_*.jsonl",
        "metrics_*.jsonl",
    )
    LOWER_IS_BETTER = DomainAdapter.LOWER_IS_BETTER | frozenset({"mape", "smape"})

    def identify(self, doc: PaperDoc, scan: RepoScan) -> ExperimentProfile:
        return self._identify(doc, scan)
