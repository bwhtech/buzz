import type { PayoutStatus } from "@/types"
import type { PayoutFix } from "@/utils/payoutRequirements"

export interface PayoutText {
	title: string
	detail: string
}

export interface PayoutBadge {
	label: string
	theme: "gray" | "green" | "amber" | "red"
}

function fixText(gateway: string, fixes: PayoutFix[]): PayoutText {
	if (fixes.length > 1)
		return {
			title: __("Fix {0} things to get paid", [String(fixes.length)]),
			detail: __("{0} rejected some of your details.", [gateway]),
		}
	if (fixes[0]?.step) return fixes[0]
	return {
		title: __("{0} needs one more thing", [gateway]),
		detail: __("Contact support to send it. This form can’t."),
	}
}

/** What an Owner reads about their team's payouts. */
export function ownerPayoutText(
	status: PayoutStatus,
	gateway: string,
	fixes: PayoutFix[],
): PayoutText {
	switch (status) {
		case "Incomplete":
			return {
				title: __("Finish your payout setup"),
				detail: __("{0} didn’t get all your details. Send them again.", [gateway]),
			}
		case "Pending":
			return {
				title: __("{0} is checking your details", [gateway]),
				detail: __("Sell tickets now. Only sales made after approval go to your bank account."),
			}
		case "Approved":
			return {
				title: __("{0} approved your account", [gateway]),
				detail: __("Payouts start soon. Sales made before then don’t go to your bank account."),
			}
		case "Needs Clarification":
			return fixText(gateway, fixes)
		case "Active":
			return {
				title: __("Payouts are active on your account"),
				detail: __("{0} sends your ticket sales to your bank account.", [gateway]),
			}
		case "Suspended":
			return {
				title: __("{0} stopped your payouts", [gateway]),
				detail: __("Contact support to turn them back on."),
			}
	}
}

/** The same news for the rest of the team, who can only ask an Owner to act on it. */
export function memberPayoutText(status: PayoutStatus | null, gateway: string): PayoutText {
	switch (status) {
		case "Active":
			return {
				title: __("Payouts are active"),
				detail: __(
					"{0} sends ticket sales to your team’s bank account. Only owners can change it.",
					[gateway],
				),
			}
		case "Pending":
			return {
				title: __("{0} is checking your team’s details", [gateway]),
				detail: __("Sell tickets now. Only owners can change payouts."),
			}
		case "Approved":
			return {
				title: __("{0} approved your team’s account", [gateway]),
				detail: __("Payouts start soon. Only owners can change them."),
			}
		case "Needs Clarification":
			return {
				title: __("{0} needs more details", [gateway]),
				detail: __("Ask a team owner to open this page and fix them."),
			}
		case "Suspended":
			return {
				title: __("{0} stopped your team’s payouts", [gateway]),
				detail: __("Ask a team owner to contact support."),
			}
		default:
			return {
				title: __("Payouts aren’t set up yet"),
				detail: __("Ask a team owner to add a bank account."),
			}
	}
}

export function payoutBadge(status: PayoutStatus | null): PayoutBadge {
	switch (status) {
		case "Active":
			return { label: __("Active"), theme: "green" }
		case "Pending":
			return { label: __("In review"), theme: "gray" }
		case "Approved":
			return { label: __("Starts soon"), theme: "gray" }
		case "Needs Clarification":
			return { label: __("Needs a fix"), theme: "amber" }
		case "Suspended":
			return { label: __("Off"), theme: "red" }
		default:
			return { label: __("Not set up"), theme: "gray" }
	}
}
