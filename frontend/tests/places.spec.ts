import { expect, test } from './fixtures';

test('景点推荐显示封面和理由，刷新后保留卡片', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.route('https://example.com/village.svg', (route) =>
		route.fulfill({
			contentType: 'image/svg+xml',
			body: '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="9"><rect width="16" height="9" fill="green"/></svg>'
		})
	);
	await page.route('https://example.com/missing.jpg', (route) => route.fulfill({ status: 404 }));
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('景点卡片测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();

	const recommendations = page.getByRole('region', { name: '推荐景点' });
	await expect(recommendations.getByRole('img', { name: '桃坪羌寨' })).toBeVisible();
	await expect(recommendations.getByText('沿着石巷看碉楼，适合慢慢逛。')).toBeVisible();
	await expect(recommendations.getByText('小鱼洞', { exact: true })).toBeVisible();
	await expect(recommendations.getByText('暂无封面')).toBeVisible();
	await expect(recommendations.getByRole('link')).toHaveCount(0);
	await expect(page.getByRole('button', { name: '发送', exact: true })).toBeVisible();

	await page.reload();
	await expect(recommendations.getByRole('img', { name: '桃坪羌寨' })).toBeVisible();
	await expect(recommendations.getByText('适合沿溪谷散步。')).toBeVisible();
});
