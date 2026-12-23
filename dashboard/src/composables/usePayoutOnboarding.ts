import { computed, inject, type InjectionKey, reactive } from "vue"

import { useBankBranch, usePinCodeArea, useSubmitPayoutAccount } from "@/data/payouts"
import { session } from "@/data/session"
import type { BankBranch, PayoutAccount, PayoutGateway } from "@/types"
import { matchIndianState } from "@/utils/payoutChoices"
import {
	cleanPayoutText,
	emptyPayoutForm,
	isIfsc,
	isPayoutFieldAsked,
	isPinCode,
	payoutDetails,
	type PayoutFieldKey,
	payoutFieldError,
} from "@/utils/payoutForm"
import { type PayoutFix, payoutFixes, type PayoutStepId } from "@/utils/payoutRequirements"
import { serverErrorMessage } from "@/utils/serverError"

export interface PayoutStep {
	id: PayoutStepId
	label: string
	icon: string
	title: string
	description: string
	fields: PayoutFieldKey[]
}

const payoutSteps = (): PayoutStep[] => [
	{
		id: "business",
		label: __("About you"),
		icon: "lucide-briefcase",
		title: __("Tell us about you"),
		description: __("Pick what matches your PAN."),
		fields: ["type", "category"],
	},
	{
		id: "legal",
		label: __("Legal details"),
		icon: "lucide-id-card",
		title: __("Your legal details"),
		description: __("Enter them as on your PAN card."),
		fields: ["legal_name", "pan", "gstin", "contact_name", "email", "phone"],
	},
	{
		id: "address",
		label: __("Address"),
		icon: "lucide-map-pin",
		title: __("Your registered address"),
		description: __("Enter your PIN code and we’ll find your city and state."),
		fields: ["line1", "line2", "postal_code", "city", "state"],
	},
	{
		id: "bank",
		label: __("Bank account"),
		icon: "lucide-landmark",
		title: __("Your bank account"),
		description: __("Your ticket sales are paid into this account."),
		fields: ["account", "confirm_account", "ifsc", "holder"],
	},
	{
		id: "review",
		label: __("Review"),
		icon: "lucide-list-checks",
		title: __("Check your details"),
		description: __("Make sure they match your PAN and bank account."),
		fields: [],
	},
]

const blankForm = () => ({
	...emptyPayoutForm(),
	contact_name: session.fullName,
	email: session.email,
})

const blankState = () => ({
	index: 0,
	// The furthest step reached. Finished steps stay open to click.
	reached: 0,
	direction: 1,
	form: blankForm(),
	termsAccepted: false,
	left: {} as Partial<Record<PayoutFieldKey, boolean>>,
	tried: {} as Partial<Record<PayoutStepId, boolean>>,
	branch: null as BankBranch | null,
	// Asking whether to throw the answers away.
	leaving: false,
	error: "",
	// An account exists, but its details are not kept, so all of them are asked for again.
	again: false,
	refused: false,
	// What the gateway wants corrected, shown on the step it belongs to.
	fixes: [] as PayoutFix[],
	// Set once the details are sent, which shows the last screen.
	result: null as PayoutAccount | null,
})

/** The payout form for one team: its answers, where the owner is in it, and sending it. */
export function usePayoutOnboarding(
	team: string,
	gatewayName: string,
	gateway: () => PayoutGateway | undefined,
	onSubmitted: (account: PayoutAccount) => void,
) {
	const steps = payoutSteps()
	const state = reactive({ open: false, ...blankState() })

	const submission = useSubmitPayoutAccount()
	const branchLookup = useBankBranch()
	const areaLookup = usePinCodeArea()

	const step = computed(() => steps[state.index])
	const isLast = computed(() => state.index === steps.length - 1)
	const isDone = computed(() => state.result !== null)
	const sending = computed(() => submission.loading)
	const isDirty = computed(() => JSON.stringify(state.form) !== JSON.stringify(blankForm()))

	const asked = (item: PayoutStep) =>
		item.fields.filter((key) => isPayoutFieldAsked(key, state.form))
	const isValid = (item: PayoutStep) =>
		asked(item).every((key) => !payoutFieldError(key, state.form))
	const isFinished = (index: number) => index < state.reached && isValid(steps[index])

	/** A field complains once it is left with an answer, or once Continue was tried. */
	function visibleError(key: PayoutFieldKey) {
		return state.left[key] || state.tried[step.value.id] ? payoutFieldError(key, state.form) : ""
	}

	/** Answers survive closing only while the gateway wants them corrected. */
	function open(at?: PayoutStepId, account: PayoutAccount | null = null) {
		const correcting = [state.result, account].every(
			(item) => item?.status === "Needs Clarification",
		)
		if (!correcting)
			Object.assign(state, blankState(), {
				again: Boolean(account),
				refused: account?.status === "Incomplete",
				fixes: payoutFixes(account),
			})
		else fix(at)
		state.open = true
	}

	function fix(at?: PayoutStepId) {
		state.fixes = payoutFixes(state.result)
		state.result = null
		state.termsAccepted = false
		goTo(
			Math.max(
				0,
				steps.findIndex((item) => item.id === at),
			),
		)
	}

	function goTo(index: number) {
		if (index > state.reached || sending.value) return
		state.direction = index < state.index ? -1 : 1
		state.error = ""
		state.index = index
	}

	function set(key: PayoutFieldKey, raw: string) {
		const value = cleanPayoutText(key, raw)
		if (value === state.form[key]) return
		state.form[key] = value
		if (key === "postal_code") fillArea(value)
		if (key === "ifsc") findBranch(value)
	}

	async function fillArea(pinCode: string) {
		if (!isPinCode(pinCode)) return
		Object.assign(state.form, { city: "", state: "" })
		const area = await areaLookup.submit({ pin_code: pinCode }).catch(() => null)
		// The PIN code may have changed, or the answers been typed, while this was in flight.
		if (!area || state.form.postal_code !== pinCode) return
		state.form.city ||= area.city
		state.form.state ||= matchIndianState(area.state)
	}

	async function findBranch(ifsc: string) {
		state.branch = null
		if (!isIfsc(ifsc)) return
		const branch = await branchLookup.submit({ ifsc }).catch(() => null)
		if (state.form.ifsc === ifsc) state.branch = branch
	}

	function next() {
		if (sending.value || state.leaving || isDone.value) return
		state.tried[step.value.id] = true
		if (!isValid(step.value)) return
		if (isLast.value) return submit()
		state.reached = Math.max(state.reached, state.index + 1)
		goTo(state.index + 1)
	}

	async function submit() {
		// An answer on an earlier step can stop being valid after a later change.
		const broken = steps.findIndex((item) => !isValid(item))
		if (broken >= 0) {
			state.tried[steps[broken].id] = true
			return goTo(broken)
		}
		if (!state.termsAccepted) {
			state.error = __("Accept the terms to continue.")
			return
		}
		state.error = ""
		const account = await submission
			.submit({ team, gateway: gatewayName, details: payoutDetails(state.form) })
			.catch(() => null)
		if (submission.error || !account) {
			state.error =
				serverErrorMessage(submission.error) || __("Could not send your details. Try again.")
			return
		}
		state.direction = 1
		state.result = account
		onSubmitted(account)
	}

	function requestClose() {
		if (sending.value) return
		if (isDirty.value && !isDone.value) state.leaving = true
		else close()
	}

	function close() {
		state.open = false
		state.leaving = false
	}

	return reactive({
		state,
		steps,
		step,
		gateway: computed(gateway),
		isLast,
		isDone,
		isDirty,
		sending,
		findingArea: computed(() => areaLookup.loading),
		asked,
		isFinished,
		visibleError,
		open,
		fix,
		goTo,
		set,
		next,
		requestClose,
		close,
	})
}

export type PayoutOnboarding = ReturnType<typeof usePayoutOnboarding>
export const payoutOnboardingKey: InjectionKey<PayoutOnboarding> = Symbol("payout-onboarding")
export const useInjectedPayoutOnboarding = () => inject(payoutOnboardingKey) as PayoutOnboarding
