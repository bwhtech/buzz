<script setup lang="ts">
import { Button, ErrorMessage } from "frappe-ui"
import { computed } from "vue"

import PayoutBankCard from "@/components/dashboard/payouts/PayoutBankCard.vue"
import type { PayoutRemoval } from "@/types"
import { bankLabel, removalMoment } from "@/utils/payoutRemoval"

import RemovalSteps from "./RemovalSteps.vue"

const props = defineProps<{
	removal: PayoutRemoval
	gateway: string
	cancelling: boolean
	error: string
}>()
defineEmits<{ cancel: []; removeNow: []; add: [] }>()

const when = computed(() => removalMoment(props.removal.remove_at))
const title = computed(() => {
	const { isDue, days } = when.value
	if (isDue) return __("Removal paused")
	if (days === 0) return __("Removal tonight")
	return days === 1 ? __("Removal in 1 day") : __("Removal in {0} days", [String(days)])
})
const detail = computed(() =>
	when.value.isDue
		? __("Finish the steps below. We try again every night at {0}.", [when.value.time])
		: __("We’ll remove {0} on {1}.", [bankLabel(props.removal.account), when.value.at]),
)
</script>

<template>
	<div class="overflow-hidden rounded-5 border border-outline-gray-2">
		<div class="flex items-center justify-between gap-6 p-6">
			<div class="min-w-0 flex-1" role="status">
				<p class="text-2xl font-semibold tabular-nums text-ink-gray-9">{{ title }}</p>
				<p class="mt-1.5 text-pretty text-p-base text-ink-gray-6">{{ detail }}</p>
			</div>
			<div class="w-36 shrink-0 max-sm:hidden">
				<PayoutBankCard
					:gateway="gateway"
					:live="false"
					:bank="removal.account.bank_name"
					:last-four="removal.account.bank_account_last4"
				/>
			</div>
		</div>
		<div
			class="flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-outline-gray-1 bg-surface-gray-1 px-6 py-4"
		>
			<p class="min-w-48 flex-1 text-pretty text-p-base text-ink-gray-7">
				{{ __("Cancel to keep this account and reopen registration.") }}
			</p>
			<Button
				variant="solid"
				size="md"
				:label="__('Cancel Removal')"
				:loading="cancelling"
				@click="$emit('cancel')"
			/>
			<ErrorMessage class="w-full" :message="error" />
		</div>

		<RemovalSteps
			:removal="removal"
			:gateway="gateway"
			@add="$emit('add')"
			@remove-now="$emit('removeNow')"
		/>
	</div>
</template>
