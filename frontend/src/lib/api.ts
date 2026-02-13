import axios, { type AxiosError } from "axios";

import type { BacktestRequest, BacktestResponse } from "@/types/backtest";
import type { BacktestHistoryDetail, BacktestHistoryItem } from "@/types/history";
import type {
  JobStatusResponse,
  OptimizationCreateResponse,
  OptimizationRequest,
  OptimizationSummary,
  OptimizationTrialListResponse,
  OptimizationTrialVisualizationResponse,
} from "@/types/optimization";
import type { StrategyCatalog, StrategyTemplate, StrategyTemplatePayload } from "@/types/strategy";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
const JOBS_API_KEY = import.meta.env.VITE_JOBS_API_KEY;

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
});

if (JOBS_API_KEY) {
  api.defaults.headers.common["X-API-Key"] = JOBS_API_KEY;
}

export async function runBacktest(payload: BacktestRequest): Promise<BacktestResponse> {
  const { data } = await api.post<BacktestResponse>("/backtest", payload);
  return data;
}

export async function listBacktestHistory(params?: {
  limit?: number;
  offset?: number;
  symbol?: string;
  strategy?: string;
}): Promise<BacktestHistoryItem[]> {
  const { data } = await api.get<BacktestHistoryItem[]>("/backtest/history", { params });
  return data;
}

export async function getBacktestHistoryDetail(backtestId: number): Promise<BacktestHistoryDetail> {
  const { data } = await api.get<BacktestHistoryDetail>(`/backtest/${backtestId}`);
  return data;
}

export async function downloadBacktestReport(backtestId: number): Promise<Blob> {
  const { data } = await api.get<Blob>(`/backtest/${backtestId}/report`, {
    responseType: "blob",
  });
  return data;
}

export async function listStrategyTemplates(): Promise<StrategyTemplate[]> {
  const { data } = await api.get<StrategyTemplate[]>("/strategies/templates");
  return data;
}

export async function createStrategyTemplate(payload: StrategyTemplatePayload): Promise<StrategyTemplate> {
  const { data } = await api.post<StrategyTemplate>("/strategies/templates", payload);
  return data;
}

export async function updateStrategyTemplate(
  templateId: number,
  payload: StrategyTemplatePayload,
): Promise<StrategyTemplate> {
  const { data } = await api.put<StrategyTemplate>(`/strategies/templates/${templateId}`, payload);
  return data;
}

export async function deleteStrategyTemplate(templateId: number): Promise<void> {
  await api.delete(`/strategies/templates/${templateId}`);
}

export async function getStrategyCatalog(): Promise<StrategyCatalog> {
  const { data } = await api.get<StrategyCatalog>("/strategies/catalog");
  return data;
}

export async function createOptimizationRun(payload: OptimizationRequest): Promise<OptimizationCreateResponse> {
  const { data } = await api.post<OptimizationCreateResponse>("/optimize", payload);
  return data;
}

export async function getOptimizationSummary(studyId: string): Promise<OptimizationSummary> {
  const { data } = await api.get<OptimizationSummary>(`/optimize/${studyId}`);
  return data;
}

export async function listOptimizationTrials(studyId: string): Promise<OptimizationTrialListResponse> {
  const { data } = await api.get<OptimizationTrialListResponse>(`/optimize/${studyId}/trials`);
  return data;
}

export async function getOptimizationVisualization(studyId: string): Promise<OptimizationTrialVisualizationResponse> {
  const { data } = await api.get<OptimizationTrialVisualizationResponse>(
    `/optimize/${studyId}/trials/visualization`,
  );
  return data;
}

export async function getJobStatus(jobId: string): Promise<JobStatusResponse> {
  const { data } = await api.get<JobStatusResponse>(`/jobs/${jobId}`);
  return data;
}

export function getApiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const axiosError = error as AxiosError<{ detail?: string }>;
    return axiosError.response?.data?.detail ?? axiosError.message;
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "Unexpected error. Please try again.";
}
