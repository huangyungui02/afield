import { expect, test } from './fixtures';

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

test('流式推荐进入行程清单，商品仅展示预订入口不提供选中', async ({ page }) => {
	await page.goto('/new');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('商品卡片测试');
	const openCart = page.getByRole('button', { name: '打开行程清单' });
	const cart = page.getByRole('dialog', { name: '行程清单' });
	await page.route(
		'**/api/conversations/*/chat',
		async (route) => {
			await expect(openCart).toBeVisible();
			await openCart.tap();
			await expect(cart.getByText('行程清单暂无推荐。')).toBeVisible();
			await route.continue();
		},
		{ times: 1 }
	);
	await page.getByRole('button', { name: '发送', exact: true }).click();

	const other = cart.getByRole('region', { name: '其他', exact: true });
	await expect(other.getByRole('heading', { name: '景区直通车' })).toBeVisible();
	const filters = cart.getByRole('radiogroup', { name: '行程分类' });
	const all = filters.getByRole('radio', { name: '全部' });
	await expect(all).toBeChecked();
	await filters.getByRole('radio', { name: '交通' }).tap();
	await expect(cart.getByText('该分类暂无推荐。')).toBeVisible();
	await expect(other).toHaveCount(0);
	await filters.getByRole('radio', { name: '其他' }).tap();
	await expect(other).toBeVisible();
	await expect(other.getByRole('heading', { name: '其他', exact: true })).toHaveCount(0);
	await all.tap();
	await expect(other.getByRole('heading', { name: '其他', exact: true })).toBeVisible();
	const cards = other.getByRole('region', { name: '推荐商品' });
	const firstCard = await cards.nth(0).boundingBox();
	const secondCard = await cards.nth(1).boundingBox();
	expect(secondCard!.y - firstCard!.y - firstCard!.height).toBeGreaterThanOrEqual(16);
	await expect(other.getByRole('link', { name: '查看预订' })).toHaveAttribute(
		'href',
		'https://example.com/ticket'
	);
	await expect(other.getByRole('button', { name: /采用/ })).toHaveCount(0);

	await page.reload();
	await openCart.tap();
	await expect(other.getByRole('heading', { name: '景区直通车' })).toBeVisible();
	await expect(cart.getByRole('button', { name: '查看原消息' })).toHaveCount(0);
	await page.keyboard.press('Escape');
	await expect(cart).not.toBeVisible();

	await page.getByRole('button', { name: '返回探索' }).click();
	await page.getByRole('link', { name: '开始一段旅行' }).click();
	await page.getByRole('textbox', { name: '旅行需求' }).fill('想去海边散步');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText(/收到你的旅行想法/)).toBeVisible();
	await openCart.tap();
	await expect(cart.getByText('行程清单暂无推荐。')).toBeVisible();
});

for (const [prompt, category, firstName, secondName, independentName] of [
	['交通卡片测试', '交通', 'G100', 'D200', '9C8868'],
	['住宿卡片测试', '住宿', '西湖测试酒店', '西湖测试民宿', '临安测试民宿']
]) {
	test(`${category}卡片底部操作栏支持加入行程、锁定同组与取消`, async ({ page }) => {
		await page.goto('/new');
		await page.getByRole('textbox', { name: '旅行需求' }).fill(prompt);
		await page.getByRole('button', { name: '发送', exact: true }).click();
		await expect(
			page.getByText(category === '交通' ? '你更想坐哪一种？' : '你更喜欢哪一家？')
		).toBeVisible();

		await page.getByRole('button', { name: '打开行程清单' }).click();
		const section = page.getByRole('dialog').getByRole('region', { name: category, exact: true });
		const firstCard = section.locator('section').first();
		const secondCard = section.locator('section').nth(1);
		const first = firstCard.getByRole('button', { name: `选择 ${firstName}`, exact: true });
		const second = firstCard.getByRole('button', { name: `选择 ${secondName}`, exact: true });
		const independent = secondCard.getByRole('button', {
			name: `选择 ${independentName}`,
			exact: true
		});

		await expect(firstCard.getByRole('button', { name: '加入行程' })).toBeDisabled();
		await first.click();
		await expect(first).toHaveAttribute('aria-pressed', 'true');

		// 测试保存失败后重试
		await page.route('**/adoption', (route) => route.fulfill({ status: 503 }), { times: 1 });
		await firstCard.getByRole('button', { name: '加入行程' }).click();
		await expect(firstCard.getByRole('alert')).toHaveText('未能保存，请重试');
		await expect(firstCard.getByText('已加入行程', { exact: true })).toHaveCount(0);

		await firstCard.getByRole('button', { name: '加入行程' }).click();
		await expect(firstCard.getByText('已加入行程', { exact: true })).toBeVisible();
		await expect(second).toHaveAttribute('aria-disabled', 'true');

		await independent.click();
		await secondCard.getByRole('button', { name: '加入行程' }).click();
		await expect(secondCard.getByText('已加入行程', { exact: true })).toBeVisible();

		// 取消加入后退回未选并解锁同组其他项
		await firstCard.getByRole('button', { name: '取消加入' }).click();
		await expect(second).not.toHaveAttribute('aria-disabled', 'true');
		await second.click();
		await firstCard.getByRole('button', { name: '加入行程' }).click();
		await expect(firstCard.getByText('已加入行程', { exact: true })).toBeVisible();
		await expect(secondCard.getByText('已加入行程', { exact: true })).toBeVisible();
	});
}
