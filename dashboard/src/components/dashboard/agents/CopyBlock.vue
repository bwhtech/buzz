<script setup lang="ts">
import { refAutoReset } from "@vueuse/core"
import { Button } from "frappe-ui"

import { useCopyToClipboard } from "@/composables/useCopyToClipboard"

const props = defineProps<{ text: string; prose?: boolean }>()

const copyToClipboard = useCopyToClipboard()
const copied = refAutoReset(false, 1500)
async function copy() {
	copied.value = await copyToClipboard(props.text)
}
</script>

<template>
	<div class="flex items-start gap-1 rounded-4 bg-surface-gray-2 p-1 pl-3">
		<p
			v-if="prose"
			class="min-w-0 flex-1 py-1.5 text-p-base text-ink-gray-8 [overflow-wrap:anywhere]"
		>
			{{ text }}
		</p>
		<code
			v-else
			class="min-w-0 flex-1 whitespace-pre-wrap py-1.5 font-mono text-xs leading-normal text-ink-gray-8 [overflow-wrap:anywhere]"
			>{{ text }}</code
		>
		<Button variant="ghost" :label="__('Copy')" @click="copy">
			<template #icon>
				<span class="grid" :data-copied="copied ? '' : undefined">
					<span class="idle lucide-copy col-start-1 row-start-1 size-4" />
					<span class="done lucide-check col-start-1 row-start-1 size-4 text-ink-green-8" />
				</span>
			</template>
		</Button>
	</div>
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
