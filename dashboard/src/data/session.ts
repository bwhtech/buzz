import { createResource, toast } from "frappe-ui"
import { computed, reactive } from "vue"

import { clearCheckInCache } from "@/composables/useOfflineCheckIn"
import { clearBookingCache } from "@/utils"

import { userResource } from "./user"

interface LoginParams {
	email: string
	password: string
}

export function sessionUser(): string {
	const cookies = new URLSearchParams(document.cookie.split("; ").join("&"))
	const _sessionUser = cookies.get("user_id")
	if (!_sessionUser || _sessionUser === "Guest") {
		return ""
	}
	return _sessionUser
}

export const session = reactive({
	login: createResource({
		url: "login",
		makeParams({ email, password }: LoginParams) {
			return {
				usr: email,
				pwd: password,
			}
		},
		onSuccess() {
			window.location.reload()
		},
	}),
	logout: createResource({
		url: "logout",
		onSuccess() {
			userResource.reset()
			session.user = sessionUser()
			clearBookingCache()
			clearCheckInCache()
			window.location.reload()
		},
		// A silent failure leaves the menu open on a session that is still live.
		onError() {
			toast.error(__("Could not sign you out. Check your connection and try again."))
		},
	}),
	user: sessionUser(),
	// Frappe v17 user IDs are random, so the address is what to show and what tickets match on.
	email: computed((): string => userResource.data?.email ?? ""),
	fullName: computed((): string => userResource.data?.full_name || session.email || session.user),
	userImage: computed((): string | null => userResource.data?.user_image ?? null),
	isLoggedIn: computed((): boolean => !!session.user),
})
