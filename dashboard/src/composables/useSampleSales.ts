import { usePreferredReducedMotion } from "@vueuse/core"
import { computed, onBeforeUnmount, type Ref, ref, watch } from "vue"

const OPENING = [
	{ title: "Sunday Listening Club", amount: 8400 },
	{ title: "Pottery for Beginners", amount: 12600 },
]
const ARRIVALS = [
	{ title: "Coffee at Subko", amount: 18500 },
	{ title: "Indie Game Night", amount: 24000 },
	{ title: "Supper Club No. 4", amount: 31200 },
	{ title: "Open Mic Friday", amount: 13700 },
]
// Uneven on purpose: sales do not arrive on a beat.
const WAITS_MS = [700, 1500, 1100, 1700]
const REST_MS = 3600
const FADE_MS = 220
const RESET_MS = 600

/** Made-up payouts landing on a bank statement one after another, for as long as `playing` holds. */
export function useSampleSales(playing: Ref<boolean>) {
	const reducedMotion = usePreferredReducedMotion()
	const landed = ref(0)
	const clearing = ref(false)
	let timer: ReturnType<typeof setTimeout> | undefined

	function land() {
		if (landed.value === ARRIVALS.length) {
			timer = setTimeout(clear, REST_MS)
			return
		}
		timer = setTimeout(() => {
			landed.value += 1
			land()
		}, WAITS_MS[landed.value])
	}

	// Starts over behind a fade, so the total never rolls backwards in view.
	function clear() {
		clearing.value = true
		timer = setTimeout(() => {
			landed.value = 0
			timer = setTimeout(() => {
				clearing.value = false
				land()
			}, RESET_MS)
		}, FADE_MS)
	}

	watch(
		[playing, reducedMotion],
		() => {
			clearTimeout(timer)
			clearing.value = false
			if (reducedMotion.value === "reduce") landed.value = ARRIVALS.length
			else if (playing.value) land()
		},
		{ immediate: true },
	)
	onBeforeUnmount(() => clearTimeout(timer))

	const sales = computed(() => [
		...ARRIVALS.slice(0, landed.value).toReversed(),
		...OPENING.toReversed(),
	])
	return {
		landed,
		clearing,
		// One more than fits, so the oldest slides out instead of vanishing.
		rows: computed(() => sales.value.slice(0, 4)),
		total: computed(() => sales.value.reduce((sum, sale) => sum + sale.amount, 0)),
	}
}
