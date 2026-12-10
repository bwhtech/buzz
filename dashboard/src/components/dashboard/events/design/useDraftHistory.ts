import { useEventListener, watchDebounced } from "@vueuse/core"
import { type Ref, computed, ref, shallowRef } from "vue"

import type { DesignDraft } from "@/components/dashboard/events/design/useEventDesign"

/** Undo and redo over draft snapshots; a burst of edits (a colour drag) lands as one step. */
export function useDraftHistory(
	draft: Ref<DesignDraft | null>,
	update: (next: Partial<DesignDraft>) => void,
) {
	const stack = shallowRef<string[]>([])
	const index = ref(-1)

	watchDebounced(
		draft,
		(value) => {
			if (!value) return
			const snapshot = JSON.stringify(value)
			// A restored snapshot comes back through here unchanged; it is not a new step.
			if (stack.value[index.value] === snapshot) return
			stack.value = [...stack.value.slice(0, index.value + 1), snapshot]
			index.value = stack.value.length - 1
		},
		{ deep: true, debounce: 250, immediate: true },
	)

	function go(step: number) {
		const next = index.value + step
		if (next < 0 || next >= stack.value.length) return
		index.value = next
		update(JSON.parse(stack.value[next]))
	}

	useEventListener(document, "keydown", (keydown: KeyboardEvent) => {
		const target = keydown.target as HTMLElement
		if (/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) || target.isContentEditable) return
		if (!(keydown.metaKey || keydown.ctrlKey) || keydown.key.toLowerCase() !== "z") return
		keydown.preventDefault()
		go(keydown.shiftKey ? 1 : -1)
	})

	return {
		undo: () => go(-1),
		redo: () => go(1),
		canUndo: computed(() => index.value > 0),
		canRedo: computed(() => index.value < stack.value.length - 1),
	}
}
