<script setup lang="ts">
import { useElementSize, usePreferredReducedMotion } from "@vueuse/core"
import {
	Divider,
	KeyboardShortcut,
	PageHeaderTarget,
	Sidebar,
	SidebarItem,
	SidebarSection,
	Skeleton,
} from "frappe-ui"
import { computed, ref, useTemplateRef, watch } from "vue"
import { useRoute } from "vue-router"

import AgentsButton from "@/components/dashboard/agents/AgentsButton.vue"
import CommandPaletteDialog from "@/components/dashboard/command-palette/CommandPaletteDialog.vue"
import { paletteOpen } from "@/components/dashboard/command-palette/paletteOpen"
import ManagerSidebarHeader from "@/components/dashboard/ManagerSidebarHeader.vue"
import NotificationsPanel from "@/components/dashboard/notifications/NotificationsPanel.vue"
import SidebarNav from "@/components/dashboard/SidebarNav.vue"
import WhatsNewCard from "@/components/dashboard/whats-new/WhatsNewCard.vue"
import WorkspaceOpening from "@/components/dashboard/WorkspaceOpening.vue"
import UserMenu from "@/components/UserMenu.vue"
import { openingTeam } from "@/composables/useWorkspaceOpening"
import {
	discoverEvents,
	navigationGroups,
	openDiscoverEvents,
	type ManagerNavItem,
	type Workspace,
} from "@/utils/managerNavigation"

const props = defineProps<{ items: ManagerNavItem[]; workspace?: Workspace }>()

const route = useRoute()
const groups = computed(() => navigationGroups(props.items))
const openPalette = () => (paletteOpen.value = true)

// Calendar, Members, Payments and Settings.
const WORKSPACE_ITEM_COUNT = 4

// SidebarItem infers this from `to` on paper, but its `active` prop is declared
// type Boolean, so Vue casts the absent prop to false and the inference never runs.
const isActive = (to: string) => route.path === to

// The header swaps between the brand mark, an event or team, and the create-event way out.
const headerKey = computed(() => {
	if (route.name === "create-event") return "create"
	return props.workspace ? "workspace" : "root"
})

// A builder slides the page panel left over the sidebar, rounded corners and all.
const fullScreen = computed(() => Boolean(route.meta.fullScreen))
const sidebarColumn = useTemplateRef<HTMLElement>("sidebarColumn")
const { width: sidebarWidth } = useElementSize(sidebarColumn)
const reducedMotion = usePreferredReducedMotion()
// A builder opened directly starts covered: until the sidebar is measured it sits out of
// flow, and the panel only animates from the frame after.
const sidebarMeasured = ref(false)
const panelAnimates = ref(false)
watch(sidebarWidth, (width) => {
	if (!width || sidebarMeasured.value) return
	sidebarMeasured.value = true
	requestAnimationFrame(() => requestAnimationFrame(() => (panelAnimates.value = true)))
})
const sidebarStyle = computed(() =>
	fullScreen.value && !sidebarMeasured.value ? { position: "absolute" as const } : undefined,
)
const panelStyle = computed(() => ({
	marginLeft: fullScreen.value && sidebarMeasured.value ? `-${sidebarWidth.value}px` : "0",
	transitionDuration: reducedMotion.value === "reduce" || !panelAnimates.value ? "0ms" : undefined,
}))

// Leaving the root pushes the sidebar left, returning to it pulls back right.
const direction = ref<"forward" | "back">("forward")
watch(headerKey, (key, previous) => {
	direction.value = previous === "root" && key !== "root" ? "forward" : "back"
})
</script>

<template>
	<!-- Not DesktopShell: it points page headers at its own bar, outside the rounded panel. -->
	<div class="flex h-full">
		<div ref="sidebarColumn" class="flex h-full shrink-0" :style="sidebarStyle" :inert="fullScreen">
			<Sidebar>
				<!-- px-1: puts the header mark on the item-icon centerline, in every state.
				     h-14 holds the height while two states overlap mid-transition. -->
				<div class="nav-stage relative h-14 shrink-0">
					<Transition :name="`nav-${direction}`">
						<div :key="headerKey" class="absolute inset-x-1 top-2 flex items-center">
							<ManagerSidebarHeader :workspace="workspace" />
						</div>
					</Transition>
				</div>

				<div class="mx-2 mt-2 shrink-0">
					<SidebarItem :label="__('Search')" icon="lucide-search" :on-click="openPalette">
						<template #suffix>
							<KeyboardShortcut combo="Mod+K" class="mr-1" />
						</template>
					</SidebarItem>
				</div>

				<SidebarNav>
					<!-- One block, not per row: absolute rows would all collapse onto the
					     container's corner. No padding here: the leaving list anchors to the
					     padding box, so it would be lifted out of line. -->
					<div class="nav-stage relative">
						<Transition :name="`nav-${direction}`">
							<div :key="headerKey" class="nav-list flex flex-col gap-0.5">
								<!-- Stands in for the workspace destinations while it opens. -->
								<template v-if="openingTeam">
									<div
										v-for="row in WORKSPACE_ITEM_COUNT"
										:key="row"
										class="flex h-7 items-center gap-2 px-2"
										aria-hidden="true"
									>
										<Skeleton class="size-4 rounded-2" />
										<Skeleton class="h-3 w-24 rounded-2" />
									</div>
								</template>
								<SidebarSection
									v-for="(group, index) in groups"
									v-else
									:key="index"
									:label="group.label && __(group.label)"
									class="first:mt-0"
								>
									<template v-for="item in group.items" :key="item.label">
										<Divider v-if="item.startsGroup" class="my-1.5" />
										<SidebarItem
											:label="item.label"
											:icon="item.icon"
											:route="item.to"
											:active="isActive(item.to)"
										>
											<template v-if="item.count" #suffix>
												<span
													class="mr-2 flex items-center gap-1.5 text-sm text-ink-gray-5 tabular-nums"
												>
													<span v-if="item.dot" class="size-1.5 rounded-full bg-surface-amber-6" />
													{{ item.count }}
												</span>
											</template>
										</SidebarItem>
									</template>
								</SidebarSection>
							</div>
						</Transition>
					</div>
				</SidebarNav>

				<div class="flex shrink-0 flex-col gap-2 px-2 pb-2 pt-1">
					<WhatsNewCard />
					<AgentsButton />
					<div class="flex flex-col gap-0.5">
						<NotificationsPanel />
						<SidebarItem
							:label="discoverEvents.label"
							:icon="discoverEvents.icon"
							:on-click="openDiscoverEvents"
						>
							<template #suffix>
								<span class="lucide-arrow-up-right mr-2 size-3.5 text-ink-gray-4" />
							</template>
						</SidebarItem>
					</div>
					<UserMenu />
				</div>
			</Sidebar>
		</div>
		<!-- Zero-width column panels dock into, flush with the sidebar edge and over the page. -->
		<div id="sidebar-panel" class="relative z-30 w-0 shrink-0" />
		<CommandPaletteDialog />

		<div
			class="shell-panel relative flex h-full min-h-0 min-w-0 flex-1 flex-col bg-surface-sidebar py-2 pl-1"
			:style="panelStyle"
		>
			<div
				class="relative flex h-full flex-col overflow-hidden rounded-l-6 bg-surface-elevation-1 shadow-base"
			>
				<PageHeaderTarget v-if="!fullScreen" />
				<main class="relative min-h-0 flex-1 overflow-y-auto">
					<router-view :key="$route.params.eventId as string" />
				</main>
				<WorkspaceOpening />
			</div>
		</div>
	</div>
</template>

<style scoped>
/* Moves the panel's left edge over the sidebar, so it grows from the corner it already has. */
.shell-panel {
	transition-property: margin-left;
	transition-timing-function: var(--ease-out);
	transition-duration: 260ms;
}

/* One vanishing point per stage, so header and list hinge off the same rail. */
.nav-stage {
	perspective: 700px;
}

.nav-forward-enter-active,
.nav-back-enter-active,
.nav-forward-leave-active,
.nav-back-leave-active {
	transform-origin: left center;
}

/* Opacity lands before the movement: a row still visible at the end of its slide
   reads as a ghost. */
.nav-forward-enter-active,
.nav-back-enter-active {
	transition:
		opacity 140ms var(--ease-out),
		transform 200ms var(--ease-out);
}

.nav-forward-leave-active,
.nav-back-leave-active {
	transition:
		opacity 100ms var(--ease-out),
		transform 140ms var(--ease-out);
}

/* Only the list leaves the flow; re-anchoring the header would shift it 4px. */
.nav-list.nav-forward-leave-active,
.nav-list.nav-back-leave-active {
	position: absolute;
	inset-inline: 0;
	top: 0;
}

.nav-forward-enter-from,
.nav-back-leave-to {
	opacity: 0;
	transform: translateX(10px) rotateY(-8deg);
}

.nav-forward-leave-to,
.nav-back-enter-from {
	opacity: 0;
	transform: translateX(-10px) rotateY(8deg);
}

@media (prefers-reduced-motion: reduce) {
	.nav-forward-enter-from,
	.nav-forward-leave-to,
	.nav-back-enter-from,
	.nav-back-leave-to {
		transform: none;
	}
}
</style>
