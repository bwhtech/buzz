<script setup lang="ts">
import { useDocumentVisibility, useTimeoutPoll } from "@vueuse/core"
import { Button, Dialog } from "frappe-ui"
import { computed, ref, watch } from "vue"

import { agentAccess, refreshAgentAccess } from "@/data/agents"

import AgentConnected from "./AgentConnected.vue"
import { agentOptions, type AgentId } from "./agentGuides"
import AgentList from "./AgentList.vue"
import AgentPicker from "./AgentPicker.vue"
import AgentSteps from "./AgentSteps.vue"

const POLL_MS = 3000

type View = "pick" | "steps" | "connected" | "list"

const open = defineModel<boolean>("open", { required: true })

const agents = computed(() => agentAccess.value?.agents ?? [])
const serverUrl = computed(() => agentAccess.value?.server_url ?? "")

const view = ref<View>("pick")
const agentId = ref<AgentId>("claude")
const agent = computed(() => agentOptions().find((option) => option.id === agentId.value)!)
const connectedName = ref("")

const title = computed(() => {
	if (view.value === "list") return __("Agents")
	if (view.value === "steps") {
		return agentId.value === "other"
			? __("Connect another agent")
			: __("Connect {0}", [agent.value.name])
	}
	if (view.value === "connected") return __("{0} is connected", [connectedName.value])
	return __("Connect your agent")
})

const previousView = computed<View | null>(() => {
	if (view.value === "steps") return "pick"
	return view.value === "pick" && agents.value.length ? "list" : null
})

watch(
	open,
	(isOpen) => {
		if (!isOpen) return
		view.value = agents.value.length ? "list" : "pick"
		refreshAgentAccess()
	},
	{ immediate: true },
)

// Disconnecting the last one leaves nothing to list.
watch(agents, (list) => {
	if (view.value === "list" && !list.length) view.value = "pick"
})

function showSteps(id: AgentId) {
	agentId.value = id
	installsBefore = null
	view.value = "steps"
}

// A sign-in finishes in another tab or app, so the steps ask the server whether one has landed.
// Installs are compared, not names: a second Claude is listed under the same name as the first.
// Signing in again to an install that is already connected changes neither, so the steps stay.
let installsBefore: Map<string, number> | null = null

const visibility = useDocumentVisibility()
const waiting = computed(
	() => open.value && view.value === "steps" && visibility.value === "visible",
)
async function checkForSignIn() {
	const refreshed = await refreshAgentAccess()
	if (!refreshed || view.value !== "steps") return
	// The first answer is the baseline: the page may have loaded long before the steps opened.
	const before = (installsBefore ??= new Map(
		agents.value.map(({ name, installs }) => [name, installs]),
	))
	const arrived = agents.value.find(({ name, installs }) => installs > (before.get(name) ?? 0))
	if (!arrived) return
	connectedName.value = arrived.name
	view.value = "connected"
}
const poll = useTimeoutPoll(checkForSignIn, POLL_MS, {
	immediate: false,
	immediateCallback: true,
})
watch(waiting, (isWaiting) => (isWaiting ? poll.resume() : poll.pause()))
</script>

<template>
	<Dialog v-model:open="open" size="xl">
		<template #title>
			<div class="flex min-h-7 items-center gap-1">
				<Button
					v-if="previousView"
					class="-ml-2"
					variant="ghost"
					icon="lucide-chevron-left"
					:label="__('Back')"
					@click="view = previousView"
				/>
				<!-- The connected view shows this under the logos. -->
				<h3
					class="text-2xl-semibold leading-6 text-ink-gray-8"
					:class="{ 'sr-only': view === 'connected' }"
				>
					{{ title }}
				</h3>
			</div>
		</template>
		<Transition name="view" mode="out-in">
			<AgentList v-if="view === 'list'" :agents="agents" @another="view = 'pick'" />
			<AgentPicker v-else-if="view === 'pick'" @pick="showSteps" />
			<AgentSteps v-else-if="view === 'steps'" :agent="agent" :server-url="serverUrl" />
			<AgentConnected v-else :name="connectedName" @another="view = 'pick'" @done="open = false" />
		</Transition>
	</Dialog>
</template>

<style scoped>
.view-enter-active {
	transition:
		opacity 200ms cubic-bezier(0.23, 1, 0.32, 1),
		transform 200ms cubic-bezier(0.23, 1, 0.32, 1);
}
.view-leave-active {
	transition: opacity 80ms ease-out;
}
.view-enter-from {
	opacity: 0;
	transform: translateX(8px);
}
.view-leave-to {
	opacity: 0;
}
@media (prefers-reduced-motion: reduce) {
	.view-enter-from {
		transform: none;
	}
}
</style>
