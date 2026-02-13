export function formatRatio(value: number): string {
  return Number.isFinite(value) ? value.toFixed(2) : "0.00";
}

export function formatPercent(value: number): string {
  if (!Number.isFinite(value)) {
    return "0.00%";
  }
  return `${(value * 100).toFixed(2)}%`;
}

export function formatCurrency(value: number, currency: string = "USD"): string {
  if (!Number.isFinite(value)) {
    return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 0 }).format(0);
  }
  return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 0 }).format(value);
}

export function formatDate(date: string): string {
  return new Date(`${date}T00:00:00`).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
  });
}

const TIMEZONE_SUFFIX = /(Z|[+-]\d{2}:?\d{2})$/i;

function normalizeDateTimeInput(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) {
    return trimmed;
  }

  // Python isoformat with microseconds may exceed JS precision and fail in some browsers.
  const truncatedFractional = trimmed.replace(/\.(\d{3})\d+/, ".$1");
  const withIsoSeparator =
    truncatedFractional.includes("T") || !truncatedFractional.includes(" ")
      ? truncatedFractional
      : truncatedFractional.replace(" ", "T");
  const hasTimeComponent = /T\d{2}:\d{2}/.test(withIsoSeparator);

  if (!hasTimeComponent || TIMEZONE_SUFFIX.test(withIsoSeparator)) {
    return withIsoSeparator;
  }

  // Backend timestamps are persisted in UTC; add explicit Z when offset is absent.
  return `${withIsoSeparator}Z`;
}

export function formatDateTime(dateTime: string): string {
  const parsed = new Date(normalizeDateTimeInput(dateTime));
  if (Number.isNaN(parsed.getTime())) {
    return dateTime;
  }
  return parsed.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
