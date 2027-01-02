import type { EventAccess, EventSection, EventTicketTypes } from "@/types"
import { canCreateEvents, canManageMembers } from "@/utils/teamRoles"

import type { OverviewEventDoc } from "./overviewData"

export type Phase = "promote" | "selling" | "today" | "over"

export type StepKey =
	| "tickets"
	| "location"
	| "link"
	| "page"
	| "payments"
	| "questions"
	| "team"
	| "talks"
	| "share"
	| "invite"
	| "announce"
	| "schedule"
	| "coupons"
	| "checkin"
	| "guests"
	| "update"
	| "thanks"
	| "attendance"
	| "transactions"
	| "again"

/** Something a host can do next, and the page that does it. */
export interface NextStep {
	key: StepKey
	title: string
	hint: string
	icon: string
	// Left out where the overview does the step itself.
	page?: string
	// Shown only to someone who can edit this section of the event.
	section?: EventSection
}

const STEPS: NextStep[] = [
	{
		key: "tickets",
		title: "Create your first ticket",
		hint: "Free or paid. Guests can register once it's there.",
		icon: "lucide-ticket",
		page: "event-tickets",
		section: "ticketing",
	},
	{
		key: "location",
		title: "Add the venue",
		hint: "So guests know where to go.",
		icon: "lucide-map-pin",
		section: "details",
	},
	{
		key: "link",
		title: "Add the meeting link",
		hint: "So guests can join online.",
		icon: "lucide-video",
		page: "event-details",
		section: "details",
	},
	{
		key: "page",
		title: "Finish the event page",
		hint: "People look for a banner and a description.",
		icon: "lucide-image",
		page: "event-details",
		section: "details",
	},
	{
		key: "payments",
		title: "Connect payments",
		hint: "Paid tickets can't sell without it.",
		icon: "lucide-credit-card",
		page: "event-payments",
		section: "ticketing",
	},
	{
		key: "questions",
		title: "Ask guests a question",
		hint: "T-shirt size, food, company: anything you need.",
		icon: "lucide-list-checks",
		page: "event-settings",
		section: "details",
	},
	{
		key: "team",
		title: "Invite your team",
		hint: "Let others help you run this event.",
		icon: "lucide-user-plus",
		page: "event-settings",
		section: "details",
	},
	{
		key: "talks",
		title: "Open a call for talks",
		hint: "Let speakers send you their ideas.",
		icon: "lucide-mic",
		page: "event-talks",
		section: "talks",
	},
	{
		key: "share",
		title: "Share the event link",
		hint: "Copy it and send it to your group.",
		icon: "lucide-link",
	},
	{
		key: "invite",
		title: "Invite guests",
		hint: "Email people, or bring them from a past event.",
		icon: "lucide-mail-plus",
		page: "event-guests",
		section: "guests",
	},
	{
		key: "announce",
		title: "Message your guests",
		hint: "One email to everyone who registered.",
		icon: "lucide-megaphone",
		page: "event-communications",
		section: "communications",
	},
	{
		key: "schedule",
		title: "Build the schedule",
		hint: "Talks and breaks, in order.",
		icon: "lucide-calendar-days",
		page: "event-schedule",
		section: "talks",
	},
	{
		key: "coupons",
		title: "Create a coupon",
		hint: "A lower price for students or early birds.",
		icon: "lucide-ticket-percent",
		page: "event-coupons",
		section: "ticketing",
	},
	{
		key: "checkin",
		title: "Start check-in",
		hint: "Scan tickets at the door.",
		icon: "lucide-scan-line",
		page: "event-check-in",
		section: "guests",
	},
	{
		key: "guests",
		title: "Open the guest list",
		hint: "Find someone by name or email.",
		icon: "lucide-users-round",
		page: "event-guests",
		section: "guests",
	},
	{
		key: "update",
		title: "Send a last-minute update",
		hint: "Directions, parking or a room change.",
		icon: "lucide-megaphone",
		page: "event-communications",
		section: "communications",
	},
	{
		key: "thanks",
		title: "Thank your guests",
		hint: "Send a note with slides or photos.",
		icon: "lucide-heart",
		page: "event-communications",
		section: "communications",
	},
	{
		key: "attendance",
		title: "See who came",
		hint: "Check-ins next to registrations.",
		icon: "lucide-user-check",
		page: "event-check-in",
		section: "guests",
	},
	{
		key: "transactions",
		title: "Review the money",
		hint: "Every payment and refund.",
		icon: "lucide-arrow-left-right",
		page: "event-transactions",
		section: "payments",
	},
	{
		key: "again",
		title: "Plan the next one",
		hint: "Start a new event.",
		icon: "lucide-calendar-plus",
		page: "create-event",
	},
]

// What is missing comes first, until the event is over; then what usually follows.
const REQUIRED: StepKey[] = ["tickets", "location", "link", "page", "payments"]
const SUGGESTED: Record<Phase, StepKey[]> = {
	promote: ["share", "invite", "schedule", "questions", "team", "coupons", "talks"],
	selling: ["announce", "schedule", "share", "coupons", "invite", "questions", "team", "talks"],
	today: ["checkin", "guests", "update"],
	over: ["thanks", "attendance", "transactions", "again"],
}

/** What the steps are worked out from. */
export interface StepFacts {
	doc: OverviewEventDoc
	ticketing: Pick<EventTicketTypes, "ticket_types" | "payment_providers" | "registration_form">
	access: EventAccess
	phase: Phase
	// The user's role in the event's team; an event collaborator has none.
	teamRole: string | undefined
	hasTeam: boolean
	proposalCount: number
}

// Steps that are finished, or that this event has no use for: a venue online, a gateway or
// coupons for free tickets, sharing a page that is offline. Or the team role is too low.
function isSettled({ doc, ticketing, teamRole, hasTeam, proposalCount }: StepFacts) {
	const isOnline = doc.medium === "Online"
	const isFree = !ticketing.ticket_types.some((type) => type.prices.some(({ price }) => price > 0))
	const settled: Partial<Record<StepKey, boolean>> = {
		tickets: ticketing.ticket_types.length > 0,
		location: isOnline || Boolean(doc.venue),
		link: !isOnline || Boolean(doc.meeting_link),
		page: Boolean(doc.banner_image && doc.about?.replace(/<[^>]+>/g, "").trim()),
		payments: isFree || ticketing.payment_providers.length > 0,
		questions: Boolean(ticketing.registration_form),
		team: hasTeam || !canManageMembers(teamRole),
		talks: proposalCount > 0,
		share: !doc.is_published || !doc.route,
		coupons: isFree,
		transactions: isFree,
		again: !canCreateEvents(teamRole),
	}
	return (key: StepKey) => Boolean(settled[key])
}

/** The steps worth showing this user now, most useful first. */
export function nextSteps(facts: StepFacts): NextStep[] {
	const settled = isSettled(facts)
	const missing = facts.phase === "over" ? [] : REQUIRED
	return [...missing, ...SUGGESTED[facts.phase]]
		.filter((key) => !settled(key))
		.flatMap((key) => STEPS.find((step) => step.key === key) ?? [])
		.filter(({ section }) => !section || facts.access[section] === "Edit")
}
