<script setup lang="ts">
import { useTemplateRef } from "vue"

import RollingAmount from "@/components/dashboard/payouts/RollingAmount.vue"
import { usePlayInView } from "@/composables/usePlayInView"
import { useSampleSales } from "@/composables/useSampleSales"

// A made-up bank statement: payouts land at the top one by one and the total rolls up.
const { visible } = usePlayInView(useTemplateRef<HTMLElement>("root"))
const { rows, total, landed, clearing } = useSampleSales(visible)
const rupees = (amount: number) => `₹${amount.toLocaleString("en-IN")}`
</script>

<template>
	<div ref="root" class="statement" :data-clearing="clearing || undefined" aria-hidden="true">
		<div class="flex items-center justify-between">
			<span class="flex items-center gap-1.5 text-ink-gray-5">
				<span class="lucide-landmark size-3.5" />
				<small class="text-[11px]">HDFC Bank •• 4821</small>
			</span>
			<b class="fades text-[15px] font-medium"><RollingAmount :value="total" /></b>
		</div>
		<div class="rows fades">
			<div
				v-for="(row, index) in rows"
				:key="row.title"
				class="row"
				:data-new="(landed > 0 && index === 0) || undefined"
				:style="{ '--index': index }"
			>
				<span class="truncate">{{ row.title }}</span><span>+{{ rupees(row.amount) }}</span>
			</div>
		</div>
	</div>
</template>

<style scoped>
.statement {
	width: 236px;
	padding: 12px 12px 4px;
	border-radius: 10px;
	background: var(--surface-elevation-1);
	box-shadow:
		0 0 0 1px var(--outline-gray-2),
		0 1px 2px rgb(0 0 0 / 0.04),
		0 12px 24px -8px rgb(0 0 0 / 0.1);
	font-size: 12px;
	line-height: 16px;
	color: var(--ink-gray-8);
}
.rows {
	position: relative;
	height: 91px;
	margin-top: 8px;
	overflow: hidden;
}
.row {
	position: absolute;
	inset: 0 0 auto;
	display: flex;
	justify-content: space-between;
	align-items: center;
	gap: 12px;
	height: 30px;
	border-top: 1px solid var(--outline-gray-1);
	font-variant-numeric: tabular-nums;
	transform: translateY(calc(var(--index) * 30px));
	transition:
		transform 380ms cubic-bezier(0.23, 1, 0.32, 1),
		opacity 240ms ease,
		color 500ms ease;
}
.row[data-new] {
	color: var(--ink-green-7);
	@starting-style {
		opacity: 0;
		transform: translateY(-30px);
	}
}
.fades {
	transition: opacity 200ms ease;
}
[data-clearing] .fades {
	opacity: 0;
}
@media (prefers-reduced-motion: reduce) {
	.row {
		transition: none;
	}
}
</style>
