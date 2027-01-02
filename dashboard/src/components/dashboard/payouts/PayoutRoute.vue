<script setup lang="ts">
import { computed, useTemplateRef } from "vue"

import { usePlayInView } from "@/composables/usePlayInView"
import type { PayoutStatus } from "@/types"
import type { PayoutFix } from "@/utils/payoutRequirements"

// The money's path. The line stops where the money would stop today. The words beside it say the same.
const props = defineProps<{
	status: PayoutStatus
	gateway: string
	fixes: PayoutFix[]
	bank?: string | null
	lastFour?: string | null
}>()
const { seen, visible } = usePlayInView(useTemplateRef<HTMLElement>("root"))

type Mark = "check" | "cross" | "alert"
interface Stop {
	note: string
	mark?: Mark
	color?: string
}
interface Route {
	// How far each line is drawn, 0 to 1.
	toGateway: number
	toBank: number
	gateway: Stop
	bank: Stop
}

const GREEN = "bg-surface-green-6"
const AMBER = "bg-surface-amber-6"
const RED = "bg-surface-red-6"

const accountNote = computed(() => (props.lastFour ? `•• ${props.lastFour}` : ""))

function fixRoute(): Route {
	const atBank = props.fixes.some((fix) => fix.step === "bank")
	const atGateway = props.fixes.some((fix) => fix.step !== "bank")
	const needsFix: Stop = { note: __("Needs a fix"), mark: "alert", color: AMBER }
	return {
		toGateway: 1,
		toBank: 0,
		gateway: atGateway ? needsFix : { note: __("Checked") },
		bank: atBank ? needsFix : { note: accountNote.value },
	}
}

const route = computed((): Route => {
	const bank = { note: accountNote.value }
	switch (props.status) {
		case "Incomplete":
			return {
				toGateway: 0.5,
				toBank: 0,
				gateway: { note: __("Not finished"), mark: "cross", color: AMBER },
				bank: { note: __("Not added") },
			}
		case "Pending":
			return { toGateway: 1, toBank: 0, gateway: { note: __("Checking") }, bank }
		case "Approved":
			return {
				toGateway: 1,
				toBank: 0.5,
				gateway: { note: __("Approved"), mark: "check", color: GREEN },
				bank: { note: __("Starts soon") },
			}
		case "Needs Clarification":
			return fixRoute()
		case "Active":
			return {
				toGateway: 1,
				toBank: 1,
				gateway: { note: __("Approved") },
				bank: { ...bank, mark: "check", color: GREEN },
			}
		default:
			return {
				toGateway: 1,
				toBank: 0,
				gateway: { note: __("Stopped"), mark: "cross", color: RED },
				bank,
			}
	}
})

const MARK_ICONS: Record<Exclude<Mark, "alert">, string> = {
	check: "lucide-check",
	cross: "lucide-x",
}
const stops = computed(() => [
	{ icon: "lucide-ticket", name: __("Ticket sales"), note: "" },
	{ icon: "lucide-shield-check", name: props.gateway, ...route.value.gateway },
	{ icon: "lucide-landmark", name: props.bank || __("Your bank"), ...route.value.bank },
])
const legs = computed(() => [
	{ drawn: route.value.toGateway, color: "ink" },
	{ drawn: route.value.toBank, color: GREEN },
])
</script>

<template>
	<div
		ref="root"
		class="route flex w-full max-w-md items-start px-4"
		:data-play="seen || undefined"
		:data-loop="visible || undefined"
		aria-hidden="true"
	>
		<template v-for="(stop, index) in stops" :key="index">
			<div v-if="index" class="leg" :style="{ '--leg': index - 1 }">
				<span class="track"><i /></span>
				<span
					class="fill"
					:class="legs[index - 1].color"
					:style="{ '--drawn': legs[index - 1].drawn }"
				/>
				<span v-if="legs[index - 1].drawn === 1" class="coin">
					<i :class="legs[index - 1].color" />
				</span>
			</div>
			<div class="node" :style="{ '--order': index }">
				<span class="tile">
					<span class="size-6" :class="stop.icon" />
					<span v-if="index === 1 && status === 'Pending'" class="dots"><i /><i /><i /></span>
					<span
						v-if="stop.mark"
						:key="status"
						class="badge"
						:class="[stop.color, index === 2 && 'late']"
					>
						<b v-if="stop.mark === 'alert'">!</b>
						<span v-else class="size-3" :class="MARK_ICONS[stop.mark]" />
					</span>
				</span>
				<p class="mt-3 line-clamp-2 text-sm font-medium text-ink-gray-8">{{ stop.name }}</p>
				<p v-if="stop.note" class="mt-1 text-sm tabular-nums text-ink-gray-5">{{ stop.note }}</p>
			</div>
		</template>
	</div>
</template>

<style scoped>
.route {
	--ease-out: cubic-bezier(0.23, 1, 0.32, 1);
	--ease-in-out: cubic-bezier(0.77, 0, 0.175, 1);
	--raised: var(--surface-elevation-1);
	--track: var(--outline-gray-3);
}
/* In the dark the ground and a panel are the same grey, so what stands on it goes a step lighter. */
[data-theme="dark"] .route {
	--raised: var(--surface-gray-3);
	--track: var(--outline-gray-5);
}
.node {
	display: flex;
	width: 6rem;
	flex-shrink: 0;
	flex-direction: column;
	align-items: center;
	text-align: center;
	opacity: 0;
	transform: translateY(8px) scale(0.97);
	transition:
		opacity 320ms ease,
		transform 320ms var(--ease-out);
	transition-delay: calc(var(--order) * 70ms);
}
[data-play] .node {
	opacity: 1;
	transform: none;
}
.tile {
	position: relative;
	display: grid;
	width: 3.75rem;
	height: 3.75rem;
	place-items: center;
	border-radius: 16px;
	color: var(--ink-gray-7);
	background: var(--raised);
	box-shadow:
		0 0 0 1px var(--outline-gray-2),
		0 1px 2px rgb(0 0 0 / 0.05);
}
/* Meets the middle of the tiles, which are 3.75rem tall. */
.leg {
	position: relative;
	height: 2px;
	flex: 1;
	margin: calc(1.875rem - 1px) -0.75rem 0;
}
.track {
	position: absolute;
	inset: 0;
	overflow: hidden;
}
.track i {
	position: absolute;
	inset: 0;
	background: radial-gradient(circle at 1px 1px, var(--track) 1px, transparent 1.2px) 0 0 / 9px 2px;
}
.ink {
	background: var(--ink-gray-9);
}
.fill {
	position: absolute;
	inset: 0;
	transform: scaleX(0);
	transform-origin: left;
	transition: transform 440ms var(--ease-in-out) calc(260ms + var(--leg) * 440ms);
}
[data-play] .fill {
	transform: scaleX(var(--drawn));
}
/* As wide as the line, so sliding it by its own width carries the dot from end to end. */
.coin {
	position: absolute;
	inset: 0;
	opacity: 0;
}
.coin i {
	position: absolute;
	right: -4px;
	top: -3px;
	width: 8px;
	height: 8px;
	border-radius: 50%;
}
[data-loop] .coin {
	animation: travel 2600ms var(--ease-in-out) calc(1200ms + var(--leg) * 700ms) infinite;
}
.badge,
.dots {
	position: absolute;
	right: -5px;
	bottom: -5px;
	height: 20px;
	place-items: center;
	box-shadow: 0 0 0 2px var(--surface-gray-1);
}
.badge {
	display: grid;
	width: 20px;
	border-radius: 50%;
	font-size: 12px;
	line-height: 1;
	color: white;
	opacity: 0;
}
[data-play] .badge {
	animation: pop 260ms var(--ease-out) 700ms both;
}
[data-play] .badge.late {
	animation-delay: 1140ms;
}
/* Someone else is working on it. */
.dots {
	display: flex;
	align-items: center;
	gap: 2.5px;
	padding: 0 6px;
	border-radius: 999px;
	background: var(--raised);
}
.dots i {
	width: 3.5px;
	height: 3.5px;
	border-radius: 50%;
	background: var(--ink-gray-9);
	opacity: 0.35;
}
[data-loop] .dots i {
	animation: speak 1500ms ease infinite;
}
[data-loop] .dots i:nth-child(2) {
	animation-delay: 160ms;
}
[data-loop] .dots i:nth-child(3) {
	animation-delay: 320ms;
}
@keyframes travel {
	0% {
		opacity: 0;
		transform: translateX(-100%);
	}
	8%,
	32% {
		opacity: 1;
	}
	40%,
	100% {
		opacity: 0;
		transform: none;
	}
}
@keyframes pop {
	from {
		opacity: 0;
		transform: scale(0.9);
	}
	to {
		opacity: 1;
		transform: none;
	}
}
@keyframes speak {
	0%,
	60%,
	100% {
		opacity: 0.35;
	}
	25% {
		opacity: 1;
	}
}
@media (prefers-reduced-motion: reduce) {
	.node {
		transform: none;
		transition-delay: 0ms;
	}
	.fill {
		transition: none;
	}
	[data-play] .badge {
		animation: none;
		opacity: 1;
	}
	.coin {
		display: none;
	}
	[data-loop] .dots i {
		animation: none;
	}
}
</style>
