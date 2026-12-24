import { useIntersectionObserver } from "@vueuse/core"
import { type Ref, ref } from "vue"

/** `seen` starts a drawing once it is on screen. `visible` pauses its loops while it is not. */
export function usePlayInView(target: Readonly<Ref<HTMLElement | null>>) {
	const seen = ref(false)
	const visible = ref(false)
	useIntersectionObserver(
		target,
		(entries) => {
			// A fast scroll can deliver several at once. The last one is current.
			visible.value = entries.at(-1)?.isIntersecting ?? false
			seen.value ||= visible.value
		},
		{ threshold: 0.4 },
	)
	return { seen, visible }
}
