import "../shared/card.css"
import { connect, toolName, type Json } from "../shared/bridge"
import { footer, h, icon, mount, onResult, pill, showLoading, staggerAll, titleBlock } from "../shared/dom"
import { plural } from "../shared/format"

const LAYOUT_TYPES = new Set(["Heading", "Paragraph", "Divider", "Page Break"])
const ICON_FOR_TYPE: Record<string, Parameters<typeof icon>[0]> = {
	Email: "mail",
	URL: "link",
	Phone: "phone",
	Select: "list",
	"Multi Select": "list",
	Radio: "list",
	Date: "calendar",
}

// The question the tool just added or changed, so the card can mark it.
let changed: string | null = null

function questionRow(question: Json): HTMLElement {
	const hidden = !question.enabled
	const isNew = changed !== null && (question.fieldname === changed || question.label === changed)
	const kind = question.is_standard ? "Standard" : question.fieldtype
	return h(
		"div",
		{ class: "row" },
		icon(ICON_FOR_TYPE[question.fieldtype] ?? "text"),
		h("span", { class: hidden ? "value meta" : isNew ? "value strong" : "value" }, question.label),
		question.mandatory ? h("span", { class: "meta" }, "Required") : null,
		hidden ? pill("Hidden") : isNew ? pill(toolName() === "add_form_field" ? "New" : "Changed", "new") : h("span", { class: "meta" }, kind ?? ""),
	)
}

function render(form: Json) {
	const questions = (form.questions ?? []).filter((question: Json) => !LAYOUT_TYPES.has(question.fieldtype))
	const rows = questions.map(questionRow)
	staggerAll(rows, 50, 20)
	const shown = questions.filter((question: Json) => question.enabled).length
	const badge = form.is_closed ? pill("Closed") : pill("Open", "ok")
	const note = form.is_closed ? "The form is closed; nobody can submit it." : "People can submit this form now."
	mount(...titleBlock(form.title, badge, plural(shown, "question")), h("div", { class: "rows" }, ...rows), footer(note))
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
