<script setup lang="ts">
import { computed } from "vue"

import type { PayoutStatus } from "@/types"

// The money's path. The line stops where the money would stop today.
const props = defineProps<{
	status: PayoutStatus
	gateway: string
	bank: string
	lastFour: string
}>()

const active = computed(() => props.status === "Active")
const needsFix = computed(() => props.status === "Needs Clarification")
const suspended = computed(() => props.status === "Suspended")
const gatewayStatus = computed(() => {
	if (active.value) return __("Approved")
	if (suspended.value) return __("Not approved")
	return needsFix.value ? __("Needs a fix") : __("Checking")
})
const bankTile = computed(() => {
	if (active.value) return "bg-surface-green-2 text-ink-green-7"
	if (needsFix.value) return "bg-surface-amber-2 text-ink-amber-7"
	return "bg-surface-gray-2 text-ink-gray-5"
})
</script>

<template>
	<div class="flex w-full max-w-md items-start px-4">
		<div class="node" style="--order: 0">
			<span class="tile bg-surface-violet-2 text-ink-violet-7">
				<span class="lucide-ticket size-6" aria-hidden="true" />
			</span>
			<p class="mt-3 text-sm font-medium text-ink-gray-8">{{ __("Ticket sales") }}</p>
		</div>

		<div class="leg" aria-hidden="true">
			<span class="fill first bg-surface-blue-6" />
			<span class="runner first"><i class="bg-surface-blue-6" /></span>
		</div>

		<div class="node" style="--order: 1">
			<span class="tile relative bg-surface-blue-2 text-ink-blue-7">
				<span v-if="status === 'Pending'" class="ripple" />
				<span class="lucide-shield-check size-6" aria-hidden="true" />
			</span>
			<p class="mt-3 text-sm font-medium text-ink-gray-8">{{ gateway }}</p>
			<p class="mt-1 text-sm text-ink-gray-5">{{ gatewayStatus }}</p>
		</div>

		<div class="leg" aria-hidden="true">
			<template v-if="active">
				<span class="fill second bg-surface-green-6" />
				<span class="runner second"><i class="bg-surface-green-6" /></span>
			</template>
		</div>

		<div class="node" style="--order: 2">
			<span class="tile relative" :class="bankTile">
				<span class="lucide-landmark size-6" aria-hidden="true" />
				<span
					v-if="active || needsFix"
					class="badge"
					:class="active ? 'bg-surface-green-6' : 'bg-surface-amber-6'"
				>
					<span :class="active ? 'lucide-check' : 'lucide-x'" class="size-3" aria-hidden="true" />
				</span>
			</span>
			<p class="mt-3 text-sm font-medium text-ink-gray-8">{{ bank }}</p>
			<p v-if="lastFour" class="mt-1 text-sm tabular-nums text-ink-gray-5">•• {{ lastFour }}</p>
		</div>
	</div>
</template>

<style scoped>
.node {
	display: flex;
	width: 6rem;
	flex-shrink: 0;
	flex-direction: column;
	align-items: center;
	text-align: center;
	animation: node-in 420ms cubic-bezier(0.23, 1, 0.32, 1) calc(var(--order) * 90ms) both;
}
.tile {
	display: grid;
	width: 3.75rem;
	height: 3.75rem;
	place-items: center;
	border-radius: 16px;
}
/* Meets the middle of the tiles, which are 3.75rem tall. */
.leg {
	position: relative;
	height: 2px;
	flex: 1;
	margin: calc(1.875rem - 1px) -0.75rem 0;
	background: repeating-linear-gradient(90deg, var(--outline-gray-3) 0 4px, transparent 4px 9px);
}
.fill,
.runner {
	position: absolute;
	inset: 0;
}
.fill {
	transform-origin: left;
	animation: draw 520ms cubic-bezier(0.77, 0, 0.175, 1) both;
}
/* As wide as the line, so sliding it by its own width carries the dot from end to end. */
.runner {
	animation: run 520ms cubic-bezier(0.77, 0, 0.175, 1) both;
}
.runner i {
	position: absolute;
	right: -4px;
	top: -3px;
	width: 8px;
	height: 8px;
	border-radius: 50%;
}
.first {
	animation-delay: 420ms;
}
.second {
	animation-delay: 1100ms;
}
.badge {
	position: absolute;
	right: -5px;
	bottom: -5px;
	display: grid;
	width: 20px;
	height: 20px;
	place-items: center;
	border-radius: 50%;
	color: white;
	box-shadow: 0 0 0 2px var(--surface-gray-1);
	animation: pop 360ms cubic-bezier(0.34, 1.56, 0.64, 1) 1560ms both;
}
.ripple {
	position: absolute;
	inset: 0;
	border-radius: inherit;
	border: 2px solid var(--surface-blue-6);
	opacity: 0;
	animation: ripple 2200ms ease-out 940ms infinite;
}
@keyframes node-in {
	from {
		opacity: 0;
		transform: translateY(12px) scale(0.95);
	}
}
@keyframes draw {
	from {
		transform: scaleX(0);
	}
}
@keyframes run {
	from {
		opacity: 0;
		transform: translateX(-100%);
	}
	15% {
		opacity: 1;
	}
	85% {
		opacity: 1;
	}
	to {
		opacity: 0;
		transform: none;
	}
}
@keyframes pop {
	from {
		opacity: 0;
		transform: scale(0.5);
	}
}
@keyframes ripple {
	from {
		opacity: 0.5;
		transform: scale(1);
	}
	70%,
	to {
		opacity: 0;
		transform: scale(1.45);
	}
}
@media (prefers-reduced-motion: reduce) {
	.node,
	.fill,
	.badge {
		animation: none;
	}
	.runner,
	.ripple {
		display: none;
	}
}
</style>
