import { type Json } from "../shared/bridge"
import { caption, footer, item, list, mount, span, status, title } from "../shared/dom"

const LAYOUT_TYPES = new Set(["Heading", "Paragraph", "Divider", "Page Break"])

function questionItem(question: Json, changed: string | null, action: string | null): HTMLElement {
	const isNew = changed !== null && (question.fieldname === changed || question.label === changed)
	const kind = question.is_standard ? "Standard" : (question.fieldtype ?? "")
	return item(
		[
			span(question.enabled ? (isNew ? "strong" : "") : "muted", question.label),
			question.mandatory ? span("muted", " *") : null,
		],
		isNew
			? span("dot warn", action === "add_field" ? "Added" : "Changed")
			: span("muted", question.enabled ? kind : "Hidden"),
	)
}

export function renderForm(form: Json, changed: string | null, action: string | null) {
	const questions = (form.questions ?? []).filter(
		(question: Json) => !LAYOUT_TYPES.has(question.fieldtype),
	)
	const open = form.is_closed ? status("Closed") : status("Open", "ok")
	mount(
		caption("Form", open),
		title(form.title),
		list(questions.map((question: Json) => questionItem(question, changed, action))) ??
			footer("No questions yet."),
	)
}
