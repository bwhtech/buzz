<script setup lang="ts">
import { ErrorMessage, Switch } from "frappe-ui"
import { computed } from "vue"

import { setShowCountdown, setShowGuestCount } from "@/data/events"
import { serverErrorMessage } from "@/utils/serverError"

const props = defineProps<{
	event: string
	// An outside registration page leaves Buzz with no guests to count.
	external?: boolean
	guestCount?: number | null
	over?: boolean
}>()
const emit = defineEmits<{ changed: [] }>()

// Flipped before the save lands so the page answers at once; a refused save flips it back.
const showCountdown = defineModel<boolean>("showCountdown", { required: true })
const showGuestCount = defineModel<boolean>("showGuestCount", { required: true })

const errorMessage = computed(() =>
	serverErrorMessage(setShowCountdown.error || setShowGuestCount.error),
)

// The event page hides the line below this many guests: MINIMUM_GUESTS in guest_summary.py.
const MINIMUM_GUESTS = 5

const guestPreview = computed(() => {
	if (!showGuestCount.value || props.guestCount == null) return ""
	const count = props.guestCount.toLocaleString()
	const line = props.over ? __("{0} went", [count]) : __("{0} going", [count])
	if (props.guestCount >= MINIMUM_GUESTS) return line
	return `${line}. ${__("Hidden below {0} guests.", [MINIMUM_GUESTS])}`
})

const switches = {
	show_countdown: [setShowCountdown, showCountdown],
	show_guest_count: [setShowGuestCount, showGuestCount],
} as const

async function save(field: keyof typeof switches, show: boolean) {
	const [request, model] = switches[field]
	model.value = show
	await request.submit({ name: props.event, [field]: show ? 1 : 0 }).catch(() => null)
	if (request.error) model.value = !show
	else emit("changed")
}
</script>

<template>
	<h3 class="text-p-sm font-medium text-ink-gray-5">Quick actions</h3>

	<div class="rounded-4 p-1 bg-surface-gray-2">
		<Switch
			:model-value="showCountdown"
			label="Show event countdown"
			description="Shows the time until the event starts on the event page banner."
			padded
			:disabled="setShowCountdown.loading"
			@update:model-value="save('show_countdown', $event)"
		/>
		<template v-if="!external">
			<Switch
				:model-value="showGuestCount"
				:label="__('Show who\'s going')"
				:description="
					__(
						'Shows initials of up to 4 guests and how many are coming on the event page, once there are 5.',
					)
				"
				padded
				:disabled="setShowGuestCount.loading"
				@update:model-value="save('show_guest_count', $event)"
			/>
			<p v-if="guestPreview" class="px-2 pb-1.5 text-p-sm text-ink-gray-7 tabular-nums">
				{{ guestPreview }}
			</p>
		</template>
	</div>
	<ErrorMessage v-if="errorMessage" :message="errorMessage" />
</template>
