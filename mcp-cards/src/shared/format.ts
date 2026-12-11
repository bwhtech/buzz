// Event dates arrive as "YYYY-MM-DD" and times as "H:MM:SS", in the event's own time zone.

export function formatDate(date: string): string {
	return new Date(`${date}T00:00:00`).toLocaleDateString("en-GB", {
		weekday: "short",
		day: "numeric",
		month: "short",
		year: "numeric",
	})
}

export function formatTime(time: string): string {
	const [hours, minutes] = time.split(":").map(Number)
	const suffix = hours < 12 ? "AM" : "PM"
	return `${hours % 12 || 12}:${String(minutes).padStart(2, "0")} ${suffix}`
}

export function formatTimeRange(start?: string | null, end?: string | null): string {
	if (start && end) return `${formatTime(start)} – ${formatTime(end)}`
	return start ? formatTime(start) : ""
}

export function timeZoneLabel(timeZone?: string | null): string {
	if (!timeZone) return ""
	try {
		const parts = new Intl.DateTimeFormat("en-US", { timeZone, timeZoneName: "short" }).formatToParts()
		return parts.find((part) => part.type === "timeZoneName")?.value ?? timeZone
	} catch {
		return timeZone
	}
}

export function formatMoney(amount: number, currency: string): string {
	try {
		return new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 2, minimumFractionDigits: 0 }).format(amount)
	} catch {
		return `${currency} ${amount}`
	}
}

export function formatCount(count: number): string {
	return new Intl.NumberFormat("en-IN").format(count)
}

export function plural(count: number, one: string, many = `${one}s`): string {
	return `${formatCount(count)} ${count === 1 ? one : many}`
}
