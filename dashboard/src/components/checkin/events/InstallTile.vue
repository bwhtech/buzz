<script setup lang="ts">
import { Button } from "frappe-ui"

const emit = defineEmits<{ install: []; dismiss: [] }>()

// Bound, not a literal src: Vite would try to bundle a static /assets path.
const APP_ICON = "/assets/buzz/images/buzz-logo-rounded.png"
</script>

<template>
	<!-- The community card from /discover: one bordered tile, all of it the target. -->
	<div class="relative">
		<button
			type="button"
			class="flex w-full items-center gap-3 rounded-6 border border-outline-gray-2 bg-surface-base p-4 pr-12 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-4 transition-[transform,border-color] duration-150 ease-out active:scale-[0.99] hover:border-[var(--ink-gray-5)] motion-reduce:transform-none motion-reduce:transition-none"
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
