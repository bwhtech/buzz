import { test as teardown } from "@playwright/test"

import { updateDoc } from "../helpers/frappe"

// onboarding.setup.ts turns onboarding on for the whole site; later runs and other
// projects must find it off again.
teardown("turn onboarding back off", async ({ request }) => {
	await updateDoc(request, "Buzz Settings", "Buzz Settings", { enable_onboarding: 0 })
})
