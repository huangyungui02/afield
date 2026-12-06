import { expect, test } from './fixtures';

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

test('流式推荐进入候选清单，商品可用触控独立采用和取消', async ({ page }) => {
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('商品卡片测试');
	const openCart = page.getByRole('button', { name: '打开候选清单' });
	const cart = page.getByRole('dialog', { name: '候选清单' });
	await page.route(
		'**/api/conversations/*/chat',
		async (route) => {
			await expect(openCart).toBeVisible();
			await openCart.tap();
			await expect(cart.getByText('候选清单暂无推荐。')).toBeVisible();
			await route.continue();
		},
		{ times: 1 }
	);
	await page.getByRole('button', { name: '发送', exact: true }).click();

	const other = cart.getByRole('region', { name: '其他', exact: true });
	await expect(other.getByRole('heading', { name: '景区直通车' })).toBeVisible();
	const filters = cart.getByRole('radiogroup', { name: '候选分类' });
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
	const adult = other.getByRole('button', { name: '采用 青山景区成人门票' });
	const morning = other.getByRole('button', { name: '采用 青山景区早场门票' });
	await adult.hover();
	await expect(other.getByText('采用', { exact: true })).toHaveCount(0);
	await adult.tap();
	await expect(adult).toHaveAttribute('aria-pressed', 'true');
	await morning.tap();
	await expect(morning).toHaveAttribute('aria-pressed', 'true');
	await expect(adult).toHaveAttribute('aria-pressed', 'true');
	await adult.tap();
	await expect(adult).toHaveAttribute('aria-pressed', 'false');
	await expect(morning).toHaveAttribute('aria-pressed', 'true');

	await page.reload();
	await openCart.tap();
	await expect(adult).toHaveAttribute('aria-pressed', 'false');
	await expect(morning).toHaveAttribute('aria-pressed', 'true');
	await expect(cart.getByRole('button', { name: '查看原消息' })).toHaveCount(0);
	await page.keyboard.press('Escape');
	await expect(cart).not.toBeVisible();

	await page.getByRole('button', { name: '打开旅行列表' }).click();
	await page.getByRole('button', { name: '开始一段旅行' }).click();
	await page.getByRole('textbox', { name: '旅行需求' }).fill('想去海边散步');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText(/收到你的旅行想法/)).toBeVisible();
	await openCart.tap();
	await expect(cart.getByText('候选清单暂无推荐。')).toBeVisible();
});

for (const [prompt, category, firstName, secondName, independentName] of [
	['交通卡片测试', '交通', 'G100', 'D200', '9C8868'],
	['住宿卡片测试', '住宿', '西湖测试酒店', '西湖测试民宿', '临安测试民宿']
]) {
	test(`${category}卡内单选，改选失败时保留原选择`, async ({ page }) => {
		await page.goto('/');
		await page.getByRole('textbox', { name: '旅行需求' }).fill(prompt);
		await page.getByRole('button', { name: '发送', exact: true }).click();
		await expect(
			page.getByText(category === '交通' ? '你更想坐哪一种？' : '你更喜欢哪一家？')
		).toBeVisible();
		await page.getByRole('button', { name: '打开候选清单' }).click();
		const section = page.getByRole('dialog').getByRole('region', { name: category, exact: true });
		const first = section.getByRole('button', { name: `采用 ${firstName}`, exact: true });
		const second = section.getByRole('button', { name: `采用 ${secondName}`, exact: true });
		const independent = section.getByRole('button', {
			name: `采用 ${independentName}`,
			exact: true
		});
		await first.press('Space');
		await expect(first).toHaveAttribute('aria-pressed', 'true');
		await expect(first).toBeFocused();
		await independent.press('Enter');
		await expect(independent).toHaveAttribute('aria-pressed', 'true');

		await page.route('**/adoption', (route) => route.fulfill({ status: 503 }), { times: 1 });
		await second.press('Enter');
		await expect(section.getByRole('alert')).toHaveText('未能保存，请重试');
		await expect(first).toHaveAttribute('aria-pressed', 'true');
		await expect(second).toHaveAttribute('aria-pressed', 'false');
		await second.press('Enter');
		await expect(second).toHaveAttribute('aria-pressed', 'true');
		await expect(first).toHaveAttribute('aria-pressed', 'false');
		await expect(independent).toHaveAttribute('aria-pressed', 'true');
	});
}
