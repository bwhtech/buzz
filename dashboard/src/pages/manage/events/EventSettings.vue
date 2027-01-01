<script setup lang="ts">
import { Button, Skeleton, dialog, toast } from "frappe-ui"
import { computed } from "vue"
import { useRoute } from "vue-router"

import CollaboratorsPanel from "@/components/dashboard/events/collaborators/CollaboratorsPanel.vue"
import EventFormsPanel from "@/components/dashboard/events/EventFormsPanel.vue"
import EventPageHeader from "@/components/dashboard/events/EventPageHeader.vue"
import EventThemeSetting from "@/components/dashboard/events/EventThemeSetting.vue"
import SettingsSectionSkeleton from "@/components/dashboard/events/SettingsSectionSkeleton.vue"
import NotificationRules from "@/components/settings/NotificationRules.vue"
import { useArchiveEvent, useCanWriteEvent, useEventDoc } from "@/data/events"
import { teams, teamsLoaded } from "@/data/teams"
import { canManageMembers } from "@/utils/teamRoles"

// A settings row and the group it belongs to. The page renders whatever this describes,
// so a new setting is an entry here rather than another block of markup.
type Setting = {
	name: string
	title: string
	description: string
	action: { label: string; theme?: "red"; onClick: () => void }
}

type SettingGroup = { name: string; title: string; settings: Setting[] }

const route = useRoute()
const eventId = route.params.eventId as string

const event = useEventDoc(() => eventId)
const archiveEvent = useArchiveEvent()

// Viewers and Frontdesk reach this page — the shell only gates on team membership — but
// the server refuses the write. Read-only sees the setting, greyed, rather than a button
// that always fails.
const canWrite = useCanWriteEvent(eventId)

// Only read once the doc has landed, so a null doc never renders as "not archived".
const archived = computed(() => !event.doc?.is_published)

const busy = computed(() => event.setValue.loading || archiveEvent.loading)

// The same people who manage the team's members manage an event's collaborators.
const canManageCollaborators = computed(() =>
	canManageMembers(teams.value.find((team) => team.name === event.doc?.team)?.team_role),
)

// Collaborators and Forms depend on permissions; until those land their sections hold space.
const permissionsPending = computed(() => !event.doc || !teamsLoaded.value || !canWrite.data)

const settingGroups = computed<SettingGroup[]>(() => [
	{ name: "danger", title: __("Danger"), settings: [archiveSetting()] },
])

// One row, two directions: which one it offers depends on where the event stands.
function archiveSetting(): Setting {
	if (archived.value)
		return {
			name: "archive",
			title: __("Unarchive event"),
			description: __(
				"Puts the event page back online. Its forms and registrations stay closed until you reopen them.",
			),
			action: { label: __("Unarchive"), onClick: unarchive },
		}

	return {
		name: "archive",
		title: __("Archive event"),
		description: __("Takes the event page offline and closes its forms and registrations."),
		action: { label: __("Archive"), theme: "red", onClick: confirmArchive },
	}
}

// Archiving takes the event off the public site, so it is worth a confirmation. Coming
// back online is not destructive and goes straight through.
function confirmArchive() {
	dialog.confirm({
		title: __("Archive Event?"),
		message: __(
			"The event page goes offline, and its forms and registrations stop accepting responses. You can unarchive the event at any time, but its forms and registrations stay closed until you reopen them.",
		),
		theme: "red",
		confirmLabel: __("Archive"),
		onConfirm: archive,
	})
}

// Archiving closes the event's forms as well as the event, so it goes through the
// endpoint that does both. The doc store never sees that write — hence the reload.
async function archive() {
	await archiveEvent.submit({ event: eventId })
	if (archiveEvent.error) {
		toast.error(archiveEvent.error.message || __("Could not archive the event"))
		return
	}
	await event.reload()
	toast.success(__("Event archived"))
}

// Publishing is the plain write its opposite is not: the forms this closed stay closed.
async function unarchive() {
	await event.setValue.submit({ is_published: 1 })
	if (event.setValue.error) {
		// An event that never had a route cannot be published — the server says so.
		toast.error(event.setValue.error.message || __("Could not save the event"))
		return
	}
	toast.success(__("Event is back online"))
}
</script>

<template>
	<EventPageHeader :title="event.doc?.title" section="Settings" />

	<div class="m-auto w-full max-w-[800px] space-y-8 px-4 py-8">
		<section class="space-y-3">
			<h2 class="text-lg font-semibold text-ink-gray-9">{{ __("Appearance") }}</h2>
			<div class="overflow-hidden rounded-6 border border-outline-gray-2">
				<EventThemeSetting :event="eventId" :disabled="!canWrite.data?.has_permission" />
			</div>
		</section>

		<section class="space-y-3">
			<div class="space-y-1">
				<h2 class="text-lg font-semibold text-ink-gray-9">{{ __("Your notifications") }}</h2>
				<p class="text-p-sm text-ink-gray-6">
					{{ __("Only for you, on this event. Your teammates keep their own.") }}
				</p>
			</div>
			<div class="rounded-5 border border-outline-gray-2 p-4">
				<NotificationRules scope-doctype="Buzz Event" :scope-name="eventId" folded />
			</div>
		</section>

		<template v-if="permissionsPending">
			<SettingsSectionSkeleton
				:title="__('Collaborators')"
				:description="
					__('Give someone access to this event only. Your team members already see every event.')
				"
			/>
			<SettingsSectionSkeleton title="Forms" row-class="h-[4.5rem]" />
		</template>
		<template v-else>
			<CollaboratorsPanel v-if="canManageCollaborators" :event="eventId" />
			<EventFormsPanel v-if="canWrite.data?.has_permission" :event="eventId" />
		</template>

		<section v-for="group in settingGroups" :key="group.name" class="space-y-3">
			<h2 class="text-lg font-semibold text-ink-gray-9">{{ group.title }}</h2>

			<!-- One row per setting, divided rather than boxed each: the card is the group. -->
			<div class="overflow-hidden rounded-6 border border-outline-gray-2">
				<div v-if="!event.doc" class="p-4">
					<Skeleton class="h-11 w-full rounded-4" />
				</div>

				<Transition
					enter-active-class="transition-opacity duration-200 ease-out motion-reduce:transition-none"
					enter-from-class="opacity-0"
				>
					<div v-if="event.doc" class="divide-y divide-outline-gray-1">
						<div
							v-for="setting in group.settings"
							:key="setting.name"
							class="flex flex-wrap items-center justify-between gap-3 p-4"
						>
							<div class="space-y-1">
								<h3 class="font-medium text-base text-ink-gray-8">{{ setting.title }}</h3>
								<p class="text-p-sm text-ink-gray-6">{{ setting.description }}</p>
							</div>

							<Button
								:label="setting.action.label"
								:theme="setting.action.theme"
								:loading="busy"
								:disabled="!canWrite.data?.has_permission"
								class="transition-transform duration-150 ease-out-quint active:scale-[0.97] motion-reduce:active:scale-100"
								@click="setting.action.onClick"
							/>
						</div>
					</div>
				</Transition>
			</div>
		</section>
	</div>
</template>
