import { callTool, connect, type Json } from "../shared/bridge"
import {
	actionButton,
	caption,
	fields,
	footer,
	h,
	mount,
	onResult,
	showLoading,
	span,
	status,
	title,
} from "../shared/dom"
import { formatCount, plural } from "../shared/format"

const AUDIENCE_NOUN: Record<string, string> = {
	Guests: "guest",
	Speakers: "speaker",
	Sponsors: "sponsor",
}

function audienceLabel(draft: Json): string {
	const audience: string = draft.audience ?? "Recipients"
	return draft.filters && draft.filters !== "[]"
		? `${audience}, filtered`
		: `All ${audience.toLowerCase()}`
}

function message(text: string | undefined): HTMLElement | null {
	return text ? h("p", { class: "message" }, text) : null
}

// The count from count_announcement_recipients, with the draft it was asked for.
function renderDraft(draft: Json) {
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
	const note = ready
		? "Nothing goes out until you send"
		: draft.count
			? "Add a subject and message to send"
			: "Nobody matches this audience"
	mount(
		caption("Announcement", status("Draft")),
		fields([
			["To", [audienceLabel(draft), " · ", span("num", formatCount(draft.count ?? 0))]],
			["Subject", draft.subject && span("strong", draft.subject)],
		]),
		message(draft.message),
		footer(note, send || null),
	)
}

// A sent or scheduled announcement from send_event_announcement.
function renderSent(sent: Json) {
	const recipients = plural(sent.recipient_count, "recipient")
	const note = sent.scheduled_at
		? `Goes to ${recipients} on ${sent.scheduled_at}`
		: `Sent to ${recipients}${sent.sent_by ? ` by ${sent.sent_by}` : ""}`
	mount(
		caption("Announcement", status(sent.scheduled_at ? "Scheduled" : "Sent", "ok")),
		sent.subject ? title(sent.subject) : null,
		message(sent.message),
		footer(note),
	)
}

showLoading("Counting recipients…")
connect("buzz-announcement-card", {
	onInput: (args) =>
		showLoading(args.expected_recipient_count ? "Sending announcement…" : "Counting recipients…"),
	onResult: onResult((data) => ("recipient_count" in data ? renderSent(data) : renderDraft(data))),
	onCancelled: () => showLoading("Cancelled"),
})
