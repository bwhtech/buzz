<script setup lang="ts">
import { Alert } from "frappe-ui"
import { computed } from "vue"
import { useRouter } from "vue-router"

import type { EventPayouts } from "@/types"

const props = defineProps<{ payouts: EventPayouts; eventId: string }>()
const router = useRouter()

const reason = computed(() => {
	const { gateway, can_manage, removal, status } = props.payouts
	const wasRemoved = removal?.status === "Removed"
	if (wasRemoved && (status === "Pending" || status === "Approved"))
		return __("{0} is checking the new account. Registration reopens once it’s approved.", [
			gateway,
		])
	if (!can_manage)
		return wasRemoved
			? __("This team has no payout account. Ask a team owner to set up payouts.")
			: __("We’re removing the payout account. Ask a team owner to keep it.")
	return wasRemoved
		? __("We removed your payout account. Set up payouts to reopen registration.")
		: __(
				"We’re removing your payout account. Cancel the removal or add a new account to reopen registration.",
			)
})

function openPayments() {
	router.push({ name: "event-payments", params: { eventId: props.eventId } })
}
const action = computed(() =>
	props.payouts.can_manage ? { label: __("Open Payments"), onClick: openPayments } : undefined,
)
</script>

<template>
	<Alert
		theme="amber"
		:title="__('Registration is closed')"
		:description="reason"
		:primary-action="action"
	/>
</template>
