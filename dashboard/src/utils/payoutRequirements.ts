import type { PayoutAccount, PayoutRequirement } from "@/types"

export type PayoutStepId = "business" | "activity" | "legal" | "address" | "bank" | "review"

export interface PayoutFix {
	// Unset when the form has no field for it.
	step?: PayoutStepId
	title: string
	detail: string
}

// A refusal that names no field: any answer may be the wrong one.
type FixTarget = PayoutStepId | "any" | undefined

function targetOf({ field_reference: field }: PayoutRequirement): FixTarget {
	if (!field) return "any"
	if (field.startsWith("settlements")) return "bank"
	// A proof is a document, which the form does not collect.
	if (field.includes("proof") || field.includes("document")) return undefined
	if (/category|business_model/.test(field)) return "activity"
	if (field.includes("business_type")) return "business"
	if (field.includes("address")) return "address"
	if (/pan|gst|legal|name|email|phone/.test(field)) return "legal"
	return undefined
}

function fixFor(step: FixTarget): PayoutFix {
	switch (step) {
		case "any":
			return {
				step: "business",
				title: __("Check your details"),
				detail: __("Correct any mistakes and send them again."),
			}
		case "business":
			return {
				step,
				title: __("Check your organizer type"),
				detail: __("Pick the type that matches your PAN."),
			}
		case "activity":
			return {
				step,
				title: __("Pick what you run again"),
				detail: __("Choose the closest match."),
			}
		case "bank":
			return {
				step,
				title: __("Fix your bank account"),
				detail: __("Correct the account number, IFSC or name on the account."),
			}
		case "address":
			return {
				step,
				title: __("Fix your address"),
				detail: __("Enter your registered address again."),
			}
		case "legal":
			return {
				step,
				title: __("Fix your legal details"),
				detail: __("Correct your name, PAN or contact details."),
			}
		default:
			return {
				title: __("Send more information"),
				detail: __("Contact support to send it. This form can’t."),
			}
	}
}

/** What the team has to do, once per step however many fields the gateway listed. */
export function payoutFixes(account: PayoutAccount | null): PayoutFix[] {
	if (account?.status !== "Needs Clarification") return []
	const targets = new Set<FixTarget>(account.requirements.map(targetOf))
	if (!targets.size) targets.add("any")
	return [...targets].map(fixFor)
}
