<script setup lang="ts">
import BuzzLogo from "@/components/common/BuzzLogo.vue"

// A drawing of the team's bank account. No network logo and no chip: it is an account, not a debit card.
defineProps<{
	gateway: string
	// Payouts reach the account. Until they do, the card is dimmed and stays put.
	live: boolean
	bank?: string | null
	lastFour?: string | null
}>()
</script>

<template>
	<div class="holder" aria-hidden="true">
		<div class="card" :data-off="!live || undefined">
			<svg class="absolute inset-0 size-full" viewBox="0 0 317 200" preserveAspectRatio="none">
				<path d="M317 74 258 154 274 200 317 200Z" fill="white" opacity=".05" />
				<path d="M317 128 274 200 317 200Z" fill="white" opacity=".04" />
			</svg>
			<span class="grain" />
			<div class="words">
				<span class="flex items-start justify-between gap-[5cqw]">
					<span class="name line-clamp-2">{{ bank || __("Bank account") }}</span>
					<BuzzLogo v-if="live" class="mark" />
					<span v-else class="mark mark-icon lucide-landmark" />
				</span>
				<span class="foot">
					<span class="number">•••• {{ lastFour || "••••" }}</span>
					<span class="truncate">{{ __("Paid by {0}", [gateway]) }}</span>
				</span>
			</div>
		</div>
	</div>
</template>

<style scoped>
.holder {
	width: 300px;
	max-width: 100%;
	container-type: inline-size;
}
/* Sizes follow the card's own width, so a narrow one is the same card further away. */
.card {
	position: relative;
	aspect-ratio: 1.586;
	overflow: hidden;
	border-radius: 4.6cqw;
	color: white;
	background:
		radial-gradient(75% 120% at -8% 66%, #6a6a6a 0%, #3a3a3a 26%, transparent 70%),
		linear-gradient(160deg, #0b0b0b, #1b1b1b 60%, #101010);
	box-shadow:
		inset 0 0 0 0.5px rgb(255 255 255 / 0.14),
		inset 0 1px 0 rgb(255 255 255 / 0.16),
		0 1px 2px rgb(0 0 0 / 0.16),
		0 4px 8px -2px rgb(0 0 0 / 0.12),
		0 18px 32px -14px rgb(0 0 0 / 0.38);
	transition: transform 220ms cubic-bezier(0.23, 1, 0.32, 1);
}
.words {
	position: absolute;
	inset: 0;
	display: flex;
	flex-direction: column;
	justify-content: space-between;
	padding: 6.5cqw 6.5cqw 5.5cqw;
}
/* The number sits high, as the card's lower edge is hidden until it rises. */
.foot {
	display: flex;
	flex-direction: column;
	gap: 6cqw;
	font-size: 4.2cqw;
	line-height: 1.3;
	opacity: 0.86;
}
.name {
	font-size: 5.6cqw;
	font-weight: 600;
	letter-spacing: -0.02em;
	line-height: 1.2;
}
.mark {
	flex-shrink: 0;
	height: 6cqw;
}
.mark-icon {
	width: 6cqw;
	opacity: 0.7;
}
.number {
	font-variant-numeric: tabular-nums;
	letter-spacing: 0.04em;
}
/* What stops a gradient looking printed on glass. */
.grain {
	position: absolute;
	inset: 0;
	opacity: 0.22;
	mix-blend-mode: overlay;
	background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix type='saturate' values='0'/%3E%3C/filter%3E%3Crect width='160' height='160' filter='url(%23n)'/%3E%3C/svg%3E");
}
.card[data-off] {
	filter: grayscale(1) contrast(0.75);
	opacity: 0.5;
	box-shadow: inset 0 0 0 0.5px rgb(0 0 0 / 0.2);
}
/* A black card on a black page needs its edge lit. */
[data-theme="dark"] .card {
	background:
		radial-gradient(75% 120% at -8% 66%, #7d7d7d 0%, #4a4a4a 26%, transparent 70%),
		linear-gradient(160deg, #1d1d1d, #2e2e2e 60%, #202020);
}
[data-theme="dark"] .card:not([data-off]) {
	outline: 1px solid rgb(255 255 255 / 0.2);
	outline-offset: -1px;
}
@media (hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference) {
	/* The holder stays put and takes the hover, so the card cannot slide out from under the pointer. */
	.holder:hover .card:not([data-off]) {
		transform: translateY(-48px);
		transition-duration: 360ms;
	}
}
</style>
