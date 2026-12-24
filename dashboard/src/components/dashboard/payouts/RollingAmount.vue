<script setup lang="ts">
import { computed } from "vue"

// Digits roll with transitions, so a new amount can land mid-roll.
const props = defineProps<{ value: number }>()

// Keyed from the right: the units stay the units when the amount grows a digit.
const characters = computed(() => {
	const text = `₹${props.value.toLocaleString("en-IN")}`
	return [...text].map((character, index) => {
		const place = text.length - index
		const isDigit = /\d/.test(character)
		return {
			character,
			isDigit,
			place,
			key: character === "₹" ? "sign" : `${isDigit ? "digit" : "comma"}-${place}`,
		}
	})
})
</script>

<template>
	<span class="amount">
		<span
			v-for="item in characters"
			:key="item.key"
			class="cell"
			:data-digit="item.isDigit || undefined"
		>
			<span
				v-if="item.isDigit"
				class="reel"
				:style="{ '--digit': item.character, '--place': item.place }"
			>
				<span v-for="digit in 10" :key="digit">{{ digit - 1 }}</span>
			</span>
			<template v-else>{{ item.character }}</template>
		</span>
	</span>
</template>

<style scoped>
.amount {
	display: inline-flex;
	line-height: 20px;
	font-variant-numeric: tabular-nums;
}
.cell {
	display: block;
	height: 20px;
	transition: opacity 240ms ease;
	@starting-style {
		opacity: 0;
	}
}
.cell[data-digit] {
	overflow: hidden;
	mask-image: linear-gradient(transparent, #000 22%, #000 78%, transparent);
}
.reel {
	display: flex;
	flex-direction: column;
	transform: translateY(calc(var(--digit) * -10%));
	/* The units settle first and the big digits last, as the sum carries over. */
	transition: transform calc((420ms + var(--place) * 45ms)) cubic-bezier(0.23, 1, 0.32, 1);
}
@media (prefers-reduced-motion: reduce) {
	.reel {
		transition: none;
	}
}
</style>
