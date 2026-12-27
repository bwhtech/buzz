<script setup lang="ts">
import { computed } from "vue"

import CopyButton from "@/components/common/CopyButton.vue"
import type { CouponItem } from "@/types"
import { accessCodeLink } from "@/utils/couponLabels"

// An access code shares as a link that unlocks its tickets; a promo code as the code itself.
const props = defineProps<{ coupon: CouponItem; registrationLink: string | null }>()

const isAccessCode = computed(() => props.coupon.coupon_type === "Access Code")
const label = computed(() => (isAccessCode.value ? "Copy link" : "Copy code"))
const text = computed(() => {
	if (!isAccessCode.value) return props.coupon.code
	return props.registrationLink && accessCodeLink(props.registrationLink, props.coupon.code)
})
</script>

<template>
	<CopyButton
		v-if="text && (isAccessCode || coupon.coupon_type === 'Promo Code')"
		:text="text"
		:icon="isAccessCode ? 'lucide-link' : 'lucide-copy'"
		:label="label"
		:tooltip="label"
		:message="isAccessCode ? 'Link copied' : 'Code copied'"
	/>
</template>
