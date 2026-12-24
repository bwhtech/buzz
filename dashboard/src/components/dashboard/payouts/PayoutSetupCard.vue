<script setup lang="ts">
import { Button } from "frappe-ui"

import PayoutStatementArt from "@/components/dashboard/payouts/PayoutStatementArt.vue"

const emit = defineEmits<{ setup: [] }>()
</script>

<template>
	<div class="grid overflow-hidden rounded-5 border border-outline-gray-2 sm:grid-cols-2">
		<div class="flex flex-col items-start justify-between gap-6 p-6">
			<div>
				<p class="text-balance text-lg font-semibold text-ink-gray-9">
					{{ __("Get paid for your events") }}
				</p>
				<p class="mt-1 text-pretty text-p-base text-ink-gray-5">
					{{ __("Add your bank account to receive your ticket sales.") }}
				</p>
			</div>
			<Button variant="solid" size="md" :label="__('Add Bank Account')" @click="emit('setup')" />
		</div>
		<div class="slot max-sm:order-first">
			<div class="art"><PayoutStatementArt /></div>
		</div>
	</div>
</template>

<style scoped>
/* The statement hangs from the top and fades out before the card's own edge. */
.slot {
	position: relative;
	min-height: 15rem;
	overflow: hidden;
	mask-image: linear-gradient(#000 45%, transparent 96%);
}
.art {
	position: absolute;
	top: 32px;
	left: 50%;
	scale: 1.3;
	translate: -50% 0;
	transform-origin: top center;
}
</style>
