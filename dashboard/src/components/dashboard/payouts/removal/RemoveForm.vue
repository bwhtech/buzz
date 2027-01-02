<script setup lang="ts">
import { Alert, Button, Checkbox, ErrorMessage, Skeleton } from "frappe-ui"
import { computed, ref, watch } from "vue"

import { useRemovalPreview, useScheduleRemoval } from "@/data/payouts"
import {
	heldEvents,
	isClear,
	liveEvents,
	liveEventsLabel,
	removalMoment,
} from "@/utils/payoutRemoval"
import { serverErrorMessage } from "@/utils/serverError"

import HoldButton from "./HoldButton.vue"
import RefundList from "./RefundList.vue"
import RemovalEventList from "./RemovalEventList.vue"
import StepSection from "./StepSection.vue"

const props = defineProps<{ team: string; gateway: string }>()
const emit = defineEmits<{ scheduled: []; busy: [busy: boolean] }>()

const preview = useRemovalPreview(props.team, props.gateway)
const schedule = useScheduleRemoval()
const agreed = ref(false)
watch(
	() => schedule.loading,
	(loading) => emit("busy", loading),
)

const events = computed(() => (preview.data ? liveEvents(preview.data) : []))
const hasRefunds = computed(() => Boolean(preview.data && !isClear(preview.data)))
const removedAt = computed(() => preview.data && removalMoment(preview.data.remove_at).at)

const intro = computed(() =>
	events.value.length
		? __(
				"We’ll remove this account on {0}. Cancel before then to keep it and reopen registration.",
				[removedAt.value ?? ""],
			)
		: __("We’ll remove this account on {0}. Cancel before then to keep it.", [
				removedAt.value ?? "",
			]),
)
const stopTitle = computed(() =>
	__("Registration closes today for {0}", [liveEventsLabel(events.value.length)]),
)
const agreement = computed(() =>
	events.value.length
		? __("Close registration for {0} today", [liveEventsLabel(events.value.length)])
		: __("Remove this account on {0}", [removedAt.value ?? ""]),
)
const finishTitle = computed(() =>
	preview.data && heldEvents(preview.data).length
		? __("Refund before we pay you")
		: __("Answer these requests"),
)

async function confirm() {
	if (!agreed.value || schedule.loading) return
	await schedule.submit({ team: props.team, gateway: props.gateway }).catch(() => null)
	if (!schedule.error) emit("scheduled")
}
</script>

<template>
	<div v-if="preview.error" class="space-y-3">
		<ErrorMessage :message="serverErrorMessage(preview.error)" />
		<Button :label="__('Try Again')" @click="preview.reload()" />
	</div>
	<div v-else-if="!preview.data" class="space-y-3" aria-busy="true">
		<span class="sr-only">{{ __("Loading what removal stops…") }}</span>
		<Skeleton class="h-5 w-full rounded-3" />
		<Skeleton class="h-16 w-full rounded-5" />
		<Skeleton class="h-16 w-full rounded-5" />
	</div>
	<template v-else>
		<div
			class="-mx-4 -mt-2 max-h-[52vh] space-y-7 overflow-y-auto border-b border-outline-gray-1 px-4 pb-5 sm:-mx-6 sm:px-6"
		>
			<p class="text-pretty text-p-base text-ink-gray-7">{{ intro }}</p>
			<StepSection
				v-if="events.length"
				:number="1"
				:title="__('Your live events')"
				:last="!hasRefunds"
			>
				<Alert
					class="mb-3 !bg-surface-amber-1"
					theme="amber"
					:title="stopTitle"
					:description="
						__('No one can register, not even for free tickets. Tickets you sold still work.')
					"
				/>
				<RemovalEventList :events="events" new-tab />
			</StepSection>
			<StepSection v-if="hasRefunds" :number="events.length ? 2 : 1" :title="finishTitle" last>
				<RefundList :preview="preview.data" />
			</StepSection>
		</div>

		<!-- Enter on the checkbox submits the form, which must not skip the hold. -->
		<form class="mt-6" novalidate @submit.prevent>
			<Checkbox v-model="agreed" class="mb-4" required :label="agreement" />
			<ErrorMessage class="mb-3" :message="serverErrorMessage(schedule.error)" />
			<HoldButton
				:label="__('Hold to Schedule Removal')"
				:disabled="!agreed"
				:busy="schedule.loading"
				@confirm="confirm"
			/>
		</form>
	</template>
</template>
