<script setup lang="ts">
import { ErrorMessage, Select, Skeleton, toast, useCall } from "frappe-ui"
import { computed, ref } from "vue"

import { serverErrorMessage } from "@/utils/serverError"

type Delivery = "email" | "inbox" | "off"

interface Kind {
	key: string
	label: string
	group: string
}

interface Settings {
	kinds: Kind[]
	rules: Record<string, Delivery>
	inherited: Record<string, Delivery>
}

// No scope means the user's rules everywhere; a team or event narrows them.
const props = defineProps<{ scopeDoctype?: "Buzz Team" | "Buzz Event"; scopeName?: string }>()

const scope = computed(() => ({
	scope_doctype: props.scopeDoctype ?? "",
	scope_name: props.scopeName ?? "",
}))

type Scope = { scope_doctype: string; scope_name: string }

const settings = useCall<Settings, Scope>({
	url: "/api/v2/method/buzz.api.notifications.get_notification_rules",
	params: () => scope.value,
})

const LABELS: Record<Delivery, string> = {
	email: __("Email"),
	inbox: __("Inbox only"),
	off: __("Off"),
}

// "default" removes the rule, so the wider setting applies. Select options cannot be empty.
const DEFAULT = "default"
function options(inherited?: Delivery) {
	const fallback = inherited ? __("Default · {0}", [LABELS[inherited]]) : __("Default")
	return [
		{ label: fallback, value: DEFAULT },
		...(Object.keys(LABELS) as Delivery[]).map((value) => ({ label: LABELS[value], value })),
	]
}

const groups = computed(() => {
	const byGroup = new Map<string, Kind[]>()
	for (const kind of settings.data?.kinds ?? []) {
		byGroup.set(kind.group, [...(byGroup.get(kind.group) ?? []), kind])
	}
	return [...byGroup]
})

const saveError = ref("")

const setRule = useCall<null, Scope & { kind: string; delivery: Delivery | "" }>({
	url: "/api/v2/method/buzz.api.notifications.set_rule",
	method: "POST",
	immediate: false,
	onSuccess() {
		saveError.value = ""
		settings.reload()
		toast.success(__("Notifications updated"))
	},
	onError(error) {
		saveError.value = serverErrorMessage(error) || __("Could not update notifications")
	},
})

function save(kind: string, value: unknown) {
	const delivery = value === DEFAULT ? "" : (value as Delivery)
	setRule.submit({ ...scope.value, kind, delivery })
}
</script>

<template>
	<Skeleton v-if="!settings.data && !settings.error" class="h-64 w-full rounded-5" />
	<ErrorMessage v-else-if="settings.error" :message="serverErrorMessage(settings.error)" />
	<div v-else-if="settings.data" class="flex flex-col gap-6">
		<ErrorMessage :message="saveError" />

		<section
			class="flex items-center justify-between gap-4 rounded-5 border border-outline-gray-2 p-4"
		>
			<div class="flex flex-col gap-1">
				<span class="text-base-medium text-ink-gray-8">{{ __("All notifications") }}</span>
				<span class="text-p-sm text-ink-gray-6">
					{{
						__(
							"Applies to every kind below that has no setting of its own. Email also lands in your inbox.",
						)
					}}
				</span>
			</div>
			<Select
				class="w-48 shrink-0"
				:aria-label="__('All notifications')"
				:model-value="settings.data.rules[''] ?? DEFAULT"
				:options="options()"
				@update:model-value="(value) => save('', value)"
			/>
		</section>

		<section v-for="[group, kinds] in groups" :key="group" class="flex flex-col gap-1">
			<span class="pb-1 text-sm-medium text-ink-gray-5">{{ group }}</span>
			<div
				v-for="kind in kinds"
				:key="kind.key"
				class="flex items-center justify-between gap-4 border-b border-outline-gray-1 py-2 last:border-b-0"
			>
				<span class="text-base text-ink-gray-8">{{ kind.label }}</span>
				<Select
					class="w-48 shrink-0"
					:aria-label="kind.label"
					:model-value="settings.data.rules[kind.key] ?? DEFAULT"
					:options="options(settings.data.inherited[kind.key])"
					@update:model-value="(value) => save(kind.key, value)"
				/>
			</div>
		</section>
	</div>
</template>
