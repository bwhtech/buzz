<script setup lang="ts">
import { Skeleton } from "frappe-ui"

// A settings section held at its loaded size: heading, optional description, one row.
withDefaults(defineProps<{ title: string; description?: string; rowClass?: string }>(), {
	description: "",
	rowClass: "h-14",
})
</script>

<template>
	<section class="space-y-3">
		<div class="space-y-1">
			<h2 class="text-lg font-semibold text-ink-gray-9">{{ title }}</h2>
			<p v-if="description" class="text-p-sm text-pretty text-ink-gray-5">{{ description }}</p>
		</div>
		<div class="rounded-6 border border-outline-gray-2 p-1">
			<Skeleton :class="[rowClass, 'w-full rounded-5']" />
		</div>
	</section>
</template>
