import { callTool, connect, openLink, type Json } from "../shared/bridge"
import {
	actionButton,
	footer,
	h,
	icon,
	ICON_CALENDAR,
	ICON_EXTERNAL,
	ICON_PIN,
	ICON_TICKET,
	ICON_VIDEO,
	mount,
	onResult,
	pill,
	showLoading,
	staggerAll,
	titleBlock,
} from "../shared/dom"
import { formatDate, formatTimeRange, plural, timeZoneLabel } from "../shared/format"

function row(...children: (Node | string | null | false)[]): HTMLElement {
	return h("div", { class: "row" }, ...children)
}

function dateRow(event: Json): HTMLElement {
	if (!event.start_date)
		return row(icon(ICON_CALENDAR), h("span", { class: "value meta" }, "No date yet"))
	const days = [formatDate(event.start_date)]
	if (event.end_date && event.end_date !== event.start_date) days.push(formatDate(event.end_date))
	const times = formatTimeRange(event.start_time, event.end_time)
	const zone = timeZoneLabel(event.time_zone, event.start_date)
	return row(
		icon(ICON_CALENDAR),
		h(
			"span",
			{ class: "value" },
			h("span", { class: "strong" }, days.join(" – ")),
			times && ` · ${times}`,
		),
		zone && h("span", { class: "meta" }, zone),
	)
}

function placeRow(event: Json): HTMLElement {
	if (event.medium === "Online")
		return row(icon(ICON_VIDEO), h("span", { class: "value strong" }, "Online"))
	const venue = event.venue
	if (!venue) return row(icon(ICON_PIN), h("span", { class: "value meta" }, "No venue yet"))
	return row(
		icon(ICON_PIN),
		h(
			"span",
			{ class: "value" },
			h("span", { class: "strong" }, venue.venue_name),
			venue.address && ` · ${venue.address}`,
		),
	)
}

function ticketRow(count: number | null | undefined): HTMLElement | null {
	if (count === null || count === undefined) return null
	const label = count ? plural(count, "ticket tier") : "No ticket tiers yet"
	return row(icon(ICON_TICKET), h("span", { class: count ? "value" : "value meta" }, label))
}

function linkButton(url: string): HTMLElement {
	const button = h("button", { class: "btn", type: "button" }, icon(ICON_EXTERNAL), "Open in Buzz")
	button.addEventListener("click", () => openLink(url))
	return button
}

function eventFooter(event: Json): HTMLElement {
	const link = event.manage_url ? linkButton(event.manage_url) : null
	if (event.is_published) return footer("The event page is live.", link)
	// Publishing makes the event page public, so it waits for the user's click.
	const publish =
		event.can_write &&
		actionButton(
			"Publish event",
			"Publishing…",
			() => callTool("update_event", { event: event.name, is_published: true }),
			render,
		)
	return footer("The event page stays hidden until you publish.", link, publish || null)
}

function render(event: Json) {
	const rows = [dateRow(event), placeRow(event), ticketRow(event.ticket_type_count)]
	staggerAll(rows)
	const badge = event.is_published ? pill("Live", "ok") : pill("Draft")
	mount(
		...titleBlock(event.title, badge, event.team_name),
		h("div", { class: "rows" }, ...rows),
		eventFooter(event),
	)
}

showLoading("Loading event…")
connect("buzz-event-card", {
	onInput: (args) => showLoading(args.title ? `Setting up ${args.title}…` : "Loading event…"),
	onResult: onResult(render),
	onCancelled: () => showLoading("Cancelled"),
})
