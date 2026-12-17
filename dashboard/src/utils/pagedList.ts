export function mergePageRows<T extends { name: string }>(
	existing: T[],
	incoming: T[],
	start: number,
): T[] {
	if (start === 0) return incoming
	// Offsets shift when new rows land after page 1, so boundary rows can arrive twice.
	const seen = new Set(existing.map((row) => row.name))
	return [...existing, ...incoming.filter((row) => !seen.has(row.name))]
}

export function applyStatusFilter<T extends { name: string; status: string }>(
	rows: T[],
	name: string,
	status: string,
	matchesFilter: boolean,
): T[] {
	return matchesFilter
		? rows.map((row) => (row.name === name ? { ...row, status } : row))
		: rows.filter((row) => row.name !== name)
}

export function canLoadMore(
	loading: boolean,
	hasError: boolean,
	hasNextPage: boolean | undefined,
	stopOnError: boolean,
): boolean {
	if (loading || !hasNextPage) return false
	return !stopOnError || !hasError
}

export function nextOffsetAfterPage(
	start: number,
	receivedCount: number,
	pageSize: number,
): number {
	return start + (receivedCount || pageSize)
}

export function nextOffsetAfterRemoval(nextOffset: number, removedCount: number): number {
	return Math.max(0, nextOffset - Math.max(0, removedCount))
}
