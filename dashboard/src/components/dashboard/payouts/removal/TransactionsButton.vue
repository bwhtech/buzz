<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed } from "vue"
import { useRouter } from "vue-router"

// Opens in a new tab, so this page is still here to come back to.
const props = defineProps<{ eventId: string; title: string }>()
const router = useRouter()
const href = computed(
	() => router.resolve({ name: "event-transactions", params: { eventId: props.eventId } }).href,
)
const label = computed(() => __("Open {0} transactions", [props.title]))
</script>

<template>
	<Button
		variant="ghost"
		icon="lucide-arrow-up-right"
		:tooltip="label"
		:aria-label="label"
		:href="href"
	/>
</template>
