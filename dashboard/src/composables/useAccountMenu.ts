import { computed } from "vue"
import { useRouter } from "vue-router"

import { session } from "@/data/session"

// The signed-in user's Dropdown group, shared by the avatar menu and the header's mobile menu.
export function useAccountMenu() {
	const router = useRouter()
	return computed(() => ({
		group: session.fullName || session.user || "",
		options: [
			{ label: __("Dashboard"), icon: "lucide-layout-dashboard", onClick: () => router.push("/") },
			{
				label: __("Log Out"),
				icon: "lucide-log-out",
				disabled: session.logout.loading,
				onClick: () => session.logout.submit(),
			},
		],
	}))
}
