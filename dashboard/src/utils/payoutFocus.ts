const FIELDS = [
	'input:not([type="hidden"]):not([type="checkbox"]):not([tabindex="-1"]):not([aria-hidden="true"])',
	'[role="radio"][tabindex="0"]',
	'[role="radio"]',
].join(",")

const checkedRadio = (field: Element) =>
	field.closest('[role="radiogroup"]')?.querySelector<HTMLElement>('[data-state="checked"]')

const isEmpty = (field: HTMLElement) =>
	field instanceof HTMLInputElement ? !field.value : !checkedRadio(field)

/** Puts the cursor on the first field with an error, else the first empty one, else the first. */
export function focusPayoutStep(form: HTMLElement | null | undefined) {
	const step = form?.querySelector<HTMLElement>("[data-step]")
	if (!form || !step) return
	const scope = form.querySelector<HTMLElement>("[data-invalid]") ?? step
	const fields = [...scope.querySelectorAll<HTMLElement>(FIELDS)]
	const field = fields.find(isEmpty) ?? fields[0]
	const target =
		(field && (checkedRadio(field) ?? field)) ??
		scope.querySelector<HTMLElement>('[type="checkbox"]') ??
		form.querySelector<HTMLElement>('[type="submit"]')
	target?.focus({ preventScroll: true })
}

/** Brings the whole field into view, its message included, not only the box with the cursor. */
export function scrollToPayoutError(form: HTMLElement | null | undefined) {
	const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches
	form
		?.querySelector("[data-invalid]")
		?.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" })
}
