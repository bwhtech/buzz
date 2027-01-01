import { dayjs, dayjsLocal } from "frappe-ui"

import type { CurrencyAmount, PayoutAccount, RemovalImpact } from "@/types"

export function bankLabel(account: PayoutAccount) {
	const { bank_name, bank_account_last4 } = account
	return bank_name && bank_account_last4
		? `${bank_name} •• ${bank_account_last4}`
		: __("this account")
}

/** A server time as the reader's own day and clock. */
export function removalMoment(removeAt: string) {
	const at = dayjsLocal(removeAt)
	const time = at.format("h:mm A")
	const fullDate = at.format("D MMM YYYY")
	return {
		time,
		fullDate,
		at: __("{0} at {1}", [fullDate, time]),
		date: at.format("D MMM"),
		isDue: !at.isAfter(dayjs()),
		days: at.startOf("day").diff(dayjs().startOf("day"), "day"),
	}
}

/** Each currency on its own: amounts in different currencies are never added up. */
export function moneyLabel(
	amounts: CurrencyAmount[],
	money: (amount: number, currency: string) => string,
) {
	return amounts.map((item) => money(item.amount, item.currency)).join(" + ")
}

export const isClear = (impact: RemovalImpact) =>
	!impact.money_on_hold.length && !impact.open_requests

export const liveEvents = (impact: RemovalImpact) =>
	impact.events.filter((event) => event.is_published)

const allEvents = (impact: RemovalImpact) => [...impact.events, ...impact.other_events]

/** The events still to be paid out, the first to go on top. */
export const heldEvents = (impact: RemovalImpact) =>
	allEvents(impact)
		.filter((event) => event.money_on_hold.length)
		.toSorted((a, b) => (a.hold_until ?? "").localeCompare(b.hold_until ?? ""))

export const askedEvents = (impact: RemovalImpact) =>
	allEvents(impact).filter((event) => event.open_requests)

export const requestsLabel = (count: number) =>
	count === 1 ? __("1 cancellation request") : __("{0} cancellation requests", [String(count)])

export const liveEventsLabel = (count: number) =>
	count === 1 ? __("1 live event") : __("{0} live events", [String(count)])

export const eventsLabel = (count: number) =>
	count === 1 ? __("1 event") : __("{0} events", [String(count)])

/** What to say once a hold has ended, or null while it runs. */
export function endedHoldLabel(holdUntil: string) {
	const until = dayjsLocal(holdUntil)
	if (until.isAfter(dayjs())) return null
	// Payouts go out every hour, so one this far behind is stuck.
	return until.isBefore(dayjs().subtract(2, "day"))
		? __("Payout is late. Contact support.")
		: __("Payout is on its way")
}

/** How long is left to refund before the money goes out. */
export function refundWindow(holdUntil: string) {
	const ended = endedHoldLabel(holdUntil)
	if (ended) return ended
	const until = dayjsLocal(holdUntil)
	const days = until.startOf("day").diff(dayjs().startOf("day"), "day")
	if (days === 0) return __("Last day to refund")
	return days === 1 ? __("1 day left to refund") : __("{0} days left to refund", [String(days)])
}
