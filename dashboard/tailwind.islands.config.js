import typography from "@tailwindcss/typography"
import frappeUIPreset from "frappe-ui/tailwind"

import lucideIconsPlugin from "./node_modules/frappe-ui/tailwind/lucideIconsPlugin.js"
// Not in frappe-ui's package exports, hence the relative paths.
import themePlugin from "./node_modules/frappe-ui/tailwind/plugin.js"

export default {
	// Without forms, whose base styles would reach the page's own inputs.
	presets: [{ ...frappeUIPreset, plugins: [typography, themePlugin, lucideIconsPlugin] }],
	// Utilities apply only inside islands, and preflight stays off, so the page keeps its styles.
	important: ".buzz-island",
	corePlugins: { preflight: false },
	theme: { extend: { transitionTimingFunction: { "out-quint": "var(--ease-out)" } } },
	// Event pages switch theme on data-mode, not data-theme.
	darkMode: ["selector", '[data-mode="dark"]'],
	content: [
		"./src/islands/**/*.{vue,ts}",
		"./src/components/dashboard/teams/{AddEventMenu,AddEventDialog,ExistingEventForm,ExternalEventForm,FollowCommunityIsland,CommunityPreferencesDialog}.vue",
		"./src/components/dashboard/teams/addEventOptions.ts",
		"./src/components/LoginDialog.vue",
		"./src/components/playground/*.vue",
		"./node_modules/frappe-ui/src/components/{Badge,Button,Dialog,Dropdown,Menu,ItemListRow,FormControl,TextInput,Combobox,DatePicker,ErrorMessage,Popover,Select,Switch,TabButtons,Toast,shared}/**/*.{vue,ts}",
		// Add each dashboard component an island imports, and the frappe-ui component folders
		// it uses, e.g. "./node_modules/frappe-ui/src/components/{Button,Dialog}/**/*.{vue,ts}".
	],
}
