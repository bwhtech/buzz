<template>
	<div class="flex flex-col text-p-sm">
		<!-- One grid for all lines, so counts, names and prices share their columns. -->
		<TransitionGroup
			v-if="lines"
			tag="ul"
			name="row"
			:css="animate"
			class="grid grid-cols-[auto_auto_minmax(0,1fr)_auto] gap-x-1.5 px-4"
		>
			<li v-if="!lines.length" key="empty" class="col-span-full grid grid-rows-[1fr]">
				<div class="min-h-0 overflow-hidden">
					<p class="pb-4 text-ink-gray-5">{{ __("No tickets selected yet") }}</p>
				</div>
			</li>
			<li
				v-for="line in lines"
				:key="line.key"
				class="col-span-full grid grid-cols-subgrid grid-rows-[1fr]"
			>
				<!-- Padding sits on the cells, or a closing line could not reach zero height. -->
				<div
					class="col-span-full grid min-h-0 grid-cols-subgrid items-baseline overflow-hidden text-ink-gray-8 *:pb-3"
				>
					<MorphText class="justify-self-end" :text="line.count" />
					<span class="text-ink-gray-5">×</span>
					<span class="break-words">{{ __(line.title) }}</span>
					<MorphText class="justify-self-end pl-1.5" :text="format(line.amount)" />
				</div>
			</li>
		</TransitionGroup>
		<div v-if="$slots.coupon" class="border-t border-outline-gray-2 px-4 py-3">
			<slot name="coupon" />
		</div>
		<Transition name="row" :css="animate">
			<div v-if="!lines || lines.length" class="grid grid-rows-[1fr]">
				<div class="min-h-0 overflow-hidden">
					<dl
						class="flex flex-col gap-1.5 border-outline-gray-2 px-4 py-3 tabular-nums"
						:class="{ 'border-t': lines || $slots.coupon }"
					>
						<template v-if="totals.subtotal > 0">
							<!-- An inclusive price with no discount makes the subtotal the total. -->
							<div
								v-if="!taxInclusive || totals.discount > 0"
								class="flex justify-between text-ink-gray-6"
							>
								<dt>{{ __("Subtotal") }}</dt>
								<dd><MorphText :text="format(totals.subtotal)" /></dd>
							</div>
							<div v-if="totals.discount > 0" class="flex justify-between text-ink-green-7">
								<dt>{{ discountLabel }}</dt>
								<dd class="flex gap-1">− <MorphText :text="format(totals.discount)" /></dd>
							</div>
							<div
								v-if="totals.tax > 0 && !taxInclusive"
								class="flex justify-between text-ink-gray-6"
							>
								<dt>{{ taxLine }}</dt>
								<dd><MorphText :text="format(totals.tax)" /></dd>
							</div>
						</template>
						<div
							class="flex items-baseline justify-between pt-1.5 text-lg font-semibold text-ink-gray-9"
						>
							<dt>{{ __("Total") }}</dt>
							<dd class="flex items-baseline gap-1.5">
								<span
									v-if="totals.discount > 0"
									class="text-xs font-normal text-ink-gray-5 line-through"
								>
									{{ format(totals.before) }}
								</span>
								<MorphText :text="format(totals.total)" />
							</dd>
						</div>
						<p v-if="totals.tax > 0 && taxInclusive" class="text-right text-xs text-ink-gray-5">
							{{ __("Inclusive of {0} {1}", [format(totals.tax), taxLine]) }}
						</p>
					</dl>
				</div>
			</div>
		</Transition>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue"

import { formatWholePriceOrFree } from "@/utils/currency"

import MorphText from "./MorphText.vue"

export interface SummaryLineItem {
	key: string
	title: string
	count: number
	amount: number
}

export interface OrderTotals {
	subtotal: number
	discount: number
	tax: number
	total: number
	before: number
}

const props = defineProps<{
	// Left out where only the totals are shown.
	lines?: SummaryLineItem[]
	totals: OrderTotals
	currency: string
	taxLabel: string
	taxPercentage: number
	taxInclusive: boolean
	discountLabel: string
}>()

// The page preselects a ticket just after mounting; that first line must not animate in.
const animate = ref(false)
onMounted(() => requestAnimationFrame(() => (animate.value = true)))

const format = (amount: number) => formatWholePriceOrFree(amount, props.currency)
const taxLine = computed(() => `${__(props.taxLabel)} (${props.taxPercentage}%)`)
</script>

<style scoped>
.row-enter-active,
.row-leave-active {
	transition-property: grid-template-rows, opacity;
	transition-duration: 240ms;
	transition-timing-function: cubic-bezier(0.23, 1, 0.32, 1);
}

.row-leave-active {
	transition-duration: 156ms;
}

.row-enter-from,
.row-leave-to {
	grid-template-rows: 0fr;
	opacity: 0;
}

@media (prefers-reduced-motion: reduce) {
	.row-enter-active {
		transition-property: opacity;
	}

	.row-enter-from {
		grid-template-rows: 1fr;
	}

	/* A line that stayed to fade would hold its space, then drop it with a jump */
	.row-leave-active {
		transition: none;
	}
}
</style>
