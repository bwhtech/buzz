<script setup lang="ts">
import { Button, Dropdown } from "frappe-ui"
import { computed } from "vue"

import PayoutAccountCard from "@/components/dashboard/payouts/PayoutAccountCard.vue"
import PayoutRoute from "@/components/dashboard/payouts/PayoutRoute.vue"
import type { PayoutAccount } from "@/types"
import { payoutFixes, type PayoutStepId } from "@/utils/payoutRequirements"
import { ownerPayoutText } from "@/utils/payoutViews"

const props = defineProps<{ account: PayoutAccount; checking?: boolean; removable?: boolean }>()
const emit = defineEmits<{ fix: [step?: PayoutStepId]; review: []; check: []; remove: [] }>()

const menu = [
	{ label: __("Remove Account"), icon: "lucide-trash-2", onClick: () => emit("remove") },
]

const fixes = computed(() => payoutFixes(props.account))
const text = computed(() =>
	ownerPayoutText(props.account.status, props.account.gateway, fixes.value),
)
// One fix gets the card's own button. More of them get a row each.
const onlyFix = computed(() => (fixes.value.length === 1 ? fixes.value[0].step : undefined))
const inReview = computed(() => ["Pending", "Approved"].includes(props.account.status))
const canCheck = computed(() => inReview.value || fixes.value.length > 0)
</script>

<template>
	<PayoutAccountCard
		v-if="account.status === 'Active'"
		class="account"
		:status="account.status"
		:gateway="account.gateway"
		:text="text"
		:bank="account.bank_name"
		:last-four="account.bank_account_last4"
	>
		<div class="flex gap-2">
			<Button :label="__('Review Details')" @click="emit('review')" />
			<Dropdown v-if="removable" :options="menu">
				<Button variant="ghost" icon="lucide-ellipsis" :aria-label="__('Account actions')" />
			</Dropdown>
		</div>
	</PayoutAccountCard>

	<div v-else class="overflow-hidden rounded-5 border border-outline-gray-2">
		<div class="grid place-items-center border-b border-outline-gray-1 bg-surface-gray-1 py-8">
			<PayoutRoute
				:status="account.status"
				:gateway="account.gateway"
				:fixes="fixes"
				:bank="account.bank_name"
				:last-four="account.bank_account_last4"
			/>
		</div>
		<div class="flex flex-wrap items-center gap-x-6 gap-y-4 p-4">
			<div class="min-w-56 flex-1" role="status">
				<p class="text-balance text-base font-medium text-ink-gray-9">{{ text.title }}</p>
				<p class="mt-1 max-w-md text-pretty text-p-sm text-ink-gray-5">{{ text.detail }}</p>
				<!-- The route is a drawing, so its number is also here for screen readers. -->
				<p v-if="account.bank_account_last4" class="sr-only">
					{{ __("Bank account ending in {0}", [account.bank_account_last4]) }}
				</p>
			</div>
			<div class="flex flex-wrap gap-2 empty:hidden">
				<Button
					v-if="account.status === 'Incomplete'"
					variant="solid"
					:label="__('Finish Setup')"
					@click="emit('fix')"
				/>
				<Button
					v-if="onlyFix"
					variant="solid"
					:label="__('Fix Details')"
					@click="emit('fix', onlyFix)"
				/>
				<Button v-if="inReview" :label="__('Review Details')" @click="emit('review')" />
				<Button
					v-if="canCheck"
					variant="ghost"
					:label="__('Check Now')"
					:loading="checking"
					@click="emit('check')"
				/>
			</div>
		</div>
		<ul
			v-if="fixes.length > 1"
			class="divide-y divide-outline-gray-1 border-t border-outline-gray-1"
		>
			<li v-for="fix in fixes" :key="fix.title" class="flex items-center gap-3 px-4 py-3">
				<div class="min-w-0 flex-1">
					<p class="text-base text-ink-gray-8">{{ fix.title }}</p>
					<p class="mt-1 text-pretty text-p-sm text-ink-gray-5">{{ fix.detail }}</p>
				</div>
				<Button
					v-if="fix.step"
					:label="__('Fix')"
					:aria-label="`${__('Fix')}: ${fix.title}`"
					@click="emit('fix', fix.step)"
				/>
			</li>
		</ul>
	</div>
</template>

<style scoped>
/* The bank card slides up into its tray, so a new account is seen to arrive. */
.account :deep(.art) {
	animation: rise 420ms cubic-bezier(0.23, 1, 0.32, 1) 80ms backwards;
}
@keyframes rise {
	from {
		opacity: 0;
		transform: translateY(40px);
	}
}
@media (prefers-reduced-motion: reduce) {
	.account :deep(.art) {
		animation: none;
	}
}
</style>
