/** How many minor units make one of the currency: 100 for INR, 1 for JPY. */
function minorUnitScale(currency: string | null): number {
	const format = new Intl.NumberFormat("en", { style: "currency", currency: currency || "INR" })
	return 10 ** (format.resolvedOptions().maximumFractionDigits ?? 2)
}

export function toMinorUnits(amount: number, currency: string | null): number {
	return Math.round(amount * minorUnitScale(currency))
}

export function sumAmounts(amounts: number[], currency: string | null): number {
	const total = amounts.reduce((sum, amount) => sum + toMinorUnits(amount, currency), 0)
	return total / minorUnitScale(currency)
}

export function isWholeMinorUnits(amount: number, currency: string | null): boolean {
	const scaled = amount * minorUnitScale(currency)
	return Math.abs(scaled - Math.round(scaled)) < 1e-6
}
