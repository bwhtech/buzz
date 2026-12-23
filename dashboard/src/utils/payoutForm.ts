import type { PayoutDetails } from "@/types"
import { parsePhone } from "@/utils/phone"

export const emptyPayoutForm = () => ({
	type: "",
	category: "",
	legal_name: "",
	pan: "",
	gstin: "",
	contact_name: "",
	email: "",
	phone: "",
	line1: "",
	line2: "",
	postal_code: "",
	city: "",
	state: "",
	account: "",
	confirm_account: "",
	ifsc: "",
	holder: "",
})
export type PayoutForm = ReturnType<typeof emptyPayoutForm>
export type PayoutFieldKey = keyof PayoutForm

export interface PayoutField {
	label: (form: PayoutForm) => string
	placeholder?: () => string
	help?: (form: PayoutForm) => string
	optional?: boolean
	// Shares its row with the next field.
	half?: boolean
	// What may be typed: capitals and digits, or digits alone.
	accepts?: "code" | "digits"
	maxLength?: number
	// Hidden but for its last four characters on the review step.
	masked?: boolean
	check?: (value: string, form: PayoutForm) => string
}

const PATTERNS = {
	pan: /^[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z]$/,
	gstin: /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/,
	email: /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
	pinCode: /^[1-9]\d{5}$/,
	account: /^\d{9,18}$/,
	ifsc: /^[A-Z]{4}0[A-Z0-9]{6}$/,
	indianMobile: /^[6-9]\d{9}$/,
	phone: /^\d{6,12}$/,
}
export const isPinCode = (value: string) => PATTERNS.pinCode.test(value)
export const isIfsc = (value: string) => PATTERNS.ifsc.test(value)

const isPerson = (form: PayoutForm) => ["individual", "proprietorship"].includes(form.type)

// The fourth letter of a PAN says who holds it. Types left out can hold more than one kind.
const PAN_HOLDER_LETTER: Record<string, string> = {
	individual: "P",
	proprietorship: "P",
	partnership: "F",
	llp: "F",
	private_limited: "C",
	public_limited: "C",
}

function checkPan(value: string, form: PayoutForm) {
	if (!PATTERNS.pan.test(value)) return __("Enter a valid PAN, like ABCPR1234F.")
	const letter = PAN_HOLDER_LETTER[form.type]
	if (!letter || value[3] === letter) return ""
	if (letter === "P") return __("This isn’t a person’s PAN. Check your PAN or organizer type.")
	if (letter === "F") return __("This isn’t a firm’s PAN. Check your PAN or organizer type.")
	return __("This isn’t a company’s PAN. Check your PAN or organizer type.")
}

function checkGstin(value: string, form: PayoutForm) {
	if (!PATTERNS.gstin.test(value)) return __("Enter a valid GSTIN, like 29ABCPR1234F1Z5.")
	return value.slice(2, 12) === form.pan ? "" : __("This GSTIN doesn’t match your PAN.")
}

function checkPhone(value: string) {
	const { dialCode, localNumber } = parsePhone(value)
	const pattern = dialCode === "+91" ? PATTERNS.indianMobile : PATTERNS.phone
	return pattern.test(localNumber) ? "" : __("Enter a valid phone number.")
}

export const payoutFields: Record<PayoutFieldKey, PayoutField> = {
	type: { label: () => __("Organizer type") },
	category: { label: () => __("What you run"), placeholder: () => __("Search") },
	legal_name: {
		label: (form) => (isPerson(form) ? __("Your full name") : __("Registered business name")),
		help: (form) =>
			isPerson(form) ? __("As on your PAN card.") : __("As on the business PAN card."),
	},
	pan: {
		label: (form) => (isPerson(form) ? __("Your PAN") : __("Business PAN")),
		placeholder: () => "ABCDE1234F",
		accepts: "code",
		maxLength: 10,
		masked: true,
		check: checkPan,
	},
	gstin: {
		label: () => __("GSTIN"),
		placeholder: () => "29ABCDE1234F1Z5",
		optional: true,
		accepts: "code",
		maxLength: 15,
		check: checkGstin,
	},
	contact_name: { label: () => __("Your name") },
	email: {
		label: () => __("Your email"),
		half: true,
		check: (value) => (PATTERNS.email.test(value) ? "" : __("Enter a valid email.")),
	},
	phone: { label: () => __("Your phone"), half: true, check: checkPhone },
	line1: { label: () => __("Address"), placeholder: () => __("Building and street") },
	line2: {
		label: () => __("Area"),
		placeholder: () => __("Area or landmark"),
		optional: true,
	},
	postal_code: {
		label: () => __("PIN code"),
		placeholder: () => "560038",
		accepts: "digits",
		maxLength: 6,
		check: (value) => (isPinCode(value) ? "" : __("Enter a 6-digit PIN code.")),
	},
	city: { label: () => __("City"), half: true },
	state: { label: () => __("State"), placeholder: () => __("Search states"), half: true },
	account: {
		label: () => __("Account number"),
		accepts: "digits",
		maxLength: 18,
		masked: true,
		check: (value) => (PATTERNS.account.test(value) ? "" : __("Enter 9 to 18 digits.")),
	},
	confirm_account: {
		label: () => __("Confirm account number"),
		accepts: "digits",
		maxLength: 18,
		check: (value, form) => (value === form.account ? "" : __("The account numbers don’t match.")),
	},
	ifsc: {
		label: () => __("IFSC"),
		placeholder: () => "HDFC0000123",
		help: () => __("Find it in your bank app or cheque book."),
		accepts: "code",
		maxLength: 11,
		check: (value) => (isIfsc(value) ? "" : __("Enter a valid IFSC, like HDFC0000123.")),
	},
	holder: { label: () => __("Name on the account"), help: () => __("It must match your PAN.") },
}

/** What was typed, less the characters the field refuses. */
export function cleanPayoutText(key: PayoutFieldKey, raw: string): string {
	const { accepts, maxLength } = payoutFields[key]
	let text = raw
	if (accepts === "digits") text = text.replace(/\D/g, "")
	if (accepts === "code") text = text.replace(/[^a-z0-9]/gi, "").toUpperCase()
	return maxLength ? text.slice(0, maxLength) : text
}

export function isPayoutFieldAsked(key: PayoutFieldKey, form: PayoutForm): boolean {
	// An individual is their own contact, and has no business to register for GST.
	if (key === "contact_name" || key === "gstin") return form.type !== "individual"
	// The PIN code fills these in, so they wait for it.
	if (key === "city" || key === "state") return isPinCode(form.postal_code) || Boolean(form.city)
	return true
}

export function payoutFieldError(key: PayoutFieldKey, form: PayoutForm): string {
	const value = form[key].trim()
	const { check, optional } = payoutFields[key]
	if (value) return check?.(value, form) ?? ""
	if (optional) return ""
	return key === "type" || key === "category" ? __("Pick one.") : __("Fill this in.")
}

/** Built only once the terms are accepted. */
export function payoutDetails(form: PayoutForm): PayoutDetails {
	const text = Object.fromEntries(
		Object.entries(form).map(([key, value]) => [key, value.trim()]),
	) as PayoutForm
	const [category, subcategory] = text.category.split("/")
	const isIndividual = text.type === "individual"
	return {
		business_type: text.type,
		business_category: category,
		business_subcategory: subcategory,
		legal_name: text.legal_name,
		contact_name: isIndividual ? text.legal_name : text.contact_name,
		email: text.email,
		// The gateway takes a plain international number, without Frappe's hyphen.
		phone: text.phone.replace("-", ""),
		pan: text.pan,
		gstin: (!isIndividual && text.gstin) || null,
		address: {
			line1: text.line1,
			line2: text.line2 || null,
			city: text.city,
			state: text.state,
			postal_code: text.postal_code,
			country: "IN",
		},
		bank_account_number: text.account,
		ifsc_code: text.ifsc,
		beneficiary_name: text.holder,
		terms_accepted: true,
	}
}
