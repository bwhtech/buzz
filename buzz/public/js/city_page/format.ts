import type { EventCard } from "../team_page/page_data"

export interface CityEvent extends EventCard {
	end_date: string
	end_time: string | null
	place: string | null
	is_live: boolean
}

function format(date: string, options: Intl.DateTimeFormatOptions): string {
	return new Date(`${date}T00:00`).toLocaleDateString(undefined, options)
}

function clock(time: string | null): string {
	if (!time) return ""
	return new Date(`1970-01-01T${time}`).toLocaleTimeString(undefined, {
		hour: "numeric",
		minute: "2-digit",
	})
}

export const monthLabel = (date: string) => format(date, { month: "short" })
export const dayNumber = (date: string) => format(date, { day: "numeric" })
export const dayLabel = (date: string) => format(date, { weekday: "short", day: "numeric" })

// "Sat · 6:30 PM – 9:00 PM", or for a multi-day event "31 Dec – 2 Jan · 10:00 PM".
export function whenLabel(event: CityEvent): string {
	const spansDays = event.end_date && event.end_date !== event.date
	const date = spansDays
		? `${format(event.date, { day: "numeric", month: "short" })} – ${format(event.end_date, { day: "numeric", month: "short" })}`
		: format(event.date, { weekday: "short" })
	const time =
		spansDays || !event.end_time
			? clock(event.time)
			: `${clock(event.time)} – ${clock(event.end_time)}`
	return [date, time].filter(Boolean).join(" · ")
}

export function escapeHtml(text: string | null): string {
	const entities: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }
	return (text ?? "").replace(/[&<>"]/g, (character) => entities[character])
}
