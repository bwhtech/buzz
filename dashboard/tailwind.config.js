import frappeUIPreset, { content as frappeUIContent } from "frappe-ui/tailwind"

export default {
	presets: [frappeUIPreset],
	// `hover:` only where a fine pointer can hover, so a tapped control never stays lit.
	future: { hoverOnlyWhenSupported: true },
	content: [
		"./index.html",
		"./src/**/*.{vue,js,ts,jsx,tsx}",
		...frappeUIContent,
		// frappe-ui/experimental is deliberately absent from the `content` export, so
		// nothing under it is scanned: ListView renders unstyled, and Accordion loses
		// its chevron rotation, which lives in a group-data variant.
		"./node_modules/frappe-ui/experimental/**/*.{vue,js,ts,jsx,tsx}",
	],
	theme: {
		extend: {
			transitionTimingFunction: { "out-quint": "var(--ease-out)" },
			fontFamily: {
				display: ['"League Gothic"', '"Arial Narrow"', "sans-serif"],
			},
		},
	},
	plugins: [],
}
