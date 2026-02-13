export type RuleComparator = ">" | ">=" | "<" | "<=" | "==" | "!=";

export type IndicatorName =
  | "rsi"
  | "sma"
  | "ema"
  | "weighted_ewma"
  | "macd_line"
  | "macd_signal"
  | "macd_hist"
  | "bollinger_upper"
  | "bollinger_lower";

export interface RuleOperandPrice {
  type: "price";
  field: "close";
}

export interface RuleOperandIndicator {
  type: "indicator";
  indicator: IndicatorName;
  params: Record<string, number | string>;
}

export interface RuleOperandNumber {
  type: "number";
  value: number;
}

export type RuleOperand = RuleOperandPrice | RuleOperandIndicator | RuleOperandNumber;

export interface RuleConditionNode {
  id: string;
  type: "condition";
  left: RuleOperand;
  comparator: RuleComparator;
  right: RuleOperand;
}

export interface RuleGroupNode {
  id: string;
  type: "group";
  operator: "AND" | "OR";
  children: RuleNode[];
}

export type RuleNode = RuleConditionNode | RuleGroupNode;

export interface SerializableConditionNode {
  type: "condition";
  left: RuleOperand;
  comparator: RuleComparator;
  right: RuleOperand;
}

export interface SerializableGroupNode {
  type: "group";
  operator: "AND" | "OR";
  children: SerializableRuleNode[];
}

export type SerializableRuleNode = SerializableConditionNode | SerializableGroupNode;
