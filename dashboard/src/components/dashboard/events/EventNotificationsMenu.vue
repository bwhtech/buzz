<script setup lang="ts">
import { Button, Dropdown, toast, useCall } from "frappe-ui"
import type { DropdownOptions } from "frappe-ui"
import { computed } from "vue"

import { serverErrorMessage } from "@/utils/serverError"

type Delivery = "email" | "inbox" | "off"

// The session user's own setting for every kind of news on one event. It beats their team
// and global settings; "Use my default" removes it.
const props = withDefaults(defineProps<{ event: string; buttonSize?: "sm" | "md" | "lg" }>(), {
	buttonSize: "sm",
})

const scope = computed(() => ({ scope_doctype: "Buzz Event", scope_name: props.event }))

type Scope = { scope_doctype: string; scope_name: string }

const settings = useCall<{ rules: Record<string, Delivery> }, Scope>({
	url: "/api/v2/method/buzz.api.notifications.get_notification_rules",
	params: () => scope.value,
})

const current = computed(() => settings.data?.rules[""] ?? "")

const setRule = useCall<null, Scope & { kind: string; delivery: Delivery | "" }>({
	url: "/api/v2/method/buzz.api.notifications.set_rule",
	method: "POST",
	immediate: false,
	onSuccess() {
		settings.reload()
		toast.success(__("Notifications for this event updated"))
	},
	onError(error) {
		toast.error(serverErrorMessage(error) || __("Could not update notifications"))
	},
})

const CHOICES: { value: Delivery | ""; label: string; icon: string }[] = [
	{ value: "", label: __("Use my default"), icon: "lucide-bell" },
	{ value: "email", label: __("Email"), icon: "lucide-mail" },
	{ value: "inbox", label: __("Inbox only"), icon: "lucide-inbox" },
	{ value: "off", label: __("Mute this event"), icon: "lucide-bell-off" },
]

const options = computed<DropdownOptions>(() =>
	CHOICES.map((choice) => ({
		label: choice.label,
		icon: choice.icon,
		selected: current.value === choice.value,
		onClick: () => setRule.submit({ ...scope.value, kind: "", delivery: choice.value }),
	})),
)

const icon = computed(() => (current.value === "off" ? "lucide-bell-off" : "lucide-bell-ring"))
</script>

<template>
	<Dropdown v-if="settings.data" :options="options" align="end">
		<Button
			variant="ghost"
			:size="buttonSize"
			:icon="icon"
			:loading="setRule.loading"
			:tooltip="__('Your notifications for this event')"
			:aria-label="__('Your notifications for this event')"
			data-testid="event-notifications"
		/>
	</Dropdown>
</template>
