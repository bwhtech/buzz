<script setup lang="ts">
import { Button } from "frappe-ui"

import BuzzLogo from "@/components/common/BuzzLogo.vue"

import { samplePrompts } from "./agentGuides"
import AgentLogo from "./AgentLogo.vue"
import { logoForName } from "./agentLogos"
import CopyBlock from "./CopyBlock.vue"

defineProps<{ name: string }>()
defineEmits<{ another: []; done: [] }>()
</script>

<template>
	<div class="flex flex-col gap-6">
		<div class="flex flex-col items-center gap-4 pt-4" role="status">
			<div class="flex items-center gap-2" aria-hidden="true">
				<span class="app"><AgentLogo :logo="logoForName(name)" class="size-6" /></span>
				<span class="line h-0.5 w-8 rounded-full bg-surface-gray-4" />
				<span class="check grid size-6 place-items-center rounded-full bg-surface-green-2">
					<span class="lucide-check size-4 text-ink-green-8" />
				</span>
				<span class="line h-0.5 w-8 rounded-full bg-surface-gray-4" />
				<span class="app"><BuzzLogo class="size-6" /></span>
			</div>
			<p class="max-w-full truncate text-xl font-semibold text-ink-gray-9">
				{{ __("{0} is connected", [name]) }}
			</p>
		</div>

		<div class="flex flex-col gap-2">
			<p class="text-sm text-ink-gray-6">{{ __("Try asking") }}</p>
			<CopyBlock v-for="prompt in samplePrompts()" :key="prompt" :text="prompt" prose />
		</div>

		<div class="flex justify-end gap-2">
			<Button variant="ghost" :label="__('Connect another')" @click="$emit('another')" />
			<Button variant="solid" :label="__('Done')" @click="$emit('done')" />
		</div>
	</div>
</template>

<style scoped>
.app {
	@apply grid size-12 place-items-center rounded-6 bg-surface-elevation-1 shadow-md;
}
.line {
	animation: draw 300ms cubic-bezier(0.23, 1, 0.32, 1) 100ms backwards;
}
.check {
	animation: pop 240ms cubic-bezier(0.23, 1, 0.32, 1) 320ms backwards;
}
@keyframes draw {
	from {
		transform: scaleX(0);
	}
}
@keyframes pop {
	from {
		opacity: 0;
		transform: scale(0.9);
	}
}
@media (prefers-reduced-motion: reduce) {
	.line,
	.check {
		animation: none;
	}
}
</style>
