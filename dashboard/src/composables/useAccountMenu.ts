import { computed } from "vue"
import { useRouter } from "vue-router"

import { isStandalone } from "@/composables/useCheckInApp"
import { session } from "@/data/session"

// The signed-in user's Dropdown group, shared by the avatar menu and the header's mobile menu.
export function useAccountMenu() {
	const router = useRouter()
	// The installed check-in app can't leave its scope, so it has no way to the dashboard.
	const dashboard = isStandalone()
		? []
		: [{ label: __("Dashboard"), icon: "lucide-layout-dashboard", onClick: () => router.push("/") }]
	return computed(() => ({
		group: session.fullName || session.user || "",
		options: [
			...dashboard,
			{
				label: __("Log Out"),
				icon: "lucide-log-out",
				disabled: session.logout.loading,
				onClick: () => session.logout.submit(),
			},
		],
	}))
}
