<script setup lang="ts">
import { Skeleton } from "frappe-ui"

// Shaped like the hero and the quick actions, so the content settles into the boxes.
defineProps<{ part: "hero" | "actions" }>()
</script>

<template>
	<section v-if="part === 'hero'" class="hero grid rounded-5 border border-outline-gray-2 p-2">
		<Skeleton class="aspect-[2/1] w-full rounded-4" />
		<div class="flex flex-col gap-3 py-2 pl-4 pr-2">
			<Skeleton class="h-5 w-12 rounded-4" />
			<Skeleton class="h-6 w-2/3 rounded-4" />
			<Skeleton class="h-10 w-full rounded-4" />
			<Skeleton class="h-10 w-full rounded-4" />
		</div>
	</section>
	<section v-else class="space-y-3">
		<Skeleton class="h-7 w-32 rounded-4" />
		<div class="tiles grid gap-3">
			<Skeleton v-for="tile in 6" :key="tile" class="h-28 rounded-5" />
		</div>
	</section>
</template>

<style scoped>
.hero {
	grid-template-columns: 60% minmax(0, 1fr);
}
.tiles {
	grid-template-columns: repeat(3, minmax(0, 1fr));
}
@container overview (max-width: 680px) {
	.hero {
		grid-template-columns: minmax(0, 1fr);
	}
}
@container overview (max-width: 600px) {
	.tiles {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}
</style>
