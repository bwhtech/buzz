<script setup lang="ts">
import { Button } from "frappe-ui"
import { ref } from "vue"

import { useCopyToClipboard } from "@/composables/useCopyToClipboard"

const props = defineProps<{ text: string; prose?: boolean }>()

const COPIED_FOR = 1500

const copyToClipboard = useCopyToClipboard()
const copied = ref(false)

async function copy() {
	if (!(await copyToClipboard(props.text))) return
	copied.value = true
	setTimeout(() => (copied.value = false), COPIED_FOR)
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
		<Button
			variant="ghost"
			:icon="copied ? 'lucide-check' : 'lucide-copy'"
			:label="__('Copy')"
			@click="copy"
		/>
	</div>
</template>
