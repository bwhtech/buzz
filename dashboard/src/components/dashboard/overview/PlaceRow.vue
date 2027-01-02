<script setup lang="ts">
import { computed } from "vue"

import FactRow from "./FactRow.vue"
import MeetingLinkForm from "./MeetingLinkForm.vue"
import type { EventSummary, SaveEvent } from "./overviewData"

// Where it happens: a venue opens the location dialog, a meeting link is typed right here.
const props = defineProps<{ summary: EventSummary; save: SaveEvent; canWrite: boolean }>()
defineEmits<{ pickLocation: [] }>()

const row = computed(() => {
	const { venue, venueDetail, venueMissing: empty, isOnline } = props.summary
	const invites = empty && props.canWrite
	const readonly = !props.canWrite
	if (isOnline)
		return {
			title: invites ? "Add meeting link" : venue,
			hint: invites ? "Guests need it to join" : venueDetail,
			icon: "lucide-video",
			changeLabel: "Change meeting link",
			empty,
			readonly,
		}
	return {
		title: invites ? "Add location" : venue,
		hint: invites ? `Guests see “${venue}”` : venueDetail,
		icon: invites ? "lucide-map-pin-plus" : "lucide-map-pin",
		changeLabel: "Change location",
		empty,
		readonly,
	}
})
</script>

<template>
	<FactRow v-if="!canWrite" v-bind="row" />
	<MeetingLinkForm v-else-if="summary.isOnline" :link="summary.meetingLink" :save="save">
		<FactRow v-bind="row" />
	</MeetingLinkForm>
	<FactRow v-else v-bind="row" aria-haspopup="dialog" @click="$emit('pickLocation')" />
</template>
