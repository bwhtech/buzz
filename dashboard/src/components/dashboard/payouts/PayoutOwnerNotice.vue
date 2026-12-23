<script setup lang="ts">
import EmptyState from "@/components/common/EmptyState.vue"
import SectionHeader from "@/components/common/SectionHeader.vue"
</script>

<template>
	<section class="space-y-3">
		<SectionHeader :title="__('Payouts')" />
		<EmptyState
			class="rounded-5 border border-outline-gray-2 px-4"
			icon="lucide-landmark"
			:title="__('Your team’s owner manages payouts')"
			:description="__('Ask them to open this page and check the team’s bank account.')"
		/>
	</section>
</template>
