import { useCall } from "frappe-ui"

import type {
	BankBranch,
	PayoutAccount,
	PayoutDetails,
	PayoutGateway,
	PinCodeArea,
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

export function usePinCodeArea() {
	return useCall<PinCodeArea | null, { pin_code: string }>({
		url: "/api/v2/method/buzz.api.payouts.get_pin_code_area",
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
