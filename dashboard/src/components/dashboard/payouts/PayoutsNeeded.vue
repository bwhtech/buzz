<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed } from "vue"
import { useRouter } from "vue-router"

import type { EventPayouts } from "@/types"

// Why a price is refused, and the way past it. Only owners can set payouts up.
const props = defineProps<{ payouts: EventPayouts; eventId: string }>()
const router = useRouter()

const inReview = computed(() => ["Pending", "Approved"].includes(props.payouts.status ?? ""))
const isLeaving = computed(() => Boolean(props.payouts.removal))
const message = computed(() => {
	const { gateway, can_manage, removal } = props.payouts
	if (inReview.value)
		return __("{0} is checking your account. You can sell paid tickets once it’s approved.", [
			gateway,
		])
	if (removal?.status === "Scheduled")
		return can_manage
			? __(
					"We’re removing your payout account. Cancel the removal or add a new account to sell paid tickets.",
				)
			: __("We’re removing your payout account. Ask a team owner to keep it.")
	return can_manage
		? __("Set up payouts to sell paid tickets.")
		: __("Ask a team owner to set up payouts to sell paid tickets.")
})

const openPayments = () =>
	router.push({ name: "event-payments", params: { eventId: props.eventId } })
</script>

<template>
	<div class="flex flex-wrap items-center gap-3 rounded-5 bg-surface-gray-2 p-3" role="status">
		<span class="lucide-landmark size-4 shrink-0 text-ink-gray-6" aria-hidden="true" />
		<p class="min-w-40 flex-1 text-pretty text-p-sm text-ink-gray-7">{{ message }}</p>
		<Button
			v-if="payouts.can_manage"
			:label="isLeaving || payouts.status ? __('Open Payments') : __('Set Up Payouts')"
			@click="openPayments"
		/>
	</div>
</template>
