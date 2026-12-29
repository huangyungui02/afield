import { expect, test } from './fixtures';

test('同类型商品共用一张卡片，不同类型分开展示', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.route('https://example.com/ticket.svg', (route) =>
		route.fulfill({
			contentType: 'image/svg+xml',
			body: '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="9"><rect width="16" height="9" fill="green"/></svg>'
		})
	);
	await page.goto('/new');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('商品卡片测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();

	const products = page.getByRole('region', { name: '推荐商品' });
	const ticket = products.filter({ hasText: '青山景区成人门票' });
	const bus = products.filter({ hasText: '青山景区直通车' });
	const booking = ticket.getByRole('link', { name: '查看预订' });
	const cover = ticket.locator('img');
	const title = ticket.getByText('青山景区成人门票', { exact: true });
	const price = ticket.getByText('¥50 起');
	const reply = page.locator('article').filter({ has: ticket });

	await expect(reply).toContainText(
		/上午入园可以选成人票。.*青山景区成人门票.*回程可以比较景区直通车。.*青山景区直通车.*直通车的发车时间还待核实。/s
	);
	await expect(ticket.getByRole('heading', { name: '门票', exact: true })).toBeVisible();
	await expect(ticket.getByRole('listitem')).toHaveText([
		/青山景区成人门票/,
		'青山景区早场门票',
		'青山景区免排队门票'
	]);
	await expect(price).toBeVisible();
	await expect(cover).toBeVisible();
	const mobileCover = (await cover.boundingBox())!;
	expect(mobileCover.width / mobileCover.height).toBeCloseTo(4 / 3, 1);
	expect((await title.boundingBox())!.x).toBeGreaterThan(mobileCover.x + mobileCover.width);
	expect((await price.boundingBox())!.x).toBeGreaterThan((await title.boundingBox())!.x);
	await expect(booking).toHaveAttribute('href', 'https://example.com/ticket');
	await expect(booking).toHaveAttribute('target', '_blank');
	await expect(bus.getByRole('heading', { name: '景区直通车', exact: true })).toBeVisible();
	await expect(bus.getByRole('listitem')).toHaveText(['青山景区直通车']);
	await expect(bus.getByRole('link')).toHaveCount(0);
	await expect(bus.locator('img')).toHaveCount(0);

	await expect(page.getByRole('button', { name: '发送', exact: true })).toBeVisible();
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.reload();
	await expect(products).toHaveCount(2);
	await expect(cover).toBeVisible();
	expect((await cover.boundingBox())!.width).toBeGreaterThan(mobileCover.width);
	await expect(ticket.getByRole('heading', { name: '门票', exact: true })).toBeVisible();
	await expect(ticket.getByRole('listitem')).toHaveCount(3);
	await expect(booking).toHaveAttribute('href', 'https://example.com/ticket');
});
