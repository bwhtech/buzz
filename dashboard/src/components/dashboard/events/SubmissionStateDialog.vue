<script setup lang="ts">
import { Button, Dialog, call, toast } from "frappe-ui"
import { computed, ref } from "vue"

const STATES = {
	registrations: {
		method: "buzz.api.events.set_registration_state",
		stateKey: "registrations_closed",
		openLabel: "Open registrations",
		closeLabel: "Close registrations",
		openedToast: "Registrations open",
		closedToast: "Registrations closed",
		staysClosedToast: "Registrations stay closed: the event has ended.",
		openDescription: "The registration page accepts new registrations again.",
		closeDescription: "New registrations stop immediately. Existing registrations are unaffected.",
		openError: "Could not open registrations. Try again.",
		closeError: "Could not close registrations. Try again.",
	},
	proposals: {
		method: "buzz.api.proposals.set_proposal_state",
		stateKey: "proposals_closed",
		openLabel: "Open proposals",
		closeLabel: "Close proposals",
		openedToast: "Proposals open",
		closedToast: "Proposals closed",
		staysClosedToast: "Proposals stay closed.",
		openDescription: "The proposal page accepts new talks again.",
		closeDescription: "New talk proposals stop immediately. Proposals already in are unaffected.",
		openError: "Could not open proposals. Try again.",
		closeError: "Could not close proposals. Try again.",
	},
} as const

const props = defineProps<{ event: string; closed: boolean; kind: keyof typeof STATES }>()
const isOpen = defineModel<boolean>({ required: true })
const emit = defineEmits<{ changed: [] }>()

const saving = ref(false)
const copy = computed(() => STATES[props.kind])

// The server owns the state (for instance, an ended event stays closed), so the toast reports
// what came back rather than what was asked for.
async function setClosed(closed: boolean) {
	const cfg = copy.value
	saving.value = true
	try {
		const state: Record<string, boolean> = await call(cfg.method, { event: props.event, closed })
		if (state[cfg.stateKey] === closed) {
			toast.success(closed ? cfg.closedToast : cfg.openedToast)
		} else {
			toast.warning(cfg.staysClosedToast)
		}
		emit("changed")
		isOpen.value = false
	} catch {
		toast.error(closed ? cfg.closeError : cfg.openError)
	} finally {
		saving.value = false
	}
}
</script>

<template>
	<Dialog v-model="isOpen" size="sm" :title="closed ? copy.openLabel : copy.closeLabel">
		<div class="space-y-4">
			<p class="text-p-base text-ink-gray-6">
				{{ closed ? copy.openDescription : copy.closeDescription }}
			</p>

			<Button
				variant="solid"
				class="w-full"
				:theme="closed ? 'gray' : 'red'"
				:label="closed ? copy.openLabel : copy.closeLabel"
				:loading="saving"
				@click="setClosed(!closed)"
			/>
		</div>
	</Dialog>
</template>
