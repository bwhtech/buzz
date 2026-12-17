<script setup lang="ts">
import { LoadingIndicator, Tooltip } from "frappe-ui"

import type { Availability } from "@/composables/useSlugAvailability"

defineProps<{ checking: boolean; availability: Availability | null }>()
</script>

<template>
	<LoadingIndicator
		v-if="checking"
		class="size-4 text-ink-gray-5"
		:aria-label="__('Checking availability')"
	/>
	<Tooltip v-else-if="availability" :text="availability.message">
		<span
			class="size-4"
			:class="availability.available ? 'lucide-check text-ink-green-6' : 'lucide-x text-ink-red-6'"
			role="img"
			:aria-label="availability.message"
		/>
	</Tooltip>
</template>
