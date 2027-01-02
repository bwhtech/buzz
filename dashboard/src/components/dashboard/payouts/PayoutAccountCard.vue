<script setup lang="ts">
import { Badge } from "frappe-ui"
import { computed } from "vue"

import PayoutBankCard from "@/components/dashboard/payouts/PayoutBankCard.vue"
import type { PayoutStatus } from "@/types"
import { payoutBadge, type PayoutText } from "@/utils/payoutViews"

const props = defineProps<{
	status: PayoutStatus | null
	gateway: string
	text: PayoutText
	bank?: string | null
	lastFour?: string | null
}>()

const badge = computed(() => payoutBadge(props.status))
</script>

<template>
	<div class="grid overflow-hidden rounded-5 border border-outline-gray-2 sm:grid-cols-2">
		<div class="flex flex-col items-start justify-between gap-6 p-6">
			<div role="status">
				<Badge :label="badge.label" :theme="badge.theme" />
				<p class="mt-3 text-balance text-lg font-semibold text-ink-gray-9">{{ text.title }}</p>
				<p class="mt-1 text-pretty text-p-base text-ink-gray-5">{{ text.detail }}</p>
				<!-- The card is a drawing, so its number is also here for screen readers. -->
				<p v-if="lastFour" class="sr-only">
					{{ __("Bank account ending in {0}", [lastFour]) }}
				</p>
			</div>
			<slot />
		</div>
		<div class="slot max-sm:order-first">
			<div class="art">
				<PayoutBankCard
					:gateway="gateway"
					:live="status === 'Active'"
					:bank="bank"
					:last-four="lastFour"
				/>
			</div>
		</div>
	</div>
</template>

<style scoped>
/* The card comes up from behind the bottom edge, like a sheet of paper in a tray. */
.slot {
	position: relative;
	min-height: 15rem;
	overflow: hidden;
}
.art {
	position: absolute;
	bottom: -42px;
	left: 50%;
	width: max-content;
	max-width: 92%;
	scale: 1.08;
	translate: -50% 0;
	transform-origin: bottom center;
}
</style>
