<script setup lang="ts">
import { useDocumentVisibility, useTimeoutPoll } from "@vueuse/core"
import { Button, Dialog, toast } from "frappe-ui"
import { computed, nextTick, ref, useTemplateRef, watch } from "vue"

import {
	agentAccess,
	connectedAgents as agents,
	disconnectAgent,
	refreshAgentAccess,
} from "@/data/agents"
import { serverErrorMessage } from "@/utils/serverError"

import AgentConnected from "./AgentConnected.vue"
import { agentOptions, type AgentId } from "./agentGuides"
import AgentSidebar from "./AgentSidebar.vue"
import AgentSteps from "./AgentSteps.vue"

const POLL_MS = 3000

const open = defineModel<boolean>("open", { required: true })

const serverUrl = computed(() => agentAccess.value?.server_url ?? "")

// The pane shows a connected agent, or else the steps to connect one.
const connectedName = ref<string | null>(null)
const guideId = ref<AgentId>("claude")
const guide = computed(() => agentOptions().find(({ id }) => id === guideId.value)!)
// Set while the agent on screen is one whose sign-in was just noticed.
const justConnected = ref(false)

const title = computed(() => {
	if (connectedName.value) return connectedName.value
	return guideId.value === "other"
		? __("Connect another agent")
		: __("Connect {0}", [guide.value.name])
})

function showConnected(name: string, isNew = false) {
	connectedName.value = name
	justConnected.value = isNew
}

function showGuide(id: AgentId) {
	guideId.value = id
	connectedName.value = null
	justConnected.value = false
	installsBefore = refreshed.then(countInstalls)
}

// The answer asked for on opening, as the page may have loaded long before.
let refreshed: Promise<boolean>

// A sign-in finishes in another tab or app, so the steps ask the server whether one has landed.
// Installs are compared, not names: a second Claude is listed under the same name as the first.
// Signing in again to an install that is already connected changes neither, so the steps stay.
// They are counted before the first check, which may already find the sign-in.
let installsBefore: Promise<Map<string, number>>
const countInstalls = () => new Map(agents.value.map(({ name, installs }) => [name, installs]))

watch(
	open,
	(isOpen) => {
		if (!isOpen) return
		refreshed = refreshAgentAccess()
		if (agents.value.length) showConnected(agents.value[0].name)
		else showGuide("claude")
	},
	{ immediate: true },
)

// The agent on screen is gone, and the button that had focus with it: the one that takes its
// place in the list is next.
const sidebar = useTemplateRef("sidebar")
watch(agents, async (list, before) => {
	const name = connectedName.value
	if (!name || list.some((agent) => agent.name === name)) return
	const next = list[before.findIndex((agent) => agent.name === name)] ?? list.at(-1)
	if (next) showConnected(next.name)
	else showGuide(guideId.value)
	await nextTick()
	sidebar.value?.focusSelected()
})

const visibility = useDocumentVisibility()
const waiting = computed(() => open.value && !connectedName.value && visibility.value === "visible")
async function checkForSignIn() {
	const before = await installsBefore
	if (!(await refreshAgentAccess()) || !waiting.value) return
	const arrived = agents.value.find(({ name, installs }) => installs > (before.get(name) ?? 0))
	if (arrived) showConnected(arrived.name, true)
}
const poll = useTimeoutPoll(checkForSignIn, POLL_MS, {
	immediate: false,
	immediateCallback: true,
})
watch(waiting, (isWaiting) => (isWaiting ? poll.resume() : poll.pause()), { immediate: true })

const disconnecting = ref<string | null>(null)
async function disconnect(name: string) {
	disconnecting.value = name
	try {
		await disconnectAgent(name)
	} catch (error) {
		toast.error(serverErrorMessage(error))
	} finally {
		if (disconnecting.value === name) disconnecting.value = null
	}
}

const pane = useTemplateRef("pane")
watch([connectedName, guideId], () => pane.value?.scrollTo({ top: 0 }), { flush: "post" })
</script>

<template>
	<Dialog v-model:open="open" size="3xl" bare>
		<div class="flex h-[min(34rem,calc(100dvh-6rem))]">
			<div
				class="flex w-60 shrink-0 flex-col overflow-y-auto border-r border-outline-gray-1 bg-surface-gray-1 p-2"
			>
				<Dialog.Title as="h2" class="px-2 pb-3 pt-2.5 text-lg font-semibold text-ink-gray-9">
					{{ __("Agents") }}
				</Dialog.Title>
				<AgentSidebar
					ref="sidebar"
					:agents="agents"
					:connected-name="connectedName"
					:guide-id="guideId"
					@connected="showConnected"
					@guide="showGuide"
				/>
				<p v-if="!agents.length" class="mt-auto px-2 pb-2 pt-4 text-p-sm text-ink-gray-6">
					{{ __("Ask it about your events, guests and talks, and have it make changes for you.") }}
				</p>
			</div>

			<div ref="pane" class="min-w-0 flex-1 overflow-y-auto p-6">
				<div class="mb-5 flex items-start justify-between gap-4">
					<div class="flex min-w-0 flex-col gap-1.5">
						<h3 class="truncate text-xl font-semibold text-ink-gray-9">{{ title }}</h3>
						<p v-if="!connectedName" class="text-sm text-ink-gray-6">{{ guide.where }}</p>
					</div>
					<Button variant="ghost" icon="lucide-x" :label="__('Close')" @click="open = false" />
				</div>
				<p class="sr-only" role="status">
					{{ justConnected ? __("{0} is connected", [connectedName]) : "" }}
				</p>
				<div class="relative">
					<!-- Browsing the list is instant. Only a sign-in that lands crossfades. -->
					<Transition name="settle" :css="justConnected">
						<AgentConnected
							v-if="connectedName"
							:key="connectedName"
							:name="connectedName"
							:logo="agents.find(({ name }) => name === connectedName)?.logo ?? null"
							:is-new="justConnected"
							:disconnecting="disconnecting === connectedName"
							@disconnect="disconnect(connectedName)"
						/>
						<!-- One for all guides, so "View only" stays picked from one agent to the next. -->
						<AgentSteps v-else :agent="guide" :server-url="serverUrl" />
					</Transition>
				</div>
			</div>
		</div>
	</Dialog>
</template>

<style scoped>
.settle-enter-active {
	transition:
		opacity 240ms cubic-bezier(0.23, 1, 0.32, 1),
		filter 240ms cubic-bezier(0.23, 1, 0.32, 1);
}
.settle-leave-active {
	position: absolute;
	inset: 0 0 auto;
	transition:
		opacity 120ms cubic-bezier(0.23, 1, 0.32, 1),
		filter 120ms cubic-bezier(0.23, 1, 0.32, 1);
}
.settle-enter-from,
.settle-leave-to {
	opacity: 0;
	filter: blur(2px);
}
@media (prefers-reduced-motion: reduce) {
	.settle-enter-from,
	.settle-leave-to {
		filter: none;
	}
}
</style>
