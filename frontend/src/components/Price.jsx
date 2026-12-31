import { currencyName, formatAmount } from "../utils/plans";

/** Amount + official Saudi Riyal mark (or named currency for others). */
export default function Price({ amount, currency, className = "" }) {
  const value = formatAmount(amount);
  if (String(currency).toUpperCase() === "SAR") {
    return <span className={className}>{value} ريال</span>;
  }
  return (
    <span className={className}>
      {value} {currencyName(currency)}
    </span>
  );
}

/** Currency label: SAR shows the official mark instead of «ريال سعودي». */
export function CurrencyLabel({ code, showCode = true, className = "" }) {
  if (String(code).toUpperCase() === "SAR") {
    return (
      <span className={`currency-label ${className}`.trim()}>
        ريال
      </span>
    );
  }
  return (
    <span className={className}>
      {showCode ? `${currencyName(code)} (${code})` : currencyName(code)}
    </span>
  );
}
