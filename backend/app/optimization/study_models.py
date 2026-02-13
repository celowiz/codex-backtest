"""Pydantic models for optimization study APIs and task payloads."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator


class IntParameterSpec(BaseModel):
    """Integer search-space specification for Optuna trials."""

    type: Literal["int"]
    low: int
    high: int
    step: int = Field(default=1, ge=1)
    log: bool = Field(default=False)

    @field_validator("high")
    @classmethod
    def validate_high(cls, value: int, info: ValidationInfo) -> int:
        low = info.data.get("low")
        if low is not None and value < low:
            raise ValueError("high must be greater than or equal to low")
        return value


class FloatParameterSpec(BaseModel):
    """Float search-space specification for Optuna trials."""

    type: Literal["float"]
    low: float
    high: float
    step: float | None = Field(default=None, gt=0.0)
    log: bool = Field(default=False)

    @field_validator("high")
    @classmethod
    def validate_high(cls, value: float, info: ValidationInfo) -> float:
        low = info.data.get("low")
        if low is not None and value < low:
            raise ValueError("high must be greater than or equal to low")
        return value


class CategoricalParameterSpec(BaseModel):
    """Categorical search-space specification for Optuna trials."""

    type: Literal["categorical"]
    choices: list[Any] = Field(min_length=1)


ParameterSpec = Annotated[
    IntParameterSpec | FloatParameterSpec | CategoricalParameterSpec,
    Field(discriminator="type"),
]


class OptimizationRequest(BaseModel):
    """Input payload for creating an optimization run."""

    symbol: str = Field(min_length=1)
    strategy: str = Field(min_length=1)
    parameter_space: dict[str, ParameterSpec] = Field(min_length=1)
    fixed_parameters: dict[str, Any] = Field(default_factory=dict)
    long_only: bool | None = Field(default=None)
    commission: float = Field(default=0.0, ge=0.0)
    slippage: float = Field(default=0.0, ge=0.0)
    initial_capital: float = Field(default=100000.0, gt=0.0)
    benchmark_symbol: str | None = Field(default=None)
    objective_metric: str = Field(default="sharpe_ratio", min_length=1)
    direction: Literal["maximize", "minimize"] = Field(default="maximize")
    n_trials: int = Field(default=25, ge=1, le=500)


class OptimizationCreateResponse(BaseModel):
    """Response payload after scheduling an optimization run."""

    study_id: str
    job_id: str
    status: str


class TrialSummary(BaseModel):
    """Serialized trial summary exposed by optimization APIs."""

    number: int
    state: str
    value: float | None
    params: dict[str, Any]
    duration_seconds: float | None
    backtest_id: int | None = None


class OptimizationSummaryResponse(BaseModel):
    """High-level optimization summary for a study."""

    study_id: str
    job_id: str | None
    status: str
    symbol: str
    strategy: str
    objective_metric: str
    direction: str
    n_trials: int
    completed_trials: int
    best_value: float | None
    best_params: dict[str, Any]


class TrialListResponse(BaseModel):
    """Collection of trial summaries for a study."""

    study_id: str
    status: str
    trials: list[TrialSummary]


class TrialVisualizationPoint(BaseModel):
    """Trial value point used for plotting optimization progress."""

    trial_number: int
    value: float | None
    best_so_far: float | None


class TrialVisualizationResponse(BaseModel):
    """Visualization-friendly payload for optimization trial charts."""

    study_id: str
    objective_metric: str
    points: list[TrialVisualizationPoint]
