<template>
	<!-- The currency symbol sits outside the morph, so it never animates with the digits. -->
	<span class="whitespace-nowrap tabular-nums">
		{{ symbol
		}}<TextMorph as="span" :text="digits" :duration="240" ease="cubic-bezier(0.23, 1, 0.32, 1)" />
	</span>
</template>

<script setup lang="ts">
import { TextMorph } from "torph/vue"
import { computed } from "vue"

const props = defineProps<{ text: string | number }>()

const parts = computed(() => String(props.text).match(/^(\D+?)(\d.*)$/))
const symbol = computed(() => parts.value?.[1])
const digits = computed(() => parts.value?.[2] ?? String(props.text))
</script>
