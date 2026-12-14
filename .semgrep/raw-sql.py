import frappe


def tickets(event):
	# ruleid: buzz-raw-sql
	frappe.db.sql("select name from `tabEvent Ticket` where event = %s", event)
	# ruleid: buzz-raw-sql
	frappe.db.sql_list("select name from `tabEvent Ticket`")
	# ruleid: buzz-raw-sql
	frappe.db.sql_ddl("drop table `tabOld`")
	# ruleid: buzz-raw-sql
	frappe.db.multisql({"mariadb": "select 1", "postgres": "select 1"})

	ticket = frappe.qb.DocType("Event Ticket")
	# ok: buzz-raw-sql
	frappe.qb.from_(ticket).select(ticket.name).where(ticket.event == event).run()
	# ok: buzz-raw-sql
	return frappe.get_all("Event Ticket", filters={"event": event}, pluck="name")
