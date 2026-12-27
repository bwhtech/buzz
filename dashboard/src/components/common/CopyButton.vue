<script setup lang="ts">
import { refAutoReset } from "@vueuse/core"
import { Button } from "frappe-ui"

import { useCopyToClipboard } from "@/composables/useCopyToClipboard"

/** An icon button that copies `text`, and shows a check once it has. */
const props = withDefaults(
	defineProps<{ text: string; label?: string; message?: string; icon?: string }>(),
	{ label: () => __("Copy"), message: undefined, icon: "lucide-copy" },
)

const copyToClipboard = useCopyToClipboard()
const copied = refAutoReset(false, 1500)
async function copy() {
	copied.value = await copyToClipboard(props.text, props.message)
}
</script>

<template>
	<Button variant="ghost" :label="label" @click="copy">
		<template #icon>
			<span class="grid" :data-copied="copied ? '' : undefined">
				<span class="idle col-start-1 row-start-1 size-4" :class="icon" />
				<span class="done lucide-check col-start-1 row-start-1 size-4 text-ink-green-8" />
			</span>
		</template>
	</Button>
</template>

<style scoped>
.idle,
.done {
	transition:
		opacity 160ms cubic-bezier(0.23, 1, 0.32, 1),
		transform 160ms cubic-bezier(0.23, 1, 0.32, 1),
		filter 160ms cubic-bezier(0.23, 1, 0.32, 1);
}
.done,
[data-copied] .idle {
	opacity: 0;
	transform: scale(0.9);
	filter: blur(2px);
}
[data-copied] .done {
	opacity: 1;
	transform: none;
	filter: none;
}
@media (prefers-reduced-motion: reduce) {
	.done,
	[data-copied] .idle {
		transform: none;
		filter: none;
	}
}
</style>
