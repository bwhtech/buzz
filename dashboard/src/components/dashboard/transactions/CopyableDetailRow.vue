<script setup lang="ts">
import CopyButton from "@/components/common/CopyButton.vue"
import DetailRow from "@/components/common/DetailRow.vue"

defineProps<{ label: string; value: string | null }>()
</script>

<template>
	<DetailRow :label="label" :value="value">
		<span v-if="value" class="font-mono text-sm" :title="value">{{ value }}</span>
		<span v-else class="text-ink-gray-5">—</span>
		<template v-if="value" #suffix>
			<CopyButton
				size="sm"
				:text="value"
				:label="`Copy ${label.toLowerCase()}`"
				:message="`${label} copied`"
			/>
		</template>
	</DetailRow>
</template>
