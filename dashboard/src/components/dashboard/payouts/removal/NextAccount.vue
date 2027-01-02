<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed } from "vue"

import type { PayoutAccount } from "@/types"

// A new account can start its review before the old one is gone.
const props = defineProps<{ account: PayoutAccount | null; gateway: string }>()
defineEmits<{ add: [] }>()

const text = computed(() => {
	const gateway = props.gateway
	const reopens = __("Once it’s approved, we remove the old one and reopen registration.")
	switch (props.account?.status) {
		case undefined:
			return {
				title: __("Switch to a new account?"),
				detail: __(
					"Add it now. Once {0} approves it, we remove this one and reopen registration.",
					[gateway],
				),
			}
		case "Approved":
			return {
				title: __("{0} approved your new account", [gateway]),
				detail: __("Once it starts, we remove the old one and reopen registration."),
			}
		case "Needs Clarification":
			return { title: __("{0} needs a fix to your new account", [gateway]), detail: reopens }
		case "Incomplete":
			return { title: __("Finish setting up your new account"), detail: reopens }
		case "Suspended":
			return {
				title: __("{0} stopped your new account", [gateway]),
				detail: __("Contact support to fix it."),
			}
		default:
			return { title: __("{0} is checking your new account", [gateway]), detail: reopens }
	}
})
</script>

<template>
	<div class="flex flex-wrap items-center gap-3">
		<div class="min-w-56 flex-1" role="status">
			<p class="text-base text-ink-gray-8">{{ text.title }}</p>
			<p class="mt-1 text-pretty text-p-sm text-ink-gray-5">{{ text.detail }}</p>
		</div>
		<Button
			v-if="!account"
			variant="outline"
			icon-left="lucide-plus"
			:label="__('Add Account')"
			@click="$emit('add')"
		/>
	</div>
</template>
