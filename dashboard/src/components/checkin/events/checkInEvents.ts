import { dayjs } from "frappe-ui"

import type { MyEvent } from "@/types"
import { dayLabel, rangeLabel, timeLabel } from "@/utils/dateLabels"

/** buzz.api.checkin.get_checkin_events: an event the user can check guests in for. */
export interface CheckInEvent {
	name: string
	title: string
	start_date: string | null
	start_time: string | null
	end_date: string | null
	end_time: string | null
	venue: string | null
	medium: string | null
	banner_image: string | null
	team_name: string | null
	team_logo: string | null
	is_live: boolean
	registered: number
	checked_in: number
}

export type CheckInTab = "all" | "live" | "today" | "upcoming"

export function tabOf(event: CheckInEvent): Exclude<CheckInTab, "all"> {
	if (event.is_live) return "live"
	return event.start_date && dayjs(event.start_date).isToday() ? "today" : "upcoming"
}

/** 0–100: walk-ins past the registrations still read as a full bar. */
export function arrivalShare(event: CheckInEvent): number {
	if (!event.registered) return 0
	return Math.min(100, Math.round((event.checked_in / event.registered) * 100))
}

const counter = new Intl.NumberFormat()
const compactCounter = new Intl.NumberFormat(undefined, {
	notation: "compact",
	maximumFractionDigits: 1,
})

/** Five digits and up go compact (14.8K), so a fraction fits beside a title. */
export function formatCount(value: number): string {
	return (value >= 10_000 ? compactCounter : counter).format(value)
}

export function whenLabel(event: CheckInEvent): string {
	if (!event.start_date) return __("Date to be announced")
	const day =
		event.end_date && event.end_date !== event.start_date
			? rangeLabel(event.start_date, event.end_date)
			: dayLabel(event.start_date)
	return event.start_time ? `${day} · ${timeLabel(event.start_time)}` : day
}

export function venueLabel(event: CheckInEvent): string {
	if (event.medium === "Online") return __("Online")
	return event.venue || __("Venue to be announced")
}

/** The dashboard EventCard's shape; the check-in desk is never the event's host view. */
export function toCardEvent(event: CheckInEvent): MyEvent {
	return {
		...event,
		route: null,
		allow_editing_talks_after_acceptance: false,
		is_host: false,
		is_attendee: false,
		team: null,
	}
}
