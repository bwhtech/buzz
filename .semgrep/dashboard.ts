// ruleid: buzz-dashboard-legacy-resource
import { createResource, toast } from "frappe-ui"
// ruleid: buzz-dashboard-legacy-resource
import { createListResource } from "frappe-ui"
// ok: buzz-dashboard-legacy-resource
import { useCall, useList } from "frappe-ui"

// ruleid: buzz-dashboard-v1-method-url
const legacy = useCall({ url: "/api/method/buzz.api.tickets.get_ticket_details" })
// ok: buzz-dashboard-v1-method-url
const ticket = useCall({ url: "/api/v2/method/buzz.api.tickets.get_ticket_details" })
