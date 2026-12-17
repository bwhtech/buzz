<script setup lang="ts">
import { Avatar, Button } from "frappe-ui"

import type { HostOutcome } from "@/components/dashboard/events/co-hosts/hostOutcomes"

defineProps<{ outcome: HostOutcome }>()
const emit = defineEmits<{ another: []; done: [] }>()
</script>

<template>
	<div class="flex flex-col items-center gap-5 py-8 text-center">
		<div class="done-mark relative">
			<span
				v-if="outcome.kind === 'email'"
				class="grid size-14 place-items-center rounded-full bg-surface-gray-2"
			>
				<span class="lucide-mail size-6 text-ink-gray-6" aria-hidden="true" />
			</span>
			<Avatar
				v-else
				:shape="outcome.kind === 'person' ? 'circle' : 'square'"
				size="3xl"
				:image="outcome.image ?? undefined"
				:label="outcome.name"
			/>
			<!-- A clock while they still have to accept, a tick once they are listed. -->
			<span
				class="status absolute -bottom-1 -right-1 grid size-6 place-items-center rounded-full"
				:class="
					outcome.pending ? 'bg-surface-gray-7 text-ink-base' : 'bg-surface-green-3 text-ink-white'
				"
			>
				<span
					:class="outcome.pending ? 'lucide-clock' : 'lucide-check'"
					class="size-3.5"
					aria-hidden="true"
				/>
			</span>
		</div>

		<div class="max-w-sm space-y-1.5">
			<p class="text-balance text-lg font-semibold text-ink-gray-9">{{ outcome.title }}</p>
			<p class="text-balance text-p-base text-ink-gray-6">{{ outcome.detail }}</p>
		</div>

		<div class="mt-1 grid w-full max-w-xs grid-cols-2 gap-2">
			<Button
				size="md"
				:label="__('Add Another')"
				icon-left="lucide-plus"
				@click="emit('another')"
			/>
			<Button size="md" variant="solid" :label="__('Done')" @click="emit('done')" />
		</div>
	</div>
</template>

<style scoped>
.status {
	box-shadow: 0 0 0 2px var(--surface-elevation-1, var(--surface-white));
}

.done-mark {
	animation: settle 300ms cubic-bezier(0.23, 1, 0.32, 1);
}

@keyframes settle {
	from {
		opacity: 0;
		transform: scale(0.9);
	}
}

@media (prefers-reduced-motion: reduce) {
	.done-mark {
		animation: fade 200ms ease;
	}
}

@keyframes fade {
	from {
		opacity: 0;
	}
}
</style>
