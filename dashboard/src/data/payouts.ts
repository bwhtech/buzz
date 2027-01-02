import { useCall } from "frappe-ui"

import type {
	BankBranch,
	PayoutAccount,
	PayoutDetails,
	PayoutGateway,
	PayoutRemoval,
	RemovalPreview,
	SavedPayoutDetails,
} from "@/types"

export function usePayoutGateways(team: string) {
	return useCall<PayoutGateway[], { team: string }>({
		url: "/api/v2/method/buzz.api.payouts.get_payout_gateways",
		params: { team },
	})
}

export function usePayoutAccount(team: string, gateway: string) {
	return useCall<PayoutAccount | null, { team: string; gateway: string }>({
		url: "/api/v2/method/buzz.api.payouts.get_payout_account",
		params: { team, gateway },
	})
}

export function useSubmitPayoutAccount() {
	return useCall<PayoutAccount, { team: string; gateway: string; details: PayoutDetails }>({
		url: "/api/v2/method/buzz.api.payouts.submit_payout_account",
		method: "POST",
		immediate: false,
	})
}

/** Asks the gateway for the latest status instead of waiting for the hourly check. */
export function useRefreshPayoutAccount() {
	return useCall<PayoutAccount | null, { team: string; gateway: string }>({
		url: "/api/v2/method/buzz.api.payouts.refresh_payout_account",
		method: "POST",
		immediate: false,
	})
}

export function useBankBranch() {
	return useCall<BankBranch | null, { ifsc: string }>({
		url: "/api/v2/method/buzz.api.payouts.get_bank_branch",
		immediate: false,
	})
}

/** Read from the gateway each time, as nothing here keeps them. */
export function useSavedPayoutDetails(team: string, gateway: string) {
	return useCall<SavedPayoutDetails | null, { team: string; gateway: string }>({
		url: "/api/v2/method/buzz.api.payouts.get_payout_details",
		params: { team, gateway },
	})
}

type TeamGateway = { team: string; gateway: string }

export function useRemovalPreview(team: string, gateway: string) {
	return useCall<RemovalPreview, TeamGateway>({
		url: "/api/v2/method/buzz.api.payouts.get_removal_preview",
		params: { team, gateway },
	})
}

export function usePayoutRemoval(team: string, gateway: string) {
	return useCall<PayoutRemoval | null, TeamGateway>({
		url: "/api/v2/method/buzz.api.payouts.get_payout_removal",
		params: { team, gateway },
	})
}

function useRemovalAction(method: "schedule_removal" | "cancel_removal" | "remove_now") {
	return useCall<PayoutRemoval | null, TeamGateway>({
		url: `/api/v2/method/buzz.api.payouts.${method}`,
		method: "POST",
		immediate: false,
	})
}

export const useScheduleRemoval = () => useRemovalAction("schedule_removal")
export const useCancelRemoval = () => useRemovalAction("cancel_removal")
export const useRemoveNow = () => useRemovalAction("remove_now")
