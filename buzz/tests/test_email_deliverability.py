import email.utils
from email import message_from_bytes
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qsl, urlparse

import frappe
from frappe.email.doctype.email_queue.email_queue import SendMailContext
from frappe.email.queue import get_unsubcribed_url
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from buzz.api.communications import count_recipients, send_communication
from buzz.api.communications import email_unsubscribe as event_unsubscribe
from buzz.api.communications.services import EVENT_UNSUBSCRIBE_METHOD
from buzz.api.community_communications import send_communication as send_community_comm
from buzz.api.followers import email_unsubscribe as follower_unsubscribe
from buzz.api.followers.services import UNSUBSCRIBE_METHOD
from buzz.emails import (
	bulk_email_sender,
	deliver_queued_batch,
	html_to_clean_plain_text,
	send_bulk_emails,
)
from buzz.tasks import email_ticket_holders
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	CommunityFollowerFactory,
	EmailAccountFactory,
	EventBookingFactory,
	EventTicketFactory,
	EventTicketTypeFactory,
	SponsorshipEnquiryFactory,
	UserFactory,
)
from buzz.tests.utils import forget_outgoing_account, html_part, mute_outgoing_email
from buzz.utils import generate_ics_file


def _raw_bytes(queue_name: str, recipient: str) -> bytes:
	queue = frappe.get_doc("Email Queue", queue_name)
	raw = SendMailContext(queue).build_message(recipient)
	return raw if isinstance(raw, bytes) else raw.encode("utf-8")


def _plain_part(raw: bytes) -> str:
	for part in message_from_bytes(raw).walk():
		if part.get_content_type() == "text/plain" and "attachment" not in str(
			part.get("Content-Disposition") or ""
		):
			return part.get_payload(decode=True).decode("utf-8", errors="replace")
	return ""


class TestEmailDeliverability(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once("ed-owner@example.com").name
		cls.manager = UserFactory.create_once("ed-manager@example.com").name
		cls.fan1_email = "ed-fan1@example.com"
		cls.fan2_email = "ed-fan2@example.com"
		cls.fan1 = UserFactory.create_once(cls.fan1_email).name
		cls.fan2 = UserFactory.create_once(cls.fan2_email).name

	def setUp(self):
		mute_outgoing_email(self)
		self.addCleanup(frappe.clear_document_cache, "Buzz Settings", "Buzz Settings")
		self.addCleanup(forget_outgoing_account)
		frappe.set_user("Administrator")
		self.team = BuzzTeamFactory.create_owned_by(self.owner, "community").name
		BuzzTeamMembershipFactory.create(team=self.team, user=self.manager, team_role="Manager")
		self.event = BuzzEventFactory.create(
			team=self.team,
			title="Deliverability Summit",
			start_date=add_days(today(), 5),
			end_date=add_days(today(), 5),
			start_time="10:00:00",
			time_zone="Asia/Kolkata",
			is_published=1,
			attach_email_ticket=0,
			send_booking_confirmation_email=1,
			send_ticket_email=1,
		)
		self.event.reload()
		self.ticket_type = EventTicketTypeFactory.create("paid", event=self.event.name)
		CommunityFollowerFactory.create(team=self.team, user=self.fan1)
		CommunityFollowerFactory.create(team=self.team, user=self.fan2)

	def test_message_id_aligned_and_isnotification_removed(self):
		with patch(
			"frappe.email.email_body.get_message_id",
			side_effect=lambda: email.utils.make_msgid(domain="buzz-backoffice.m.frappe.cloud"),
		):
			booking = EventBookingFactory.create(
				event=self.event.name,
				user=self.owner,
				attendees=[
					{
						"first_name": "Asha",
						"last_name": "Rao",
						"email": self.fan1_email,
						"ticket_type": self.ticket_type.name,
					}
				],
			)
			booking.send_booking_confirmation_email()
		qname = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Event Booking", "reference_name": booking.name},
			pluck="name",
		)[0]
		msg = message_from_bytes(_raw_bytes(qname, self.fan1_email))
		mid = msg["Message-Id"]
		self.assertIsNotNone(mid)
		self.assertNotIn("frappe.cloud", mid)
		self.assertNotIn("isnotification", msg)
		self.assertEqual(msg["Auto-Submitted"], "auto-generated")
		self.assertNotIn("✅", msg["Subject"])

	def test_plain_text_strips_image_urls_and_base_footer_drops_github(self):
		booking = EventBookingFactory.create(
			event=self.event.name,
			user=self.owner,
			attendees=[
				{
					"first_name": "Asha",
					"last_name": "Rao",
					"email": self.fan1_email,
					"ticket_type": self.ticket_type.name,
				}
			],
		)
		booking.send_booking_confirmation_email()
		qname = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Event Booking", "reference_name": booking.name},
			pluck="name",
		)[0]
		raw = _raw_bytes(qname, self.fan1_email)
		plain = _plain_part(raw)
		html = html_part(raw.decode("utf-8", errors="replace"))
		self.assertNotIn(".png", plain)
		self.assertNotIn("github.com/bwhtech/buzz", html)
		self.assertNotIn("github.com/bwhtech/buzz", plain)
		self.assertIn("Booking confirmed", plain)

	def test_non_event_email_renders_single_logo(self):
		from buzz.api.booking.guests import deliver_otp

		before = set(frappe.get_all("Email Queue", pluck="name"))
		deliver_otp("email", self.fan1_email, "123456")
		created = [n for n in frappe.get_all("Email Queue", pluck="name") if n not in before]
		self.assertEqual(len(created), 1)
		html = html_part(_raw_bytes(created[0], self.fan1_email).decode("utf-8", errors="replace"))
		self.assertEqual(html.count("buzz-wordmark-dark.png"), 1)

	def test_html_to_clean_plain_text_preserves_unsubscribe_placeholder(self):
		text = html_to_clean_plain_text(
			'<p><img src="https://buzz.events/logo.png" alt="Buzz"></p>'
			'<p>Hello</p><a href=" <!--unsubscribe_url-->">Mute or unfollow</a>'
		)
		self.assertNotIn("logo.png", text)
		self.assertIn("Hello", text)
		self.assertIn("Mute or unfollow (<!--unsubscribe_url-->)", text)

	def test_ticket_and_sponsorship_subjects_clean_and_ics_uid_fqdn(self):
		ticket = EventTicketFactory.create(
			"submitted",
			event=self.event.name,
			ticket_type=self.ticket_type.name,
			attendee_email=self.fan1_email,
		)
		ticket.send_ticket_email()
		qname = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Event Ticket", "reference_name": ticket.name},
			pluck="name",
		)[0]
		raw_ticket = _raw_bytes(qname, self.fan1_email)
		tmsg = message_from_bytes(raw_ticket)
		self.assertNotIn("🎟", tmsg["Subject"])
		self.assertEqual(tmsg["Auto-Submitted"], "auto-generated")
		inline_pngs = [
			part for part in tmsg.walk() if part.get_content_type() == "image/png" and part.get("Content-ID")
		]
		self.assertEqual(len(inline_pngs), 1)
		self.assertIn('src="cid:', html_part(raw_ticket.decode("utf-8", errors="replace")))

		enq = SponsorshipEnquiryFactory.create(
			event=self.event.name, company_name="Acme Corp", contact_email="sponsor@example.com"
		)
		enq.send_approval_notification()
		sqname = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Sponsorship Enquiry", "reference_name": enq.name},
			pluck="name",
		)[0]
		smsg = message_from_bytes(_raw_bytes(sqname, "sponsor@example.com"))
		self.assertNotIn("[Payment Pending]", smsg["Subject"])
		self.assertNotIn("!", smsg["Subject"])

		ics = generate_ics_file(self.event, self.fan1_email, SimpleNamespace(join_url=None, platform=None))
		self.assertNotIn("@buzz\n", ics)
		self.assertNotIn("@buzz\r\n", ics)
		self.assertRegex(ics, r"UID:[^@\s]+@[^\s]+\.[^\s]+")

		with patch("frappe.utils.get_url", return_value="http://test_site:8000"):
			fallback_ics = generate_ics_file(
				self.event, self.fan1_email, SimpleNamespace(join_url=None, platform=None)
			)
		self.assertRegex(fallback_ics, r"UID:[^@\s]+@buzz\.events")

	def test_community_comm_unique_message_ids_and_rfc8058_headers(self):
		frappe.set_user(self.manager)
		item = send_community_comm(self.team, "Weekly news", "<p>See you soon</p>")
		frappe.set_user("Administrator")

		rows = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Community Communication", "reference_name": item.name},
			fields=["name"],
		)
		self.assertEqual(len(rows), 2)
		mids = set()
		for row in rows:
			recip = frappe.db.get_value("Email Queue Recipient", {"parent": row.name}, "recipient")
			msg = message_from_bytes(_raw_bytes(row.name, recip))
			mids.add(msg["Message-Id"])
			self.assertTrue(msg["List-Unsubscribe"].startswith("<http"))
			self.assertIn("_signature=", msg["List-Unsubscribe"])
			self.assertNotIn("=3D", msg["List-Unsubscribe"])
			self.assertEqual(msg["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")
		self.assertEqual(len(mids), 2)

	def test_event_comm_and_reminders_emit_rfc8058_headers_and_respect_unsubscribe(self):
		EventTicketFactory.create(
			"submitted",
			event=self.event.name,
			ticket_type=self.ticket_type.name,
			attendee_email=self.fan1_email,
		)
		EventTicketFactory.create(
			"submitted",
			event=self.event.name,
			ticket_type=self.ticket_type.name,
			attendee_email=self.fan2_email,
		)

		with self.set_user(self.manager):
			ec = send_communication(str(self.event.name), "Guests", "<p>Doors open at 9</p>", subject="Doors")
		rows = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Event Communication", "reference_name": ec.name},
			fields=["name"],
		)
		self.assertEqual(len(rows), 2)
		sample_recip = frappe.db.get_value("Email Queue Recipient", {"parent": rows[0].name}, "recipient")
		sample_msg = message_from_bytes(_raw_bytes(rows[0].name, sample_recip))
		self.assertIn(EVENT_UNSUBSCRIBE_METHOD, sample_msg["List-Unsubscribe"])
		self.assertEqual(sample_msg["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")

		# RFC 8058 POST unsubscribe opts fan1 out of this event's updates
		unsub_url = sample_msg["List-Unsubscribe"].strip("<>")
		query = urlparse(unsub_url).query
		params = {k: v for k, v in parse_qsl(query) if k != "_signature"}
		prev_req = getattr(frappe.local, "request", None)
		prev_sq = frappe.local.flags.signed_query_string
		try:
			frappe.local.request = SimpleNamespace(
				method="POST",
				form={"List-Unsubscribe": "One-Click"},
				data=b"List-Unsubscribe=One-Click",
				query_string=query.encode(),
			)
			frappe.local.flags.signed_query_string = query
			with self.set_user("Guest"):
				event_unsubscribe(**params)
		finally:
			if prev_req is None and hasattr(frappe.local, "request"):
				delattr(frappe.local, "request")
			elif prev_req is not None:
				frappe.local.request = prev_req
			frappe.local.flags.signed_query_string = prev_sq

		with self.set_user(self.manager):
			self.assertEqual(count_recipients(str(self.event.name), "Guests").count, 1)

		# Daily reminder skips unsubscribed fan and sets Auto-Submitted + low priority
		email_ticket_holders(self.event.name, "Reminder: {0}", "See you at {0}")
		rem_rows = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Buzz Event", "reference_name": self.event.name},
			fields=["name", "priority"],
		)
		self.assertEqual(len(rem_rows), 1)
		self.assertEqual(rem_rows[0].priority, 0)
		rem_recip = frappe.db.get_value("Email Queue Recipient", {"parent": rem_rows[0].name}, "recipient")
		rem_msg = message_from_bytes(_raw_bytes(rem_rows[0].name, rem_recip))
		self.assertEqual(rem_msg["Auto-Submitted"], "auto-generated")
		self.assertEqual(rem_msg["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")

		# Essential event changes (date/time/venue) still reach opted-out ticket holders at priority 1
		before_essential = set(frappe.get_all("Email Queue", pluck="name"))
		email_ticket_holders(self.event.name, "{0} has changed", "Venue changed for {0}", essential=True)
		ess_names = [n for n in frappe.get_all("Email Queue", pluck="name") if n not in before_essential]
		self.assertEqual(len(ess_names), 2)
		ess_recips = set()
		for ename in ess_names:
			eq = frappe.db.get_value(
				"Email Queue", ename, ["priority", "reference_doctype", "reference_name"], as_dict=True
			)
			self.assertEqual(eq.priority, 1)
			self.assertIsNone(eq.reference_doctype)
			self.assertIsNone(eq.reference_name)
			recip = frappe.db.get_value("Email Queue Recipient", {"parent": ename}, "recipient")
			ess_recips.add(recip)
			emsg = message_from_bytes(_raw_bytes(ename, recip))
			self.assertIsNone(emsg["List-Unsubscribe"])
			self.assertEqual(emsg["Auto-Submitted"], "auto-generated")
		self.assertSetEqual(ess_recips, {self.fan1_email, self.fan2_email})

	def test_follower_rfc8058_post_mutes_follower_and_rejects_bad_sig(self):
		url = get_unsubcribed_url(
			"Community Communication", "CC-TEST", self.fan1_email, UNSUBSCRIBE_METHOD, {"team": self.team}
		)
		query = urlparse(url).query
		params = {k: v for k, v in parse_qsl(query) if k != "_signature"}
		prev_req = getattr(frappe.local, "request", None)
		prev_sq = frappe.local.flags.signed_query_string
		try:
			frappe.local.request = SimpleNamespace(
				method="POST",
				form={},
				data=b"List-Unsubscribe=One-Click",
				query_string=(query + "tamper").encode(),
			)
			frappe.local.flags.signed_query_string = query + "tamper"
			with self.set_user("Guest"):
				follower_unsubscribe(**params)
			self.assertEqual(
				frappe.db.get_value("Community Follower", {"team": self.team, "user": self.fan1}, "is_muted"),
				0,
			)
			self.assertEqual(frappe.local.response.get("http_status_code"), 403)

			frappe.local.request = SimpleNamespace(
				method="POST", form={}, data=b"List-Unsubscribe=One-Click", query_string=query.encode()
			)
			frappe.local.flags.signed_query_string = query
			with self.set_user("Guest"):
				follower_unsubscribe(**params)
			self.assertEqual(
				frappe.db.get_value("Community Follower", {"team": self.team, "user": self.fan1}, "is_muted"),
				1,
			)
		finally:
			if prev_req is None and hasattr(frappe.local, "request"):
				delattr(frappe.local, "request")
			elif prev_req is not None:
				frappe.local.request = prev_req
			frappe.local.flags.signed_query_string = prev_sq

	def test_bulk_email_account_routing_and_validation(self):
		frappe.flags.mute_emails = False
		suffix = frappe.generate_hash(length=6)
		default_email = f"ed-default-{suffix}@buzz.events"
		bulk_email = f"updates-{suffix}@updates.buzz.events"
		prev_defaults = frappe.get_all("Email Account", filters={"default_outgoing": 1}, pluck="name")
		for acc in prev_defaults:
			frappe.db.set_value("Email Account", acc, "default_outgoing", 0)
		self.addCleanup(
			lambda: [
				frappe.db.set_value("Email Account", acc, "default_outgoing", 1) for acc in prev_defaults
			]
		)
		default_acc = EmailAccountFactory.create(
			email_account_name=f"ED Default Acc {suffix}", email_id=default_email, default_outgoing=1
		).name
		bulk_acc = EmailAccountFactory.create(
			email_account_name=f"ED Bulk Acc {suffix}", email_id=bulk_email, default_outgoing=0
		).name
		disabled_acc = EmailAccountFactory.create(
			email_account_name=f"ED Disabled Acc {suffix}",
			email_id=f"off-{suffix}@buzz.events",
			enable_outgoing=0,
		).name
		self.addCleanup(
			frappe.db.delete, "Email Account", {"name": ["in", [default_acc, bulk_acc, disabled_acc]]}
		)
		self.addCleanup(frappe.db.set_single_value, "Buzz Settings", "bulk_email_account", None)

		settings = frappe.get_doc("Buzz Settings")
		settings.bulk_email_account = disabled_acc
		with self.assertRaises(frappe.ValidationError):
			settings.save()

		frappe.db.set_single_value("Buzz Settings", "bulk_email_account", bulk_acc)
		frappe.clear_document_cache("Buzz Settings", "Buzz Settings")
		self.assertIn(bulk_email, bulk_email_sender())

		with self.set_user(self.manager):
			cc = send_community_comm(self.team, "Bulk routed", "<p>Hi</p>")
		sender = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Community Communication", "reference_name": cc.name},
			pluck="sender",
		)[0]
		self.assertIn(bulk_email, sender)

		booking = EventBookingFactory.create(
			event=self.event.name,
			user=self.owner,
			attendees=[
				{
					"first_name": "Asha",
					"last_name": "Rao",
					"email": self.fan1_email,
					"ticket_type": self.ticket_type.name,
				}
			],
		)
		booking.send_booking_confirmation_email()
		txn_sender = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Event Booking", "reference_name": booking.name},
			pluck="sender",
		)[0]
		self.assertIn(default_email, txn_sender)

	def test_deliver_queued_batch_reuses_single_smtp_connection_and_quits(self):
		send_bulk_emails(
			[self.fan1_email, self.fan2_email],
			"Batch",
			"<p>Hi</p>",
			reference_doctype="Buzz Event",
			reference_name=self.event.name,
		)
		queue_names = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Buzz Event", "reference_name": self.event.name},
			pluck="name",
		)
		self.assertEqual(len(queue_names), 2)

		mock_smtp = MagicMock()
		mock_get_smtp = MagicMock(return_value=mock_smtp)
		account = SimpleNamespace(service="Custom", get_smtp_server=mock_get_smtp)
		with (
			patch("frappe.are_emails_muted", return_value=False),
			patch(
				"frappe.email.doctype.email_queue.email_queue.EmailQueue.get_email_account",
				return_value=account,
			),
			patch("frappe.email.doctype.email_queue.email_queue.EmailQueue.send") as mock_send,
		):
			sent = deliver_queued_batch(queue_names)

		self.assertEqual(sent, 2)
		mock_get_smtp.assert_called_once()
		self.assertEqual(mock_send.call_count, 2)
		for call in mock_send.call_args_list:
			self.assertEqual(
				call.kwargs,
				{"smtp_server_instance": mock_smtp, "frappe_mail_client": None},
			)
		mock_smtp.quit.assert_called_once()

	def test_deliver_queued_batch_handles_mute_frappe_mail_and_circuit_breaker(self):
		with patch("frappe.get_doc") as mock_get_doc:
			self.assertEqual(deliver_queued_batch(["EQ-1"]), 0)
			mock_get_doc.assert_not_called()

		mock_fm = MagicMock()
		mock_get_fm = MagicMock(return_value=mock_fm)
		fm_account = SimpleNamespace(service="Frappe Mail", get_frappe_mail_client=mock_get_fm)
		fm_docs = []
		for _i in range(2):
			doc = MagicMock()
			doc.can_send_now.return_value = True
			doc.get_email_account.return_value = fm_account
			fm_docs.append(doc)
		with (
			patch("frappe.are_emails_muted", return_value=False),
			patch("frappe.get_doc", side_effect=fm_docs),
		):
			self.assertEqual(deliver_queued_batch(["EQ-1", "EQ-2"]), 2)
		mock_get_fm.assert_called_once()
		for doc in fm_docs:
			doc.send.assert_called_once_with(smtp_server_instance=None, frappe_mail_client=mock_fm)

		mock_smtp = MagicMock()
		smtp_account = SimpleNamespace(service="Custom", get_smtp_server=MagicMock(return_value=mock_smtp))
		failing_docs = []
		for _i in range(12):
			doc = MagicMock()
			doc.can_send_now.return_value = True
			doc.get_email_account.return_value = smtp_account
			doc.send.side_effect = RuntimeError("SMTP down")
			failing_docs.append(doc)
		with (
			patch("frappe.are_emails_muted", return_value=False),
			patch("frappe.get_doc", side_effect=failing_docs),
		):
			self.assertEqual(deliver_queued_batch([f"EQ-{i}" for i in range(12)]), 0)
		self.assertEqual(sum(doc.send.call_count for doc in failing_docs), 10)
		mock_smtp.quit.assert_called_once()

	def test_send_bulk_emails_enqueues_immediate_batches_and_defers_scheduled(self):
		with (
			patch("frappe.in_test", False),
			patch("buzz.emails.BULK_DELIVERY_BATCH_SIZE", 2),
			patch("frappe.enqueue") as mock_enqueue,
		):
			count = send_bulk_emails(
				["a@example.com", "b@example.com", "c@example.com"],
				"Now",
				"<p>Hi</p>",
			)
			self.assertEqual(count, 3)
			self.assertEqual(mock_enqueue.call_count, 2)
			first, second = mock_enqueue.call_args_list
			self.assertEqual(first.args, ("buzz.emails.queue_bulk_emails",))
			self.assertEqual(first.kwargs["queue"], "long")
			self.assertTrue(first.kwargs["enqueue_after_commit"])
			self.assertTrue(first.kwargs["deliver_now"])
			self.assertEqual(first.kwargs["recipients"], ["a@example.com", "b@example.com"])
			self.assertEqual(second.args, ("buzz.emails.queue_bulk_emails",))
			self.assertEqual(second.kwargs["queue"], "long")
			self.assertTrue(second.kwargs["enqueue_after_commit"])
			self.assertTrue(second.kwargs["deliver_now"])
			self.assertEqual(second.kwargs["recipients"], ["c@example.com"])

			mock_enqueue.reset_mock()
			with patch("buzz.emails.queue_bulk_emails") as mock_queue:
				send_bulk_emails(
					["a@example.com", "b@example.com"],
					"Later",
					"<p>Hi</p>",
					send_after="2099-01-01 00:00:00",
				)
				self.assertEqual(mock_enqueue.call_count, 0)
				mock_queue.assert_called_once()
				self.assertFalse(mock_queue.call_args.kwargs["deliver_now"])
