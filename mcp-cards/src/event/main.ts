import { callTool, connect, openLink, type Json } from "../shared/bridge"
import {
	actionButton,
	caption,
	fields,
	footer,
	h,
	mount,
	onResult,
	showLoading,
	status,
	title,
} from "../shared/dom"
import { formatDate, formatTimeRange, plural, timeZoneLabel } from "../shared/format"

function whenLabel(event: Json): string {
	if (!event.start_date) return "No date yet"
	const days = [formatDate(event.start_date)]
	if (event.end_date && event.end_date !== event.start_date) days.push(formatDate(event.end_date))
	const times = formatTimeRange(event.start_time, event.end_time)
	const zone = timeZoneLabel(event.time_zone, event.start_date)
	return [days.join(" – "), [times, zone].filter(Boolean).join(" ")].filter(Boolean).join(" · ")
}

function whereLabel(event: Json): string {
	if (event.medium === "Online") return "Online"
	const venue = event.venue
	if (!venue) return "No venue yet"
	return [venue.venue_name, venue.address].filter(Boolean).join(", ")
}

function ticketsLabel(count: number | null | undefined): string | null {
	if (count === null || count === undefined) return null
	return count ? plural(count, "tier") : "No tiers yet"
}

function linkButton(url: string): HTMLElement {
	const button = h("button", { class: "btn", type: "button" }, "Open in Buzz")
	button.addEventListener("click", () => openLink(url))
	return button
}

function eventFooter(event: Json): HTMLElement | null {
	const link = event.manage_url ? linkButton(event.manage_url) : null
	if (event.is_published) return footer("", link)
	// Publishing makes the event page public, so it waits for the user's click.
	const publish =
		event.can_write &&
		actionButton(
			"Publish",
			"Publishing…",
			() => callTool("update_event", { event: event.name, is_published: true }),
			render,
		)
	return footer("Hidden until published", link, publish || null)
}

function render(event: Json) {
	const live = event.is_published ? status("Live", "ok") : status("Draft")
	mount(
		caption(["Event", event.team_name].filter(Boolean).join(" · "), live),
		title(event.title),
		fields([
			["When", whenLabel(event)],
			["Where", whereLabel(event)],
			["Tickets", ticketsLabel(event.ticket_type_count)],
		]),
		eventFooter(event),
	)
}

showLoading("Loading event…")
connect("buzz-event-card", {
	onInput: (args) => showLoading(args.title ? `Setting up ${args.title}…` : "Loading event…"),
	onResult: onResult(render),
	onCancelled: () => showLoading("Cancelled"),
})
