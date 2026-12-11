import "../shared/card.css"
import { callTool, connect, type Json } from "../shared/bridge"
import { actionButton, footer, h, icon, mount, onResult, pill, showLoading, staggerAll, titleBlock } from "../shared/dom"
import { plural } from "../shared/format"

const AUDIENCE_NOUN: Record<string, string> = { Guests: "guest", Speakers: "speaker", Sponsors: "sponsor" }

function audienceLabel(draft: Json): string {
	return draft.filters && draft.filters !== "[]" ? `${draft.audience}, filtered` : `All ${draft.audience.toLowerCase()}`
}

function messageRows(draft: Json): HTMLElement[] {
	return [
		h("div", { class: "row" }, icon("users"), h("span", { class: "value" }, audienceLabel(draft))),
		draft.subject && h("div", { class: "row" }, icon("mail"), h("span", { class: "value strong" }, draft.subject)),
		draft.message && h("div", { class: "row" }, h("p", { class: "value message" }, draft.message)),
	].filter(Boolean) as HTMLElement[]
}

// The count from count_announcement_recipients, with the draft it was asked for.
function renderDraft(draft: Json) {
	const rows = messageRows(draft)
	staggerAll(rows)
	const noun = AUDIENCE_NOUN[draft.audience] ?? "recipient"
	const ready = draft.subject && draft.message && draft.count > 0
	// Sending emails people, so it waits for the user's click, and the server refuses it
	// if the count changed since the user saw it.
	const send =
		ready &&
		actionButton(
			`Send to ${plural(draft.count, noun)}`,
			"Sending…",
			() =>
				callTool("send_event_announcement", {
					event: draft.event,
					audience: draft.audience,
					filters: draft.filters,
					subject: draft.subject,
					message: draft.message,
					expected_recipient_count: draft.count,
				}),
			renderSent,
		)
	const note = ready ? "Nothing is sent until you press Send." : draft.count ? "Ask Claude for a subject and message to send." : "Nobody matches this audience."
	mount(...titleBlock("Announcement", pill(plural(draft.count, noun))), h("div", { class: "rows" }, ...rows), footer(note, send || null))
}

// A sent or scheduled announcement from send_event_announcement.
function renderSent(sent: Json) {
	const rows = messageRows(sent)
	staggerAll(rows)
	const when = sent.scheduled_at ? `Scheduled for ${sent.scheduled_at}` : `Sent by ${sent.sent_by}`
	const badge = pill(sent.scheduled_at ? "Scheduled" : "Sent", "ok")
	mount(...titleBlock("Announcement", badge, plural(sent.recipient_count, "recipient")), h("div", { class: "rows" }, ...rows), footer(when))
}

showLoading("Counting recipients…")
connect("buzz-announcement-card", {
	onInput: (args) => showLoading(args.expected_recipient_count ? "Sending announcement…" : "Counting recipients…"),
	onResult: onResult((data) => ("recipient_count" in data ? renderSent(data) : renderDraft(data))),
	onCancelled: () => showLoading("Cancelled"),
})
