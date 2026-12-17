<script setup lang="ts">
import { Avatar, Dropdown } from "frappe-ui"

import { useAccountMenu } from "@/composables/useAccountMenu"
import { session } from "@/data/session"

const accountMenu = useAccountMenu()
</script>

<template>
	<Dropdown :options="[accountMenu]" align="end">
		<button
			type="button"
			class="rounded-full transition-transform duration-150 ease-out active:scale-[0.97] motion-reduce:transition-none"
			:aria-label="__('Account menu')"
		>
			<Avatar :image="session.userImage ?? undefined" :label="session.fullName" size="lg" />
		</button>
	</Dropdown>
</template>
