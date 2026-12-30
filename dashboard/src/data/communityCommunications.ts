import { useCall } from "frappe-ui"

// v2 paths: useCall reads the payload from `data`, which /api/method names `message`.
// Uncached: cacheKey would persist a team's followers and messages to IndexedDB past a logout.
const API = "/api/v2/method/buzz.api.community_communications"

export interface FollowerRow {
	name: string
	user: string
	full_name: string | null
	email: string | null
	user_image: string | null
	creation: string
}

export interface CommunityFollowersResponse {
	total: number
	filtered_total: number
	followers: FollowerRow[]
}

export type FollowerSort = "recent" | "name" | "oldest"

export type FollowerQuery = {
	team: string
	search: string
	sort: FollowerSort
	page: number
	page_length: number
}

export function useCommunityFollowers(params: () => FollowerQuery) {
	return useCall<CommunityFollowersResponse, FollowerQuery>({
		url: "/api/v2/method/buzz.api.followers.get_community_followers",
		params,
		refetch: true,
	})
}

export type DigestFrequency = "Off" | "Weekly" | "Monthly"

export interface AutomationSettings {
	auto_notify_new_event: boolean
	auto_notify_approved_events: boolean
	auto_remind_before_days: number
	event_digest_frequency: DigestFrequency
	show_support_email: boolean
}

export type CommunityTrigger =
	| "Manual"
	| "Event Published"
	| "Event Approved"
	| "Event Reminder"
	| "Digest"

export type CommunityCommunicationStatus = "Scheduled" | "Sending" | "Sent" | "Cancelled" | "Failed"

export interface CommunityCommunicationItem {
	name: string
	event: string | null
	trigger_type: CommunityTrigger
	status: CommunityCommunicationStatus
	subject: string
	message: string
	exclude_registered: boolean
	recipient_count: number
	scheduled_at: string | null
	sent_at: string | null
	sent_by: string
	creation: string
}

export interface CommunityCommunicationsResponse {
	can_write: boolean
	can_edit_settings: boolean
	support_email: string | null
	emailable_followers: number
	automations: AutomationSettings
	communications: CommunityCommunicationItem[]
}

export function useCommunityCommunications(team: string) {
	return useCall<CommunityCommunicationsResponse, { team: string }>({
		url: `${API}.get_community_communications`,
		params: { team },
	})
}

export type CommunityRecipientQuery = { team: string; event: string; exclude_registered: boolean }

export function useCommunityRecipientCount(params: () => CommunityRecipientQuery) {
	return useCall<{ count: number }, CommunityRecipientQuery>({
		url: `${API}.count_recipients`,
		params,
		refetch: true,
	})
}

export type CommunitySendPayload = {
	team: string
	subject: string
	message: string
	scheduled_at: string | null
	event: string | null
	exclude_registered: boolean
}

export function useSendCommunityCommunication() {
	return useCall<CommunityCommunicationItem, CommunitySendPayload>({
		url: `${API}.send_communication`,
		method: "POST",
		immediate: false,
	})
}

export function useCancelCommunityCommunication() {
	return useCall<CommunityCommunicationItem, { name: string }>({
		url: `${API}.cancel_communication`,
		method: "POST",
		immediate: false,
	})
}

export function useUpdateAutomationSettings() {
	return useCall<
		AutomationSettings,
		Partial<AutomationSettings> & { team: string; support_email?: string }
	>({
		url: `${API}.update_automation_settings`,
		method: "POST",
		immediate: false,
	})
}
