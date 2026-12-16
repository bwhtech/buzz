import { telemetryPlugin } from "@framework/ui/telemetry"
import {
	Alert,
	Badge,
	Button,
	Dialog,
	ErrorMessage,
	FormControl,
	TextInput,
	frappeRequest,
	resourcesPlugin,
	setConfig,
} from "frappe-ui"
import { createApp } from "vue"

import App from "./App.vue"
import { applyLanguageFromQuery } from "./composables/useLanguage"
import { session } from "./data/session"
import router from "./router"
import { initSocket } from "./socket"
import { captureLongFrames, loadPosthog } from "./telemetry"
import translationPlugin from "./translation"
import { reloadForNewBuild } from "./utils/staleBuild"

import "./index.css"

const globalComponents = {
	Button,
	TextInput,
	FormControl,
	ErrorMessage,
	Dialog,
	Alert,
	Badge,
}

const app = createApp(App)

setConfig("resourceFetcher", frappeRequest)

// Before the router runs and may redirect away from the query.
applyLanguageFromQuery(router)

// Before the router, whose afterEach translates page titles through `__`.
app.use(translationPlugin)
app.use(router)
app.use(resourcesPlugin)
if (session.isLoggedIn) app.use(telemetryPlugin, { app_name: "buzz", router })

// The bench renders boot data into the page; the Vite dev server does not, so dev fetches it
// before mounting, as App.vue reads `window.playground` at setup.
const bootData =
	process.env.NODE_ENV === "development"
		? fetch("/api/v2/method/buzz.www.dashboard.get_context_for_dev", { method: "POST" })
				.then((response) => response.json())
				.then(({ data }) => Object.assign(window, data))
				.catch(() => {})
		: Promise.resolve()

// Covers async components too (dialogs, the rich text editor). Deferred, so a failed page
// load reloads through router.onError into the page being opened.
window.addEventListener("vite:preloadError", () => setTimeout(() => reloadForNewBuild()))

const socket = initSocket()
app.config.globalProperties.$socket = socket

for (const [key, component] of Object.entries(globalComponents)) {
	app.component(key, component)
}

bootData.then(() => {
	loadPosthog()
	captureLongFrames(router)
	app.mount("#app")
})
