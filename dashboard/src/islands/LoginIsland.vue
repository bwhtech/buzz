<script setup lang="ts">
import { watch } from "vue"

import LoginDialog from "@/components/LoginDialog.vue"
import { useLoginDialog } from "@/composables/useLoginDialog"

// `next` is where to land once signed in. While the dialog is open the address shows it, so
// login's reload opens it and signup's return link is built from it; closing restores the page.
const props = defineProps<{ open: boolean; next?: string }>()
const emit = defineEmits<{ "update:open": [value: boolean] }>()
const here = window.location.pathname + window.location.search

const showAddress = (open: boolean) => {
	if (props.next) window.history.replaceState(window.history.state, "", open ? props.next : here)
}

// LoginDialog opens from the shared composable; the island opens it through its prop. Every
// login island shares that state, so only a close is passed back: another island opening the
// dialog must not mark this one open, or it would take over the address.
const { is_open } = useLoginDialog()
watch(
	() => props.open,
	(value) => {
		showAddress(value)
		is_open.value = value
	},
	{ immediate: true },
)
watch(is_open, (value) => {
	if (value || !props.open) return
	showAddress(false)
	emit("update:open", false)
})
</script>

<template>
	<LoginDialog v-if="props.open" />
</template>
