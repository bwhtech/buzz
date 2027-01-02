import { useCall } from "frappe-ui"
import { ref } from "vue"

import { serverErrorMessage } from "@/utils/serverError"

/** A POST that moves money or tickets: one request at a time, its failure kept for the dialog. */
export function useMoneyAction<T, P extends Record<string, unknown>>(method: string) {
	const call = useCall<T, P>({
		url: `/api/v2/method/buzz.api.transactions.${method}`,
		method: "POST",
		immediate: false,
	})
	const sending = ref(false)
	const error = ref("")
	// Set once a request has left: what the drawer shows may be out of date from then on.
	const attempted = ref(false)

	async function send(params: P): Promise<T | null> {
		if (sending.value) return null
		sending.value = true
		attempted.value = true
		error.value = ""
		try {
			return await call.submit(params)
		} catch (failure) {
			error.value = serverErrorMessage(failure)
			return null
		} finally {
			sending.value = false
		}
	}

	function reset() {
		error.value = ""
		attempted.value = false
	}

	return { send, sending, error, attempted, reset }
}
