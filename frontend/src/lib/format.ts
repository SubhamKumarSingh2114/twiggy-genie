const inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function formatINR(amount: number): string {
  return inrFormatter.format(amount);
}

const PRICE_BAND_LABELS: Record<number, string> = {
  1: "Budget",
  2: "Moderate",
  3: "Premium",
  4: "Fine",
};

export function formatPriceBand(band: number): string {
  return PRICE_BAND_LABELS[band] ?? "Moderate";
}
