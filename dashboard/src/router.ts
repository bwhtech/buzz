import { call } from "frappe-ui"
import {
	type RouteLocationNormalized,
	type RouteRecordRaw,
	createRouter,
	createWebHistory,
} from "vue-router"

import { isEventDesignEnabled } from "@/data/design"
import { loadUser, userResource } from "@/data/user"
import type { EventAccess } from "@/types"
import { firstEventPath } from "@/utils/managerNavigation"

const APP_NAME = "Buzz"

// New users finish onboarding before the dashboard. Other pages (check-in, booking) never wait.
// A deep link into /manage is kept, so onboarding ends where the user was going.
async function onboardingRedirect(to: RouteLocationNormalized) {
	await loadUser()
	if (!userResource.data?.needs_onboarding) return undefined
	const query = to.path === "/" ? {} : { "redirect-to": `/b${to.fullPath}` }
	return { name: "onboarding", query }
}

const routes: RouteRecordRaw[] = [
	{
		path: "/",
		name: "dashboard",
		// Never rendered — the guard always redirects — but a record needs a component.
		component: { render: () => null },
		beforeEnter: async (to) => (await onboardingRedirect(to)) ?? { name: "manage" },
	},
	{
		// Outside the manage shell: the invitee may not be logged in, or on any team.
		path: "/manage/collaborator-invite",
		name: "collaborator-invite",
		meta: { isPublic: true, title: "Event Invitation" },
		component: () => import("@/pages/manage/CollaboratorInvite.vue"),
	},
	{
		// Outside the manage shell: the invitee may not have an account yet.
		path: "/manage/co-host-invite",
		name: "co-host-invite",
		meta: { isPublic: true, title: "Host Invitation" },
		component: () => import("@/pages/manage/CoHostInvite.vue"),
	},
	{
		// Its own page, outside the manage shell: the editor needs the whole width.
		path: "/manage/events/:eventId/forms/:formName",
		name: "event-form",
		meta: { fullBleed: true, title: "Form" },
		component: () => import("@/pages/manage/events/EventForm.vue"),
	},
	{
		path: "/manage",
		meta: { fullBleed: true },
		beforeEnter: onboardingRedirect,
		component: () => import("@/layouts/ManagerLayout.vue"),
		children: [
			{
				path: "",
				name: "manage",
				redirect: { name: "events" },
			},
			{
				path: "events",
				name: "events",
				meta: { title: "My Events" },
				component: () => import("@/pages/manage/MyEvents.vue"),
			},
			{
				path: "events/:eventId",
				// A collaborator may not have Details; open the first section they have.
				component: { render: () => null },
				beforeEnter: async (to) => {
					const eventId = to.params.eventId as string
					const access = await call<EventAccess>("buzz.api.events.collaborators.get_event_access", {
						event: eventId,
					})
					return firstEventPath(eventId, access) ?? "/manage/events"
				},
			},
			{
				path: "events/:eventId/overview",
				name: "event-overview",
				meta: { title: "Overview" },
				component: () => import("@/pages/manage/events/EventOverview.vue"),
			},
			{
				path: "events/:eventId/details",
				name: "event-details",
				meta: { title: "Details" },
				component: () => import("@/pages/manage/events/EventDetails.vue"),
			},
			{
				path: "events/:eventId/design",
				name: "event-design",
				meta: { title: "Design", fullScreen: true },
				beforeEnter: (to) =>
					isEventDesignEnabled() || {
						name: "event-details",
						params: { eventId: to.params.eventId },
					},
				component: () => import("@/pages/manage/events/EventDesign.vue"),
			},
			{
				path: "events/:eventId/tickets",
				name: "event-tickets",
				meta: { title: "Tickets" },
				component: () => import("@/pages/manage/events/EventTickets.vue"),
			},
			{
				path: "events/:eventId/payments",
				name: "event-payments",
				meta: { title: "Payments" },
				component: () => import("@/pages/manage/events/EventPayments.vue"),
			},
			{
				path: "events/:eventId/transactions",
				name: "event-transactions",
				meta: { title: "Transactions" },
				component: () => import("@/pages/manage/events/EventTransactions.vue"),
			},
			{
				path: "events/:eventId/coupons",
				name: "event-coupons",
				meta: { title: "Coupons" },
				component: () => import("@/pages/manage/events/EventCoupons.vue"),
			},
			{
				path: "events/:eventId/guests",
				name: "event-guests",
				meta: { title: "Guests" },
				component: () => import("@/pages/manage/events/EventGuests.vue"),
			},
			{
				path: "events/:eventId/check-in",
				name: "event-check-in",
				meta: { title: "Check-in" },
				component: () => import("@/pages/manage/events/EventCheckIn.vue"),
			},
			{
				path: "events/:eventId/approvals",
				name: "event-approvals",
				meta: { title: "Approvals" },
				props: { requestType: "Approval" },
				component: () => import("@/pages/manage/events/EventRequestQueue.vue"),
			},
			{
				path: "events/:eventId/waitlist",
				name: "event-waitlist",
				meta: { title: "Waitlist" },
				props: { requestType: "Waitlist" },
				component: () => import("@/pages/manage/events/EventRequestQueue.vue"),
			},
			{
				path: "events/:eventId/talks",
				name: "event-talks",
				meta: { title: "Talks" },
				component: () => import("@/pages/manage/events/EventTalks.vue"),
			},
			{
				path: "events/:eventId/schedule",
				name: "event-schedule",
				meta: { title: "Schedule", fullScreen: true },
				component: () => import("@/pages/manage/events/EventScheduleBuilder.vue"),
			},
			{
				path: "events/:eventId/communications",
				name: "event-communications",
				meta: { title: "Announcements" },
				component: () => import("@/pages/manage/events/EventCommunications.vue"),
			},
			{
				path: "events/:eventId/sponsorships",
				name: "event-sponsorships",
				meta: { title: "Sponsorships" },
				component: () => import("@/pages/manage/events/EventSponsorships.vue"),
			},
			{
				path: "events/:eventId/settings",
				name: "event-settings",
				meta: { title: "Settings" },
				component: () => import("@/pages/manage/events/EventSettings.vue"),
			},
			// Old links and bookmarks.
			{ path: "events/:eventId/more", redirect: { name: "event-settings" } },
			{
				path: "events/:eventId/:section",
				component: () => import("@/pages/manage/WorkInProgress.vue"),
			},
			{
				path: "team/events/new",
				name: "create-event",
				meta: { title: "Create New Event", fullScreen: true },
				component: () => import("@/pages/manage/events/CreateEvent.vue"),
			},
			{
				path: "communities",
				name: "communities",
				meta: { title: "Communities" },
				component: () => import("@/pages/manage/MyTeams.vue"),
			},
			{
				// Old links from before teams were called communities.
				path: "teams/:rest(.*)*",
				redirect: (to) => to.fullPath.replace("/manage/teams", "/manage/communities"),
			},
			{
				path: "communities/:teamId",
				redirect: (to) => `/manage/communities/${to.params.teamId}/calendar`,
			},
			{
				// Old links from before the page was called Calendar.
				path: "communities/:teamId/events",
				redirect: (to) => `/manage/communities/${to.params.teamId}/calendar`,
			},
			{
				path: "communities/:teamId/calendar",
				name: "team-calendar",
				meta: { title: "Calendar" },
				component: () => import("@/pages/manage/MyEvents.vue"),
			},
			{
				path: "communities/:teamId/members",
				name: "team-members",
				meta: { title: "Members" },
				component: () => import("@/pages/manage/teams/TeamMembers.vue"),
			},
			{
				path: "communities/:teamId/payments",
				name: "team-payments",
				meta: { title: "Payments" },
				component: () => import("@/pages/manage/teams/TeamPayments.vue"),
			},
			{
				path: "communities/:teamId/co-hosting",
				name: "team-co-hosting",
				meta: { title: "Co-hosting" },
				component: () => import("@/pages/manage/teams/TeamCoHosting.vue"),
			},
			{
				path: "communities/:teamId/followers",
				name: "team-followers",
				meta: { title: "Followers" },
				component: () => import("@/pages/manage/teams/TeamFollowers.vue"),
			},
			{
				path: "communities/:teamId/announcements",
				name: "team-announcements",
				meta: { title: "Announcements" },
				component: () => import("@/pages/manage/teams/TeamAnnouncements.vue"),
			},
			{
				// One record with an optional section, so the form survives the list and back.
				path: "communities/:teamId/settings/:section?",
				name: "team-settings",
				meta: { title: "Settings", hideMobileNavWith: "section" },
				component: () => import("@/pages/manage/teams/TeamSettings.vue"),
			},
			{
				path: "proposals",
				name: "proposals",
				meta: { title: "My Proposals" },
				component: () => import("@/pages/manage/MyProposals.vue"),
			},
			{
				path: "sponsorship",
				name: "my-sponsorships",
				meta: { title: "Sponsorship" },
				component: () => import("@/pages/manage/MySponsorships.vue"),
			},
			// Sidebar destinations that have no page yet. Unnamed on purpose: SidebarItem
			// falls back to matching on path, so each one lights up on its own. Enumerated
			// so a mistyped path reaches the 404 below — keep in step with the sidebar
			// items in ManagerLayout.vue.
			{
				path: ":section(overview|registrations|sponsors|more)",
				component: () => import("@/pages/manage/WorkInProgress.vue"),
			},
			// Claims the rest of /manage before the two-segment custom form route can:
			// /manage/anything otherwise reads as an event route and a form route.
			{
				path: ":pathMatch(.*)*",
				component: () => import("@/pages/NotFound.vue"),
			},
		],
	},
	{
		path: "/check-in/:eventName?",
		name: "check-in",
		props: true,
		meta: { title: "Check In" },
		component: () => import("@/pages/CheckIn.vue"),
	},
	{
		path: "/register/:eventRoute",
		props: true,
		name: "event-booking",
		meta: { isPublic: true, wide: true },
		component: () => import("@/pages/BookTickets.vue"),
	},
	{
		path: "/playground",
		name: "playground",
		meta: { isPublic: true, title: "Playground" },
		component: () => import("@/pages/Playground.vue"),
	},
	{
		path: "/communities/new",
		name: "new-community",
		meta: {
			fullBleed: true,
			title: "New community",
			loginMessage: "Sign in or sign up to create your community.",
		},
		// A new user makes their community in onboarding, with that path already picked.
		beforeEnter: async () => {
			await loadUser()
			if (userResource.data?.needs_onboarding)
				return { name: "onboarding", query: { choice: "community" } }
			return undefined
		},
		component: () => import("@/pages/onboarding/NewCommunityPage.vue"),
	},
	{
		path: "/onboarding",
		name: "onboarding",
		meta: { fullBleed: true, title: "Welcome" },
		component: () => import("@/pages/onboarding/OnboardingPage.vue"),
	},
	{
		path: "/login",
		name: "login",
		meta: { isPublic: true, title: "Log In" },
		component: () => import("@/pages/LoginPage.vue"),
	},
	{
		path: "/event-proposal",
		name: "event-proposal",
		meta: { isPublic: true },
		component: () => import("@/pages/EventProposalForm.vue"),
	},
	{
		path: "/booking-success/:bookingId",
		name: "booking-success",
		props: true,
		meta: { isPublic: true, title: "Booking Confirmed" },
		component: () => import("@/pages/BookingSuccess.vue"),
	},
	{
		path: "/invite/:booking",
		name: "invite-accept",
		props: true,
		meta: { isPublic: true, title: "Invitation" },
		component: () => import("@/pages/InviteAccept.vue"),
	},
	{
		path: "/register-interest/:campaign",
		props: true,
		name: "register-interest",
		meta: { title: "Register Interest" },
		component: () => import("@/pages/RegisterInterest.vue"),
	},
	// Back-compat: old in-app paths redirect to the shortened scheme.
	{
		path: "/book-tickets/:eventRoute",
		redirect: (to) => ({ name: "event-booking", params: to.params }),
	},
	{
		path: "/events/:eventRoute/forms/:formRoute",
		redirect: (to) => ({ name: "custom-form", params: to.params }),
	},
	{
		path: "/bookings",
		redirect: { name: "events" },
	},
	{
		path: "/bookings/:bookingId",
		redirect: (to) => ({
			name: "events",
			query: { booking: to.params.bookingId },
		}),
	},
	{
		path: "/tickets",
		redirect: { name: "events" },
	},
	{
		path: "/tickets/:ticketId",
		redirect: (to) => ({
			name: "events",
			query: { ticket: to.params.ticketId },
		}),
	},
	// Event custom form: /b/<event>/<form>. Declared last — two dynamic segments,
	// so it only matches after every static route above has been ruled out.
	{
		path: "/:eventRoute/:formRoute",
		props: true,
		name: "custom-form",
		meta: { isPublic: true },
		component: () => import("@/pages/CustomFormPage.vue"),
	},
	// Last: everything above must be ruled out before a path counts as unknown.
	{
		path: "/:pathMatch(.*)*",
		name: "not-found",
		meta: { isPublic: true, title: "Not Found" },
		component: () => import("@/pages/NotFound.vue"),
	},
]

const router = createRouter({
	history: createWebHistory("/b"),
	routes,
})

router.beforeEach(async (to, from, next) => {
	const userLoaded = loadUser()
	// The manager shell reads user info reactively, so its pages render their skeletons
	// while it loads.
	if (!to.meta.fullBleed) await userLoaded
	next()
})

router.afterEach((to, from) => {
	// Skipped on a same-path navigation: a usePageMeta watcher built only on loaded
	// data won't rerun, so overwriting here would strand the generic title.
	if (to.path === from.path) return
	const title = to.meta.title as string | undefined
	document.title = title ? `${__(title)} | ${APP_NAME}` : APP_NAME
})

export default router
