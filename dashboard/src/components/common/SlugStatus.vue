<script setup lang="ts">
import { LoadingText } from "frappe-ui"

import type { Availability } from "@/composables/useSlugAvailability"

defineProps<{ checking: boolean; availability: Availability | null }>()
</script>

<template>
	<!-- At least one line tall, with the states stacked in one grid cell so they crossfade in
	     place: a line that came and went would shift everything below it while the check runs.
	     A long message wraps instead of being cut off. -->
	<div class="grid min-h-[1lh] *:[grid-area:1/1]">
		<Transition
			enter-active-class="transition duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none"
			enter-from-class="opacity-0"
			leave-active-class="transition duration-100 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none"
			leave-to-class="opacity-0"
		>
			<LoadingText
				v-if="checking"
				key="checking"
				class="!text-[length:inherit]"
				:text="__('Checking availability')"
			/>
			<p
				v-else-if="availability"
				key="answer"
				class="flex items-start gap-1"
				:class="availability.available ? 'text-ink-green-6' : 'text-ink-amber-7'"
			>
				<span class="flex h-[1lh] shrink-0 items-center" aria-hidden="true">
					<span
						class="size-3.5"
						:class="availability.available ? 'lucide-check' : 'lucide-triangle-alert'"
					/>
				</span>
				<span class="min-w-0">{{ availability.message }}</span>
			</p>
			<span v-else key="hint">
				<slot />
			</span>
		</Transition>
	</div>
</template>
