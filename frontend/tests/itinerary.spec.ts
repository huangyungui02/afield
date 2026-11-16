import { expect, test } from './fixtures';

for (const mobile of [false, true]) {
	test(`${mobile ? '手机' : '桌面'}逐天行程保存、修改和基础安排变更`, async ({ page }) => {
		await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
		await page.goto('/');
		const send = async (text: string) => {
			await page.getByRole('textbox', { name: '旅行需求' }).fill(text);
			await page.getByRole('button', { name: '发送', exact: true }).click();
		};
		await send('展示方案');
		const proposal = page.getByRole('region', { name: '交通与住宿方案' });
		await proposal.getByRole('button', { name: '确认方案', exact: true }).click();
		await expect(proposal.getByText('已确认方案', { exact: true })).toBeVisible();
		await send('每日行程测试');
		const cards = page.getByRole('region', { name: '每日行程', exact: true });
		await expect(cards).toHaveCount(2);
		await expect(page.getByText('可以继续告诉我想调整的内容。', { exact: true })).toBeVisible();
		await page.reload();
		await expect(cards).toHaveCount(2);
		await expect(cards.first().getByText('09:30–12:00', { exact: true })).toBeVisible();
		await expect(
			cards
				.first()
				.locator('p')
				.filter({ hasText: /^12:00$/ })
		).toBeVisible();
		const url = page.url();
		const id = url.split('/').at(-1);
		let detail = await (await page.request.get(`/api/conversations/${id}`)).json();
		expect(detail.itineraries).toHaveLength(2);
		await send('修改当天行程');
		await expect(cards).toHaveCount(3);
		await expect(cards.first().getByText('已有新版行程', { exact: true })).toBeVisible();
		await page.reload();
		await expect(cards.last().getByText('调整后的第一天', { exact: true })).toBeVisible();
		detail = await (await page.request.get(`/api/conversations/${id}`)).json();
		expect(detail.itineraries.map((day: { title: string }) => day.title)).toEqual([
			'调整后的第一天',
			'第二天'
		]);
		await send('换酒店');
		await expect(cards).toHaveCount(3);
		await page.reload();
		await expect(cards).toHaveCount(3);
		expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
			true
		);
	});
}
