<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed } from "vue"

import type { PayoutFix, PayoutStepId } from "@/utils/payoutRequirements"

// What stands between the team and its first payout, in order.
const props = defineProps<{ gateway: string; fixes: PayoutFix[] }>()
const emit = defineEmits<{ fix: [step: PayoutStepId] }>()

interface ChecklistItem {
	mark: "done" | "waiting" | "failed" | "next"
	title: string
	detail?: string
	step?: PayoutStepId
}

const MARKS = {
	done: "lucide-circle-check text-ink-green-6",
	waiting: "lucide-clock text-ink-blue-6",
	failed: "lucide-circle-alert text-ink-amber-6",
	next: "lucide-circle-dashed text-ink-gray-4",
}

const items = computed((): ChecklistItem[] => {
	const review: ChecklistItem = {
		mark: "waiting",
		title: __("{0} is checking your details", [props.gateway]),
		detail: __("You can sell tickets now. Only sales made after approval go to your bank account."),
	}
	const failed = props.fixes.map((fix): ChecklistItem => ({ mark: "failed", ...fix }))
	return [
		{ mark: "done", title: __("You sent your details") },
		...(failed.length ? failed : [review]),
		{ mark: "next", title: __("Ticket sales go to your bank account") },
	]
})
</script>

<template>
	<ol class="space-y-3" role="status">
		<li v-for="item in items" :key="item.title" class="flex items-start gap-3">
			<span class="mt-px size-4 shrink-0" :class="MARKS[item.mark]" aria-hidden="true" />
			<div class="min-w-0 flex-1">
				<p class="text-base" :class="item.mark === 'next' ? 'text-ink-gray-5' : 'text-ink-gray-8'">
					{{ item.title }}
				</p>
				<p v-if="item.detail" class="mt-1 text-pretty text-p-sm text-ink-gray-5">
					{{ item.detail }}
				</p>
			</div>
			<Button
				v-if="item.step"
				variant="solid"
				:label="__('Fix')"
				:aria-label="`${__('Fix')}: ${item.title}`"
				@click="emit('fix', item.step)"
			/>
		</li>
	</ol>
</template>
