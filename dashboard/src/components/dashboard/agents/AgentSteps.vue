<script setup lang="ts">
import { Button, TabButtons } from "frappe-ui"
import { computed, ref } from "vue"

import { connectPrompt, guideSteps, type AgentOption } from "./agentGuides"
import CopyBlock from "./CopyBlock.vue"

const props = defineProps<{ agent: AgentOption; serverUrl: string }>()

const access = ref<"edit" | "view">("edit")
const accessOptions = [
	{ value: "edit", label: __("View and edit") },
	{ value: "view", label: __("View only") },
]

const method = ref<"steps" | "prompt">("steps")
const methodOptions = [
	{ value: "steps", label: __("Steps") },
	{ value: "prompt", label: __("Paste a prompt") },
]

const url = computed(() =>
	access.value === "view" ? `${props.serverUrl}?read_only=true` : props.serverUrl,
)
const steps = computed(() => guideSteps(props.agent.id, url.value))
const showPrompt = computed(() => props.agent.takesPrompt && method.value === "prompt")

const isWebLink = (href: string) => href.startsWith("https:")
// An app link opened in a new tab leaves that tab behind, empty.
const openApp = (href: string) => window.location.assign(href)
</script>

<template>
	<div class="flex flex-col gap-5">
		<div class="flex flex-wrap items-center justify-between gap-2">
			<TabButtons
				v-if="agent.takesPrompt"
				v-model="method"
				:options="methodOptions"
				:aria-label="__('Setup method')"
			/>
			<TabButtons v-model="access" :options="accessOptions" :aria-label="__('Access')" />
		</div>

		<div v-if="showPrompt" class="flex flex-col gap-2">
			<p class="text-p-base text-ink-gray-7">
				{{ __("Paste this into your agent. It adds Buzz, then opens your browser to sign in.") }}
			</p>
			<CopyBlock :text="connectPrompt(url)" prose />
		</div>
		<ol v-else class="flex flex-col">
			<li
				v-for="(step, index) in steps"
				:key="step.title"
				class="group/step relative flex gap-3 pb-5 last:pb-0"
			>
				<span
					class="absolute bottom-1 left-[11px] top-7 w-px bg-outline-gray-2 group-last/step:hidden"
					aria-hidden="true"
				/>
				<span
					class="grid size-6 shrink-0 place-items-center rounded-full bg-surface-gray-2 text-sm font-medium tabular-nums text-ink-gray-7"
					aria-hidden="true"
				>
					{{ index + 1 }}
				</span>
				<div class="flex min-w-0 flex-1 flex-col gap-2">
					<div class="flex min-h-6 flex-col justify-center gap-1">
						<h4 class="text-base font-medium text-ink-gray-9">{{ step.title }}</h4>
						<p v-if="step.body" class="text-p-sm text-ink-gray-7">{{ step.body }}</p>
					</div>
					<CopyBlock v-if="step.code" :key="step.code" :text="step.code" />
					<template v-if="step.link">
						<Button
							v-if="isWebLink(step.link.href)"
							class="self-start"
							:href="step.link.href"
							:label="step.link.label"
							icon-right="lucide-arrow-up-right"
						/>
						<Button
							v-else
							class="self-start"
							:label="step.link.label"
							@click="openApp(step.link.href)"
						/>
					</template>
				</div>
			</li>
		</ol>

		<p
			class="flex items-center gap-2.5 border-t border-outline-gray-1 pt-4 text-sm text-ink-gray-6"
		>
			<span
				class="pulse relative size-1.5 shrink-0 rounded-full bg-surface-green-6"
				aria-hidden="true"
			/>
			{{ __("Waiting for you to sign in. This updates by itself.") }}
		</p>
	</div>
</template>

<style scoped>
/* A ring that leaves the dot, so the wait reads as live. */
.pulse::after {
	content: "";
	position: absolute;
	inset: 0;
	border-radius: inherit;
	background: inherit;
	animation: ring 2s cubic-bezier(0.23, 1, 0.32, 1) infinite;
}
@keyframes ring {
	from {
		opacity: 0.6;
	}
	to {
		opacity: 0;
		transform: scale(3.2);
	}
}
@media (prefers-reduced-motion: reduce) {
	.pulse::after {
		animation: none;
	}
}
</style>
