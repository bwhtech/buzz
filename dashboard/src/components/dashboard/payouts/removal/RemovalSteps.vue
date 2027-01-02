<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed } from "vue"

import type { PayoutRemoval } from "@/types"
import { isClear, liveEvents, removalMoment } from "@/utils/payoutRemoval"

import NextAccount from "./NextAccount.vue"
import OpenItems from "./OpenItems.vue"
import RemovalEventList from "./RemovalEventList.vue"

// What stopped, what is open, and when the account goes, down one line.
const props = defineProps<{ removal: PayoutRemoval; gateway: string }>()
defineEmits<{ add: []; removeNow: [] }>()

const when = computed(() => removalMoment(props.removal.remove_at))
const clear = computed(() => isClear(props.removal))
const events = computed(() => liveEvents(props.removal))

const stopped = computed(() => {
	const count = events.value.length
	if (!count) return __("No live events were closed")
	return count === 1
		? __("Registration closed for 1 event")
		: __("Registration closed for {0} events", [String(count)])
})
</script>

<template>
	<ol class="border-t border-outline-gray-1 p-6">
		<li class="step" data-done>
			<p class="text-base font-medium text-ink-gray-9">{{ stopped }}</p>
			<RemovalEventList v-if="events.length" class="mt-3" :events="events" />
		</li>
		<li class="step" :data-done="clear || undefined">
			<p class="text-base font-medium text-ink-gray-9">
				{{ clear ? __("Nothing left to finish") : __("Finish these first") }}
			</p>
			<OpenItems class="mt-1" :removal="removal" />
		</li>
		<li class="step">
			<p class="text-base font-medium text-ink-gray-9">
				{{ when.isDue ? __("Then we remove the account") : __("{0}: account removed", [when.at]) }}
			</p>
			<NextAccount
				class="mt-3 rounded-5 bg-surface-gray-1 p-4"
				:account="removal.next_account"
				:gateway="gateway"
				@add="$emit('add')"
			/>
			<div class="mt-3 flex flex-wrap items-center gap-3 px-4">
				<div class="min-w-56 flex-1">
					<p class="text-base text-ink-gray-8">{{ __("Don’t want to wait?") }}</p>
					<p class="mt-1 text-p-sm text-ink-gray-5">
						{{
							clear
								? __("Remove the account today. You can’t undo it.")
								: __("Finish the open steps first.")
						}}
					</p>
				</div>
				<Button
					theme="red"
					:label="__('Remove Now')"
					:disabled="!clear"
					@click="$emit('removeNow')"
				/>
			</div>
		</li>
	</ol>
</template>

<style scoped>
.step {
	position: relative;
	padding: 0 0 1.5rem 1.75rem;
}
.step:last-child {
	padding-bottom: 0;
}
.step::before {
	content: "";
	position: absolute;
	left: 0;
	top: 0.25rem;
	width: 0.625rem;
	height: 0.625rem;
	border-radius: 999px;
	border: 1.5px solid var(--outline-gray-4);
	background: var(--surface-base);
}
.step[data-done]::before {
	border-color: var(--ink-gray-9);
	background: var(--ink-gray-9);
}
.step:not(:last-child)::after {
	content: "";
	position: absolute;
	left: 0.28rem;
	top: 1.125rem;
	bottom: -0.125rem;
	width: 1px;
	background: var(--outline-gray-2);
}
</style>
