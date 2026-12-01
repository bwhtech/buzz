<script setup lang="ts">
import { watchDebounced } from "@vueuse/core"
import { Avatar, Badge, Button, FormControl, ItemListRow } from "frappe-ui"
import { computed, ref, watch } from "vue"

import { useCoHostCandidates } from "@/data/coHosts"
import type { CoHostCandidate } from "@/types"

const props = defineProps<{ event: string; canAddManually: boolean }>()
const emit = defineEmits<{
	pick: [candidate: CoHostCandidate]
	invite: [email: string]
	manual: []
}>()
const query = defineModel<string>("query", { required: true })
const noMatches = defineModel<boolean>("noMatches", { default: false })

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const LINK_PATTERN = /^(https?:\/\/|www\.|([a-z0-9-]+\.)+[a-z]{2,}(\/|$)|\/)/i

const HINTS = [
	{ icon: "lucide-search", text: __("Find a person or a community by name") },
	{ icon: "lucide-mail", text: __("Type an email to invite a person") },
	{ icon: "lucide-link", text: __("Paste a community page or /@profile link") },
]

const text = computed(() => query.value.trim())
const email = computed(() => (EMAIL_PATTERN.test(text.value) ? text.value.toLowerCase() : ""))
// A pasted link searches by its last path part: a community route or a /@username.
// A leading @ is dropped, since usernames are stored without it.
const searchText = computed(() => {
	if (email.value) return ""
	const path = text.value.replace(/[?#].*$/, "").replace(/\/+$/, "")
	const last = LINK_PATTERN.test(text.value) ? (path.split("/").pop() ?? "") : text.value
	return last.replace(/^@/, "")
})

const candidates = useCoHostCandidates(props.event)
const results = computed(() => (searchText.value ? (candidates.data ?? []) : []))
const active = ref(0)

watchDebounced(searchText, (txt) => txt && candidates.submit({ event: props.event, txt }), {
	debounce: 250,
	immediate: true,
})
watch(results, () => (active.value = 0))
watch(
	() => !!searchText.value && !candidates.loading && !results.value.length,
	(empty) => (noMatches.value = empty),
	{ immediate: true },
)

function onKeydown(event: KeyboardEvent) {
	if (event.key === "Enter" && email.value) return emit("invite", email.value)
	if (!results.value.length) return
	const last = results.value.length - 1
	if (event.key === "ArrowDown") active.value = Math.min(active.value + 1, last)
	else if (event.key === "ArrowUp") active.value = Math.max(active.value - 1, 0)
	else if (event.key === "Enter") emit("pick", results.value[active.value])
	else return
	event.preventDefault()
}
</script>

<template>
	<div class="space-y-3">
		<FormControl
			v-model="query"
			type="text"
			size="md"
			:placeholder="__('Search, paste a link, or type an email')"
			autofocus
			@keydown="onKeydown"
		>
			<template #prefix>
				<span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" />
			</template>
		</FormControl>

		<div class="max-h-80 overflow-y-auto">
			<div v-if="!text" class="space-y-3 px-1 py-2">
				<ul class="space-y-2.5">
					<li
						v-for="hint in HINTS"
						:key="hint.text"
						class="flex items-center gap-3 text-sm text-ink-gray-6"
					>
						<span class="grid size-7 shrink-0 place-items-center rounded-5 bg-surface-gray-2">
							<span :class="hint.icon" class="size-3.5 text-ink-gray-6" aria-hidden="true" />
						</span>
						{{ hint.text }}
					</li>
				</ul>
				<Button
					v-if="canAddManually"
					:label="__('Add Details Manually')"
					icon-left="lucide-pencil"
					@click="emit('manual')"
				/>
			</div>

			<button
				v-else-if="email"
				type="button"
				class="block w-full rounded-4 text-left transition-colors duration-100 hover:bg-surface-gray-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
				@click="emit('invite', email)"
			>
				<ItemListRow size="lg" active>
					<template #prefix>
						<span class="lucide-send size-4 text-ink-gray-6" aria-hidden="true" />
					</template>
					<span class="block truncate text-ink-gray-8">{{
						__("Send a host invite to {0}", [email])
					}}</span>
				</ItemListRow>
			</button>

			<ul v-else-if="results.length" class="space-y-2">
				<li v-for="(row, index) in results" :key="row.team">
					<button
						type="button"
						class="flex w-full items-center gap-3 rounded-5 border px-3 py-2.5 text-left transition-colors duration-150"
						:class="
							index === active ? 'border-outline-gray-3 bg-surface-gray-1' : 'border-outline-gray-1'
						"
						@mouseenter="active = index"
						@click="emit('pick', row)"
					>
						<Avatar
							:shape="row.kind === 'team' ? 'square' : 'circle'"
							size="xl"
							:image="row.logo ?? undefined"
							:label="row.label"
						/>
						<span class="min-w-0 flex-1">
							<span class="block truncate text-base font-medium text-ink-gray-8">{{
								row.label
							}}</span>
							<span class="block truncate text-sm text-ink-gray-5">{{ row.subtitle }}</span>
						</span>
						<Badge
							v-if="row.managed"
							:theme="row.kind === 'person' ? 'violet' : 'gray'"
							variant="solid"
							:label="row.kind === 'person' ? __('Your Profile') : __('You manage this')"
						/>
						<span
							class="lucide-arrow-right size-4 text-ink-gray-5 transition-transform duration-150"
							:class="index === active ? 'translate-x-0.5' : 'opacity-0'"
							aria-hidden="true"
						/>
					</button>
				</li>
			</ul>

			<div v-else-if="noMatches" class="space-y-1 px-1 py-3 text-sm">
				<p class="text-ink-gray-7">{{ __("No teams or people match.") }}</p>
				<p class="text-ink-gray-5">
					{{ __("Check the spelling, or try their email or profile link.") }}
				</p>
			</div>
		</div>

		<div
			v-if="text && canAddManually"
			class="flex items-center justify-between border-t border-outline-gray-1 pt-3"
		>
			<span class="text-sm text-ink-gray-5">{{ __("Not on Buzz?") }}</span>
			<Button
				variant="ghost"
				size="sm"
				:label="__('Add Details Manually')"
				icon-left="lucide-pencil"
				@click="emit('manual')"
			/>
		</div>
	</div>
</template>
