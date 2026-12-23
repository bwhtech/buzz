<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed } from "vue"

import PayoutChecklist from "@/components/dashboard/payouts/PayoutChecklist.vue"
import type { PayoutAccount } from "@/types"
import { payoutFixes, type PayoutStepId } from "@/utils/payoutRequirements"

const props = defineProps<{ account: PayoutAccount; checking?: boolean }>()
const emit = defineEmits<{ fix: [step?: PayoutStepId]; review: []; check: [] }>()

const fixes = computed(() => payoutFixes(props.account))
// Nothing is left to do or wait for, so the checklist gives way to one line.
const settled = computed(() => {
	if (props.account.status === "Active")
		return {
			icon: "lucide-badge-check",
			tile: "bg-surface-green-2 text-ink-green-7",
			title: __("Payouts are active on your account"),
			detail: __("Your ticket sales go to your bank account."),
		}
	if (props.account.status === "Suspended")
		return {
			icon: "lucide-ban",
			tile: "bg-surface-red-2 text-ink-red-7",
			title: __("Payouts are off"),
			detail: __("{0} stopped payouts to your account. Contact support.", [props.account.gateway]),
		}
	return null
})
</script>

<template>
	<div class="rounded-5 border border-outline-gray-2 p-4">
		<div v-if="settled" class="flex flex-wrap items-center gap-3">
			<span
				class="grid size-10 shrink-0 place-items-center rounded-4"
				:class="settled.tile"
				aria-hidden="true"
			>
				<span class="size-5" :class="settled.icon" />
			</span>
			<div class="min-w-48 flex-1" role="status">
				<p class="text-base font-medium text-ink-gray-9">{{ settled.title }}</p>
				<p class="mt-1 text-pretty text-p-sm text-ink-gray-5">{{ settled.detail }}</p>
			</div>
			<Button
				v-if="account.status === 'Active'"
				:label="__('Review Details')"
				@click="emit('review')"
			/>
		</div>

		<template v-else>
			<PayoutChecklist :gateway="account.gateway" :fixes="fixes" @fix="emit('fix', $event)" />
			<div class="mt-4 flex gap-2 border-t border-outline-gray-1 pt-3">
				<Button :label="__('Review Details')" @click="emit('review')" />
				<Button
					variant="ghost"
					:label="__('Check Now')"
					:loading="checking"
					@click="emit('check')"
				/>
			</div>
		</template>
	</div>
</template>
