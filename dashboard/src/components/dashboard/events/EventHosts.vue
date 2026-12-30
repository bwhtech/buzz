<script setup lang="ts">
import { Avatar, Badge, Button, dialog, toast } from "frappe-ui"
import { computed, ref } from "vue"

import AddCoHostDialog from "@/components/dashboard/events/AddCoHostDialog.vue"
import AddHostDialog from "@/components/dashboard/events/co-hosts/AddHostDialog.vue"
import CoHostAccessDrawer from "@/components/dashboard/events/co-hosts/CoHostAccessDrawer.vue"
import CollaboratorDrawer from "@/components/dashboard/events/collaborators/CollaboratorDrawer.vue"
import { useRemoveCoHost } from "@/data/events"
import { isFeatureEnabled } from "@/data/teams"
import type { EventHostRef } from "@/types"

const props = defineProps<{
	event: string
	primaryHost: EventHostRef | null
	coHosts: EventHostRef[]
}>()
const emit = defineEmits<{ changed: [] }>()

const addingHost = ref(false)
const addingManually = ref(false)
const addingCollaborator = ref(false)
// Typing in a host by hand is for teams that have the flag; everyone else links one.
const canAddManually = computed(() => isFeatureEnabled("feature_manual_co_hosts"))
const REMOVE_TARGET = { manual: "host", email: "email", team: "team", person: "team" } as const
const statusTheme = { Pending: "gray", Declined: "red" } as const
const accessFor = ref<EventHostRef | null>(null)
const accessOpen = ref(false)

function manageAccess(host: EventHostRef) {
	accessFor.value = host
	accessOpen.value = true
}
const removeCoHost = useRemoveCoHost()

function confirmRemove(host: EventHostRef) {
	dialog.confirm({
		title: __("Remove Host"),
		message:
			host.kind === "manual"
				? __("{0} will no longer be listed as a host of this event.", [host.label])
				: __(
						"{0} will no longer be listed as a host of this event, and loses any access this gave them.",
						[host.label],
					),
		theme: "red",
		confirmLabel: __("Remove"),
		onConfirm: async () => {
			await removeCoHost.submit({ event: props.event, [REMOVE_TARGET[host.kind]]: host.host })
			// useCall settles either way, so the failure has to be rethrown to reach the dialog.
			if (removeCoHost.error) throw removeCoHost.error
			emit("changed")
			toast.success(__("{0} was removed as a host.", [host.label]))
		},
	})
}
</script>

<template>
	<section class="space-y-3">
		<div class="flex items-center justify-between">
			<h2 class="text-sm font-medium uppercase tracking-wide text-ink-gray-5">Hosted by</h2>
			<Button
				variant="subtle"
				:label="__('Add Host')"
				icon-left="lucide-plus"
				@click="addingHost = true"
			/>
		</div>

		<TransitionGroup tag="ul" name="host" class="relative space-y-2">
			<li key="primary" v-if="primaryHost" class="flex items-center gap-3">
				<Avatar
					shape="square"
					size="lg"
					:image="primaryHost.logo ?? undefined"
					:label="primaryHost.label"
				/>
				<span class="truncate text-base text-ink-gray-8">{{ primaryHost.label }}</span>
			</li>

			<li v-for="host in coHosts" :key="host.host" class="flex items-center justify-between gap-3">
				<div class="flex min-w-0 items-center gap-3">
					<span
						v-if="host.kind === 'email'"
						class="grid size-8 shrink-0 place-items-center rounded-5 bg-surface-gray-2"
					>
						<span class="lucide-mail size-4 text-ink-gray-6" aria-hidden="true" />
					</span>
					<Avatar
						v-else
						shape="square"
						size="lg"
						:image="host.logo ?? undefined"
						:label="host.label"
					/>
					<span class="truncate text-base text-ink-gray-8">{{ host.label }}</span>
					<Badge
						v-if="host.status !== 'Accepted'"
						:theme="statusTheme[host.status]"
						:label="host.status === 'Pending' ? __('Pending') : __('Declined')"
					/>
				</div>

				<div class="flex shrink-0 gap-1">
					<Button
						v-if="(host.kind === 'team' || host.kind === 'person') && host.status !== 'Declined'"
						variant="ghost"
						:label="__('Manage access')"
						@click="manageAccess(host)"
					/>
					<Button
						variant="ghost"
						icon="lucide-x"
						:aria-label="__('Remove {0}', [host.label])"
						@click="confirmRemove(host)"
					/>
				</div>
			</li>
		</TransitionGroup>

		<AddHostDialog
			v-model="addingHost"
			:event="event"
			:can-add-manually="canAddManually"
			@added="emit('changed')"
			@manual="addingManually = true"
			@collaborator="addingCollaborator = true"
		/>
		<AddCoHostDialog v-model="addingManually" :event="event" @added="emit('changed')" />
		<CollaboratorDrawer
			v-model:open="addingCollaborator"
			:event="event"
			:collaborator="null"
			:taken="[]"
		/>
		<CoHostAccessDrawer
			v-model:open="accessOpen"
			:event="event"
			:co-host="accessFor"
			@saved="emit('changed')"
		/>
	</section>
</template>

<style scoped>
.host-enter-active {
	transition:
		opacity 200ms var(--ease-out),
		transform 200ms var(--ease-out);
}

.host-enter-from {
	opacity: 0;
	transform: translateY(0.5rem);
}

/* The leaving row is taken out of flow so the rows below start closing the gap
   straight away rather than waiting for the fade to finish. */
.host-leave-active {
	position: absolute;
	inset-inline: 0;
	transition:
		opacity 150ms var(--ease-out),
		transform 150ms var(--ease-out);
}

.host-leave-to {
	opacity: 0;
	transform: translateX(0.5rem);
}

.host-move {
	transition: transform 250ms var(--ease-out);
}

@media (prefers-reduced-motion: reduce) {
	.host-enter-from,
	.host-leave-to {
		transform: none;
	}

	.host-move {
		transition: none;
	}
}
</style>
