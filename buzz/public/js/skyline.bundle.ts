import { Skyline } from "./skyline/skyline"

for (const root of document.querySelectorAll<HTMLElement>("[data-skyline]"))
	new Skyline(root).start()
