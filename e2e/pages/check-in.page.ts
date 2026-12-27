import { expect, Locator, Page } from "@playwright/test"

export class CheckInPage {
	private page: Page
	accessDeniedMessage: Locator
	manualTicketInput: Locator
	ticketModal: Locator
	private scanButton: Locator
	private checkButton: Locator
	private checkInButton: Locator

	constructor(page: Page) {
		this.page = page
		this.accessDeniedMessage = page.getByText("Access denied")
		this.manualTicketInput = page.getByPlaceholder("Enter ticket ID manually")
		this.scanButton = page.getByRole("button", { name: "Scan tickets", exact: true })
		this.checkButton = page.getByRole("button", { name: "Check", exact: true })
		this.ticketModal = page.getByRole("dialog")
		this.checkInButton = page.getByRole("button", { name: "Check in", exact: true })
	}

	async goto(eventName?: string): Promise<void> {
		await this.page.goto(eventName ? `/b/check-in/${eventName}` : "/b/check-in")
		await this.page.waitForLoadState("networkidle")
	}

	async submitTicketId(ticketId: string): Promise<void> {
		await this.manualTicketInput.fill(ticketId)
		await this.checkButton.click()
	}

	/** Clicks Check in and waits for the request to land; the scanner then reopens on its own. */
	async confirmCheckIn(): Promise<void> {
		const recorded = this.page.waitForResponse(
			(response) => response.url().includes("checkin_ticket") && response.status() === 200,
		)
		await this.checkInButton.click()
		await recorded
		await expect(this.manualTicketInput).toBeVisible()
	}

	async expectScannerVisible(): Promise<void> {
		await this.scanButton.click({ timeout: 15000 })
		await expect(this.manualTicketInput).toBeVisible({ timeout: 15000 })
		await expect(this.accessDeniedMessage).toBeHidden()
	}

	async expectAccessDenied(): Promise<void> {
		await expect(this.accessDeniedMessage).toBeVisible({ timeout: 15000 })
	}

	async expectTicketModal(attendeeName: string): Promise<void> {
		await expect(this.ticketModal).toBeVisible({ timeout: 15000 })
		await expect(this.ticketModal.getByText(attendeeName)).toBeVisible()
	}

	/** Nothing cuts the text off. Clipped text is still in the DOM, so toBeVisible passes on it. */
	async expectReadInFull(text: string): Promise<void> {
		const line = this.ticketModal.getByText(text)
		await expect(line).toBeVisible()
		const clippedBy = await line.evaluate((element) => {
			const range = document.createRange()
			range.selectNodeContents(element)
			const content = range.getBoundingClientRect()
			const cutting: string[] = []
			for (let box: Element | null = element; box; box = box.parentElement) {
				if (getComputedStyle(box).overflow === "visible") continue
				const edge = box.getBoundingClientRect()
				// Half a pixel of slack for subpixel layout.
				if (content.right > edge.right + 0.5 || content.bottom > edge.bottom + 0.5)
					cutting.push(box.className)
			}
			return cutting
		})
		expect(clippedBy).toEqual([])
	}

	async expectToast(message: string | RegExp): Promise<void> {
		await expect(this.page.getByText(message).first()).toBeVisible({ timeout: 15000 })
	}
}
