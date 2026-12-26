<script setup lang="ts">
import { Button, toast } from "frappe-ui"
import { nextTick, ref, useTemplateRef } from "vue"

import { disconnectAgent, type ConnectedAgent } from "@/data/agents"

import AgentLogo from "./AgentLogo.vue"
import { logoForName } from "./agentLogos"

defineProps<{ agents: ConnectedAgent[] }>()
defineEmits<{ another: [] }>()

const confirming = ref<string | null>(null)
const disconnecting = ref(false)

// Asking and keeping swap the row's buttons, so focus moves to the one that takes their place:
// Keep, or Disconnect again. Once an agent is gone, it moves to the row that takes its place.
const list = useTemplateRef("list")
async function confirm(name: string | null, index: number) {
	confirming.value = name
	await nextTick()
	const row = list.value?.children[index] ?? list.value?.lastElementChild
	row?.querySelector("button")?.focus()
}

async function disconnect(name: string, index: number) {
	disconnecting.value = true
	try {
		await disconnectAgent(name)
	} catch (error) {
		toast.error((error as Error).message)
		return
	} finally {
		disconnecting.value = false
	}
	await confirm(null, index)
}
</script>

<template>
	<div class="flex flex-col gap-4">
		<ul ref="list" class="divide-y divide-outline-gray-1" :aria-label="__('Connected agents')">
			<li
				v-for="(agent, index) in agents"
				:key="agent.name"
				class="flex min-h-14 items-center gap-3 py-2"
			>
				<span
					class="grid size-9 shrink-0 place-items-center rounded-5 bg-surface-elevation-1 shadow-sm ring-1 ring-outline-gray-1"
				>
					<AgentLogo :logo="logoForName(agent.name)" class="size-5" />
				</span>
				<div
					v-if="confirming === agent.name"
					class="flex min-w-0 flex-1 items-center gap-3"
					role="group"
					:aria-label="__('Disconnect {0}?', [agent.name])"
				>
					<p class="min-w-0 flex-1 truncate text-base text-ink-gray-8">
						{{ __("Disconnect {0}?", [agent.name]) }}
					</p>
					<Button
						variant="ghost"
						:label="__('Keep')"
						:disabled="disconnecting"
						@click="confirm(null, index)"
					/>
					<Button
						variant="solid"
						theme="red"
						:label="__('Disconnect')"
						:loading="disconnecting"
						@click="disconnect(agent.name, index)"
					/>
				</div>
				<template v-else>
					<p class="min-w-0 flex-1 truncate text-base font-medium text-ink-gray-9">
						{{ agent.name }}
					</p>
					<!-- Slotted text: a label prop would win over the accessible name. -->
					<Button
						:aria-label="__('Disconnect {0}', [agent.name])"
						:disabled="disconnecting"
						@click="confirm(agent.name, index)"
					>
						{{ __("Disconnect") }}
					</Button>
				</template>
			</li>
		</ul>
		<div class="flex items-center justify-between gap-4 border-t border-outline-gray-1 pt-4">
			<p class="text-sm text-ink-gray-6">
				{{ __("Disconnecting signs it out on every device.") }}
			</p>
			<Button
				icon-left="lucide-plus"
				:label="__('Connect another')"
				:disabled="disconnecting"
				@click="$emit('another')"
			/>
		</div>
	</div>
</template>
