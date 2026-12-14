import { connect, toolName, type Json } from "../shared/bridge"
import {
	caption,
	footer,
	item,
	list,
	mount,
	onResult,
	showLoading,
	span,
	status,
	title,
} from "../shared/dom"

const LAYOUT_TYPES = new Set(["Heading", "Paragraph", "Divider", "Page Break"])

// The question the tool just added or changed, so the card can mark it.
let changed: string | null = null

function questionItem(question: Json): HTMLElement {
	const isNew = changed !== null && (question.fieldname === changed || question.label === changed)
	const kind = question.is_standard ? "Standard" : (question.fieldtype ?? "")
	return item(
		[
			span(question.enabled ? (isNew ? "strong" : "") : "muted", question.label),
			question.mandatory ? span("muted", " *") : null,
		],
		isNew
			? span("dot warn", toolName() === "add_form_field" ? "Added" : "Changed")
			: span("muted", question.enabled ? kind : "Hidden"),
	)
}

function render(form: Json) {
	const questions = (form.questions ?? []).filter(
		(question: Json) => !LAYOUT_TYPES.has(question.fieldtype),
	)
	const open = form.is_closed ? status("Closed") : status("Open", "ok")
	mount(
		caption("Form", open),
		title(form.title),
		list(questions.map(questionItem)),
		questions.length ? null : footer("No questions yet."),
	)
}

showLoading("Loading form…")
connect("buzz-form-card", {
	onInput: (args) => {
		changed = args.fieldname ?? args.label ?? null
		showLoading("Updating form…")
	},
	onResult: onResult(render),
	onCancelled: () => showLoading("Cancelled"),
})
