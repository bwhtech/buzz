<script setup lang="ts">
import { computed } from "vue"

import CopyButton from "@/components/common/CopyButton.vue"
import { eventUrl } from "@/utils/eventUrl"

// The event link, ready to share. It lies over the banner on its own surface, so it reads
// on any picture.
const props = defineProps<{ route: string }>()

const url = computed(() => eventUrl(props.route))
const display = computed(() => url.value.replace(/^https?:\/\//, ""))
</script>

<template>
	<div class="copy-link flex h-7 min-w-0 items-center gap-1.5 rounded-4 pl-2 pr-0.5">
		<span class="lucide-globe size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
		<span class="min-w-0 flex-1 truncate text-p-sm text-ink-gray-6" :title="display">{{
			display
		}}</span>
		<CopyButton size="xs" :text="url" label="Copy event link" message="Event link copied" />
	</div>
</template>

<style scoped>
.copy-link {
	background: color-mix(in srgb, var(--surface-elevation-1) 88%, transparent);
	-webkit-backdrop-filter: blur(12px);
	backdrop-filter: blur(12px);
	box-shadow:
		0 0 0 1px rgb(0 0 0 / 0.06),
		0 1px 3px rgb(0 0 0 / 0.1);
}
[data-theme="dark"] .copy-link {
	box-shadow: 0 0 0 1px rgb(255 255 255 / 0.1);
}
/* The shared button's check is green; here it stays in the card's greys. */
.copy-link :deep(.done) {
	color: var(--ink-gray-9);
}
</style>
