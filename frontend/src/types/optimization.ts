export type OptimizationDirection = "maximize" | "minimize";

export type OptimizationParameterSpec =
  | {
      type: "int";
      low: number;
      high: number;
      step: number;
      log?: boolean;
    }
  | {
      type: "float";
      low: number;
      high: number;
      step?: number;
      log?: boolean;
    }
  | {
      type: "categorical";
      choices: Array<string | number | boolean>;
    };

export interface OptimizationRequest {
  symbol: string;
  strategy: string;
  parameter_space: Record<string, OptimizationParameterSpec>;
  fixed_parameters?: Record<string, unknown>;
  long_only?: boolean;
  commission?: number;
  slippage?: number;
  initial_capital?: number;
  benchmark_symbol?: string;
  objective_metric?: string;
  direction?: OptimizationDirection;
  n_trials?: number;
}

export interface OptimizationCreateResponse {
  study_id: string;
  job_id: string;
  status: string;
}

export interface OptimizationSummary {
  study_id: string;
  job_id: string | null;
  status: string;
  symbol: string;
  strategy: string;
  objective_metric: string;
  direction: OptimizationDirection;
  n_trials: number;
  completed_trials: number;
  best_value: number | null;
  best_params: Record<string, unknown>;
}

export interface OptimizationTrialSummary {
  number: number;
  state: string;
  value: number | null;
  params: Record<string, unknown>;
  duration_seconds: number | null;
  backtest_id: number | null;
}

export interface OptimizationTrialListResponse {
  study_id: string;
  status: string;
  trials: OptimizationTrialSummary[];
}

export interface OptimizationTrialVisualizationPoint {
  trial_number: number;
  value: number | null;
  best_so_far: number | null;
}

export interface OptimizationTrialVisualizationResponse {
  study_id: string;
  objective_metric: string;
  points: OptimizationTrialVisualizationPoint[];
}

export interface JobStatusResponse {
  job_id: string;
  job_type: string;
  status: string;
  retry_count: number;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  error_message: string | null;
}
