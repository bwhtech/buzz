import { callTool, type Json } from "../shared/bridge"
import { actionButton, caption, fields, footer, h, mount, span, status, title } from "../shared/dom"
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

export function renderAnnouncementDraft(draft: Json) {
	const noun = AUDIENCE_NOUN[draft.audience] ?? "recipient"
	const ready = draft.can_send && draft.subject && draft.message && draft.count > 0
	// Sending emails people, so it waits for the user's click, and the server refuses it
	// if the count changed since the user saw it.
	const send =
		ready &&
		actionButton(
			`Send to ${plural(draft.count, noun)}`,
			"Sending…",
			() =>
				callTool("send_announcement", {
					event: draft.event,
					audience: draft.audience,
					filters: draft.filters,
					subject: draft.subject,
					message: draft.message,
					expected_recipient_count: draft.count,
				}),
			renderAnnouncementSent,
		)
	const note = ready
		? "Nothing goes out until you send"
		: !draft.can_send
			? "Preview only"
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

export function renderAnnouncementSent(sent: Json) {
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
