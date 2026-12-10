<script setup lang="ts">
import { Button } from "frappe-ui"

import AccountMenu from "@/components/AccountMenu.vue"
import { session } from "@/data/session"

defineProps<{ eventName?: string }>()
</script>

<template>
	<header class="-mt-4 mb-6 grid grid-cols-[1fr_auto_1fr] items-center gap-2 md:-mt-8">
		<Button
			variant="ghost"
			size="sm"
			icon-left="lucide-chevron-left"
			:label="eventName ? __('Events') : __('Dashboard')"
			class="-ml-2 justify-self-start"
			:route="eventName ? { name: 'check-in' } : '/'"
		/>
		<p v-if="eventName" class="text-base font-semibold text-ink-gray-9">{{ __("Check In") }}</p>
		<span v-else />
		<div class="justify-self-end">
			<AccountMenu v-if="session.isLoggedIn" />
		</div>
	</header>
</template>
