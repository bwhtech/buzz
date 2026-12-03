<script setup lang="ts">
import { Skeleton } from "frappe-ui"

import { FORM_CARD_SKELETON } from "@/components/dashboard/form-builder/FormEditCard.vue"

// Stands in for a page's quick actions while its data loads, at the loaded block's exact
// size: on a phone the actions sit above the page, so any difference pushes it around.
const props = withDefaults(
	defineProps<{
		// Tiles grouped in the rail's padded block; `bare` drops the block.
		tiles?: number
		bare?: boolean
		form?: boolean
		actions?: number
		// A two-line note under the actions.
		note?: boolean
	}>(),
	{ tiles: 1, bare: false, form: false, actions: 0, note: false },
)

const hasBlockAbove = props.tiles > 0 || props.form
</script>

<template>
	<div class="space-y-3" aria-hidden="true">
		<h3 class="text-p-sm font-medium text-ink-gray-5">Quick actions</h3>
		<div v-if="tiles" class="flex flex-col" :class="!bare && 'p-1'">
			<Skeleton v-for="tile in tiles" :key="tile" class="h-[60.5px] w-full rounded-4" />
		</div>
		<Skeleton v-if="form" :class="FORM_CARD_SKELETON" />
		<div v-if="actions || note" class="space-y-1" :class="hasBlockAbove && 'pt-1'">
			<Skeleton v-for="action in actions" :key="action" class="h-7 w-full rounded-3" />
			<Skeleton v-if="note" class="h-10 w-full rounded-3" />
		</div>
	</div>
</template>
