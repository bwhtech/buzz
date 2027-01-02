app_name = "buzz"
app_title = "Buzz"
app_publisher = "BWH Studios"
app_description = "Event Management App built on Frappe"
app_email = "hussain@buildwithhussain.com"
app_license = "agpl-3.0"

# Apps
# ------------------

required_apps = ["bwhtech/bwh_payments"]

export_python_type_annotations = True

# Require all whitelisted methods to have type annotations
require_type_annotated_api_methods = True

after_install = "buzz.install.after_install"

before_uninstall = "buzz.uninstall.before_uninstall"


# /<city> pages: claimed only for a city some venue names, when no page or document lives there.
# Markdown views and feeds of public pages, for AI agents and feed readers.
page_renderer = [
	"buzz.www.markdown_pages.MarkdownPageRenderer",
	"buzz.www.feeds.FeedPageRenderer",
	"buzz.events.doctype.event_venue.city_page.CityPageRenderer",
]

website_route_rules = [
	{"from_route": "/events/<event_route>/schedule", "to_route": "event/schedule"},
	{"from_route": "/events/<event_route>", "to_route": "event"},
	{"from_route": "/@<username>", "to_route": "user_profile"},
	{"from_route": "/pay/<order_id>", "to_route": "pay"},
	{"from_route": "/b", "to_route": "dashboard"},
	{"from_route": "/b/<path:app_path>", "to_route": "dashboard"},
]

# Keep old /dashboard/* links working: redirect to the shortened /b/* scheme.
# Ordered specific -> catch-all; the first matching source wins.
# forward_query_parameters is required on every rule: without it the query
# string is dropped, which would strip the access token off guest booking
# confirmation links.
website_redirects = [
	{
		"source": r"/dashboard/events/([^/]+)/forms/([^/]+)",
		"target": r"/b/\1/\2",
		"forward_query_parameters": True,
	},
	{
		"source": r"/dashboard/book-tickets/(.+)",
		"target": r"/b/register/\1",
		"forward_query_parameters": True,
	},
	{"source": r"/dashboard/(.*)", "target": r"/b/\1", "forward_query_parameters": True},
	# Additional event pages used to have their own URL; they are tabs on the event page now.
	{
		"source": r"/events/([^/]+)/(?!schedule(\.md)?$)[^/]+",
		"target": r"/events/\1",
		"forward_query_parameters": True,
	},
	# Profiles moved from /u/<username> to /@<username>.
	{"source": r"/u/([^/]+)", "target": r"/@\1", "forward_query_parameters": True},
	# Bare /dashboard has no trailing slash for the catch-all above to match, and
	# www/dashboard.html would otherwise serve the SPA shell under the wrong base.
	{"source": r"/dashboard", "target": "/b", "forward_query_parameters": True},
	# /b/account was folded into /b/manage; an id in the old path opens its drawer there.
	{
		"source": r"/b/account/proposals/([^/]+)",
		"target": r"/b/manage/proposals?proposal=\1",
		"forward_query_parameters": True,
	},
	{
		"source": r"/b/account/proposals",
		"target": r"/b/manage/proposals",
		"forward_query_parameters": True,
	},
	{
		"source": r"/b/account/sponsorships/([^/]+)",
		"target": r"/b/manage/sponsorship?enquiry=\1",
		"forward_query_parameters": True,
	},
	{
		"source": r"/b/account/sponsorships",
		"target": r"/b/manage/sponsorship",
		"forward_query_parameters": True,
	},
	{
		"source": r"/b/account/tickets/([^/]+)",
		"target": r"/b/manage/events?ticket=\1",
		"forward_query_parameters": True,
	},
	{
		"source": r"/b/account/bookings/([^/]+)",
		"target": r"/b/manage/events?booking=\1",
		"forward_query_parameters": True,
	},
	{
		"source": r"/b/account(/.*)?",
		"target": r"/b/manage/events",
		"forward_query_parameters": True,
	},
	# The event's Registrations page was renamed to Tickets.
	{
		"source": r"/b/manage/events/([^/]+)/registrations",
		"target": r"/b/manage/events/\1/tickets",
		"forward_query_parameters": True,
	},
]

update_website_context = ["buzz.www.route_meta.apply_route_meta"]

# Scheduled Tasks
# ---------------

scheduler_events = {
	"all": [
		"buzz.hosted_payments.webhook_ping.retry_due_pings",
	],
	"hourly": [
		"buzz.ticketing.doctype.ticket_hold.ticket_hold.delete_expired_holds",
		"buzz.playground.cleanup.delete_expired_sandboxes",
	],
	"daily": [
		"buzz.tasks.unpublish_ticket_types_after_last_date",
		"buzz.tasks.send_event_reminders",
		"buzz.tasks.send_feedback_requests",
		"buzz.telemetry_scan.send_site_profile",
		# Teams' share images count their upcoming events, which drift as days pass
		"buzz.events.community_og_image.enqueue_all_published",
		"buzz.events.city_og_image.enqueue_all_cities",
		"buzz.api.community_communications.automations.schedule_event_reminders",
		"buzz.api.community_communications.automations.schedule_event_digests",
		"buzz.email_log.keep_scheduled_emails",
	],
	"cron": {
		"*/5 * * * *": [
			"buzz.api.community_communications.dispatcher.dispatch_due_communications",
			"buzz.email_log.sync_statuses",
		],
		"0 1 * * *": [
			"buzz.events.doctype.payout_account_removal.payout_account_removal.remove_due_accounts"
		],
	},
}

# Testing
# -------

before_tests = "buzz.install.before_tests"


doc_events = {
	"User": {
		"after_insert": [
			"buzz.utils.add_buzz_user_role",
			"buzz.events.doctype.buzz_team.buzz_team.create_personal_team_on_signup",
			"buzz.api.onboarding.services.mark_pending_on_signup",
		],
		"on_update": [
			"buzz.events.doctype.speaker_profile.speaker_profile.update_speaker_display_name",
			"buzz.events.profile_og_image.enqueue_for_user",
		],
	},
	"Gateway Payment Request": {"on_update": "buzz.hosted_payments.webhook_ping.sync_hosted_payment"},
	"Currency": {
		"on_update": "buzz.api.payments.currencies.clear_currency_cache",
		"on_trash": "buzz.api.payments.currencies.clear_currency_cache",
	},
	"Website Route Meta": {
		"on_update": "buzz.www.route_meta.clear_route_meta_cache",
		"on_trash": "buzz.www.route_meta.clear_route_meta_cache",
		"after_rename": "buzz.www.route_meta.clear_route_meta_cache",
	},
	# Team-direct doctypes. Descendants derive their team through their event link.
	**{
		doctype: {"validate": "buzz.events.doctype.buzz_team.buzz_team.set_team_from_sole_membership"}
		for doctype in ("Buzz Event", "Event Venue", "Event Host", "Event Template", "Buzz Campaign")
	},
}

doc_events["Buzz Event"].update(
	{
		"on_update": [
			"buzz.events.buzz_events_listing.enqueue_push",
			"buzz.api.booking.cache.invalidate_for_event",
			"buzz.events.city_og_image.enqueue_for_event",
			"buzz.api.community_communications.automations.on_event_published",
		],
		"on_trash": [
			"buzz.events.buzz_events_listing.enqueue_remove",
			"buzz.api.booking.cache.invalidate_for_event",
			"buzz.events.city_og_image.enqueue_for_event",
		],
		"after_rename": ["buzz.api.booking.cache.invalidate_for_event"],
	}
)

doc_events["Event Venue"].update(
	{
		"on_update": ["buzz.events.city_og_image.enqueue_for_venue"],
		"on_trash": ["buzz.events.city_og_image.enqueue_for_venue"],
	}
)

booking_metadata_doctypes = [
	"Event Ticket Type",
	"Event Ticket Category",
	"Ticket Add-on",
	"Offline Payment Method",
	"Buzz Custom Field",
	"Buzz Form",
	"Event Check-in Zone",
]
for _doctype in booking_metadata_doctypes:
	for _event in ("on_update", "on_trash", "after_rename"):
		doc_events.setdefault(_doctype, {}).setdefault(_event, []).append(
			"buzz.api.booking.cache.invalidate_for_event_child"
		)

# A payout account removal closes events that sell something paid through its gateway.
doc_events["Buzz Event"]["on_update"].append(
	"buzz.events.doctype.payout_account_removal.closing.settle_saved_event"
)
for _doctype in ("Event Ticket Type", "Ticket Add-on"):
	for _event in ("on_update", "after_delete"):
		doc_events[_doctype].setdefault(_event, []).append(
			"buzz.events.doctype.payout_account_removal.closing.settle_sold_event"
		)
doc_events["Gateway Linked Account"] = {
	"on_update": "buzz.events.doctype.payout_account_removal.payout_account_removal.on_linked_account_update"
}

# Records a Buzz Tag can be applied to; deleting one also removes its tags.
taggable_doctypes = [
	"Event Sponsor",
	"Buzz Event",
	"Talk Proposal",
	"Buzz Team Membership",
	"Event Ticket",
]
for _doctype in taggable_doctypes:
	doc_events.setdefault(_doctype, {}).setdefault("on_trash", []).append(
		"buzz.events.doctype.buzz_tag.buzz_tag.delete_tag_links"
	)

commentable_doctypes = ["Talk Proposal", "Event Booking", "Event Ticket"]
for _doctype in commentable_doctypes:
	doc_events.setdefault(_doctype, {}).setdefault("on_trash", []).append(
		"buzz.subscriptions.delete_record_subscriptions"
	)
doc_events["Communication"] = {"after_insert": "buzz.comments.notify_team_of_email"}
doc_events["User Invitation"] = {
	"before_insert": "buzz.events.doctype.buzz_team_membership.buzz_team_membership.validate_invitation_before_mailing"
}
doc_events["OAuth Client"] = {"before_validate": "buzz.mcp.token_scope.open_to_every_user"}
doc_events["Email Queue"] = {
	"after_insert": ["buzz.email_log.log_queued_email", "buzz.playground.inbox.capture_email"]
}
doc_events.setdefault("Buzz Team", {})["after_insert"] = "buzz.playground.demo_data.seed_community_requests"
doc_events["Buzz Team"]["on_trash"] = [
	"buzz.events.doctype.community_follower.community_follower.delete_team_followers"
]
doc_events["User"]["on_trash"] = [
	"buzz.events.doctype.community_follower.community_follower.delete_user_follows"
]
for _doctype in ("Buzz Event", "Buzz Team", "User"):
	doc_events[_doctype]["on_trash"].append(
		"buzz.buzz.doctype.buzz_notification_rule.buzz_notification_rule.delete_rules"
	)
for _event in ("on_update", "on_trash"):
	doc_events.setdefault("Language", {}).setdefault(_event, []).append(
		"buzz.api.account.clear_enabled_languages_cache"
	)
	doc_events.setdefault("Social Login Key", {}).setdefault(_event, []).append(
		"buzz.api.auth.clear_social_login_cache"
	)
	doc_events.setdefault("Payment Gateway Profile", {}).setdefault(_event, []).append(
		"buzz.payments.clear_payment_gateway_caches"
	)
# Inbox-only rows, and news Buzz already emails itself such as mentions, send no Frappe email.
notification_skip_email_types = ["Buzz Inbox", "Buzz Mention"]
extend_doctype_class = {"Comment": ["buzz.comments.TeamComment"]}
make_email_body_message = ["buzz.emails.prepare_email_headers"]

fixtures = [
	{"dt": "Role", "filters": {"name": ["in", ["Buzz User", "Event Manager", "Frontdesk Manager"]]}},
	{"dt": "Buzz Theme", "filters": {"is_standard": 1}},
	{"dt": "Event Topic", "filters": {"is_standard": 1}},
	{"dt": "Buzz Schedule Item Type", "filters": {"is_standard": 1}},
	{"dt": "Buzz Schedule Track", "filters": {"is_standard": 1}},
	{
		"dt": "Notification Type",
		"filters": {"name": ["in", ["Buzz Activity", "Buzz Update", "Buzz Inbox", "Buzz Mention"]]},
	},
]

user_invitation = {
	"allowed_roles": {"Event Manager": ["Buzz User"], "Buzz User": ["Buzz User"]},
	"extra_invite_params": ["buzz_team", "buzz_team_role"],
	"after_accept": ["buzz.events.doctype.buzz_team_membership.buzz_team_membership.on_invitation_accepted"],
}


ignore_links_on_delete = [
	"Ticket Cancellation Request",
	"Ticket Add-on Value",
	"Buzz Notification Subscription",
	"Buzz Notification Rule",
	"Community Follower",
	"Buzz Email Log",
]

after_app_install = "buzz.install.after_app_install"

# Each item in the list will be shown as an app in the apps page
add_to_apps_screen = [
	{
		"name": "buzz",
		"logo": "/assets/buzz/images/buzz-logo-rounded.png",
		"title": "Buzz",
		"route": "/b",
		"has_permission": "buzz.api.account.has_app_permission",
	}
]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/events/css/events.css"
# app_include_js = "/assets/buzz/js/events.js"

# include js, css files in header of web template
# web_include_css = "/assets/events/css/events.css"
# web_include_js = "/assets/events/js/events.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "events/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "events/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

jinja = {
	"methods": [
		"buzz.emails.email_event_header",
		"buzz.emails.email_brand",
		"buzz.analytics.posthog_config",
		"buzz.islands.island_script",
		"buzz.playground.playground_boot",
		"buzz.www.site_header.buzz_navbar",
		"buzz.www.discover.footer_cities",
	],
}

# Installation
# ------------

# before_install = "events.install.before_install"

# Uninstallation
# ------------

# before_uninstall = "events.uninstall.before_uninstall"
# after_uninstall = "events.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "events.utils.before_app_install"


# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "events.utils.before_app_uninstall"
after_app_uninstall = "buzz.install.after_app_uninstall"
after_migrate = "buzz.install.on_migrate"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "events.notifications.get_notification_config"

# Permissions
# -----------
# Row-level team isolation. Doctypes with a team column are scoped on it; the rest reach
# their team through their event link. Talk Proposal keeps its own pair of functions, which
# compose the team scope with the speaker carve-out — one function per doctype per hook.

permission_query_conditions = {
	"Buzz Form": "buzz.permissions.derived_query_conditions",
	"Buzz Event": "buzz.permissions.team_query_conditions",
	"Buzz Campaign": "buzz.permissions.team_query_conditions",
	"Event Host": "buzz.permissions.team_query_conditions",
	"Event Template": "buzz.permissions.team_query_conditions",
	"Event Venue": "buzz.permissions.team_query_conditions",
	"Buzz Tag": "buzz.permissions.team_query_conditions",
	"Hosted Payment": "buzz.permissions.team_query_conditions",
	"Hosted Payout": "buzz.permissions.team_query_conditions",
	"Payout Account Removal": "buzz.permissions.team_query_conditions",
	"Buzz Team Settings": "buzz.permissions.team_query_conditions",
	"Community Follower": "buzz.permissions.team_query_conditions",
	"Community Communication": "buzz.permissions.team_query_conditions",
	"Buzz Email Log": "buzz.events.doctype.buzz_email_log.buzz_email_log.get_permission_query_conditions",
	"Additional Event Page": "buzz.permissions.derived_query_conditions",
	"Buzz Coupon Code": "buzz.permissions.derived_query_conditions",
	"Buzz Custom Field": "buzz.permissions.derived_query_conditions",
	"Event Booking": "buzz.permissions.derived_query_conditions",
	"Event Check In": "buzz.permissions.derived_query_conditions",
	"Event Check-in Zone": "buzz.permissions.derived_query_conditions",
	"Event Communication": "buzz.permissions.derived_query_conditions",
	"Event Feedback": "buzz.permissions.derived_query_conditions",
	"Event Sponsor": "buzz.permissions.derived_query_conditions",
	"Event Talk": "buzz.permissions.derived_query_conditions",
	"Event Ticket": "buzz.permissions.derived_query_conditions",
	"Event Ticket Category": "buzz.permissions.derived_query_conditions",
	"Event Ticket Type": "buzz.permissions.derived_query_conditions",
	"Buzz Schedule": "buzz.permissions.derived_query_conditions",
	"Buzz Schedule Track": "buzz.permissions.derived_query_conditions",
	"Buzz Schedule Item Type": "buzz.permissions.item_type_query_conditions",
	"Offline Payment Method": "buzz.permissions.derived_query_conditions",
	"Sponsorship Enquiry": "buzz.permissions.derived_query_conditions",
	"Sponsorship Tier": "buzz.permissions.derived_query_conditions",
	"Ticket Add-on": "buzz.permissions.derived_query_conditions",
	"Ticket Hold": "buzz.permissions.derived_query_conditions",
	"Buzz Event Collaborator": "buzz.permissions.team_query_conditions",
	"Event Payment": "buzz.booking_permissions.booking_query_conditions",
	"Ticket Cancellation Request": "buzz.booking_permissions.booking_query_conditions",
	"Event Booking Refund": "buzz.booking_permissions.booking_query_conditions",
	"Attendee Ticket Add-on": "buzz.booking_permissions.booking_query_conditions",
	"Buzz Team": "buzz.permissions.team_doc_query_conditions",
	"Buzz Team Membership": "buzz.permissions.membership_query_conditions",
	"Talk Proposal": "buzz.proposals.doctype.talk_proposal.talk_proposal.get_permission_query_conditions",
	"Community Event Request": "buzz.events.doctype.community_event_request.community_event_request.request_query_conditions",
}

# Every Buzz Team link field, not one form at a time: the permission hooks let a System
# Manager read all teams, which is right for support and wrong for a picker.
standard_queries = {"Buzz Team": "buzz.permissions.team_link_query"}

has_permission = {
	"Comment": "buzz.comments.team_note_has_permission",
	"Buzz Form": "buzz.permissions.derived_has_permission",
	"Buzz Event": "buzz.permissions.team_has_permission",
	"Buzz Campaign": "buzz.permissions.team_has_permission",
	"Event Host": "buzz.permissions.team_has_permission",
	"Event Template": "buzz.permissions.team_has_permission",
	"Event Venue": "buzz.permissions.team_has_permission",
	"Buzz Tag": "buzz.permissions.team_has_permission",
	"Hosted Payment": "buzz.permissions.team_has_permission",
	"Hosted Payout": "buzz.permissions.team_has_permission",
	"Payout Account Removal": "buzz.permissions.team_has_permission",
	"Community Follower": "buzz.permissions.team_has_permission",
	"Community Communication": "buzz.permissions.team_has_permission",
	"Buzz Email Log": "buzz.events.doctype.buzz_email_log.buzz_email_log.has_permission",
	"Buzz Team Settings": "buzz.permissions.team_admin_has_permission",
	"Additional Event Page": "buzz.permissions.derived_has_permission",
	"Buzz Coupon Code": "buzz.permissions.derived_has_permission",
	"Buzz Custom Field": "buzz.permissions.derived_has_permission",
	"Event Booking": "buzz.permissions.derived_has_permission",
	"Event Check In": "buzz.permissions.derived_has_permission",
	"Event Check-in Zone": "buzz.permissions.derived_has_permission",
	"Event Communication": "buzz.permissions.derived_has_permission",
	"Event Feedback": "buzz.permissions.derived_has_permission",
	"Event Sponsor": "buzz.permissions.derived_has_permission",
	"Event Talk": "buzz.permissions.derived_has_permission",
	"Event Ticket": "buzz.permissions.derived_has_permission",
	"Event Ticket Category": "buzz.permissions.derived_has_permission",
	"Event Ticket Type": "buzz.permissions.derived_has_permission",
	"Buzz Schedule": "buzz.permissions.derived_has_permission",
	"Buzz Schedule Track": "buzz.permissions.derived_has_permission",
	"Buzz Schedule Item Type": "buzz.permissions.item_type_has_permission",
	"Offline Payment Method": "buzz.permissions.derived_has_permission",
	"Sponsorship Enquiry": "buzz.permissions.derived_has_permission",
	"Sponsorship Tier": "buzz.permissions.derived_has_permission",
	"Ticket Add-on": "buzz.permissions.derived_has_permission",
	"Ticket Hold": "buzz.permissions.derived_has_permission",
	"Buzz Event Collaborator": "buzz.permissions.team_admin_has_permission",
	"Event Payment": "buzz.booking_permissions.booking_has_permission",
	"Ticket Cancellation Request": "buzz.booking_permissions.booking_has_permission",
	"Event Booking Refund": "buzz.booking_permissions.booking_has_permission",
	"Attendee Ticket Add-on": "buzz.booking_permissions.booking_has_permission",
	"Speaker Profile": "buzz.booking_permissions.speaker_profile_has_permission",
	"Buzz Team": "buzz.permissions.team_doc_has_permission",
	"Buzz Team Membership": "buzz.permissions.team_admin_has_permission",
	"Talk Proposal": "buzz.proposals.doctype.talk_proposal.talk_proposal.has_talk_proposal_permission",
	"Community Event Request": "buzz.events.doctype.community_event_request.community_event_request.has_request_permission",
}

# Document Events
# ---------------
# Hook on document methods and events


# Overriding Methods
# ------------------------------
#
# Desk's tag editor reads and writes Buzz Tags on taggable records.
override_whitelisted_methods = {
	f"frappe.desk.doctype.tag.tag.{_method}": f"buzz.api.tags.desk.{_method}"
	for _method in ("add_tag", "add_tags", "remove_tag", "get_tags")
}
# AI apps connecting over MCP see Buzz's screen instead of Frappe's.
override_whitelisted_methods["frappe.integrations.oauth2.authorize"] = "buzz.mcp.connect.authorize"
# Frappe's invitation link joins on the first open. Buzz's opens a page that asks first.
override_whitelisted_methods["frappe.core.api.user_invitation.accept_invitation"] = (
	"buzz.api.teams.invite_links.open_invitation"
)
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "events.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["events.utils.before_request"]
after_request = ["buzz.playground.add_noindex_header", "buzz.mcp.endpoint.point_to_resource_metadata"]

# Job Events
# ----------
# before_job = ["events.utils.before_job"]
# after_job = ["events.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

auth_hooks = ["buzz.mcp.token_scope.confine_mcp_tokens"]

# Automatically update python controller files with type annotations for this app.

default_log_clearing_doctypes = {"Buzz Email Log": 90}
