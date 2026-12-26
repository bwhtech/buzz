import { defineConfig, devices } from "@playwright/test"

// Auth state file path (added to .gitignore)
const authFile = "e2e/.auth/user.json"
const frontdeskFile = "e2e/.auth/frontdesk.json"
const ticketsAttendeeFile = "e2e/.auth/tickets-attendee.json"
const settingsUserFile = "e2e/.auth/settings-user.json"
const agentOwnerFile = "e2e/.auth/agent-owner.json"
const baseURL = process.env.BASE_URL || "http://buzz.test:8000"

/**
 * Playwright configuration for Buzz E2E tests.
 *
 * Uses the recommended "setup project" pattern for authentication:
 * 1. Setup project runs first and saves auth state to file
 * 2. Other projects depend on setup and reuse the stored auth state
 *
 * @see https://playwright.dev/docs/auth
 * @see https://playwright.dev/docs/test-configuration
 */
export default defineConfig({
	testDir: "./e2e/tests",
	// Specs run in parallel; tests within a spec keep their order.
	fullyParallel: false,
	forbidOnly: !!process.env.CI,
	retries: process.env.CI ? 2 : 0,
	workers: 4,
	// CI runs in shards; each writes a blob report that a later job merges into HTML.
	reporter: process.env.CI ? [["github"], ["blob"]] : "html",

	timeout: 60000,
	expect: {
		timeout: 10000,
	},

	/* Shared settings for all the projects below. See https://playwright.dev/docs/api/class-testoptions. */
	use: {
		baseURL,
		trace: "on-first-retry",
		video: "on-first-retry",
		screenshot: "only-on-failure",
		actionTimeout: 15000,
		navigationTimeout: 30000,
	},

	/* Configure projects for major browsers */
	projects: [
		{
			name: "setup",
			testMatch: /auth\.setup\.ts/,
		},
		{
			// Every seeded user is created here, serially: parallel setups deadlock on User.
			name: "users-setup",
			testMatch: /users\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["setup"],
		},
		{
			name: "event-setup",
			testMatch: /\/event\.setup\.ts$/,
			use: {
				storageState: authFile,
			},
			dependencies: ["setup"],
		},
		{
			name: "login-modal",
			testMatch: /login-modal\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: { cookies: [], origins: [] },
			},
			dependencies: ["setup"],
		},
		{
			name: "chromium",
			testIgnore:
				/guest-booking|custom-forms|form-builder|event-proposal|login-modal|check-in|tickets|language|user-settings|ticket-holds|offline-payment|coupons|add-host|registration-requests|onboarding|agents/,
			use: {
				...devices["Desktop Chrome"],
				storageState: authFile,
			},
			// create-community.spec.ts signs in as the member user-settings-setup seeds.
			dependencies: ["setup", "event-setup", "user-settings-setup"],
		},
		{
			name: "guest-event-setup",
			testMatch: /guest-event\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["setup"],
		},
		{
			name: "guest-chromium",
			testMatch: /guest-booking\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
			},
			dependencies: ["guest-event-setup"],
		},
		{
			name: "event-proposal-setup",
			testMatch: /event-proposal\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["setup"],
		},
		{
			name: "event-proposal-chromium",
			testMatch: /event-proposal\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: authFile,
			},
			dependencies: ["event-proposal-setup"],
		},
		{
			name: "check-in-setup",
			testMatch: /check-in\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["users-setup"],
		},
		{
			name: "check-in-chromium",
			testMatch: /check-in\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: frontdeskFile,
				// Offline check-in keeps its guest list in CacheStorage, which exists only in a
				// secure context. CI serves plain http on a non-localhost host. The headless
				// shell ignores this flag, so these specs run on full Chromium.
				channel: "chromium",
				launchOptions: {
					args: [`--unsafely-treat-insecure-origin-as-secure=${new URL(baseURL).origin}`],
				},
			},
			dependencies: ["check-in-setup"],
		},
		{
			name: "tickets-setup",
			testMatch: /tickets\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["users-setup"],
		},
		{
			name: "tickets-chromium",
			testMatch: /tickets\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: ticketsAttendeeFile,
			},
			dependencies: ["tickets-setup"],
		},
		{
			name: "user-settings-setup",
			testMatch: /user-settings\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["users-setup"],
		},
		{
			// Its own user: the spec rewrites the session user's profile, which the shared
			// session's other specs read.
			name: "user-settings-chromium",
			testMatch: /user-settings\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: settingsUserFile,
			},
			dependencies: ["user-settings-setup"],
		},
		{
			name: "agents-setup",
			testMatch: /agents\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["users-setup"],
		},
		{
			// Its own user: the spec signs agents in and out of the session user's account.
			name: "agents-chromium",
			testMatch: /agents\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: agentOwnerFile,
			},
			dependencies: ["agents-setup"],
		},
		{
			name: "language-setup",
			testMatch: /language\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["setup"],
		},
		{
			// The guest specs in here drop the storage state per describe block.
			name: "language-chromium",
			testMatch: /language\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: authFile,
			},
			dependencies: ["language-setup"],
		},
		{
			name: "offline-payment-setup",
			testMatch: /offline-payment\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["setup"],
		},
		{
			name: "offline-payment-chromium",
			testMatch: /offline-payment\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: authFile,
			},
			dependencies: ["offline-payment-setup"],
		},
		{
			name: "custom-forms-setup",
			testMatch: /custom-forms\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["users-setup"],
		},
		{
			name: "custom-forms-chromium",
			testMatch: /(custom-forms(-access)?|form-builder)\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: authFile,
			},
			dependencies: ["custom-forms-setup"],
		},

		{
			name: "coupons-setup",
			testMatch: /coupons\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["setup"],
		},
		{
			name: "coupons-chromium",
			testMatch: /coupons(-dashboard)?\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: authFile,
			},
			dependencies: ["coupons-setup"],
		},
		{
			name: "add-host-setup",
			testMatch: /add-host\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["setup"],
		},
		{
			name: "add-host-chromium",
			testMatch: /add-host\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: authFile,
			},
			dependencies: ["add-host-setup"],
		},
		{
			name: "registration-requests-setup",
			testMatch: /registration-requests\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["users-setup"],
		},
		{
			// The organizer runs on the shared session; the requester gets a context of their own.
			name: "registration-requests-chromium",
			testMatch: /registration-requests\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: authFile,
			},
			dependencies: ["registration-requests-setup"],
		},
		{
			name: "onboarding-setup",
			testMatch: /onboarding\.setup\.ts/,
			teardown: "onboarding-teardown",
			use: {
				storageState: authFile,
			},
			dependencies: ["users-setup"],
		},
		{
			name: "onboarding-teardown",
			testMatch: /onboarding\.teardown\.ts/,
			use: {
				storageState: authFile,
			},
		},
		{
			// Each flow runs as a user of its own (see onboarding.setup.ts).
			name: "onboarding-chromium",
			testMatch: /onboarding\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
			},
			dependencies: ["onboarding-setup"],
		},
		{
			name: "ticket-holds-setup",
			testMatch: /ticket-holds\.setup\.ts/,
			use: {
				storageState: authFile,
			},
			dependencies: ["setup"],
		},
		{
			name: "ticket-holds-chromium",
			testMatch: /ticket-holds\.spec\.ts/,
			use: {
				...devices["Desktop Chrome"],
				storageState: authFile,
			},
			dependencies: ["ticket-holds-setup"],
		},

		// {
		// 	name: "firefox",
		// 	use: { ...devices["Desktop Firefox"] },
		// },

		// {
		// 	name: "webkit",
		// 	use: { ...devices["Desktop Safari"] },
		// },

		/* Test against mobile viewports. */
		// {
		//   name: 'Mobile Chrome',
		//   use: { ...devices['Pixel 5'] },
		// },
		// {
		//   name: 'Mobile Safari',
		//   use: { ...devices['iPhone 12'] },
		// },

		/* Test against branded browsers. */
		// {
		//   name: 'Microsoft Edge',
		//   use: { ...devices['Desktop Edge'], channel: 'msedge' },
		// },
		// {
		//   name: 'Google Chrome',
		//   use: { ...devices['Desktop Chrome'], channel: 'chrome' },
		// },
	],

	/* Run your local dev server before starting the tests */
	// webServer: {
	//   command: 'npm run start',
	//   url: 'http://localhost:3000',
	//   reuseExistingServer: !process.env.CI,
	// },
})
