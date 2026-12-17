from collections.abc import Iterable

import frappe

from buzz.notifications.kinds import DELIVERIES, KINDS, Delivery
from buzz.permissions import HUMAN_MEMBER_FILTERS, event_team_of

RULE = "Buzz Notification Rule"
TEAM, EVENT = "Buzz Team", "Buzz Event"
GLOBAL = ("", "")


class Preferences:
	"""How one kind of news about one event or team reaches each user.

	The narrowest scope with a rule wins: the event, then the host team, then the co-host
	teams, then the user's global rules, then the kind's default. On one scope, a rule for
	this kind beats a rule for every kind. Team rules count only on teams the user is on;
	when two co-host teams disagree, the quieter one wins."""

	def __init__(self, kind: str, event: str | int | None = None, team: str | None = None):
		if kind not in KINDS:
			raise ValueError(f"Unknown notification kind: {kind}")
		self.kind = KINDS[kind]
		self.event = str(event) if event else None
		self.team = team

	def delivery(self, users: Iterable[str], inherited: bool = False) -> dict[str, Delivery]:
		"""With `inherited`, what each user gets without the rules on the narrowest scope."""
		users = list(set(users))
		if not users:
			return {}
		levels = self.levels()[1:] if inherited else self.levels()
		scopes = [scope for level in levels for scope in level]
		self.members = self.memberships(users, [name for doctype, name in scopes if doctype == TEAM])
		self.rules = self.load_rules(users, [name for _, name in scopes])
		return {user: self.resolve(user, levels) for user in users}

	def split(self, users: Iterable[str]) -> tuple[list[str], list[str]]:
		"""(email_users, inbox_users). Users with `off` are in neither."""
		deliveries = self.delivery(users)
		return (
			sorted(user for user, delivery in deliveries.items() if delivery == "email"),
			sorted(user for user, delivery in deliveries.items() if delivery == "inbox"),
		)

	def levels(self) -> list[list[tuple[str, str]]]:
		levels = [[(EVENT, self.event)]] if self.event else []
		if self.team:
			levels.append([(TEAM, self.team)])
		elif self.event:
			levels.append([(TEAM, event_team_of(self.event))])
			levels.append([(TEAM, team) for team in co_host_teams(self.event)])
		return [*levels, [GLOBAL]]

	def resolve(self, user: str, levels: list[list[tuple[str, str]]]) -> Delivery:
		for level in levels:
			found = [delivery for scope in level if (delivery := self.rule(user, scope))]
			if found:
				return max(found, key=DELIVERIES.index)
		return self.kind.default

	def rule(self, user: str, scope: tuple[str, str]) -> Delivery | None:
		if scope[0] == TEAM and (user, scope[1]) not in self.members:
			return None
		return self.rules.get((user, *scope, self.kind.key)) or self.rules.get((user, *scope, ""))

	def load_rules(self, users: list[str], scope_names: list[str]) -> dict[tuple, Delivery]:
		rows = frappe.get_all(
			RULE,
			filters={
				"user": ("in", users),
				"kind": ("in", [self.kind.key, ""]),
				"scope_name": ("in", scope_names),
			},
			fields=["user", "scope_doctype", "scope_name", "kind", "delivery"],
		)
		return {(row.user, row.scope_doctype, row.scope_name, row.kind): row.delivery for row in rows}

	@staticmethod
	def memberships(users: list[str], teams: list[str]) -> set[tuple[str, str]]:
		if not teams:
			return set()
		rows = frappe.get_all(
			"Buzz Team Membership",
			filters={**HUMAN_MEMBER_FILTERS, "user": ("in", users), "team": ("in", teams)},
			fields=["user", "team"],
		)
		return {(row.user, row.team) for row in rows}


def co_host_teams(event: str) -> list[str]:
	return frappe.get_all(
		"Event CoHost",
		filters={"parenttype": EVENT, "parent": event, "status": "Accepted", "team": ("is", "set")},
		pluck="team",
	)


def save_rule(user: str, scope_doctype: str, scope_name: str, kind: str, delivery: Delivery | None) -> None:
	"""Sets one rule, or with no `delivery` removes it so the wider scope applies."""
	key = {
		"user": user,
		"scope_doctype": scope_doctype or "",
		"scope_name": str(scope_name or ""),
		"kind": kind or "",
	}
	name = frappe.db.get_value(RULE, key)
	if delivery is None:
		if name:
			frappe.delete_doc(RULE, name, ignore_permissions=True)
		return
	doc = frappe.get_doc(RULE, name) if name else frappe.new_doc(RULE).update(key)
	doc.delivery = delivery
	doc.save(ignore_permissions=True)
