<script setup lang="ts">
import { Button } from "frappe-ui"

const emit = defineEmits<{ install: []; dismiss: [] }>()

const APP_ICON = "/assets/buzz/images/buzz-logo-rounded.png"
</script>

<template>
	<!-- The community card from /discover: one bordered tile, all of it the target. -->
	<div class="relative">
		<button
			type="button"
			class="check-in-install flex w-full items-center gap-3 rounded-6 border border-outline-gray-2 bg-surface-base p-4 pr-12 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-4"
			@click="emit('install')"
		>
			<img :src="APP_ICON" alt="" class="size-11 shrink-0 rounded-5 border border-outline-gray-1" />
			<span class="flex min-w-0 flex-col gap-0.5">
				<span class="text-[15px] font-semibold text-ink-gray-9">
					{{ __("Install the Check-in app") }}
				</span>
				<span class="line-clamp-2 text-sm text-ink-gray-6">
					{{
						__("Keep scanning when the venue Wi-Fi drops. Check-ins sync once you're back online.")
					}}
				</span>
				<span class="mt-1.5 text-[13px] font-medium text-ink-gray-9">
					{{ __("Add to home screen") }} →
				</span>
			</span>
		</button>
		<Button
			variant="ghost"
			size="sm"
			icon="lucide-x"
			:aria-label="__('Dismiss')"
			class="absolute right-2 top-2 text-ink-gray-5"
			@click="emit('dismiss')"
		/>
	</div>
</template>

<style scoped>
.check-in-install {
	transition:
		transform 160ms cubic-bezier(0.23, 1, 0.32, 1),
		border-color 150ms ease;
}

.check-in-install:active {
	transform: scale(0.99);
}

@media (hover: hover) and (pointer: fine) {
	.check-in-install:hover {
		border-color: var(--ink-gray-5);
	}
}

@media (prefers-reduced-motion: reduce) {
	.check-in-install:active {
		transform: none;
	}
}
</style>
