#!/usr/bin/env python3
"""Seed a deterministic, realistic Buzz dataset for load testing and contract locking.

Run via bench/pilot Python or `frappe --site <site> execute`:
    BENCH=/home/antigravity/pilot/benches/dev-buzz
    "$BENCH/env/bin/python" perf/seed_data.py --site dev-buzz.localhost --bench "$BENCH"
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import frappe

ORGANIZER_EMAIL = "perf_organizer@example.com"
VIEWER_EMAIL = "perf_viewer@example.com"
BOOKER_EMAILS = [f"perf_attendee_{i:02d}@example.com" for i in range(1, 21)]
TEAM_PREFIX = "Perf Community "
CITIES = [
	("Bengaluru", "India", 12.9716, 77.5946),
	("Mumbai", "India", 19.0760, 72.8777),
	("San Francisco", "United States", 37.7749, -122.4194),
	("London", "United Kingdom", 51.5072, -0.1276),
	("Berlin", "Germany", 52.5200, 13.4050),
]
TOPICS = ["Tech", "Startups", "Open Source", "Education", "Design", "AI"]
MEDIUMS = ["In Person", "Online"]
SEARCH_TERMS = ["Summit", "Workshop", "Meetup", "Hack", "Conf", "Design", "AI", "Cloud", "Demo", "Forum"]


def deterministic_token(seed: str) -> str:
	return hashlib.sha256(seed.encode()).hexdigest()[:24]


def ensure_user(email: str, first_name: str, last_name: str, roles: list[str]) -> tuple[str, str, str]:
	existing = frappe.db.get_value("User", {"email": email}, "name")
	if existing:
		doc = frappe.get_doc("User", existing)
	else:
		doc = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first_name,
				"last_name": last_name,
				"enabled": 1,
				"send_welcome_email": 0,
				"user_type": "Website User" if "Event Manager" not in roles else "System User",
			}
		)
		doc.flags.ignore_permissions = True
		doc.flags.no_welcome_mail = True
		doc.insert(ignore_permissions=True)

	existing_roles = {r.role for r in doc.roles}
	changed = False
	for role in roles:
		if role not in existing_roles:
			doc.append("roles", {"role": role})
			changed = True
	if not doc.api_key:
		doc.api_key = deterministic_token(f"key:{email}")[:15]
		changed = True
	api_secret = deterministic_token(f"secret:{email}")
	if not doc.get("api_secret"):
		doc.api_secret = api_secret
		changed = True
	if changed:
		doc.flags.ignore_permissions = True
		doc.save(ignore_permissions=True)
	else:
		api_secret = doc.get_password("api_secret")
	return doc.name, doc.api_key, api_secret


def load_or_write_manifest(manifest_path: Path) -> dict | None:
	if manifest_path.exists():
		return json.loads(manifest_path.read_text())
	return None


def main():
	parser = argparse.ArgumentParser()
	parser.add_argument("--site", required=True)
	parser.add_argument("--bench", required=True)
	parser.add_argument("--manifest", default=str(Path(__file__).resolve().parent / "manifest.json"))
	parser.add_argument("--force", action="store_true", help="Rebuild manifest even if marker exists")
	args = parser.parse_args()

	os.chdir(Path(args.bench) / "sites")
	frappe.init(site=args.site)
	frappe.connect()
	frappe.flags.mute_emails = True
	frappe.flags.in_test = False
	# Standalone CLI seeder runs as Administrator
	frappe.set_user("Administrator")  # nosemgrep

	try:
		manifest_path = Path(args.manifest)
		marker_team = f"{TEAM_PREFIX}01"
		already_seeded = bool(frappe.db.exists("Buzz Team", {"team_name": marker_team}))
		if already_seeded and not args.force and manifest_path.exists():
			print(f"Dataset already seeded and manifest exists at {manifest_path}")
			return

		rng = random.Random(42)

		org_user, org_key, org_secret = ensure_user(
			ORGANIZER_EMAIL, "Perf", "Organizer", ["Event Manager", "Buzz User"]
		)
		viewer_user, viewer_key, viewer_secret = ensure_user(VIEWER_EMAIL, "Perf", "Viewer", ["Buzz User"])
		attendees = []
		for i, email in enumerate(BOOKER_EMAILS, 1):
			u_name, _, _ = ensure_user(email, f"Attendee{i:02d}", "Perf", ["Buzz User"])
			attendees.append((u_name, email, f"Attendee{i:02d}", f"Attendee{i:02d} Perf"))

		if not already_seeded:
			seed_all(rng, org_user, viewer_user, attendees)
		elif frappe.db.count("Event Booking", {"name": ["like", "PERF-BKG-%"]}) < 50:
			print("Resuming booking/ticket seeding for existing perf events...")
			seed_bookings_for_existing_events(rng, org_user, viewer_user, attendees)
		else:
			print("Dataset already present in DB; regenerating manifest only.")

		manifest = build_manifest(org_user, org_key, org_secret, viewer_user, viewer_key, viewer_secret)
		manifest_path.parent.mkdir(parents=True, exist_ok=True)
		manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
		# Standalone CLI seeder commits seeded records
		frappe.db.commit()  # nosemgrep
		print(
			f"Wrote manifest to {manifest_path}: "
			f"{len(manifest['public_event_routes'])} public events, "
			f"{len(manifest['flagship_events'])} flagship events, "
			f"{len(manifest['cities'])} cities, "
			f"{len(manifest['communities'])} communities"
		)
	finally:
		frappe.destroy()


def seed_all(
	rng: random.Random, org_user: str, viewer_user: str, attendees: list[tuple[str, str, str, str]]
) -> None:
	print("Seeding teams, venues, hosts, and events...")
	teams = []
	for i in range(1, 9):
		published = 1 if i <= 6 else 0
		slug = f"perf-community-{i:02d}"
		doc = frappe.get_doc(
			{
				"doctype": "Buzz Team",
				"team_name": f"{TEAM_PREFIX}{i:02d}",
				"slug": slug,
				"route": slug,
				"is_published": published,
				"is_featured": 1 if i <= 3 else 0,
				"accept_community_submissions": 1 if published else 0,
				"short_description": f"Performance benchmark community {i:02d} hosting developer events.",
			}
		)
		doc.flags.owner_user = org_user if i <= 5 else viewer_user
		doc.insert(ignore_permissions=True)
		teams.append(doc)

		# Give viewer membership on teams 1 and 2, organizer Owner on 1..5.
		if i <= 2:
			_add_member(doc.name, viewer_user, "Viewer")
		if i == 6:
			_add_member(doc.name, org_user, "Admin")

	# Ensure Buzz Tags exist for Event Ticket on organizer teams.
	tags_by_team: dict[str, list[str]] = {}
	for team in teams[:5]:
		tag_names = []
		for label, color in [("VIP", "purple"), ("Speaker", "blue"), ("Press", "green")]:
			tag = frappe.get_doc(
				{
					"doctype": "Buzz Tag",
					"label": label,
					"color": color,
					"team": team.name,
					"document_type": "Event Ticket",
				}
			).insert(ignore_permissions=True)
			tag_names.append(tag.name)
		tags_by_team[team.name] = tag_names

	venues_by_team: dict[str, object] = {}
	for i, team in enumerate(teams, 1):
		city, country, lat, lon = CITIES[(i - 1) % len(CITIES)]
		venue = frappe.get_doc(
			{
				"doctype": "Event Venue",
				"venue_name": f"Perf Hall {city} T{i:02d}",
				"team": team.name,
				"city": city,
				"venue_country": country,
				"address": f"{100 + i} Benchmark Avenue, {city}",
				"latitude": lat,
				"longitude": lon,
			}
		).insert(ignore_permissions=True)
		venues_by_team[team.name] = venue
	# Second venue in Bengaluru for team 0 (multi-venue city queries).
	frappe.get_doc(
		{
			"doctype": "Event Venue",
			"venue_name": "Perf Hub Koramangala",
			"team": teams[0].name,
			"city": "Bengaluru",
			"venue_country": "India",
			"address": "42 Benchmark Road, Bengaluru",
			"latitude": 12.9352,
			"longitude": 77.6245,
		}
	).insert(ignore_permissions=True)

	hosts_by_team: dict[str, object] = {}
	for team in teams:
		host = frappe.get_doc(
			{
				"doctype": "Event Host",
				"host_name": f"Host {team.team_name}",
				"team": team.name,
				"by_line": "Organizing team",
			}
		).insert(ignore_permissions=True)
		hosts_by_team[team.name] = host

	# Ensure Speaker Profiles exist for organizer and a few attendees.
	speaker_profiles = []
	for idx, user_id in enumerate([org_user, viewer_user, *[a[0] for a in attendees[:4]]], 1):
		sp = frappe.get_doc(
			{
				"doctype": "Speaker Profile",
				"user": user_id,
				"display_name": f"Speaker {idx:02d}",
				"designation": "Staff Engineer",
				"company": f"PerfCorp {idx}",
			}
		).insert(ignore_permissions=True)
		speaker_profiles.append(sp.name)

	# Categories
	categories = frappe.get_all("Event Category", pluck="name") or ["Meetups"]
	# Create 40 upcoming published events + 10 past/unpublished events.
	base_future = date(2027, 6, 1)
	base_past = date(2025, 1, 10)
	events = []
	ticket_types_by_event: dict[str, list[frappe._dict]] = {}
	zones_by_event: dict[str, list[str]] = {}
	add_ons_by_event: dict[str, list[str]] = {}

	for i in range(1, 51):
		is_upcoming = i <= 40
		is_published = 1 if i <= 45 else 0
		team_idx = (i - 1) % 5 if i <= 35 else (i - 1) % 8
		team = teams[team_idx]
		medium = MEDIUMS[(i - 1) % len(MEDIUMS)]
		venue = venues_by_team[team.name] if medium != "Online" else None
		ev_date = (
			base_future + timedelta(days=(i * 3) % 120) if is_upcoming else base_past + timedelta(days=i)
		)
		term = SEARCH_TERMS[(i - 1) % len(SEARCH_TERMS)]
		free_event = 1 if (i % 4 == 0) else 0
		route = f"perf-event-{i:02d}-{term.lower()}"
		chosen_topics = rng.sample(TOPICS, k=2)

		event_doc = frappe.get_doc(
			{
				"doctype": "Buzz Event",
				"title": f"Perf {term} #{i:02d}",
				"route": route,
				"team": team.name,
				"category": categories[(i - 1) % len(categories)],
				"host": hosts_by_team[team.name].name,
				"start_date": str(ev_date),
				"end_date": str(ev_date),
				"start_time": "10:00:00",
				"end_time": "18:00:00",
				"time_zone": "Asia/Kolkata" if i % 2 == 0 else "UTC",
				"medium": medium,
				"venue": venue.name if venue else None,
				"short_description": f"Realistic benchmark event {i:02d} covering {chosen_topics[0]} and {chosen_topics[1]}.",
				"about": f"<p>Detailed description for Perf {term} #{i:02d}. Join engineers and builders for talks and workshops.</p>",
				"is_published": is_published,
				"free_event": free_event,
				"topics": [{"topic": t} for t in chosen_topics],
				"featured_speakers": [{"speaker": sp} for sp in speaker_profiles[:3]] if i <= 12 else [],
				"external_links": [
					{"icon": "globe", "label": "Website", "url": f"https://example.com/{route}"}
				],
				"co_hosts": (
					[
						{
							"team": teams[(team_idx + 1) % 5].name,
							"status": "Accepted",
							"details_access": "View",
							"guests_access": "View",
						}
					]
					if i in (2, 7, 15, 22)
					else []
				),
			}
		)
		event_doc.insert(ignore_permissions=True)
		events.append((i, event_doc))

		# Ticket category
		cat_doc = frappe.get_doc(
			{"doctype": "Event Ticket Category", "event": event_doc.name, "title": "General"}
		).insert(ignore_permissions=True)

		# 2 to 4 ticket types per event
		tt_list = []
		num_types = 3 if i <= 10 else 2
		for t_idx in range(1, num_types + 1):
			price = 0 if free_event else (500 * t_idx)
			tt_doc = frappe.get_doc(
				{
					"doctype": "Event Ticket Type",
					"event": event_doc.name,
					"title": ["Early Bird", "Standard", "VIP", "Student"][t_idx - 1],
					"category": cat_doc.name,
					"is_published": 1,
					"is_hidden": 0,
					"max_tickets_available": 1000 if i <= 4 else 150,
					"enable_waitlist": 1 if t_idx == 2 else 0,
					"prices": [
						{"currency": "INR", "price": price},
						{"currency": "USD", "price": 0 if free_event else 10 * t_idx},
					],
				}
			).insert(ignore_permissions=True)
			tt_list.append(
				frappe._dict(name=str(tt_doc.name), title=tt_doc.title, price=price, currency="INR")
			)
		ticket_types_by_event[str(event_doc.name)] = tt_list

		# Registration & attendee Buzz Forms (with custom fields on first 12 events)
		reg_fields = []
		att_fields = []
		if i <= 12:
			reg_fields = [
				{
					"fieldname": "company_name",
					"label": "Company",
					"fieldtype": "Data",
					"enabled": 1,
					"is_standard": 0,
					"width": "Half",
				},
				{
					"fieldname": "dietary_pref",
					"label": "Dietary Preference",
					"fieldtype": "Select",
					"options": "Veg\nNon-Veg\nVegan",
					"enabled": 1,
					"is_standard": 0,
					"width": "Half",
				},
			]
			att_fields = [
				{
					"fieldname": "tshirt_size",
					"label": "T-Shirt Size",
					"fieldtype": "Select",
					"options": "S\nM\nL\nXL",
					"enabled": 1,
					"is_standard": 0,
					"width": "Half",
				}
			]
		for form_dt, form_title, form_route, extra_fields, extra_meta in [
			(
				"Event Booking",
				f"Register {i:02d}",
				f"register-{i:02d}",
				reg_fields,
				{"success_title": "You are registered!", "success_message": "See you at the event."},
			),
			("Event Ticket", f"Attendee {i:02d}", f"attendee-{i:02d}", att_fields, {}),
		]:
			existing_form = frappe.db.get_value(
				"Buzz Form", {"event": event_doc.name, "form_doctype": form_dt}, "name"
			)
			if existing_form:
				form_doc = frappe.get_doc("Buzz Form", existing_form)
				form_doc.publish = 1 if is_published else 0
				for k, v in extra_meta.items():
					form_doc.set(k, v)
				existing_fns = {f.fieldname for f in form_doc.questions}
				for f in extra_fields:
					if f["fieldname"] not in existing_fns:
						form_doc.append("questions", f)
				form_doc.save(ignore_permissions=True)
			else:
				frappe.get_doc(
					{
						"doctype": "Buzz Form",
						"title": form_title,
						"event": event_doc.name,
						"form_doctype": form_dt,
						"route": form_route,
						"publish": 1 if is_published else 0,
						**extra_meta,
						"questions": extra_fields,
					}
				).insert(ignore_permissions=True)

		# Add-ons and offline payment methods on first 15 events
		if i <= 15:
			ao = frappe.get_doc(
				{
					"doctype": "Ticket Add-on",
					"event": event_doc.name,
					"title": "Workshop Kit",
					"price": 200 if not free_event else 0,
					"currency": "INR",
					"enabled": 1,
					"user_selects_option": 1,
					"options": "Kit A\nKit B\nKit C",
				}
			).insert(ignore_permissions=True)
			add_ons_by_event[str(event_doc.name)] = [ao.name]
			frappe.get_doc(
				{
					"doctype": "Offline Payment Method",
					"event": event_doc.name,
					"title": "Bank Transfer",
					"description": "Transfer via NEFT/IMPS",
					"enabled": 1,
				}
			).insert(ignore_permissions=True)

		# Check-in zones: default zone created by event hook or ensure at least 1 default + 1 VIP zone for flagship.
		existing_zones = frappe.get_all(
			"Event Check-in Zone", filters={"event": event_doc.name}, pluck="name"
		)
		if not existing_zones:
			z = frappe.get_doc(
				{
					"doctype": "Event Check-in Zone",
					"title": "Main Gate",
					"color": "blue",
					"event": event_doc.name,
					"repeat_rule": "Once per event",
					"enabled": 1,
					"is_default": 1,
				}
			).insert(ignore_permissions=True)
			existing_zones = [z.name]
		if i <= 6:
			z2 = frappe.get_doc(
				{
					"doctype": "Event Check-in Zone",
					"title": "VIP Lounge",
					"color": "purple",
					"event": event_doc.name,
					"repeat_rule": "Once per event",
					"enabled": 1,
					"is_default": 0,
				}
			).insert(ignore_permissions=True)
			existing_zones.append(z2.name)
		zones_by_event[str(event_doc.name)] = existing_zones

		# Rich public event content (sponsors, schedule, extra page) on first 12 events
		if i <= 12:
			tier = frappe.get_doc(
				{
					"doctype": "Sponsorship Tier",
					"event": event_doc.name,
					"title": "Gold",
					"prices": [{"currency": "INR", "price": 50000}],
				}
			).insert(ignore_permissions=True)
			frappe.get_doc(
				{
					"doctype": "Event Sponsor",
					"event": event_doc.name,
					"company_name": f"PerfSponsor {i:02d}",
					"tier": tier.name,
					"website": "https://example.com",
				}
			).insert(ignore_permissions=True)
			frappe.get_doc(
				{
					"doctype": "Additional Event Page",
					"event": event_doc.name,
					"title": "FAQ",
					"content": "<p>Frequently asked questions about the event.</p>",
					"is_published": 1,
				}
			).insert(ignore_permissions=True)
			frappe.get_doc(
				{
					"doctype": "Buzz Schedule",
					"event": event_doc.name,
					"is_published": 1,
					"items": [
						{
							"date": str(ev_date),
							"start_time": "10:00:00",
							"end_time": "11:00:00",
							"duration": 3600,
							"title": f"Opening Keynote {i:02d}",
							"type": "Keynote",
							"track": "Main Track",
						},
						{
							"date": str(ev_date),
							"start_time": "11:30:00",
							"end_time": "12:30:00",
							"duration": 3600,
							"title": f"Deep Dive Session {i:02d}",
							"type": "Talk",
							"track": "Main Track",
						},
					],
				}
			).insert(ignore_permissions=True)

	# Standalone CLI seeder commits seeded records
	frappe.db.commit()  # nosemgrep
	seed_bookings(
		rng,
		org_user,
		viewer_user,
		attendees,
		events,
		ticket_types_by_event,
		zones_by_event,
		add_ons_by_event,
		tags_by_team,
	)


def seed_bookings_for_existing_events(
	rng: random.Random, org_user: str, viewer_user: str, attendees: list[tuple[str, str, str, str]]
) -> None:
	event_rows = frappe.get_all(
		"Buzz Event",
		filters={"route": ["like", "perf-event-%"]},
		fields=["name", "route", "team", "free_event", "start_date"],
		order_by="route asc",
	)
	events = [(idx, row) for idx, row in enumerate(event_rows, 1)]
	ticket_types_by_event: dict[str, list[frappe._dict]] = {}
	zones_by_event: dict[str, list[str]] = {}
	add_ons_by_event: dict[str, list[str]] = {}
	tags_by_team: dict[str, list[str]] = {}
	for _, ev in events:
		ev_id = str(ev.name)
		tt_rows = frappe.get_all(
			"Event Ticket Type", filters={"event": ev_id}, fields=["name", "title"], order_by="creation asc"
		)
		tt_list = []
		for tt in tt_rows:
			price = (
				frappe.db.get_value(
					"Buzz Price",
					{"parenttype": "Event Ticket Type", "parent": str(tt.name), "currency": "INR"},
					"price",
				)
				or 0
			)
			tt_list.append(frappe._dict(name=str(tt.name), title=tt.title, price=price, currency="INR"))
		ticket_types_by_event[ev_id] = tt_list
		zones_by_event[ev_id] = frappe.get_all(
			"Event Check-in Zone",
			filters={"event": ev_id},
			pluck="name",
			order_by="is_default desc, creation asc",
		)
		addons = frappe.get_all("Ticket Add-on", filters={"event": ev_id}, pluck="name")
		if addons:
			add_ons_by_event[ev_id] = addons
		if ev.team not in tags_by_team:
			tags_by_team[ev.team] = frappe.get_all(
				"Buzz Tag", filters={"team": ev.team, "document_type": "Event Ticket"}, pluck="name"
			)
	seed_bookings(
		rng,
		org_user,
		viewer_user,
		attendees,
		events,
		ticket_types_by_event,
		zones_by_event,
		add_ons_by_event,
		tags_by_team,
	)


def seed_bookings(
	rng: random.Random,
	org_user: str,
	viewer_user: str,
	attendees: list[tuple[str, str, str, str]],
	events: list[tuple[int, object]],
	ticket_types_by_event: dict[str, list[frappe._dict]],
	zones_by_event: dict[str, list[str]],
	add_ons_by_event: dict[str, list[str]],
	tags_by_team: dict[str, list[str]],
) -> None:
	print("Seeding bookings, tickets, payments, check-ins, and custom answers...")

	# Bulk seed ~800 bookings and ~1,200 tickets (concentrated on flagship events 1..4).
	base_ts = datetime(2026, 11, 1, 9, 0, 0)
	booking_seq = 0
	ticket_seq = 0
	payment_seq = 0
	checkin_seq = 0
	af_seq = 0
	aov_seq = 0
	taglink_seq = 0

	for i, event_doc in events:
		if i > 16:
			# Give organizer/viewer a few attendee records on later events too.
			target_bookings = 4 if i <= 24 else 0
		elif i <= 4:
			target_bookings = 160  # flagship events: ~240 tickets each
		elif i <= 10:
			target_bookings = 22
		else:
			target_bookings = 8

		if target_bookings == 0:
			continue

		ev_id = str(event_doc.name)
		tt_list = ticket_types_by_event[ev_id]
		ev_zones = zones_by_event[ev_id]
		ev_addons = add_ons_by_event.get(ev_id, [])
		ev_tags = tags_by_team.get(event_doc.team, [])
		is_free = bool(event_doc.free_event)

		for b in range(target_bookings):
			booking_seq += 1
			ts = base_ts + timedelta(minutes=booking_seq * 7)
			if b == 0 and i in (1, 2, 3):
				booker_user, booker_email, first_name, full_name = (
					org_user,
					ORGANIZER_EMAIL,
					"Perf",
					"Perf Organizer",
				)
			elif b == 1 and i in (1, 2, 4, 5):
				booker_user, booker_email, first_name, full_name = (
					viewer_user,
					VIEWER_EMAIL,
					"Perf",
					"Perf Viewer",
				)
			else:
				booker_user, booker_email, first_name, full_name = attendees[rng.randrange(len(attendees))]

			num_tickets = 2 if (i <= 4 and b % 2 == 0) else 1
			tt = tt_list[rng.randrange(len(tt_list))]
			currency = "INR"
			amount = tt.price * num_tickets
			is_offline = (not is_free) and (b % 7 == 0)
			payment_status = (
				"Verification Pending"
				if (is_offline and b % 14 == 0)
				else ("Paid" if not is_free else "Unpaid")
			)
			docstatus = 0 if payment_status == "Verification Pending" else 1
			status = "Payment Pending" if docstatus == 0 else "Booked"
			refund_status = "Refunded" if (docstatus == 1 and not is_free and b % 23 == 0) else None

			booking_name = f"PERF-BKG-{booking_seq:05d}"
			b_doc = frappe.get_doc(
				{
					"doctype": "Event Booking",
					"name": booking_name,
					"event": ev_id,
					"user": booker_user,
					"buyer_name": full_name,
					"buyer_email": booker_email,
					"currency": currency,
					"net_amount": amount,
					"total_amount": amount,
					"payment_method": "Offline" if is_offline else ("Stripe" if not is_free else ""),
					"offline_payment_method": "Bank Transfer" if is_offline else None,
					"payment_status": payment_status,
					"refund_status": refund_status,
					"status": status,
					"docstatus": docstatus,
				}
			)
			b_doc.creation = ts
			b_doc.modified = ts
			b_doc.owner = booker_user
			b_doc.modified_by = booker_user
			b_doc.db_insert(ignore_if_duplicate=True)

			if not is_free and not is_offline:
				payment_seq += 1
				p_doc = frappe.get_doc(
					{
						"doctype": "Event Payment",
						"name": payment_seq,
						"user": booker_user,
						"reference_doctype": "Event Booking",
						"reference_docname": booking_name,
						"payment_gateway": "Stripe" if b % 2 == 0 else "Razorpay",
						"payment_id": f"pay_perf_{payment_seq:05d}",
						"order_id": f"ord_perf_{payment_seq:05d}",
						"payment_received": 1,
						"amount": amount,
						"currency": currency,
					}
				)
				p_doc.creation = ts
				p_doc.modified = ts
				p_doc.owner = booker_user
				p_doc.modified_by = booker_user
				p_doc.db_insert(ignore_if_duplicate=True)

			if i <= 12:
				for idx_af, (fn, lbl, val) in enumerate(
					[
						("company_name", "Company", f"Org {b % 15}"),
						("dietary_pref", "Dietary Preference", ["Veg", "Non-Veg", "Vegan"][b % 3]),
					],
					1,
				):
					af_seq += 1
					af = frappe.get_doc(
						{
							"doctype": "Additional Field",
							"name": f"PERF-AF-{af_seq:06d}",
							"parent": booking_name,
							"parenttype": "Event Booking",
							"parentfield": "additional_fields",
							"idx": idx_af,
							"fieldname": fn,
							"label": lbl,
							"value": val,
						}
					)
					af.creation = ts
					af.modified = ts
					af.owner = booker_user
					af.modified_by = booker_user
					af.db_insert(ignore_if_duplicate=True)

			for a_idx in range(1, num_tickets + 1):
				att_row = frappe.get_doc(
					{
						"doctype": "Event Booking Attendee",
						"name": f"PERF-ATT-{booking_seq:05d}-{a_idx}",
						"parent": booking_name,
						"parenttype": "Event Booking",
						"parentfield": "attendees",
						"idx": a_idx,
						"ticket_type": tt.name,
						"first_name": first_name,
						"last_name": f"P{a_idx}",
						"email": booker_email,
						"currency": currency,
						"amount": tt.price,
					}
				)
				att_row.creation = ts
				att_row.modified = ts
				att_row.owner = booker_user
				att_row.modified_by = booker_user
				att_row.db_insert(ignore_if_duplicate=True)

				if docstatus == 1:
					ticket_seq += 1
					t_name = f"PERF-TKT-{ticket_seq:05d}"
					t_doc = frappe.get_doc(
						{
							"doctype": "Event Ticket",
							"name": t_name,
							"event": ev_id,
							"booking": booking_name,
							"ticket_type": tt.name,
							"first_name": f"{first_name}",
							"last_name": f"G{ticket_seq % 97}",
							"attendee_name": f"{first_name} G{ticket_seq % 97}",
							"attendee_email": booker_email,
							"docstatus": 1,
						}
					)
					t_doc.creation = ts + timedelta(seconds=a_idx)
					t_doc.modified = ts + timedelta(seconds=a_idx)
					t_doc.owner = booker_user
					t_doc.modified_by = booker_user
					t_doc.db_insert(ignore_if_duplicate=True)

					if i <= 12:
						af_seq += 1
						af = frappe.get_doc(
							{
								"doctype": "Additional Field",
								"name": f"PERF-AF-{af_seq:06d}",
								"parent": t_name,
								"parenttype": "Event Ticket",
								"parentfield": "additional_fields",
								"idx": 1,
								"fieldname": "tshirt_size",
								"label": "T-Shirt Size",
								"value": ["S", "M", "L", "XL"][ticket_seq % 4],
							}
						)
						af.creation = ts
						af.modified = ts
						af.owner = booker_user
						af.modified_by = booker_user
						af.db_insert(ignore_if_duplicate=True)

					if ev_addons and ticket_seq % 2 == 0:
						aov_seq += 1
						aov = frappe.get_doc(
							{
								"doctype": "Ticket Add-on Value",
								"name": f"PERF-AOV-{aov_seq:06d}",
								"parent": t_name,
								"parenttype": "Event Ticket",
								"parentfield": "add_ons",
								"idx": 1,
								"add_on": ev_addons[0],
								"value": ["Kit A", "Kit B", "Kit C"][ticket_seq % 3],
							}
						)
						aov.creation = ts
						aov.modified = ts
						aov.owner = booker_user
						aov.modified_by = booker_user
						aov.db_insert(ignore_if_duplicate=True)

					if ev_tags and ticket_seq % 5 == 0:
						taglink_seq += 1
						tl = frappe.get_doc(
							{
								"doctype": "Buzz Tag Link",
								"name": f"PERF-TAGL-{taglink_seq:06d}",
								"tag": ev_tags[ticket_seq % len(ev_tags)],
								"document_type": "Event Ticket",
								"document_name": t_name,
							}
						)
						tl.creation = ts
						tl.modified = ts
						tl.owner = org_user
						tl.modified_by = org_user
						tl.db_insert(ignore_if_duplicate=True)

					if ticket_seq % 3 == 0:
						checkin_seq += 1
						ci = frappe.get_doc(
							{
								"doctype": "Event Check In",
								"name": f"PERF-CI-{checkin_seq:05d}",
								"event": ev_id,
								"ticket": t_name,
								"zone": ev_zones[0],
								"date": str(event_doc.start_date),
								"docstatus": 1,
							}
						)
						ci.creation = ts + timedelta(hours=1)
						ci.modified = ts + timedelta(hours=1)
						ci.owner = org_user
						ci.modified_by = org_user
						ci.db_insert(ignore_if_duplicate=True)

	if payment_seq > 0:
		# Bulk db_insert uses explicit integer names; advance the sequence so subsequent inserts never collide.
		next_payment_id = int(payment_seq) + 1
		# No Frappe API for sequence restart; value is strictly an int
		frappe.db.sql(  # nosemgrep
			f"ALTER SEQUENCE IF EXISTS `event_payment_id_seq` RESTART WITH {next_payment_id}"
		)
	# Standalone CLI seeder commits seeded records
	frappe.db.commit()  # nosemgrep
	print(
		f"Seeded {len(events)} events, {booking_seq} bookings, {ticket_seq} tickets, "
		f"{payment_seq} payments, {checkin_seq} check-ins."
	)


def _add_member(team_name: str, user: str, role: str) -> None:
	frappe.get_doc(
		{
			"doctype": "Buzz Team Membership",
			"team": team_name,
			"user": user,
			"team_role": role,
			"enabled": 1,
		}
	).insert(ignore_permissions=True)


def build_manifest(
	org_user: str,
	org_key: str,
	org_secret: str,
	viewer_user: str,
	viewer_key: str,
	viewer_secret: str,
) -> dict:
	public_events = frappe.get_all(
		"Buzz Event",
		filters={"is_published": 1, "route": ["like", "perf-event-%"]},
		fields=["name", "route", "title", "team", "medium", "free_event"],
		order_by="route asc",
	)
	flagship_ids = []
	for ev in public_events:
		ev_id = str(ev.name)
		t_count = frappe.db.count("Event Ticket", {"event": ev_id, "docstatus": 1})
		if t_count >= 50:
			zones = frappe.get_all(
				"Event Check-in Zone", filters={"event": ev_id, "enabled": 1}, pluck="name"
			)
			flagship_ids.append({"id": ev_id, "route": ev.route, "tickets": t_count, "zones": zones})

	organizer_teams = frappe.get_all(
		"Buzz Team Membership",
		filters={"user": org_user, "enabled": 1},
		pluck="team",
	)
	communities = frappe.get_all(
		"Buzz Team",
		filters={"team_name": ["like", f"{TEAM_PREFIX}%"], "is_published": 1},
		pluck="slug",
		order_by="slug asc",
	)

	return {
		"organizer": {
			"user": org_user,
			"email": ORGANIZER_EMAIL,
			"auth_header": f"token {org_key}:{org_secret}",
		},
		"viewer": {
			"user": viewer_user,
			"email": VIEWER_EMAIL,
			"auth_header": f"token {viewer_key}:{viewer_secret}",
		},
		"public_event_routes": [ev.route for ev in public_events],
		"public_event_ids": [str(ev.name) for ev in public_events],
		"flagship_events": flagship_ids,
		"organizer_teams": organizer_teams,
		"communities": communities,
		"cities": [c[0].lower().replace(" ", "-") for c in CITIES],
		"topics": TOPICS,
		"search_terms": SEARCH_TERMS,
	}


if __name__ == "__main__":
	main()
