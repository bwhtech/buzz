<script setup lang="ts">
import BuzzLogo from "@/components/common/BuzzLogo.vue"

import { samplePrompts } from "./agentGuides"
import AgentLogo from "./AgentLogo.vue"
import { logoForName } from "./agentLogos"
import CopyBlock from "./CopyBlock.vue"
import HoldButton from "./HoldButton.vue"

defineProps<{ name: string; isNew: boolean; disconnecting: boolean }>()
defineEmits<{ disconnect: [] }>()
</script>

<template>
	<div class="flex flex-col gap-6">
		<div class="flex flex-col items-center gap-4 py-4">
			<div class="flex items-center gap-2" :class="{ 'is-new': isNew }" aria-hidden="true">
				<span class="app"><AgentLogo :logo="logoForName(name)" class="size-6" /></span>
				<span class="line origin-left" />
				<span class="check grid size-6 place-items-center rounded-full bg-surface-green-2">
					<span class="lucide-check size-4 text-ink-green-8" />
				</span>
				<span class="line origin-right" />
				<span class="app"><BuzzLogo class="size-6" /></span>
			</div>
			<p class="text-center text-p-base text-ink-gray-7 [overflow-wrap:anywhere]">
				{{ __("{0} can use your Buzz account.", [name]) }}
			</p>
		</div>

		<div class="flex flex-col gap-2">
			<p class="text-sm text-ink-gray-6">{{ __("Try asking") }}</p>
			<CopyBlock v-for="prompt in samplePrompts()" :key="prompt" :text="prompt" prose />
		</div>

		<div class="flex items-center justify-between gap-4 border-t border-outline-gray-1 pt-4">
			<p class="text-sm text-ink-gray-6">
				{{ __("Disconnecting signs it out on every device.") }}
			</p>
			<HoldButton
				:label="__('Hold to disconnect')"
				:busy="disconnecting"
				@confirm="$emit('disconnect')"
			/>
		</div>
	</div>
</template>

<style scoped>
.app {
	@apply grid size-12 place-items-center rounded-6 bg-surface-elevation-1 text-ink-gray-9 shadow-md ring-1 ring-outline-gray-1;
}
.line {
	@apply h-0.5 w-8 rounded-full bg-surface-gray-4;
}
/* Each line leaves its own app, and the two meet at the check. */
.is-new .line {
	animation: draw 240ms cubic-bezier(0.77, 0, 0.175, 1) 80ms backwards;
}
.is-new .check {
	animation: pop 240ms cubic-bezier(0.23, 1, 0.32, 1) 280ms backwards;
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
	.is-new .line,
	.is-new .check {
		animation: none;
	}
}
</style>
