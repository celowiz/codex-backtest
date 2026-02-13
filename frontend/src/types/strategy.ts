export type StrategyType =
  | "rsi"
  | "price_vs_ma"
  | "ma_crossover"
  | "didi_needle"
  | "macd"
  | "bollinger_bands"
  | "rule_blocks";

export interface StrategyTemplatePayload {
  name: string;
  description?: string | null;
  strategy: StrategyType;
  parameters: Record<string, unknown>;
}

export interface StrategyTemplate extends StrategyTemplatePayload {
  id: number;
  created_at: string;
  updated_at: string;
}

export interface StrategyCatalog {
  strategies: StrategyType[];
  definitions: StrategyDefinition[];
}

export interface StrategyParameterOption {
  value: string;
  label: string;
}

export interface StrategyParameterDefinition {
  key: string;
  label: string;
  type: "int" | "float" | "boolean" | "select";
  required: boolean;
  default: number | string | boolean;
  min?: number;
  max?: number;
  step?: number;
  options?: StrategyParameterOption[];
}

export interface StrategyDefinition {
  key: StrategyType;
  label: string;
  description: string;
  parameters: StrategyParameterDefinition[];
}
