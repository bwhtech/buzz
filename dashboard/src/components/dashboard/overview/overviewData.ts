import { dayjs, useDoc, useList } from "frappe-ui"
import { computed, ref, watchEffect } from "vue"

import {
	type ScheduleDraft,
	formatTime,
	minutesOf,
	timeOf,
} from "@/components/dashboard/events/create/schedule/scheduleTime"
import { useEventAccess, useEventDoc, useRegistrationTrend } from "@/data/events"
import { useProposalTrend } from "@/data/proposals"
import { teams, teamsLoaded } from "@/data/teams"
import { useEventTicketTypes } from "@/data/ticketTypes"
import { normalizedTime } from "@/utils/eventDates"
import { serverErrorMessage } from "@/utils/serverError"
import { currentTimeZone } from "@/utils/timeZones"

import { nextSteps, type Phase, type StepFacts } from "./nextSteps"
import { buildMetrics } from "./overviewMetrics"

export interface EventSummary {
	title: string
	dateLabel: string
	timeLabel: string
	startDate: string | null
	// What the date picker edits; times are filled in when the event has none.
	schedule: ScheduleDraft
	venue: string
	venueDetail: string
	venueMissing: boolean
	isOnline: boolean
	meetingLink: string
	banner: string | null
	route: string
	isPublished: boolean
}

export type OverviewEventDoc = {
	title: string
	team: string | null
	route: string | null
	start_date?: string | null
	start_time?: string | null
	end_date?: string | null
	end_time?: string | null
	time_zone?: string | null
	time_zone_label?: string | null
	venue?: string | null
	medium?: string | null
	meeting_link?: string | null
	banner_image?: string | null
	about?: string | null
	is_published: 0 | 1
}

/** Saves fields of the event; answers with the error to show, empty once saved. */
export type SaveEvent = (values: Partial<OverviewEventDoc>) => Promise<string>

type VenueDoc = { name: string; venue_name: string; city: string | null; address: string | null }

// A call that fails (no access to that section) counts as settled with nothing to show.
const settled = (call: { data: unknown; error: unknown }) => Boolean(call.data || call.error)

const LAST_MINUTE = 24 * 60 - 1

const NO_TICKETING: StepFacts["ticketing"] = {
	ticket_types: [],
	payment_providers: [],
	registration_form: null,
}

/** Everything the overview reads: the event, what to do next and its numbers. */
export function useEventOverview(eventId: string) {
	const event = useEventDoc(() => eventId)
	const doc = computed(() => event.doc as unknown as OverviewEventDoc | null)
	const venue = useDoc<VenueDoc>({ doctype: "Event Venue", name: () => doc.value?.venue || "" })
	const access = useEventAccess(() => eventId)
	access.fetch()
	const ticketing = useEventTicketTypes(eventId)
	const collaborators = useList<{ name: string }>({
		doctype: "Buzz Event Collaborator",
		filters: { event: eventId },
		fields: ["name"],
		limit: 1,
	})
	const registrations = useRegistrationTrend(eventId)
	const proposals = useProposalTrend(eventId)

	const phase = computed(() => phaseOf(doc.value, Boolean(registrations.data?.total)))
	// The stats sit above the steps, so both wait for the same calls and land together.
	const stepsLoaded = computed(() =>
		Boolean(
			doc.value &&
			teamsLoaded.value &&
			settled(access) &&
			settled(ticketing) &&
			settled(registrations) &&
			settled(proposals),
		),
	)
	// Without access to ticketing its steps are hidden anyway, so nothing is known of it.
	const steps = computed(() =>
		doc.value && access.data && stepsLoaded.value
			? nextSteps({
					doc: doc.value,
					ticketing: ticketing.data ?? NO_TICKETING,
					access: access.data,
					phase: phase.value,
					teamRole: teams.value.find(({ name }) => name === doc.value?.team)?.team_role,
					hasTeam: Boolean(collaborators.data?.length),
					proposalCount: proposals.data?.total ?? 0,
				})
			: [],
	)
	const summary = computed(() => summarise(doc.value, venue.doc, Boolean(venue.error)))
	const metrics = computed(() => buildMetrics(registrations.data, proposals.data, ticketing.data))

	// Held until the venue's name is in, so the hero never shows the venue's id. Then it
	// stays: a venue changed on the page loads its name without tearing the card down.
	const heroLoaded = ref(false)
	watchEffect(() => {
		if (doc.value && settled(access) && (!doc.value.venue || venue.doc || venue.error))
			heroLoaded.value = true
	})

	const canWrite = computed(() => access.data?.details === "Edit")
	// The server emails ticket holders a new date, time or venue, unless the event's last day
	// is past. While the number of registrations is unknown, assume there are some.
	const hasTicketHolders = computed(
		() => Boolean(doc.value?.is_published) && registrations.data?.total !== 0,
	)
	const moveEmailsGuests = computed(
		() => hasTicketHolders.value && Boolean(doc.value?.start_date) && phase.value !== "over",
	)

	const save: SaveEvent = async (values) => {
		try {
			await event.setValue.submit(values as Parameters<typeof event.setValue.submit>[0])
		} catch (error) {
			return serverErrorMessage(error) || "Could not save the event"
		}
		return serverErrorMessage(event.setValue.error)
	}

	return {
		doc,
		summary,
		steps,
		metrics,
		heroLoaded,
		stepsLoaded,
		canWrite,
		hasTicketHolders,
		moveEmailsGuests,
		save,
	}
}

function phaseOf(doc: OverviewEventDoc | null, hasGuests: boolean): Phase {
	const today = dayjs().format("YYYY-MM-DD")
	const first = doc?.start_date
	const last = doc?.end_date || first
	if (last && last < today) return "over"
	if (first && first <= today) return "today"
	return hasGuests ? "selling" : "promote"
}

function summarise(
	doc: OverviewEventDoc | null,
	venue: VenueDoc | null,
	venueFailed: boolean,
): EventSummary {
	return {
		title: doc?.title || "",
		...dateLabels(doc),
		schedule: scheduleOf(doc),
		...venueLabels(doc, venue, venueFailed),
		isOnline: doc?.medium === "Online",
		meetingLink: doc?.meeting_link || "",
		banner: doc?.banner_image || null,
		route: doc?.route || "",
		isPublished: Boolean(doc?.is_published),
	}
}

function scheduleOf(doc: OverviewEventDoc | null): ScheduleDraft {
	const startTime = normalizedTime(doc?.start_time || "18:00:00")
	const threeHoursLater = timeOf(Math.min(minutesOf(startTime) + 180, LAST_MINUTE))
	return {
		startDate: doc?.start_date || "",
		startTime,
		endDate: doc?.end_date || doc?.start_date || "",
		endTime: normalizedTime(doc?.end_time || threeHoursLater),
		timeZone: doc?.time_zone || currentTimeZone(),
	}
}

function dateLabels(doc: OverviewEventDoc | null) {
	if (!doc?.start_date) return { startDate: null, dateLabel: "Date to be announced", timeLabel: "" }
	const first = dayjs(doc.start_date)
	const isOneDay = !doc.end_date || doc.end_date === doc.start_date
	return {
		startDate: doc.start_date,
		dateLabel: isOneDay
			? first.format("dddd, D MMMM")
			: `${first.format("ddd, D MMM")} – ${dayjs(doc.end_date).format("ddd, D MMM")}`,
		timeLabel: timeLabel(doc),
	}
}

function timeLabel(doc: OverviewEventDoc) {
	if (!doc.start_time) return "Time to be announced"
	const times = [doc.start_time, doc.end_time].flatMap((time) => (time ? formatTime(time) : []))
	return `${times.join(" – ")} ${doc.time_zone_label || ""}`.trim()
}

function venueLabels(doc: OverviewEventDoc | null, venue: VenueDoc | null, failed: boolean) {
	if (doc?.medium === "Online")
		return doc.meeting_link
			? { venue: "Online", venueDetail: "Link shared with guests", venueMissing: false }
			: { venue: "Online", venueDetail: "Meeting link missing", venueMissing: true }
	if (doc?.venue)
		return {
			venue: venue?.venue_name || (failed ? doc.venue : "Loading…"),
			venueDetail: venue?.city || venue?.address || "",
			venueMissing: false,
		}
	return { venue: "Venue to be announced", venueDetail: "", venueMissing: true }
}
