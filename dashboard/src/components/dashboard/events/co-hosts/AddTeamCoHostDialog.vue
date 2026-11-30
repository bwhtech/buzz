<script setup lang="ts">
import { watchDebounced } from "@vueuse/core"
import { Avatar, Badge, Dialog, ErrorMessage, FormControl, toast } from "frappe-ui"
import { computed, ref, watch } from "vue"

import { useAddTeamCoHost, useCoHostCandidates } from "@/data/coHosts"
import type { CoHostCandidate } from "@/types"
import { serverErrorMessage } from "@/utils/serverError"

const props = defineProps<{ event: string }>()
const isOpen = defineModel<boolean>({ required: true })
const emit = defineEmits<{ added: [] }>()

const query = ref("")
const candidates = useCoHostCandidates(props.event)
const addTeamCoHost = useAddTeamCoHost()
const errorMessage = computed(() => serverErrorMessage(addTeamCoHost.error))

const results = computed(() => (query.value.includes("@") ? [] : (candidates.data ?? [])))
const showCollaboratorHint = computed(
	() =>
		query.value.includes("@") ||
		(!candidates.loading && query.value.trim() && !results.value.length),
)

function search() {
	if (query.value.includes("@")) return
	candidates.submit({ event: props.event, txt: query.value.trim() })
}

watch(isOpen, (open) => {
	if (!open) return
	query.value = ""
	addTeamCoHost.reset()
	search()
})
watchDebounced(query, search, { debounce: 250 })

async function add(candidate: CoHostCandidate) {
	const added = await addTeamCoHost.submit({ event: props.event, team: candidate.team })
	if (addTeamCoHost.error || !added) return
	const message =
		added.status === "Pending"
			? __("Sent {0} a request to co-host.", [candidate.label])
			: __("{0} was added as a co-host.", [candidate.label])
	toast.success(message)
	emit("added")
	isOpen.value = false
}
</script>

<template>
	<Dialog v-model="isOpen" :title="__('Add a Team or Person')">
		<div class="space-y-3">
			<FormControl
				v-model="query"
				type="text"
				:placeholder="__('Search teams and people')"
				autofocus
			/>

			<ul class="max-h-80 space-y-1 overflow-y-auto">
				<li v-for="candidate in results" :key="candidate.team">
					<button
						type="button"
						class="flex w-full items-center gap-3 rounded-5 px-2 py-1.5 text-left hover:bg-surface-gray-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3 disabled:opacity-50"
						:disabled="addTeamCoHost.loading"
						@click="add(candidate)"
					>
						<Avatar
							:shape="candidate.kind === 'team' ? 'square' : 'circle'"
							size="lg"
							:image="candidate.logo ?? undefined"
							:label="candidate.label"
						/>
						<span class="min-w-0 flex-1">
							<span class="block truncate text-base text-ink-gray-8">{{ candidate.label }}</span>
							<span v-if="candidate.subtitle" class="block truncate text-sm text-ink-gray-5">
								{{ candidate.subtitle }}
							</span>
						</span>
						<Badge :label="candidate.kind === 'team' ? __('Team') : __('Person')" />
					</button>
				</li>
			</ul>

			<p v-if="showCollaboratorHint" class="text-sm text-ink-gray-5">
				{{ __("Inviting a person to help run the event? Add them as a collaborator instead.") }}
			</p>
			<ErrorMessage :message="errorMessage" />
		</div>
	</Dialog>
</template>
