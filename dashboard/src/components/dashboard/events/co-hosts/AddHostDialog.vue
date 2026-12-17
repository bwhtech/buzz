<script setup lang="ts">
import { Alert, Avatar, Badge, Button, Dialog, ErrorMessage } from "frappe-ui"
import { computed, ref, watch } from "vue"

import AddHostDone from "@/components/dashboard/events/co-hosts/AddHostDone.vue"
import HostAccessPicker, {
	type AccessPreset,
} from "@/components/dashboard/events/co-hosts/HostAccessPicker.vue"
import {
	candidateOutcome,
	type HostOutcome,
	inviteOutcome,
} from "@/components/dashboard/events/co-hosts/hostOutcomes"
import HostSearch from "@/components/dashboard/events/co-hosts/HostSearch.vue"
import { useAddTeamCoHost, useInviteCoHost } from "@/data/coHosts"
import type { CoHostCandidate } from "@/types"
import { emptySectionLevels } from "@/utils/eventSections"
import { serverErrorMessage } from "@/utils/serverError"

const props = defineProps<{ event: string; canAddManually: boolean }>()
const isOpen = defineModel<boolean>({ required: true })
const emit = defineEmits<{ added: []; manual: []; collaborator: [] }>()

type Step = "find" | "access" | "done"
const STEPS = [
	{ label: __("Find a host"), icon: "lucide-search" },
	{ label: __("Set access"), icon: "lucide-key-round" },
]

const step = ref<Step>("find")
const direction = ref(1)
const query = ref("")
const noMatches = ref(false)
const candidate = ref<CoHostCandidate | null>(null)
const email = ref("")
const preset = ref<AccessPreset>("Listed")
const sections = ref(emptySectionLevels())
const outcome = ref<HostOutcome | null>(null)

const addTeam = useAddTeamCoHost()
const invite = useInviteCoHost()
const saving = computed(() => addTeam.loading || invite.loading)
const errorMessage = computed(() => serverErrorMessage(addTeam.error ?? invite.error))

const stepIndex = computed(() => ({ find: 0, access: 1, done: 2 })[step.value])
const done = computed(() => step.value === "done")
const title = computed(() =>
	step.value === "find" ? __("Who’s hosting with you?") : __("Set access"),
)
const description = computed(() =>
	step.value === "access" ? __("Choose what they can do in this event.") : "",
)
const targetLabel = computed(() => candidate.value?.label ?? email.value)
const primaryLabel = computed(() => {
	if (email.value) return __("Send Invite")
	return candidate.value?.managed ? __("Add Host") : __("Send Request")
})

function reset() {
	step.value = "find"
	query.value = ""
	candidate.value = null
	email.value = ""
	preset.value = "Listed"
	sections.value = emptySectionLevels()
	addTeam.reset()
	invite.reset()
}

watch(isOpen, (open) => open && reset())

function go(next: Step, towards = 1) {
	direction.value = towards
	step.value = next
}

function pick(row: CoHostCandidate) {
	candidate.value = row
	email.value = ""
	go("access")
}

function inviteByEmail(address: string) {
	candidate.value = null
	email.value = address
	go("access")
}

async function commit() {
	const access = { event: props.event, sections: sections.value }
	const added = candidate.value
		? await addTeam.submit({ ...access, team: candidate.value.team })
		: await invite.submit({ ...access, email: email.value })
	if (addTeam.error || invite.error || !added) return
	outcome.value = candidate.value ? candidateOutcome(candidate.value) : inviteOutcome(email.value)
	emit("added")
	go("done")
}

function handOff(event: "manual" | "collaborator") {
	isOpen.value = false
	if (event === "manual") emit("manual")
	else emit("collaborator")
}
</script>

<template>
	<Dialog v-model="isOpen" bare size="4xl" position="top">
		<!-- On the last step the rail folds away and the pane fills the dialog. -->
		<div class="split grid min-h-[30rem] rounded-7 bg-surface-gray-1 shadow-xl" :data-done="done">
			<aside class="rail min-w-0 overflow-hidden" :inert="done">
				<div class="flex h-full w-60 flex-col p-5">
					<h2 class="text-xl font-semibold text-ink-gray-9">{{ __("Add a host") }}</h2>
					<p class="mt-1 text-sm text-ink-gray-5">
						{{
							__(
								"Add a host to highlight them on the event page or to get help managing the event.",
							)
						}}
					</p>
					<ol class="mt-6 space-y-1">
						<li
							v-for="(item, index) in STEPS"
							:key="item.label"
							class="relative flex items-center gap-3 rounded-5 px-3 py-2 text-base transition-colors duration-150"
							:class="
								index === stepIndex
									? 'bg-surface-elevation-1 text-ink-gray-9 shadow-sm'
									: index < stepIndex
										? 'text-ink-gray-7'
										: 'text-ink-gray-4'
							"
						>
							<span
								v-if="index === stepIndex"
								class="absolute -left-2 inset-y-2 w-0.5 rounded-full bg-surface-gray-7"
							/>
							<span :class="item.icon" class="size-4" aria-hidden="true" />
							{{ item.label }}
							<span
								v-if="index < stepIndex"
								class="lucide-circle-check ml-auto size-4 text-ink-green-6"
								:aria-label="__('Done')"
							/>
						</li>
					</ol>
					<div class="mt-auto space-y-2 pt-6">
						<p class="text-xs font-medium uppercase tracking-wide text-ink-gray-5">
							{{ __("Step {0} of {1}", [Math.min(stepIndex + 1, STEPS.length), STEPS.length]) }}
						</p>
						<div class="h-1.5 overflow-hidden rounded-full bg-surface-gray-3">
							<span
								class="progress block h-full bg-surface-gray-7"
								:style="{ transform: `scaleX(${stepIndex / STEPS.length || 0.04})` }"
							/>
						</div>
					</div>
				</div>
			</aside>

			<section class="pane relative flex min-w-0 flex-col bg-surface-elevation-1 p-6">
				<Button
					class="absolute right-4 top-4"
					variant="ghost"
					icon="lucide-x"
					:aria-label="__('Close')"
					@click="isOpen = false"
				/>
				<template v-if="!done">
					<h3 class="pr-10 text-xl font-semibold text-ink-gray-9">{{ title }}</h3>
					<p v-if="description" class="mt-1 text-base text-ink-gray-5">{{ description }}</p>
				</template>

				<div
					class="step-viewport flex flex-1 flex-col"
					:class="done ? 'justify-center' : 'mt-5'"
					:style="{ '--direction': direction }"
				>
					<Transition name="step" mode="out-in">
						<HostSearch
							v-if="step === 'find'"
							v-model:query="query"
							v-model:no-matches="noMatches"
							:event="event"
							:can-add-manually="canAddManually"
							@pick="pick"
							@invite="inviteByEmail"
							@manual="handOff('manual')"
						/>
						<div v-else-if="step === 'access'" class="space-y-4">
							<div class="flex items-center gap-3 rounded-5 bg-surface-gray-1 p-3">
								<span
									v-if="email"
									class="grid size-10 place-items-center rounded-full bg-surface-gray-2"
								>
									<span class="lucide-mail size-5 text-ink-gray-6" aria-hidden="true" />
								</span>
								<Avatar
									v-else
									:shape="candidate?.kind === 'team' ? 'square' : 'circle'"
									size="xl"
									:image="candidate?.logo ?? undefined"
									:label="targetLabel"
								/>
								<div class="min-w-0 flex-1">
									<p class="truncate text-base font-medium text-ink-gray-8">{{ targetLabel }}</p>
									<p class="truncate text-sm text-ink-gray-5">
										{{ email ? __("Email invite") : candidate?.subtitle }}
									</p>
								</div>
								<Badge
									:theme="candidate?.managed ? 'green' : 'gray'"
									:label="candidate?.managed ? __('Added now') : __('Request')"
								/>
							</div>
							<HostAccessPicker v-model:preset="preset" v-model:sections="sections" />
							<ErrorMessage :message="errorMessage" />
						</div>
						<AddHostDone
							v-else-if="outcome"
							:outcome="outcome"
							@another="reset"
							@done="isOpen = false"
						/>
					</Transition>

					<Alert
						v-if="step === 'find' && noMatches"
						class="mt-auto"
						icon="lucide-users-round-collaboration"
						:title="__('Only need help managing?')"
						:description="
							__(
								'Collaborators get access to this event, or to one section of it, without being shown on the event page.',
							)
						"
						:primary-action="{
							label: __('Add Collaborator'),
							onClick: () => handOff('collaborator'),
						}"
					/>
				</div>

				<footer v-if="!done" class="mt-6 flex items-center justify-between">
					<Button
						v-if="step === 'access'"
						:label="__('Back')"
						icon-left="lucide-arrow-left"
						@click="go('find', -1)"
					/>
					<span v-else />
					<Button
						v-if="step === 'access'"
						variant="solid"
						:label="primaryLabel"
						:loading="saving"
						@click="commit"
					/>
				</footer>
			</section>
		</div>
	</Dialog>
</template>

<style scoped>
/* A one-off morph at the end of the flow, so it gets the on-screen ease-in-out curve. */
.split {
	grid-template-columns: 15rem minmax(0, 1fr);
	padding: 0.5rem;
	transition:
		grid-template-columns 360ms cubic-bezier(0.77, 0, 0.175, 1),
		padding 360ms cubic-bezier(0.77, 0, 0.175, 1);
}
.split[data-done="true"] {
	grid-template-columns: 0rem minmax(0, 1fr);
	padding: 0;
}

.rail {
	transition: opacity 200ms ease-out 120ms;
}
.split[data-done="true"] .rail {
	opacity: 0;
	transition: opacity 120ms ease-out;
}

.pane {
	border-radius: var(--radius-6, 12px);
	box-shadow: 0 1px 2px rgb(0 0 0 / 0.05);
	transition:
		border-radius 360ms cubic-bezier(0.77, 0, 0.175, 1),
		box-shadow 360ms ease;
}
.split[data-done="true"] .pane {
	border-radius: inherit;
	box-shadow: none;
}

.progress {
	transform-origin: left;
	transition: transform 300ms cubic-bezier(0.23, 1, 0.32, 1);
}

/* Clips the sliding step but leaves room for focus rings. */
.step-viewport {
	overflow: clip;
	overflow-clip-margin: 4px;
}
.step-enter-active {
	transition:
		opacity 200ms cubic-bezier(0.23, 1, 0.32, 1),
		transform 200ms cubic-bezier(0.23, 1, 0.32, 1);
}
/* Exits are quicker than entrances, so the next step is never kept waiting. */
.step-leave-active {
	transition:
		opacity 120ms ease-out,
		transform 120ms ease-out;
}
.step-enter-from {
	opacity: 0;
	transform: translateX(calc(16px * var(--direction)));
}
.step-leave-to {
	opacity: 0;
	transform: translateX(calc(-16px * var(--direction)));
}

@media (prefers-reduced-motion: reduce) {
	.split,
	.pane {
		transition: none;
	}
	.step-enter-from,
	.step-leave-to {
		transform: none;
	}
}
</style>
