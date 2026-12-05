import { call, toast, useCall } from "frappe-ui"

const METHOD = "/api/v2/method/buzz.api.followers"

// A per-community override: "" inherits the global setting.
export type PreferenceOverride = "" | "Enabled" | "Disabled"

export interface FollowPreferences {
	notify_announcements: PreferenceOverride
	notify_new_events: PreferenceOverride
	notify_event_reminders: PreferenceOverride
	notify_event_digests: PreferenceOverride
}

export interface FollowStatus {
	is_following: boolean
	is_muted: boolean
	follower_count: number
	preferences: FollowPreferences | null
}

export interface FollowedCommunity {
	team: string
	team_name: string
	route: string | null
	logo: string | null
	short_description: string | null
	is_muted: boolean
	preferences: FollowPreferences
	upcoming_event_count: number
}

export interface NotificationPreferences {
	mute_all_community_emails: boolean
	notify_announcements: boolean
	notify_new_events: boolean
	notify_event_reminders: boolean
	notify_event_digests: boolean
}

export const EMAIL_KINDS = [
	{
		field: "notify_announcements",
		label: "Announcements",
		description: "Messages the organizers send to followers",
	},
	{
		field: "notify_new_events",
		label: "New events",
		description: "When the community publishes an event",
	},
	{
		field: "notify_event_reminders",
		label: "Event reminders",
		description: "Before an upcoming event starts",
	},
	{
		field: "notify_event_digests",
		label: "Event digests",
		description: "A roundup of upcoming events",
	},
] as const satisfies readonly {
	field: keyof FollowPreferences & keyof NotificationPreferences
	label: string
	description: string
}[]

export type CommunityPreferencesUpdate = Partial<FollowPreferences> & {
	team: string
	is_muted?: boolean
}

export type FollowAction =
	| "follow"
	| "unfollow"
	| "mute"
	| "unmute"
	| "update_community_preferences"

function runFollowAction(action: FollowAction, params: CommunityPreferencesUpdate) {
	return call<FollowStatus>(`buzz.api.followers.${action}`, params).catch((error: Error) => {
		toast.error(error.message)
		return null
	})
}

/** The follower's own actions on one community. `run` resolves to the new status, or null once the failure is toasted. */
export function useFollowActions() {
	return { run: runFollowAction }
}

export function useFollowedCommunities() {
	return useCall<FollowedCommunity[]>({
		url: `${METHOD}.get_my_followed_communities`,
		immediate: true,
	})
}

export function useNotificationPreferences() {
	return useCall<NotificationPreferences>({
		url: `${METHOD}.get_notification_preferences`,
		immediate: false,
	})
}

export function useUpdateNotificationPreferences() {
	return useCall<NotificationPreferences, Partial<NotificationPreferences>>({
		url: `${METHOD}.update_notification_preferences`,
		method: "POST",
		immediate: false,
	})
}

export function followerCountLabel(count: number): string {
	return count === 1 ? __("1 follower") : __("{0} followers", [String(count)])
}
