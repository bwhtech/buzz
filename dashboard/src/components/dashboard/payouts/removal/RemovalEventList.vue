<script setup lang="ts">
import type { RemovalEvent } from "@/types"

import RemovalEventItem from "./RemovalEventItem.vue"

defineProps<{ events: RemovalEvent[]; newTab?: boolean }>()
</script>

<template>
	<ul class="divide-y divide-outline-gray-1 rounded-5 border border-outline-gray-2">
		<li v-for="event in events" :key="event.name">
			<RemovalEventItem :event="event" :new-tab="newTab" />
		</li>
	</ul>
</template>
