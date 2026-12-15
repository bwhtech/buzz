import frappe

from buzz.api.comments import add_comment
from buzz.api.events import add_team_co_host
from buzz.api.notifications import reset_rules, set_rule
from buzz.notifications.preferences import Preferences, save_rule
from buzz.subscriptions import Subscriptions, notify_users
from buzz.tests.base_test_cases import TeamPermissionTestCase
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	TalkProposalFactory,
	UserFactory,
)
from buzz.tests.utils import inbox, mute_outgoing_email, subjects_sent_to
from buzz.users import email_of

TEAM, EVENT = "Buzz Team", "Buzz Event"


class TestPreferences(TeamPermissionTestCase):
	"""Alice hosts event A on team A. Carol is on team A and on team B, which co-hosts it.
	Dan is on the co-host teams B and C only."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.carol = UserFactory.create_once("prefs-carol@example.com").name
		cls.dan = UserFactory.create_once("prefs-dan@example.com").name
		cls.team_c = BuzzTeamFactory.create_owned_by(cls.dan, team_name="Prefs Team C").name
		for team, user in ((cls.team_a, cls.carol), (cls.team_b, cls.carol), (cls.team_b, cls.dan)):
			BuzzTeamMembershipFactory.create(team=team, user=user, team_role="Manager")
		for team in (cls.team_b, cls.team_c):
			add_team_co_host(str(cls.event_a), team, {"talks_access": "Edit"})

	def setUp(self):
		super().setUp()
		frappe.db.delete("Buzz Notification Rule")

	def delivery(self, user: str, kind: str = "talk_proposal", **scope) -> str:
		return Preferences(kind, **(scope or {"event": self.event_a})).delivery([user])[user]

	def test_each_kind_has_a_default(self):
		self.assertEqual(self.delivery(self.alice, "new_booking"), "inbox")
		self.assertEqual(self.delivery(self.alice, "talk_proposal"), "email")

	def test_the_narrowest_scope_wins(self):
		save_rule(self.alice, "", "", "", "off")
		self.assertEqual(self.delivery(self.alice), "off")
		save_rule(self.alice, TEAM, self.team_a, "", "inbox")
		self.assertEqual(self.delivery(self.alice), "inbox")
		save_rule(self.alice, EVENT, self.event_a, "", "email")
		self.assertEqual(self.delivery(self.alice), "email")
		self.assertEqual(self.delivery(self.alice, event=self.event_a2), "inbox")

	def test_a_kind_rule_beats_an_every_kind_rule_on_the_same_scope(self):
		save_rule(self.alice, "", "", "", "off")
		save_rule(self.alice, "", "", "talk_proposal", "email")
		self.assertEqual(self.delivery(self.alice, "talk_proposal"), "email")
		self.assertEqual(self.delivery(self.alice, "sponsorship_enquiry"), "off")

	def test_muting_an_event_beats_a_kind_rule_on_the_team(self):
		save_rule(self.alice, TEAM, self.team_a, "talk_proposal", "email")
		save_rule(self.alice, EVENT, self.event_a, "", "off")
		self.assertEqual(self.delivery(self.alice), "off")

	def test_the_host_team_beats_a_co_host_team(self):
		save_rule(self.carol, TEAM, self.team_a, "", "off")
		save_rule(self.carol, TEAM, self.team_b, "", "email")
		self.assertEqual(self.delivery(self.carol), "off")
		save_rule(self.carol, TEAM, self.team_a, "", "email")
		save_rule(self.carol, TEAM, self.team_b, "", "off")
		self.assertEqual(self.delivery(self.carol), "email")

	def test_a_co_host_team_applies_when_the_host_team_has_none(self):
		save_rule(self.carol, TEAM, self.team_b, "", "inbox")
		self.assertEqual(self.delivery(self.carol), "inbox")

	def test_the_quieter_co_host_team_wins(self):
		save_rule(self.dan, TEAM, self.team_b, "", "email")
		save_rule(self.dan, TEAM, self.team_c, "", "off")
		self.assertEqual(self.delivery(self.dan), "off")

	def test_rules_of_a_team_the_user_has_left_do_not_apply(self):
		membership = BuzzTeamMembershipFactory.create(team=self.team_b, user=self.alice, team_role="Manager")
		save_rule(self.alice, TEAM, self.team_b, "", "off")
		frappe.db.set_value("Buzz Team Membership", membership.name, "enabled", 0)
		self.assertEqual(self.delivery(self.alice), "email")

	def test_a_message_to_one_team_reads_only_that_team(self):
		save_rule(self.carol, TEAM, self.team_a, "", "off")
		self.assertEqual(self.delivery(self.carol, "co_host_update", team=self.team_b), "email")
		save_rule(self.carol, TEAM, self.team_b, "", "inbox")
		self.assertEqual(self.delivery(self.carol, "co_host_update", team=self.team_b), "inbox")


class TestDelivery(TeamPermissionTestCase):
	"""What a notification leaves in the inbox and the mailbox, per delivery."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.manager = UserFactory.create_once("prefs-manager@example.com").name
		cls.viewer = UserFactory.create_once("prefs-viewer@example.com").name
		BuzzTeamMembershipFactory.create(team=cls.team_a, user=cls.manager, team_role="Manager")
		BuzzTeamMembershipFactory.create(team=cls.team_a, user=cls.viewer, team_role="Manager")

	def setUp(self):
		super().setUp()
		mute_outgoing_email(self)
		frappe.db.delete("Buzz Notification Rule")
		self.proposal = TalkProposalFactory.create(event=self.event_a, title="Prefs talk").name

	def test_email_inbox_and_off(self):
		save_rule(self.manager, "", "", "", "inbox")
		save_rule(self.viewer, "", "", "", "off")
		subject = "Prefs: refund failed"
		notify_users(
			"refund_update",
			[self.alice, self.manager, self.viewer],
			subject,
			"Talk Proposal",
			self.proposal,
			event=self.event_a,
		)

		def heard(user: str) -> tuple[bool, bool]:
			in_inbox = bool(frappe.db.exists("Notification Log", {"for_user": user, "subject": subject}))
			return in_inbox, subject in subjects_sent_to(email_of(user))

		self.assertEqual(heard(self.alice), (True, True))
		self.assertEqual(heard(self.manager), (True, False))
		self.assertEqual(heard(self.viewer), (False, False))

	def test_inbox_only_notes_still_show_as_comments_and_mentions(self):
		save_rule(self.alice, "", "", "", "inbox")
		Subscriptions("Talk Proposal", self.proposal).subscribe(self.alice)
		frappe.db.delete("Notification Log", {"for_user": self.alice})
		mention = f'<span class="mention" data-type="mention" data-id="{self.alice}">@alice</span>'
		with self.set_user(self.manager):
			add_comment("Talk Proposal", self.proposal, "<p>Looks good</p>")
			add_comment("Talk Proposal", self.proposal, f"<p>{mention} can you chair this?</p>")

		self.assertEqual([kind for kind, _ in inbox(self.alice)], ["mention", "comment"])
		notes = [
			s for s in subjects_sent_to(email_of(self.alice)) if "Prefs talk" in s and "proposal" not in s
		]
		self.assertEqual(notes, [])


class TestSetRule(TeamPermissionTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.delete("Buzz Notification Rule")

	def test_a_user_sets_and_clears_their_own_rule(self):
		with self.set_user(self.alice):
			set_rule(EVENT, str(self.event_a), "", "off")
			self.assertEqual(
				Preferences("talk_proposal", event=self.event_a).delivery([self.alice])[self.alice], "off"
			)
			set_rule(EVENT, str(self.event_a), "", None)
		self.assertFalse(frappe.db.exists("Buzz Notification Rule", {"user": self.alice}))

	def test_a_user_cannot_set_a_rule_where_they_are_not_staff(self):
		published = BuzzEventFactory.create(team=self.team_b).name
		with self.set_user(self.alice):
			for scope in ((TEAM, self.team_b), (EVENT, str(self.event_b)), (EVENT, str(published))):
				with self.assertRaises(frappe.PermissionError):
					set_rule(*scope, "", "off")
			with self.assertRaises(frappe.ValidationError):
				set_rule("", "", "no_such_kind", "off")

	def test_a_reset_clears_only_that_scope(self):
		with self.set_user(self.alice):
			set_rule("", "", "talk_proposal", "off")
			set_rule(EVENT, str(self.event_a), "", "inbox")
			set_rule(EVENT, str(self.event_a), "talk_proposal", "email")
			reset_rules(EVENT, str(self.event_a))
		self.assertEqual(
			frappe.get_all("Buzz Notification Rule", {"user": self.alice}, pluck="scope_doctype"), [""]
		)
