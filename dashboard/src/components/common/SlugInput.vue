<script setup lang="ts">
import { computed, watch } from "vue"

import PrefixedInput from "@/components/common/PrefixedInput.vue"
import SlugCheckIcon from "@/components/common/SlugCheckIcon.vue"
import { type Availability, useSlugAvailability } from "@/composables/useSlugAvailability"

export type { Availability }

const props = defineProps<{
	prefix: string
	label: string
	placeholder?: string
	disabled?: boolean
	savedSlug?: string | null
	check: (slug: string) => Promise<Availability | null>
}>()
const slug = defineModel<string>({ required: true })
// Slugs are lowercase on the server, so capitals are folded as the user types. The input is
// also styled lowercase: retyping a letter in capitals leaves the value unchanged, so Vue
// would not re-render the capital away.
const lowercaseSlug = computed({
	get: () => slug.value,
	set: (value: string) => (slug.value = value.toLowerCase()),
})
const availability = defineModel<Availability | null>("availability", { default: null })

const live = useSlugAvailability(slug, props.check, () => props.savedSlug)
watch(live.availability, (value) => (availability.value = value), { immediate: true })
</script>

<template>
	<PrefixedInput
		v-model="lowercaseSlug"
		class="[&_input]:lowercase"
		:prefix="prefix"
		:label="label"
		:placeholder="placeholder"
		:disabled="disabled"
	>
		<template #suffix>
			<SlugCheckIcon :checking="live.checking.value" :availability="live.availability.value" />
		</template>
	</PrefixedInput>
</template>
