<template>
	<span class="whitespace-nowrap tabular-nums">
		<!-- The rolling digits repeat themselves in the page, so readers get the plain figure. -->
		<span class="sr-only">{{ text }}</span>
		<!-- The currency symbol sits outside the morph, so it never animates with the digits. The key
		     swaps "Free" for a price at once, rather than rolling letters into digits. -->
		<span aria-hidden="true">
			{{ symbol
			}}<component
				:is="textMorph"
				v-if="textMorph"
				:key="symbol"
				as="span"
				:text="digits"
				:duration="240"
				ease="cubic-bezier(0.23, 1, 0.32, 1)"
			/><template v-else>{{ digits }}</template>
		</span>
	</span>
</template>

<script lang="ts">
import { type Component, computed, onMounted, shallowRef } from "vue"

// Loaded after the first paint, which never animates, and never for reduced motion.
const textMorph = shallowRef<Component>()
let loading: Promise<void> | undefined

function loadMorph() {
	loading ??= import("torph/vue").then(
		(torph) => void (textMorph.value = torph.TextMorph),
		// Figures simply change without rolling
		() => {},
	)
}
</script>

<script setup lang="ts">
const props = defineProps<{ text: string | number }>()

const parts = computed(() => String(props.text).match(/^(\D+?)(\d.*)$/))
const symbol = computed(() => parts.value?.[1])
const digits = computed(() => parts.value?.[2] ?? String(props.text))

onMounted(() => {
	if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) loadMorph()
})
</script>
