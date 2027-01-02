// App-facing type hub. Domain entities re-export the generated DocType types in
// src/types/*; interfaces below cover shapes the dashboard sees that the stored
// schema does not describe (API-joined/computed fields and non-DocType data).

export type { AdditionalEventPage } from "@/types/Events/AdditionalEventPage"
export type { BuzzEvent } from "@/types/Events/BuzzEvent"
export type { EventBooking } from "@/types/Ticketing/EventBooking"
export type { EventTicket } from "@/types/Ticketing/EventTicket"
export type { TicketAddOnValue } from "@/types/Ticketing/TicketAddOnValue"
export type { FrappeField } from "@/composables/useCustomFields"
export type { TalkProposal } from "@/types/Proposals/TalkProposal"

import type { Condition, FilterField } from "@/components/common/filters/fields"
import type { FrappeField } from "@/composables/useCustomFields"
import type { EventTicket } from "@/types/Ticketing/EventTicket"
import type { TicketAddOnValue } from "@/types/Ticketing/TicketAddOnValue"

// A speaker listed on a proposal. Proposal Speaker holds contact details only —
// no photo, bio or Speaker Profile link until a proposal is accepted.
export interface ProposalSpeaker {
	first_name: string
	last_name: string | null
	email: string
}

// Rows from buzz.api.proposals.get_my_proposals: proposals where the session
// user is the submitter or a listed speaker, with the event columns joined on.
export interface ProposalListItem {
	name: string
	title: string
	event: string
	// Event columns come over a link hop, so a deleted event leaves them null.
	event_title: string | null
	start_date: string | null
	start_time: string | null
	end_date: string | null
	venue: string | null
	banner_image: string | null
	allow_editing_talks_after_acceptance: boolean
	status: string
	creation: string
	modified: string
	speakers: ProposalSpeaker[]
}

// buzz.api.proposals.get_event_proposals: one page of an event's own pipeline.
export interface EventProposals {
	title: string | null
	total: number
	matched: number
	proposals: ProposalListItem[]
	has_next_page: boolean
	// Read access alone is a Viewer or Frontdesk, who cannot change a status.
	can_write: boolean
	// Where talks are proposed, and whether that page still takes them.
	proposal_link: string | null
	proposal_form: string | null
	proposals_closed: boolean
	filter_fields: FilterField[]
}

// buzz.api.proposals.accept_proposal
export interface AcceptedProposal {
	proposal: string
	status: string
	talk: string
}

// buzz.api.proposals.get_event_proposal_trend
export interface DailySubmissions {
	date: string
	count: number
}

export interface StatusTotal {
	status: string
	count: number
}

export interface ProposalTrend {
	total: number
	per_day: DailySubmissions[]
	by_status: StatusTotal[]
}

// A proposal whose event row still resolves — the only kind the timeline can place.
export type ProposalWithEvent = ProposalListItem & { event_title: string }

// Errors rejected by frappe-ui resources carry server messages beyond Error.
export interface FrappeError extends Error {
	messages?: string[]
	type?: string
	exc?: string
	exc_type?: string
}

export interface NavbarLink {
	label: string
	url: string | null
	open_in_new_tab: boolean
	right: boolean
	child_items: NavbarLink[]
}

// Website Settings' navbar fields.
export interface Navbar {
	links: NavbarLink[]
	call_to_action: string | null
	call_to_action_url: string | null
	show_login: boolean
	show_language_picker: boolean
}

// Buzz Settings' whitelabel logos; `is_default` means none is set and the Buzz wordmark shows.
export interface Brand {
	logo: string
	logo_dark: string | null
	icon: string | null
	name: string
	is_default: boolean
}

// buzz.api.account.get_user_info: every field but is_logged_in, brand and navbar
// is absent for guests, so the session fields stay optional.
export interface UserInfo {
	is_logged_in: boolean
	brand: Brand
	navbar: Navbar
	name?: string
	first_name?: string | null
	last_name?: string | null
	full_name?: string | null
	email?: string
	username?: string | null
	user_image?: string | null
	bio?: string | null
	roles?: { role: string }[]
	language?: string | null
	time_zone?: string | null
	needs_onboarding?: boolean
	whats_new_seen?: string | null
}

export interface EmailAttachment {
	name: string
	url: string
	size: number
}

export interface ActivityEntry {
	name: string
	kind: "comment" | "email" | "change" | "created" | "edit"
	owner: string
	owner_name: string
	owner_image: string | null
	creation: string
	content: string | null
	quoted_content: string | null
	snippet: string | null
	attachments: EmailAttachment[]
	recipients: string[]
	cc: string[]
	received: boolean
	field: string | null
	fields: string[]
	old_value: string | null
	new_value: string | null
}

// buzz.api.notifications.get_notifications: newest first.
export interface NotificationItem {
	name: string
	kind: "comment" | "reply" | "mention" | "update"
	actor: string
	actor_image: string | null
	snippet: string | null
	creation: string
	read: boolean
	reference_doctype: string
	reference_name: string
	title: string | null
	event_title: string | null
	link: string | null
}

export interface TeamMember {
	user: string
	full_name: string | null
	email: string | null
	user_image: string | null
	team_role: string
}

// Rows from buzz.api.teams.get_my_teams: the session user's enabled memberships
// with the team title, logo and members joined on.
export interface TeamOption {
	name: string
	team_name: string
	logo: string | null
	slug: string | null
	is_published: boolean
	accept_community_submissions: boolean
	is_personal: boolean
	short_description: string | null
	upcoming_event_count: number
	team_role: string
	members: TeamMember[]
	feature_flags: Record<string, boolean>
}

// An event another team asked a community to list.
export interface CommunityRequest {
	name: string
	creation: string
	event: string | null
	is_external_event: boolean
	event_url: string | null
	event_title: string
	event_route: string | null
	start_date: string | null
	start_time: string | null
	place: string | null
	banner_image: string | null
	event_team: string | null
	event_team_name: string | null
	event_team_logo: string | null
	community: string
	community_name: string
	status: string
	submitted_by: string | null
	submitter_name: string | null
	review_note: string | null
}

export interface CommunityQueue {
	pending: CommunityRequest[]
	approved: CommunityRequest[]
}

// Someone invited by email who has not accepted yet, so has no User row.
export interface TeamInvite {
	email: string
	team_role: string
}

/** What the invite page shows before the person answers. */
export interface TeamInviteDetails {
	team_name: string
	team_logo: string | null
	team_role: string
	inviter: string
	email: string
	needs_login: boolean
}

export interface TeamOverview {
	name: string
	team_name: string
	slug: string | null
	logo: string | null
	is_published: boolean
	accept_community_submissions: boolean
	public_url: string | null
	short_description: string | null
	about: string | null
	// An uploaded share image, then the one Buzz drew; the shared link shows the first it has.
	meta_image: string | null
	og_image: string | null
	share_title: string
	share_description: string
	links: EventExternalLink[]
	my_role: string
	members: TeamMember[]
	invites: TeamInvite[]
	tax_details: TeamTaxDetails
}

export interface TeamTaxDetails {
	legal_name: string | null
	tax_id: string | null
	billing_address: string | null
}

// buzz.api.teams.invite_members: one row per address, saying which route it took.
export interface InviteOutcome {
	email: string
	status: "added" | "invited" | "already_a_member"
	full_name?: string | null
}

// buzz.api.booking.invites.get_invite: what the guest sees behind an invite link.
export interface GuestInvite {
	event_title: string
	start_date: string | null
	start_time: string | null
	venue: string | null
	ticket_type: string
	status: "Invited" | "Confirmed" | "Rejected"
	first_name: string | null
	last_name: string | null
}

// buzz.api.booking.invites.send_invites and add_guests: one row per new address.
export interface GuestInviteOutcome {
	email: string
	status: "invited" | "added" | "registered" | "already invited"
	booking: string | null
}

// buzz.api.events.get_my_events: events the user's teams host, plus events they
// hold a ticket to. is_host separates the two.
export interface MyEvent {
	name: string
	title: string
	route: string | null
	start_date: string | null
	end_date: string | null
	start_time: string | null
	end_time: string | null
	venue: string | null
	medium: string | null
	banner_image: string | null
	allow_editing_talks_after_acceptance: boolean
	is_published?: boolean
	is_host: boolean
	/** A team of the user co-hosts it; `is_host` says whether it also gave them access. */
	is_co_host?: boolean
	is_attendee: boolean
	team: string | null
	team_name: string | null
	team_logo: string | null
}

/** buzz.api.booking.get_booking_summary: one ticket type per line, add-ons beneath. */
export interface BookingLine {
	label: string
	quantity: number
	amount: number
	add_ons: BookingLine[]
}

export interface BookingSummary {
	name: string
	booked_by: string | null
	status: string
	payment_status: string
	payment_method: string | null
	is_offline: boolean
	currency: string
	booked_on: string
	lines: BookingLine[]
	net_amount: number
	discount_amount: number
	coupon_code: string | null
	tax_amount: number
	tax_label: string | null
	tax_percentage: number
	total_amount: number
}

/** buzz.api.booking.get_booking_details, narrowed to what the booker's receipt acts on. */
export interface BookingDetails {
	doc: { name: string; status: string; docstatus: number }
	tickets: DashboardTicket[]
	event: { free_event: boolean }
	can_request_cancellation: boolean
	cancellation_request: { cancel_full_booking: boolean; creation: string } | null
	cancellation_requested_tickets: string[]
	cancelled_tickets: string[]
	invoice_available: boolean
}

/** An Event Booking row the session user made, for the event drawer. */
export interface MyBooking {
	name: string
	status: string
	docstatus: number
	payment_method: string | null
	request_type: "Approval" | "Waitlist" | "" | null
}

/** buzz.api.teams.get_team_events: a calendar row, the team's own or one its community approved. */
export interface TeamEvent extends MyEvent {
	is_community_request: boolean
	is_external: boolean
	event_url: string | null
}

export interface MyEvents {
	upcoming: MyEvent[]
	past: MyEvent[]
}

export interface GuestAddOn {
	title: string
	value: string | null
}

// buzz.api.events.get_event_guests: one row per submitted ticket, not per person.
export interface EventGuest {
	name: string
	attendee_name: string | null
	attendee_email: string | null
	ticket_type: string | null
	registered_at: string | null
	add_ons: GuestAddOn[]
	// Today's check-in in the chosen zone, if the guest has arrived.
	checked_in_at?: string | null
	// Where the guest stands at each enabled zone, default first.
	zones: ZoneStatus[]
	booking: string | null
	// Ticket answers first, then the booking's.
	answers: GuestAnswer[]
	tags: TagItem[]
}

export interface GuestAnswer {
	label: string
	value: string
}

// buzz.api.events.get_event_registration_trend
export interface DailyRegistrations {
	date: string
	ticket_type: string | null
	count: number
}

export interface TicketTypeTotal {
	ticket_type: string | null
	count: number
}

export interface RegistrationTrend {
	total: number
	per_day: DailyRegistrations[]
	by_ticket_type: TicketTypeTotal[]
}

export interface GuestZone {
	name: string
	title: string
	color?: TagColor
	is_default?: boolean
	// Guests checked in at the zone, out of the tickets it lets in.
	checked_in?: number
	eligible?: number
}

export interface CheckInDay {
	date: string
	count: number
}

export interface ZoneSummary extends GuestZone {
	color: TagColor
	// Guests checked in on each day with a scan here, oldest first.
	days: CheckInDay[]
}

export interface CheckInSummary {
	title: string | null
	start_date: string | null
	end_date: string | null
	total: number
	checked_in: number
	zones: ZoneSummary[]
	// Every day with a scan, oldest first, days outside the event too.
	days: CheckInDay[]
	// Today's arrivals every 15 minutes, up to now; null when today is not an event day.
	arrivals: CheckInArrivals[] | null
}

export interface CheckInArrivals {
	time: string
	count: number
}

export interface ZoneStatus {
	name: string
	title: string
	allowed: boolean
	checked_in_at: string | null
}

export interface EventGuests {
	title: string | null
	start_date: string | null
	start_time: string | null
	end_date: string | null
	venue: string | null
	route: string | null
	total: number
	matched: number
	checked_in: number
	checked_in_any_zone: number
	end_time: string | null
	is_live: boolean
	guests: EventGuest[]
	has_next_page: boolean
	filter_fields: FilterField[]
	zones: GuestZone[]
	// The team's guest tags, which the guest drawer offers, and the team it makes new ones in.
	team: string | null
	tags: TagItem[]
	can_tag: boolean
}

export interface EventCheckIn {
	name: string
	ticket: string
	attendee_name: string | null
	attendee_email: string | null
	ticket_type: string | null
	zone: string | null
	zone_title: string | null
	zone_color: TagColor | null
	date: string
	checked_in_at: string
	// Who scanned the ticket in.
	checked_in_by: string | null
}

export interface EventCheckIns {
	check_ins: EventCheckIn[]
	has_next_page: boolean
	// Every day with a scan, newest first.
	days: { date: string; count: number }[]
	filter_fields: FilterField[]
}

export interface VerificationMethods {
	email: boolean
	phone: boolean
}

export interface VenueLocation {
	venue_name: string
	label: string | null
	address: string | null
	latitude: number | null
	longitude: number | null
	map_link: string | null
}

// A single venue lists itself as its only location.
export interface VenueDetails {
	name: string
	venue_name: string
	address: string | null
	map_link: string | null
	has_multiple_locations: boolean
	locations: VenueLocation[]
}

// One name under "Hosted by": the event's team, or one of its co-hosts.
export type CoHostStatus = "Accepted" | "Pending" | "Declined"

/** `host` names an Event Host when `kind` is manual, an email when invited, else a Buzz Team. */
export interface EventHostRef {
	host: string
	label: string
	logo: string | null
	kind: "manual" | "team" | "person" | "email"
	status: CoHostStatus
	url: string | null
	access: Partial<Record<EventSection, SectionLevel | null>>
}

export interface CoHostCandidate {
	team: string
	label: string
	logo: string | null
	kind: "team" | "person"
	subtitle: string | null
	managed: boolean
}

export interface CoHostInvite {
	event_title: string
	host_name: string
	inviter: string
	email: string
	has_account: boolean
}

export interface CoHostedEvent {
	event: string
	title: string
	route: string | null
	start_date: string | null
	end_date: string | null
	host: EventHostRef | null
	status: "Accepted" | "Pending"
	access: Partial<Record<EventSection, SectionLevel | null>>
}

export interface EventExternalLink {
	icon: string | null
	label: string
	url: string
}

// buzz.api.events.get_event: one event with everything its manage page edits.
export interface EventDetail {
	name: string
	title: string
	route: string | null
	team: string | null
	modified: string
	start_date: string | null
	end_date: string | null
	start_time: string | null
	end_time: string | null
	time_zone: string | null
	short_description: string | null
	about: string | null
	banner_image: string | null
	allow_editing_talks_after_acceptance: boolean
	medium: string | null
	venue: VenueDetails | null
	meeting_link: string | null
	is_published: boolean
	show_countdown: boolean
	show_guest_count: boolean
	guest_count: number | null
	external_registration_page: boolean
	// Null once the event is over.
	countdown: { starts_at: string; ends_at: string } | null
	primary_host: EventHostRef | null
	co_hosts: EventHostRef[]
	external_links: EventExternalLink[]
	topics: string[]
	can_write: boolean
}

// A ticket the user holds, flattened with the context its event carries.
export interface TicketStub {
	name: string
	attendee_name: string
	attendee_email: string | null
	ticket_type: string
	qr_code: string | null
	// A ticket issued outside a booking has none.
	booking: string | null
	// Event columns come over a link hop, so a deleted event leaves them null.
	event_title: string | null
	start_date: string | null
	start_time: string | null
	end_date: string | null
}

// A ticket whose event row still resolves — the only kind the ticket UI can draw.
export type TicketWithEvent = TicketStub & {
	event_title: string
	venue: string | null
}

// buzz.api.tickets.get_ticket_details. doc, event and booking pass through as whole
// documents, so only the fields the drawer reads are typed.
export interface TicketDetails {
	doc: {
		name: string
		first_name: string | null
		last_name: string | null
		attendee_name: string
		attendee_email: string | null
		ticket_type: string
		qr_code: string | null
		booking: string | null
		creation: string
	}
	add_ons: TicketAddOnDetail[]
	event: { name: string; title: string; route: string | null; ticket_print_format: string | null }
	venue: string | null
	// Null for an attendee who did not pay for the ticket themselves.
	booking: {
		name: string
		user: string | null
		owner: string
		total_amount: number
		currency: string
	} | null
	ticket_type: { title: string }
	can_transfer_ticket: boolean
	can_change_add_ons: boolean
	zoom_join_url: string | null
}

export interface TicketAddOnDetail {
	id: string
	title: string | null
	value: string | null
	price: number | null
	currency: string | null
	user_selects_option: boolean
	// The event's choices for an add-on the attendee picks an option of.
	options: string[]
}

// Languages served by the translation API (not a Buzz DocType).
export interface Language {
	name: string
	language_name: string
	language_code: string
}

// Ticket add-on rows come back with the add-on definition joined on, so they
// carry an id, title and selectable options on top of the stored fields.
export interface TicketAddOn extends TicketAddOnValue {
	id?: string
	title?: string
	user_selects_option?: 0 | 1 | boolean
	options?: string[]
}

// Tickets rendered in the dashboard carry the joined add-on rows.
export interface DashboardTicket extends EventTicket {
	add_ons?: TicketAddOn[]
}

// Booking-form view models (shapes assembled client-side, not stored DocTypes).

export interface AvailableTicketType {
	name: string | number
	event?: string
	title?: string
	price?: number
	currency?: string
	description?: string
	remaining_tickets?: number
	max_tickets_available?: number
	free_add_ons?: string[]
	add_ons?: string[]
	prices?: { currency: string; price: number }[]
	price_note?: string
	category?: string | null
	needs_approval?: boolean
	waitlisted?: boolean
}

// buzz.api.booking.hold_tickets
export interface TicketHold {
	hold_token: string
	expires_in_seconds: number | null
	remaining: Record<string, number>
	waitlisted: string[]
}

// buzz.api.booking.get_event_booking_data: categories that hold an available ticket type.
export interface BookingTicketCategory {
	name: string
	title: string
	description: string | null
}

export interface AvailableAddOn {
	name: string
	title?: string
	description?: string
	price?: number
	currency?: string
	prices?: { currency: string; price: number }[]
	price_note?: string
	options?: string[]
	user_selects_option?: 0 | 1 | boolean
	// Event Ticket Type names it is offered with; empty means all.
	ticket_types?: string[]
}

export interface AttendeeAddOnSelection {
	selected: boolean
	option: string | null
}

export interface BookingAttendee {
	id: number
	first_name: string
	last_name: string
	email: string
	ticket_type?: string
	add_ons?: Record<string, AttendeeAddOnSelection>
	custom_fields?: Record<string, any>
	[key: string]: any
}

export interface OfflineMethod {
	name?: string
	title: string
	description?: string
	collect_payment_proof?: 0 | 1 | boolean
	custom_fields?: FrappeField[]
}

// buzz.api.booking.get_discount: coupon_code is null when an automatic coupon applied.
export interface DiscountQuote {
	discount_amount: number
	coupon_code: string | null
	error: string | null
	offer_name: string | null
}

// buzz.api.communications: a message sent (or scheduled) to an event's guests, speakers or sponsors.
export type CommunicationAudience = "Guests" | "Speakers" | "Sponsors"

export interface CommunicationItem {
	name: string
	audience: CommunicationAudience
	// JSON conditions, as the audience's list page sends them.
	filters: string
	subject: string
	message: string
	recipient_count: number
	scheduled_at: string | null
	sent_by: string
	creation: string
}

export interface EventCommunications {
	title: string | null
	can_write: boolean
	can_edit_settings: boolean
	support_email: string | null
	// The filters each audience's own list page offers.
	filter_fields: Record<CommunicationAudience, FilterField[]>
	communications: CommunicationItem[]
}

// What the composer holds between the inline box and the Advanced drawer.
export interface CommunicationDraft {
	audience: CommunicationAudience
	conditions: Condition[]
	subject: string
	message: string
	scheduled_at: string
}

// buzz.api.sponsorships.get_event_sponsorships: an event's sponsorship Buzz Form, as read
// on the manage page.
export interface EnquiryFormState {
	name: string
	closed: boolean
	link: string | null
}

export interface CurrencyItem {
	name: string
	symbol: string | null
	number_format: string | null
}

export interface PaymentGatewayLogo {
	name: string
	logo: string
	logo_dark: string
}

export interface TierPrice {
	currency: string
	price: number
}

export interface SponsorshipTierItem {
	name: string
	title: string
	prices: TierPrice[]
	/** 0 means unlimited. */
	slots: number
	enabled: boolean
	perks: string | null
	sponsor_count: number
}

export interface EventSponsorItem {
	name: string
	company_name: string
	company_logo: string | null
	website: string | null
	country: string | null
	contact_email: string | null
	enquiry: string | null
	tier: string | null
	tier_title: string
	tags: TagItem[]
}

// buzz.api.tags: a team's tag for one kind of record.
export type TagColor =
	| "gray"
	| "red"
	| "orange"
	| "amber"
	| "yellow"
	| "green"
	| "teal"
	| "cyan"
	| "blue"
	| "violet"
	| "purple"
	| "pink"

export interface TagItem {
	name: string
	label: string
	color: TagColor
}

export interface EnquiryAnswer {
	label: string
	value: string | null
	fieldtype: string | null
}

export interface EnquiryDetail {
	name: string
	company_name: string
	company_logo: string | null
	status: string
	tier: string | null
	tier_title: string
	website: string | null
	country: string | null
	phone: string | null
	contact: string | null
	creation: string
	modified: string
	sponsor: string | null
	answers: EnquiryAnswer[]
}

// buzz.api.sponsorships.get_user_sponsorship_inquiries: one of the user's own enquiries.
export interface SponsorshipListItem {
	name: string
	company_name: string
	// The confirmed sponsor's logo once there is one, the enquiry's until then.
	company_logo: string | null
	event: string
	// Joined over the event link, so a deleted event leaves them empty.
	event_title: string | null
	start_date: string | null
	start_time: string | null
	end_date: string | null
	venue: string | null
	banner_image: string | null
	tier: string | null
	tier_title: string
	tier_price: number | null
	tier_currency: string | null
	status: string
	creation: string
	sponsor: string | null
	has_sponsor: boolean
}

// An enquiry whose event row still resolves — the only kind the timeline can place.
export type SponsorshipWithEvent = SponsorshipListItem & { event_title: string }

export interface EventEnquiryItem {
	name: string
	company_name: string
	company_logo: string | null
	website: string | null
	status: string
	tier: string | null
	tier_title: string
	tier_price: number | null
	tier_currency: string | null
	creation: string
}

export interface EventSponsorships {
	title: string
	can_write: boolean
	form: EnquiryFormState | null
	tiers: SponsorshipTierItem[]
	sponsors: EventSponsorItem[]
	team: string
	tags: TagItem[]
	import_enabled: boolean
}

export interface EventSponsors {
	total: number
	sponsors: EventSponsorItem[]
	filter_fields: FilterField[]
}

export interface EventEnquiries {
	total: number
	matched: number
	enquiries: EventEnquiryItem[]
	has_next_page: boolean
	filter_fields: FilterField[]
}

export interface TicketTypePrice extends TierPrice {
	tickets_sold?: number
}

// buzz.api.events.get_event_ticket_types: the ticket types an event sells, for its Tickets page.
export interface TicketCategoryItem {
	name: string
	title: string
	description: string | null
	sort_order: number
}

export interface TicketTypeItem {
	name: string
	title: string
	description: string | null
	category: string | null
	max_tickets_available: number
	auto_unpublish_after: string | null
	is_published: boolean
	is_hidden: boolean
	requires_approval: boolean
	enable_waitlist: boolean
	tickets_sold: number
	prices: TicketTypePrice[]
}

export interface EventPayouts {
	team: string
	// The one this event splits payments through.
	gateway: string
	// Owners only.
	can_manage: boolean
	// Null until the team submits its details.
	status: PayoutStatus | null
	// A paid ticket type cannot go on sale.
	paid_tickets_blocked: boolean
	// The team's payout account being removed, or already removed with no new one active.
	removal: EventRemoval | null
}

export type RemovalStatus = "Scheduled" | "Removed"

export interface EventRemoval {
	status: RemovalStatus
	remove_at: string
	// Whether this event's registration is closed by it.
	closes_event: boolean
}

export interface CurrencyAmount {
	currency: string
	amount: number
}

export interface RemovalEvent {
	name: string
	title: string
	is_published: boolean
	start_date: string | null
	tickets_sold: number
	money_on_hold: CurrencyAmount[]
	// When the first of the money goes.
	hold_until: string | null
	open_requests: number
}

export interface RemovalImpact {
	// The events the removal closes.
	events: RemovalEvent[]
	// Events it leaves open that still hold money or an open request.
	other_events: RemovalEvent[]
	money_on_hold: CurrencyAmount[]
	open_requests: number
}

export interface RemovalPreview extends RemovalImpact {
	remove_at: string
}

export interface PayoutRemoval extends RemovalImpact {
	name: string
	status: RemovalStatus
	remove_at: string
	account: PayoutAccount
	// A new account, which replaces `account` once active.
	next_account: PayoutAccount | null
}

export interface PayoutGateway {
	name: string
	terms_url: string | null
	privacy_url: string | null
	// This site's own policy.
	site_privacy_url: string | null
}

// Incomplete: the first submission was refused, so the form is still to be sent.
// Approved: the gateway said yes but cannot pay the account yet.
export type PayoutStatus =
	| "Incomplete"
	| "Pending"
	| "Approved"
	| "Active"
	| "Needs Clarification"
	| "Suspended"

export interface PayoutRequirement {
	field_reference?: string
	reason_code?: string
}

export interface PayoutAccount {
	name: string
	gateway: string
	status: PayoutStatus
	bank_name: string | null
	bank_account_last4: string | null
	requirements: PayoutRequirement[]
}

// Mirrors LinkedAccountDetails in bwh_payments. Only the last four digits of the bank account are stored.
export interface PayoutDetails {
	business_type: string
	business_category: string
	business_subcategory: string
	legal_name: string
	contact_name: string
	email: string
	phone: string
	pan: string
	gstin: string | null
	address: {
		line1: string
		line2: string | null
		city: string
		state: string
		postal_code: string
		country: string
	}
	bank_account_number: string
	ifsc_code: string
	beneficiary_name: string
	terms_accepted: true
	sharing_accepted: true
}

// What the gateway holds. Null where it returns nothing.
export interface SavedPayoutDetails {
	legal_name: string | null
	contact_name: string | null
	email: string | null
	phone: string | null
	beneficiary_name: string | null
	ifsc_code: string | null
	bank_account_last4: string | null
}

export interface BankBranch {
	bank: string
	branch: string
}

export interface EventTicketTypes {
	title: string
	can_write: boolean
	registration_link: string | null
	registration_form: string | null
	registrations_closed: boolean
	allow_guest_booking: boolean
	guest_verification_method: string
	requires_approval: boolean
	enable_waitlist: boolean
	apply_tax: boolean
	tax_inclusive: boolean
	tax_label: string
	tax_percentage: number
	team_legal_name: string | null
	team_tax_id: string | null
	has_team_tax_details: boolean
	can_edit_team: boolean
	categories: TicketCategoryItem[]
	ticket_types: TicketTypeItem[]
	payment_providers: PaymentProviderItem[]
	// Null while this event's payments are not split with its team.
	payouts: EventPayouts | null
	revenue: CurrencyRevenue[]
	add_ons: AddOnItem[]
}

export interface AddOnItem {
	name: string
	title: string
	description: string | null
	price: number
	currency: string
	enabled: boolean
	user_selects_option: boolean
	options: string[]
	// Event Ticket Type names; empty means all.
	ticket_types: string[]
}

export interface CurrencyRevenue {
	currency: string
	collected: number
	refunded: number
	bookings: number
	tickets: number
}

export interface PaymentProviderItem {
	name: string
	is_default: boolean
}

export type EventSection =
	| "details"
	| "guests"
	| "ticketing"
	| "payments"
	| "talks"
	| "sponsors"
	| "communications"

export type SectionLevel = "View" | "Edit"

// buzz.api.events.collaborators.get_event_access: null means no access to that section.
export type EventAccess = Record<EventSection, SectionLevel | null>

export type AccessSection = keyof EventAccess

// A `Buzz Event Collaborator` row; a blank level is no access.
export type EventCollaborator = {
	name: string
	email: string
	user: string | null
	status: "Pending" | "Accepted" | "Revoked"
} & { [Section in EventSection as `${Section}_access`]: SectionLevel | "" }

export type CouponStatus = "Active" | "Disabled" | "Used up" | "Ended" | "Scheduled"

export interface CouponItem {
	name: string
	coupon_type: "Promo Code" | "Automatic" | "Access Code"
	/** Typed at checkout for a promo or access code; the offer name for an automatic one. */
	code: string
	description: string | null
	enabled: boolean
	discount_type: "Percentage" | "Flat Amount" | "None"
	discount_percentage: number
	discount_amounts: TierPrice[]
	applies_to_all_ticket_types: boolean
	ticket_types: string[]
	minimum_requirement: "None" | "Minimum Order Amount" | "Minimum Ticket Count"
	minimum_order_amounts: TierPrice[]
	minimum_ticket_count: number
	/** 0 means unlimited. */
	usage_limit: number
	once_per_buyer: boolean
	starts_on: string | null
	expires_on: string | null
	times_used: number
	status: CouponStatus
}

export interface CouponTicketType {
	name: string
	title: string
	prices: TierPrice[]
	is_hidden?: boolean
}

export interface EventCoupons {
	title: string
	can_write: boolean
	registration_link: string | null
	/** The last day a coupon can run to. */
	end_date: string | null
	coupons: CouponItem[]
	ticket_types: CouponTicketType[]
	discounted: { currency: string; amount: number }[]
}

// buzz.api.booking.requests
export type RequestType = "Approval" | "Waitlist"

export type RequestStatus =
	| "Requested"
	| "Waitlisted"
	| "Payment Pending"
	| "Rejected"
	| "Confirmed"

export interface RegistrationRequest {
	name: string
	status: RequestStatus
	request_type: RequestType
	docstatus: 0 | 1 | 2
	// Waitlist rank within its ticket type, waiting rows only.
	position: number | null
	// Null on a Payment Pending row once the payment window has lapsed.
	offer_expires_at: string | null
	buyer_name: string | null
	buyer_email: string | null
	total_amount: number
	currency: string | null
	requested_at: string
	attendees: { full_name: string; email: string | null; ticket_type: string }[]
	answers: { label: string | null; value: string | null }[]
}

export interface RequestCounts {
	pending: number
	waiting: number
	// Unsold seats by ticket type title, only for ticket types with people waiting.
	seats_free: Record<string, number>
}

// buzz.api.transactions: bookings that took, or are waiting on, money.
export interface TransactionRow {
	name: string
	created_at: string
	buyer_name: string | null
	buyer_email: string | null
	tickets: number
	total_amount: number
	currency: string | null
	payment_method: string | null
	payment_status: string | null
	refund_status: string | null
	payment_id: string | null
}

export interface TransactionsPage {
	title: string | null
	currencies: string[]
	total: number
	matched: number
	transactions: TransactionRow[]
	has_next_page: boolean
	filter_fields: FilterField[]
}

export interface TransactionBuyer {
	name: string | null
	email: string | null
	phone: string | null
	user: string | null
	business_name: string | null
	tax_id: string | null
	billing_state: string | null
	billing_address: string | null
	invoice_requested: boolean
}

export interface TransactionAmounts {
	net_amount: number
	discount_amount: number
	coupon_code: string | null
	access_code: string | null
	tax_label: string | null
	tax_percentage: number
	tax_amount: number
	total_amount: number
	refunded_amount: number
	net_received: number
}

export interface TransactionLineItem {
	attendee_name: string | null
	attendee_email: string | null
	ticket_type: string | null
	amount: number
	add_ons: string[]
	add_on_items: { title: string; price: number }[]
	add_on_total: number
}

export interface TransactionPayment {
	name: string
	payment_gateway: string | null
	payment_id: string | null
	order_id: string | null
	amount: number
	currency: string | null
	payment_received: boolean
	created_at: string
}

export interface TransactionRefund {
	name: string
	refund_id: string | null
	amount: number
	status: string | null
	created_at: string
	tickets: string[]
	cancellation_request: string | null
}

export interface TransactionTicket {
	name: string
	attendee_name: string | null
	attendee_email: string | null
	ticket_type: string | null
	add_ons: string[]
	checked_in: boolean
}

// An Additional Field row as saved; its shape follows each event's form.
export interface TransactionAnswer {
	fieldname?: string
	label?: string | null
	value?: unknown
	fieldtype?: string | null
}

export interface RefundableTicket {
	ticket: string
	attendee: string | null
	ticket_type: string | null
	amount: number
}

export interface OpenCancellationRequest {
	name: string
	asked_on: string
	full_booking: boolean
	// Empty for a full-booking request.
	tickets: string[]
	refund_in_progress: boolean
}

export interface TransactionRefunding {
	can_refund: boolean
	reason: string | null
	remaining: number
	refund_by: string | null
	tickets: RefundableTicket[]
	cancellation_request: OpenCancellationRequest | null
}

export interface RefundResult {
	status: string
}

export interface CancellationAnswer {
	name: string
	outcome: "declined" | "refunded" | "cancelled"
	amount: number
	refund_status: string | null
}

export interface TransactionDetail {
	name: string
	created_at: string
	modified_at: string
	currency: string | null
	payment_status: string | null
	refund_status: string | null
	status: string | null
	payment_method: string | null
	offline_payment_method: string | null
	buyer: TransactionBuyer
	amounts: TransactionAmounts
	line_items: TransactionLineItem[]
	payments: TransactionPayment[]
	refunds: TransactionRefund[]
	tickets: TransactionTicket[]
	utm: { utm_name: string | null; value: string | null }[]
	answers: TransactionAnswer[]
	// Null for those who may not refund.
	refunding: TransactionRefunding | null
}

export interface CurrencySummary {
	currency: string
	collected: number
	refunded: number
	net: number
	tax: number
	discounts: number
	bookings: number
	tickets: number
	average_order_value: number
}

export interface DailyRevenue {
	date: string
	currency: string | null
	collected: number
	refunded: number
	bookings: number
}

export interface TransactionSummary {
	currencies: CurrencySummary[]
	daily: DailyRevenue[]
	pending_verification: { currency: string | null; bookings: number; amount: number }[]
	by_payment_method: {
		currency: string | null
		payment_method: string | null
		bookings: number
		amount: number
	}[]
}
