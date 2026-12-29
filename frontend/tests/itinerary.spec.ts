import { expect, test } from './fixtures';

for (const mobile of [false, true]) {
	test(`${mobile ? '手机' : '桌面'}逐天行程保存、修改和基础安排变更`, async ({ page }) => {
		await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
		await page.goto(mobile ? '/new' : '/');
		const send = async (text: string) => {
			await page.getByRole('textbox', { name: '旅行需求' }).fill(text);
			await page.getByRole('button', { name: '发送', exact: true }).click();
		};
		await send('展示交通住宿');
		await expect(
			page.getByText('建议乘 G123 到杭州，入住测试酒店。请在聊天中确认。')
		).toBeVisible();
		const packing = page.getByRole('region', { name: '行李清单', exact: true });
		await send('确认交通住宿');
		await expect(page.getByText('好的，接下来安排每日行程。')).toBeVisible();
		await expect(packing).toHaveCount(0);
		await send('每日行程测试');
		const cards = page.getByRole('region', { name: '每日行程', exact: true });
		await expect(cards).toHaveCount(2);
		await expect(page.getByText('可以继续告诉我想调整的内容。', { exact: true })).toBeVisible();
		await expect(packing.getByRole('listitem')).toHaveText(['身份证', '充电宝', '折叠伞']);
		await page.reload();
		await expect(packing.getByRole('listitem')).toHaveText(['身份证', '充电宝', '折叠伞']);
		await expect(cards).toHaveCount(2);
		await expect(cards.first().getByText('09:30–12:00', { exact: true })).toBeVisible();
		await expect(cards.first().getByText('12:00–13:00', { exact: true })).toBeVisible();
		const secondNotes = cards.nth(1).locator('footer .prose p');
		await expect(secondNotes).toHaveText(['穿衣：带防滑鞋。', '待核实：开放信息尚需核实。']);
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
		await expect(page.getByText('已更新酒店建议，请在聊天中确认。')).toBeVisible();
		await expect(cards).toHaveCount(3);
		await page.reload();
		await expect(cards).toHaveCount(3);
		expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
			true
		);
	});
}
