<script setup lang="ts">
import { computed } from "vue"

import SectionHeader from "@/components/common/SectionHeader.vue"
import PayoutAccountCard from "@/components/dashboard/payouts/PayoutAccountCard.vue"
import type { PayoutStatus } from "@/types"
import { memberPayoutText } from "@/utils/payoutViews"

// For the team's other members: how payouts are going, without the bank account or anything to press.
const props = defineProps<{ gateway: string; status: PayoutStatus | null }>()
const text = computed(() => memberPayoutText(props.status, props.gateway))
</script>

<template>
	<section class="space-y-3">
		<SectionHeader :title="__('Payouts')" />
		<PayoutAccountCard :status="status" :gateway="gateway" :text="text" />
	</section>
</template>
