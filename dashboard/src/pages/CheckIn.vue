<script setup lang="ts">
import { useRoute, useRouter } from "vue-router"

import CheckInGuestList from "@/components/checkin/CheckInGuestList.vue"
import CheckInHeader from "@/components/checkin/CheckInHeader.vue"
import type { CheckInEvent } from "@/components/checkin/events/checkInEvents"
import CheckInEvents from "@/components/checkin/events/CheckInEvents.vue"
import { useCheckInApp } from "@/composables/useCheckInApp"

defineProps<{ eventName?: string }>()

const route = useRoute()
const router = useRouter()
useCheckInApp()

const openEvent = (event: CheckInEvent, scan = false) =>
	router.push({
		name: "check-in",
		params: { eventName: event.name },
		query: scan ? { scan: "1" } : {},
	})
</script>

<template>
	<CheckInHeader :event-name="eventName" />
	<CheckInGuestList
		v-if="eventName"
		:key="eventName"
		:event="eventName"
		:scan="route.query.scan === '1'"
	/>
	<CheckInEvents v-else @open="openEvent" @scan="openEvent($event, true)" />
</template>
