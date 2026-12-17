import json

import frappe

from buzz.api.events import get_event_guests
from buzz.api.tags import create_tag, desk, set_tags
from buzz.api.tags.exceptions import EmptyTagLabel, NotTaggable
from buzz.tests.base_test_cases import TeamPermissionTestCase
from buzz.tests.factories import (
	BuzzTagFactory,
	BuzzTeamMembershipFactory,
	EventSponsorFactory,
	EventTicketFactory,
	UserFactory,
)


class TestCreateTag(TeamPermissionTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.viewer = UserFactory.create_once("tags-viewer@example.com").name
		BuzzTeamMembershipFactory.create(team=cls.team_a, user=cls.viewer, team_role="Viewer")

	def create_as(self, user: str, team: str, label: str, document_type: str = "Event Sponsor"):
		with self.set_user(user):
			return create_tag(team, document_type, label)

	def test_same_label_in_two_teams_stays_apart(self):
		tag_a = self.create_as(self.alice, self.team_a, "VIP")
		tag_b = self.create_as(self.bob, self.team_b, "VIP")

		self.assertNotEqual(tag_a.name, tag_b.name)

	def test_same_label_on_two_record_types_stays_apart(self):
		sponsor_tag = self.create_as(self.alice, self.team_a, "Returning")
		event_tag = self.create_as(self.alice, self.team_a, "Returning", "Buzz Event")

		self.assertNotEqual(sponsor_tag.name, event_tag.name)

	def test_color_is_kept_and_defaults_to_gray(self):
		with self.set_user(self.alice):
			colored = create_tag(self.team_a, "Event Sponsor", "Paid", "green")
			plain = create_tag(self.team_a, "Event Sponsor", "Booth")

		self.assertEqual((colored.color, plain.color), ("green", "gray"))

	def test_existing_label_returns_that_tag(self):
		first = self.create_as(self.alice, self.team_a, "Follow up")
		again = self.create_as(self.alice, self.team_a, "  follow   UP ")

		self.assertEqual(again.name, first.name)

	def test_database_refuses_a_second_tag_with_the_same_label(self):
		BuzzTagFactory.create(team=self.team_a, label="Speaker")

		with self.assertRaises(frappe.UniqueValidationError):
			BuzzTagFactory.create(team=self.team_a, label="speaker")

	def test_viewer_and_outsider_cannot_create(self):
		for user in (self.viewer, self.outsider):
			with self.assertRaises(frappe.PermissionError):
				self.create_as(user, self.team_a, "Nope")

	def test_blank_label_and_untaggable_type_are_refused(self):
		with self.assertRaises(EmptyTagLabel):
			self.create_as(self.alice, self.team_a, "   ")
		with self.assertRaises(NotTaggable):
			self.create_as(self.alice, self.team_a, "Paid", "Event Booking")

	def test_every_member_reads_their_team_tags_only(self):
		own = BuzzTagFactory.create(team=self.team_a).name
		other = BuzzTagFactory.create(team=self.team_b).name

		visible = self.list_as(self.viewer, "Buzz Tag")

		self.assertIn(own, visible)
		self.assertNotIn(other, visible)


class TestSetTags(TeamPermissionTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.viewer = UserFactory.create_once("tags-viewer@example.com").name
		BuzzTeamMembershipFactory.create(team=cls.team_a, user=cls.viewer, team_role="Viewer")

	def setUp(self):
		super().setUp()
		self.sponsor = EventSponsorFactory.create(event=self.event_a).name
		self.vip = BuzzTagFactory.create(team=self.team_a).name
		self.gold = BuzzTagFactory.create(team=self.team_a).name

	def tag_sponsor(self, *tags: str, user: str | None = None) -> set[str]:
		with self.set_user(user or self.alice):
			return {tag.name for tag in set_tags("Event Sponsor", self.sponsor, list(tags))}

	def test_replaces_the_record_tags(self):
		self.assertEqual(self.tag_sponsor(self.vip, self.gold), {self.vip, self.gold})
		self.assertEqual(self.tag_sponsor(self.gold), {self.gold})
		self.assertEqual(self.tag_sponsor(), set())

	def test_tag_of_another_team_or_type_is_refused(self):
		other_team = BuzzTagFactory.create(team=self.team_b).name
		event_tag = BuzzTagFactory.create(team=self.team_a, document_type="Buzz Event").name

		for tag in (other_team, event_tag):
			with self.assertRaises(frappe.ValidationError):
				self.tag_sponsor(tag)

	def test_viewer_cannot_tag(self):
		with self.assertRaises(frappe.PermissionError):
			self.tag_sponsor(self.vip, user=self.viewer)

	def test_event_names_are_integers(self):
		tag = BuzzTagFactory.create(team=self.team_a, document_type="Buzz Event").name

		with self.set_user(self.alice):
			tags = set_tags("Buzz Event", str(self.event_a), [tag])

		self.assertEqual([item.name for item in tags], [tag])

	def test_deleting_the_record_or_the_tag_removes_links(self):
		self.tag_sponsor(self.vip, self.gold)

		frappe.delete_doc("Buzz Tag", self.gold)
		self.assertEqual(frappe.db.count("Buzz Tag Link", {"document_name": self.sponsor}), 1)

		frappe.delete_doc("Event Sponsor", self.sponsor)
		self.assertFalse(frappe.db.exists("Buzz Tag Link", {"document_name": self.sponsor}))


class TestGuestTags(TeamPermissionTestCase):
	def setUp(self):
		super().setUp()
		# Bob organizes team B's events, so his role may write tickets; this one he holds as a guest.
		self.ticket = EventTicketFactory.create(
			"submitted", event=self.event_a, attendee_email="perm-bob@example.com"
		).name
		self.untagged = EventTicketFactory.create("submitted", event=self.event_a).name
		self.vip = BuzzTagFactory.create(team=self.team_a, document_type="Event Ticket").name

	def guests_as_alice(self, **arguments):
		with self.set_user(self.alice):
			return get_event_guests(str(self.event_a), **arguments)

	def test_organizer_tags_a_guest_and_filters_the_list_by_it(self):
		with self.set_user(self.alice):
			set_tags("Event Ticket", self.ticket, [self.vip])

		everyone = self.guests_as_alice()
		tagged = self.guests_as_alice(filters=json.dumps([["tags", "in", [self.vip]]]))

		# The team's guest tags; other tests may have added more to the same team.
		self.assertIn(self.vip, [tag.name for tag in everyone.tags])
		self.assertTrue(everyone.can_tag)
		by_name = {guest.name: guest for guest in everyone.guests}
		self.assertEqual([tag.name for tag in by_name[self.ticket].tags], [self.vip])
		self.assertEqual(by_name[self.untagged].tags, [])
		self.assertEqual([guest.name for guest in tagged.guests], [self.ticket])

	def test_guest_cannot_change_the_tags_on_their_own_ticket(self):
		with self.set_user(self.alice):
			set_tags("Event Ticket", self.ticket, [self.vip])
		self.assertTrue(self.has_permission_as(self.bob, "write", "Event Ticket", self.ticket))

		with self.set_user(self.bob), self.assertRaises(frappe.PermissionError):
			set_tags("Event Ticket", self.ticket, [])

		self.assertTrue(frappe.db.exists("Buzz Tag Link", {"document_name": self.ticket}))

	def test_guest_tag_labels_stay_off_the_ticket_the_guest_can_read(self):
		with self.set_user(self.alice):
			set_tags("Event Ticket", self.ticket, [self.vip])

		self.assertFalse(frappe.db.get_value("Event Ticket", self.ticket, "_user_tags"))


class TestDeskTags(TeamPermissionTestCase):
	def setUp(self):
		super().setUp()
		self.sponsor = EventSponsorFactory.create(event=self.event_a).name

	def desk_tags(self) -> str:
		return frappe.db.get_value("Event Sponsor", self.sponsor, "_user_tags")

	def test_buzz_tags_show_in_desk_and_follow_renames_and_deletes(self):
		vip = BuzzTagFactory.create(team=self.team_a, label="VIP")
		gold = BuzzTagFactory.create(team=self.team_a, label="Gold")
		with self.set_user(self.alice):
			set_tags("Event Sponsor", self.sponsor, [vip.name, gold.name])
		self.assertEqual(self.desk_tags(), "Gold,VIP")

		vip.label = "Headline"
		vip.save()
		self.assertEqual(self.desk_tags(), "Gold,Headline")

		gold.delete()
		self.assertEqual(self.desk_tags(), "Headline")

	def test_desk_editor_adds_and_removes_team_tags(self):
		with self.set_user(self.alice):
			desk.add_tag("Returning", "Event Sponsor", self.sponsor)
		tag = frappe.db.get_value(
			"Buzz Tag", {"label": "Returning", "document_type": "Event Sponsor"}, "team"
		)
		self.assertEqual(tag, self.team_a)
		self.assertEqual(self.desk_tags(), "Returning")

		with self.set_user(self.alice):
			desk.remove_tag("Returning", "Event Sponsor", self.sponsor)
		self.assertEqual(self.desk_tags(), "")

	def test_desk_bulk_add_tags_applies_once_across_records(self):
		second_sponsor = EventSponsorFactory.create(event=self.event_a).name
		original_bulk = frappe.db.get_value("User", self.alice, "bulk_actions")
		self.addCleanup(frappe.db.set_value, "User", self.alice, "bulk_actions", original_bulk)
		frappe.db.set_value("User", self.alice, "bulk_actions", 1)
		frappe.clear_document_cache("User", self.alice)

		with self.set_user(self.alice):
			desk.add_tags(["Gold", "VIP"], "Event Sponsor", [self.sponsor, second_sponsor])
			desk.add_tags(["Gold"], "Event Sponsor", [self.sponsor, second_sponsor])

		self.assertEqual(self.desk_tags(), "Gold,VIP")
		self.assertEqual(
			frappe.db.get_value("Event Sponsor", second_sponsor, "_user_tags").strip(","), "Gold,VIP"
		)

	def test_desk_bulk_add_tags_requires_bulk_actions_permission(self):
		original_bulk = frappe.db.get_value("User", self.alice, "bulk_actions")
		self.addCleanup(frappe.db.set_value, "User", self.alice, "bulk_actions", original_bulk)
		frappe.db.set_value("User", self.alice, "bulk_actions", 0)
		frappe.clear_document_cache("User", self.alice)

		with self.set_user(self.alice), self.assertRaises(frappe.PermissionError):
			desk.add_tags(["Gold"], "Event Sponsor", [self.sponsor])

	def test_desk_suggests_only_the_users_team_tags(self):
		BuzzTagFactory.create(team=self.team_a, label="Alpha Only")
		BuzzTagFactory.create(team=self.team_b, label="Beta Only")

		with self.set_user(self.alice):
			suggested = desk.get_tags("Event Sponsor", "only")

		self.assertEqual(suggested, ["Alpha Only"])

	def test_label_with_a_comma_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			BuzzTagFactory.create(team=self.team_a, label="Gold, Silver")

	def test_other_doctypes_keep_frappe_tags(self):
		label = f"Frappe {frappe.generate_hash(length=8)}"

		desk.add_tag(label, "User", self.alice)

		self.assertTrue(frappe.db.exists("Tag", label))
		self.assertIn(label, frappe.db.get_value("User", self.alice, "_user_tags"))
		self.assertFalse(frappe.db.exists("Buzz Tag", {"label": label}))
