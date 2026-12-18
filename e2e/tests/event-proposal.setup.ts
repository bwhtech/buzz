import { test as setup } from "@playwright/test"

import { ensureDoc } from "../helpers/frappe"

setup("setup event proposal category", async ({ request }) => {
	await ensureDoc(request, "Event Category", {
		name: "E2E Test Category",
		enabled: 1,
		slug: "e2e-test-category",
	})
})
