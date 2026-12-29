import { expect, test } from './fixtures';

test('景点推荐可打开已保存的飞猪详情并返回对话', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.route('https://example.com/village.svg', (route) =>
		route.fulfill({
			contentType: 'image/svg+xml',
			body: '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="9"><rect width="16" height="9" fill="green"/></svg>'
		})
	);
	await page.route('https://example.com/missing.jpg', (route) => route.fulfill({ status: 404 }));
	await page.route('https://webapi.amap.com/maps?*', (route) =>
		route.fulfill({
			contentType: 'application/javascript',
			body: `
				window.AMap = {
					Map: class {
						constructor(container, options) {
							this.container = container;
							container.dataset.center = (options.center || []).join(',');
						}
						on(event, listener) { this.complete = listener; }
						add(markers) {
							for (const marker of markers) this.container.append(marker.element);
							this.complete?.();
						}
						destroy() { this.container.replaceChildren(); }
					},
					Marker: class {
						constructor({ content, title }) {
							this.element = document.createElement('div');
							this.element.title = title;
							this.element.append(content);
						}
					}
				};
				window.___onAPILoaded();
			`
		})
	);
	await page.goto('/new');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('景点卡片测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();

	const recommendations = page.getByRole('region', { name: '推荐景点' });
	await expect(recommendations.getByRole('img', { name: '桃坪羌寨' })).toBeVisible();
	const rank = recommendations.getByText('阿坝本地人推荐景点榜第2名', { exact: true });
	await expect(rank).toBeVisible();
	await expect(rank).toHaveCount(1);
	await expect(recommendations.getByText('沿着石巷看碉楼，适合慢慢逛。')).toBeVisible();
	await expect(recommendations.getByText('小鱼洞', { exact: true })).toBeVisible();
	await expect(recommendations.getByText('暂无封面')).toBeVisible();
	await expect(recommendations).toHaveCount(2);
	await expect(recommendations.first().getByRole('link')).toHaveCount(1);
	await expect(recommendations.last().getByRole('link')).toHaveCount(1);
	const reply = page.locator('article').filter({ has: recommendations });
	await expect(reply).toContainText(/第一处适合逛古村。.*桃坪羌寨.*第二处适合走溪边。.*小鱼洞/s);
	const cover = recommendations.getByRole('img', { name: '桃坪羌寨' });
	const title = recommendations.getByText('桃坪羌寨', { exact: true });
	const mobileCover = (await cover.boundingBox())!;
	expect((await title.boundingBox())!.y).toBeGreaterThanOrEqual(mobileCover.y + mobileCover.height);
	await expect(page.getByRole('button', { name: '发送', exact: true })).toBeVisible();

	await page.setViewportSize({ width: 1440, height: 900 });
	await page.reload();
	await expect(cover).toBeVisible();
	await expect(rank).toBeVisible();
	const desktopCover = (await cover.boundingBox())!;
	const desktopCard = (await recommendations.first().boundingBox())!;
	const desktopText = (await reply.locator('.prose').first().boundingBox())!;
	expect(desktopCard.x).toBe(desktopText.x);
	expect(desktopCard.width).toBe(desktopText.width);
	expect(Math.abs(desktopCover.width - desktopCard.width / 3)).toBeLessThan(1);
	expect((await title.boundingBox())!.x).toBeGreaterThanOrEqual(
		desktopCover.x + desktopCover.width
	);
	await expect(recommendations.getByText('适合沿溪谷散步。')).toBeVisible();
	await expect(reply).toContainText(/第一处适合逛古村。.*桃坪羌寨.*第二处适合走溪边。.*小鱼洞/s);

	await recommendations.getByRole('link', { name: '查看桃坪羌寨详情' }).click();
	await expect(page).toHaveURL(/\/chat\/[^/]+\/pois\/search-pois:1$/);
	await expect(page.getByRole('heading', { name: '桃坪羌寨', exact: true })).toBeVisible();
	const detailCover = page.getByRole('img', { name: '桃坪羌寨' });
	const description = page.getByText('沿着石巷，可以看见羌族碉楼。');
	await expect(detailCover).toBeVisible();
	await expect(description).toBeVisible();
	await expect(page.getByText('古镇古村', { exact: true })).toHaveCount(0);
	const coverBounds = (await detailCover.boundingBox())!;
	const descriptionBounds = (await description.boundingBox())!;
	expect(coverBounds.x).toBe(descriptionBounds.x);
	expect(coverBounds.width).toBe(descriptionBounds.width);
	const location = page.getByRole('region', { name: '地理位置' });
	await expect(location.getByText('四川省阿坝州理县桃坪镇')).toBeVisible();
	await expect(page.getByLabel('桃坪羌寨的高德地图')).toHaveCount(0);
	await location.getByRole('button', { name: '查看地图' }).click();
	const expandedMap = page.getByRole('dialog', { name: '桃坪羌寨' });
	const map = expandedMap.getByLabel('桃坪羌寨的高德地图');
	await expect(map).toHaveAttribute('data-center', '103.442845,31.564535');
	await expect(map.getByTitle('桃坪羌寨')).toBeVisible();
	await expect(expandedMap.getByRole('link', { name: '在高德地图中打开' })).toHaveAttribute(
		'href',
		/^https:\/\/uri\.amap\.com\/marker\?position=103\.442845%2C31\.564535&/
	);
	await expandedMap.getByRole('button', { name: '关闭地图' }).click();
	await expect(expandedMap).toBeHidden();
	await expect(page.getByText('参考票价 ¥60')).toBeVisible();
	await expect(page.getByRole('link', { name: '去飞猪查看' })).toHaveAttribute(
		'href',
		'https://example.com/booking'
	);
	await page.reload();
	await expect(page.getByRole('heading', { name: '桃坪羌寨', exact: true })).toBeVisible();
	const back = page.getByRole('link', { name: '返回对话' });
	await expect(back).toHaveText('');
	await page.setViewportSize({ width: 390, height: 844 });
	await expect(page.getByRole('button', { name: '返回探索' })).toBeHidden();
	await back.click();
	await expect(recommendations.getByRole('link', { name: '查看桃坪羌寨详情' })).toBeVisible();
	await recommendations.getByRole('link', { name: '查看小鱼洞详情' }).click();
	await expect(page.getByRole('heading', { name: '小鱼洞', exact: true })).toBeVisible();
	await expect(location).toHaveCount(0);
});
