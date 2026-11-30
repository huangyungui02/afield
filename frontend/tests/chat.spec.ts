import type { Detail } from '../src/lib/api';
import { expect, test, type Page } from './fixtures';

test('从出发意图开始旅行，灵感可以编辑后再发送', async ({ page }) => {
	await page.goto('/');
	await expect(page.getByRole('heading', { name: '这次，想怎样出走？' })).toBeVisible();
	await expect(page.getByRole('main').locator('img')).toHaveCount(0);
	const composer = page.getByRole('textbox', { name: '旅行需求' });
	await composer.fill('只有两天时间。');
	const inspiration = page.getByRole('button', { name: '想找个安静的地方放空两天。' });
	await inspiration.click();
	await inspiration.click();
	await expect(composer).toHaveValue('只有两天时间。\n想找个安静的地方放空两天。');
	await expect(page).toHaveURL('/');
	await composer.fill('只有两天时间，想去海边走走。');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText(/收到你的旅行想法/)).toBeVisible();
	await expect(page.locator('article').first()).toContainText('只有两天时间，想去海边走走。');
});

for (const mobile of [false, true]) {
	test(`${mobile ? '手机' : '桌面'}新旅行发送前不创建会话，空白会话不能重复新建`, async ({
		page
	}) => {
		await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
		let creates = 0;
		page.on('request', (request) => {
			if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/conversations')
				creates++;
		});
		await page.goto('/');
		const existing = await (await page.request.get('/api/conversations')).json();
		const newTravel = page.getByRole('button', {
			name: '开始一段旅行',
			exact: true
		});
		if (mobile) await page.getByRole('button', { name: '打开旅行列表' }).click();
		await expect(newTravel).toBeDisabled();
		if (mobile) await page.keyboard.press('Escape');
		await page.getByRole('textbox', { name: '旅行需求' }).fill('想去四姑娘山');
		if (mobile) await page.getByRole('button', { name: '打开旅行列表' }).click();
		await expect(newTravel).toBeDisabled();
		if (mobile) await page.keyboard.press('Escape');
		expect(creates).toBe(0);
		expect(await (await page.request.get('/api/conversations')).json()).toHaveLength(
			existing.length
		);
		await page.getByRole('button', { name: '发送', exact: true }).click();
		await expect(page.getByText(/收到你的旅行想法/)).toBeVisible();
		expect(creates).toBe(1);
		if (mobile) await page.getByRole('button', { name: '打开旅行列表' }).click();
		await newTravel.click();
		await expect(page).toHaveURL('/');
		if (mobile) await page.getByRole('button', { name: '打开旅行列表' }).click();
		await expect(newTravel).toBeDisabled();
		await page.reload();
		if (mobile) await page.getByRole('button', { name: '打开旅行列表' }).click();
		await expect(newTravel).toBeDisabled();
		expect(creates).toBe(1);
		expect(await (await page.request.get('/api/conversations')).json()).toHaveLength(
			existing.length + 1
		);
	});
}

test('模型思考时显示动画并隐藏思考内容，正式输出时立即移除', async ({ page }) => {
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('思考测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const records = page.getByRole('region', { name: '行程查询记录' });
	const activity = records.getByRole('status').filter({ hasText: '正在思考' });
	await expect(activity).toBeVisible();
	await expect(activity).toHaveText('正在思考');
	// reasoning 事件已到达并进入 streaming 状态，仍然保留提示。
	await expect(page.locator('article')).toHaveCount(2);
	await expect(activity).toBeVisible();
	await expect(activity.locator('svg')).toHaveClass(/animate-spin/);
	await expect(page.getByText('这是不应展示的思考内容')).toHaveCount(0);
	await expect(page.getByText('旅行建议已整理好。')).toBeVisible();
	await expect(activity).toHaveCount(0);
	await expect(page.getByRole('button', { name: '停止', exact: true })).toBeVisible();
	await expect(page.getByText('接下来一起确定出发日期。', { exact: false })).toBeVisible();
	await expect(activity).toHaveCount(0);
});

test('手机可以刷新后回答部分问题，提交后隐藏提问区', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('问题卡测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const card = page.getByRole('form', { name: '旅行问题' });
	const submit = card.getByRole('button', { name: '提交回答' });
	await expect(card.getByRole('radio', { name: '山里散步' })).toBeEnabled();
	await page.reload();
	await expect(card.getByRole('radio', { name: '山里散步' })).toBeEnabled();
	await expect(submit).toBeDisabled();

	await card.getByRole('radio', { name: '一个人' }).check();
	await card.getByRole('radio', { name: '山里散步' }).check();
	await card.getByRole('radio', { name: '小城逛吃' }).check();
	await expect(card.getByRole('radio', { name: '一个人' })).toBeChecked();
	await expect(card.getByRole('radio', { name: '山里散步' })).not.toBeChecked();
	await card.getByRole('radio', { name: '一个人' }).click();
	await expect(card.getByRole('radio', { name: '一个人' })).not.toBeChecked();
	await card.getByRole('radio', { name: '两天' }).check();
	const answerText = '旅行偏好：小城逛吃\n旅行时长：两天';
	const submission = page.waitForRequest(
		(request) => request.method() === 'POST' && new URL(request.url()).pathname.endsWith('/chat')
	);
	await submit.click();
	const submitted = (await submission).postDataJSON().messages.at(-1);
	expect(submitted).toMatchObject({
		role: 'user',
		parts: [{ type: 'text', text: answerText }]
	});
	expect(submitted).not.toHaveProperty('metadata');
	await expect(card).toHaveCount(0);
	const userAnswer = page.locator('article').getByText('旅行偏好：小城逛吃 旅行时长：两天', {
		exact: true
	});
	await expect(userAnswer).toHaveJSProperty('textContent', answerText);
	await expect(page.getByText('收到你的旅行想法：', { exact: false })).toBeVisible();
	await page.reload();
	await expect(userAnswer).toHaveJSProperty('textContent', answerText);
	await expect(card).toHaveCount(0);
});

test('自定义选项保存后自动选中，并与其他答案一起提交', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('问题卡测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const card = page.getByRole('form', { name: '旅行问题' });
	const question = card.getByRole('group', { name: '这次想怎么过？' });
	const add = question.getByRole('button', { name: '添加选项' });
	const input = question.getByPlaceholder('输入回答');
	const save = question.getByRole('button', { name: '确认添加' });
	await question.getByRole('radio', { name: '山里散步' }).check();
	await card.getByRole('radio', { name: '和朋友' }).check();

	await add.click();
	await expect(input).toBeFocused();
	await expect(question.locator('input').first()).toHaveAttribute('placeholder', '输入回答');
	await input.fill('   ');
	await expect(save).toBeDisabled();
	await input.fill('看日出');
	await question.getByRole('button', { name: '取消添加' }).click();
	await expect(add).toBeFocused();
	await expect(question.getByRole('radio', { name: '看日出' })).toHaveCount(0);

	await add.click();
	await input.fill('  海边骑行  ');
	await save.click();
	await expect(question.getByRole('radio', { name: '海边骑行' })).toBeChecked();
	await expect(question.getByRole('radio').first()).toHaveAccessibleName('海边骑行');
	await expect(question.getByRole('radio', { name: '山里散步' })).not.toBeChecked();
	await expect(card.getByRole('radio', { name: '和朋友' })).toBeChecked();

	await add.click();
	await input.fill('海边骑行');
	await input.press('Enter');
	await expect(question.getByRole('radio', { name: '海边骑行' })).toHaveCount(1);
	await expect(question.getByRole('radio', { name: '海边骑行' })).toBeChecked();
	await card.getByRole('button', { name: '提交回答' }).click();
	await expect(
		page.locator('article').filter({ hasText: '旅行偏好：海边骑行' }).first()
	).toContainText('同行人：和朋友');
	await expect(card).toHaveCount(0);
});

test('直接打字回答后隐藏提问区', async ({ page }) => {
	await page.goto('/');
	const composer = page.getByRole('textbox', { name: '旅行需求' });
	const send = page.getByRole('button', { name: '发送', exact: true });
	await composer.fill('问题卡测试');
	await send.click();
	const card = page.getByRole('form', { name: '旅行问题' });
	await expect(card.getByRole('radio', { name: '山里散步' })).toBeEnabled();
	await composer.fill('想带家人去海边走走。');
	await send.click();
	await expect(card).toHaveCount(0);
	await expect(page.getByText('想带家人去海边走走。', { exact: true })).toBeVisible();
	await expect(page.getByText('收到你的旅行想法：想带家人去海边走走。')).toBeVisible();
	await page.reload();
	await expect(page.getByText('想带家人去海边走走。', { exact: true })).toBeVisible();
	await expect(card).toHaveCount(0);
});

test('新建、发送、工具展示、刷新恢复、切换与删除', async ({ page }) => {
	const errors: string[] = [];
	page.on('pageerror', (error) => errors.push(error.message));
	await page.goto('/');
	await page.screenshot({
		path: '/private/tmp/afield-welcome.png',
		fullPage: true
	});
	await expect(page.getByRole('button', { name: '开始一段旅行' })).toBeDisabled();
	const prompt = `去杭州 ${Date.now()}`;
	await page.getByRole('textbox', { name: '旅行需求' }).fill(prompt);
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page).toHaveURL(/\/chat\//);
	const firstUrl = page.url();
	await expect(page.getByText(`收到你的旅行想法：${prompt}。`)).toBeVisible();
	const userMessage = page.locator('article').getByText(prompt, { exact: true });
	const selection = await userMessage.evaluate((element) => {
		const range = document.createRange();
		range.selectNodeContents(element);
		const selected = window.getSelection()!;
		selected.removeAllRanges();
		selected.addRange(range);
		const style = getComputedStyle(element, '::selection');
		return { text: selected.toString(), color: style.color, background: style.backgroundColor };
	});
	expect(selection).toEqual({
		text: prompt,
		color: 'rgb(255, 252, 247)',
		background: 'rgb(70, 93, 67)'
	});
	await page.evaluate(() => window.getSelection()?.removeAllRanges());
	await expect(page.getByText('核对北京时间')).toBeVisible();
	await expect(page.getByRole('button', { name: /核对北京时间/ })).toHaveCount(0);
	await expect(page.getByText('2026-11-06 10:00', { exact: false })).toHaveCount(0);
	await page.reload();
	await expect(page.getByText(`收到你的旅行想法：${prompt}。`)).toBeVisible();
	await page.getByRole('button', { name: '开始一段旅行' }).click();
	await expect(page.getByRole('textbox', { name: '旅行需求' })).toBeVisible();
	await page.getByRole('link', { name: new RegExp(prompt) }).click();
	await expect(page).toHaveURL(firstUrl);
	await expect(page.getByText(`收到你的旅行想法：${prompt}。`)).toBeVisible();
	await page.screenshot({
		path: '/private/tmp/afield-desktop.png',
		fullPage: true
	});
	await expect(page.getByRole('button', { name: `删除 ${prompt}` })).toHaveCount(0);
	await page.getByRole('button', { name: `更多操作 ${prompt}` }).click();
	await page.getByRole('button', { name: `删除 ${prompt}` }).click();
	await expect(page.getByRole('alertdialog')).toBeVisible();
	await page.getByRole('button', { name: '确认删除', exact: true }).click();
	await expect(page).toHaveURL('/');
	const deletedId = new URL(firstUrl).pathname.split('/').at(-1)!;
	await expect.poll(() => cachedConversation(page, deletedId)).toBeUndefined();
	expect(errors).toEqual([]);
});

test('手机界面可输入、发送和读取历史，页面没有横向溢出', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('开始旅行');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText(/收到你的旅行想法/)).toBeVisible();
	const id = page.url().split('/').at(-1);
	const detail = await (await page.request.get(`/api/conversations/${id}`)).json();
	await expect(page.locator('header h1')).toHaveText(detail.summary.title);
	await expect(page.getByRole('button', { name: '新建旅行', exact: true })).toHaveCount(0);
	await page.getByRole('textbox', { name: '旅行需求' }).fill('我想去重庆');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText('收到你的旅行想法：我想去重庆。')).toBeVisible();
	await page.reload();
	await expect(page.getByText('收到你的旅行想法：我想去重庆。')).toBeVisible();
	expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
		true
	);
	await page.getByRole('button', { name: '打开旅行列表' }).click();
	await page.getByRole('button', { name: `更多操作 ${detail.summary.title}` }).click();
	await page.getByRole('button', { name: `删除 ${detail.summary.title}` }).click();
	await expect(page.getByRole('alertdialog')).toBeVisible();
	await page.getByRole('button', { name: '保留', exact: true }).click();
	await expect(page.getByRole('alertdialog')).toBeHidden();
	await page.keyboard.press('Escape');
	await expect(page.getByRole('dialog', { name: '我的旅行' })).toBeHidden();
	await page.screenshot({
		path: '/private/tmp/afield-mobile.png',
		fullPage: true
	});
});

test('停止生成后仍能读取已保存记录并继续聊天', async ({ page }) => {
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('开始旅行');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText(/收到你的旅行想法/)).toBeVisible();
	await page.getByRole('textbox', { name: '旅行需求' }).fill('停止测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText('正在安排这次旅行…')).toBeVisible();
	await page.getByRole('button', { name: '停止' }).click();
	await expect(page.getByText('正在思考', { exact: true })).toHaveCount(0);
	await page.reload();
	await expect(page.getByText('停止测试', { exact: true }).last()).toBeVisible();
	await page.getByRole('textbox', { name: '旅行需求' }).fill('继续聊杭州');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText('收到你的旅行想法：继续聊杭州。')).toBeVisible();
});

test('手机空白会话直接发送想法，刷新恢复原文并继续探索', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	const conversation = await (await page.request.post('/api/conversations')).json();
	await page.goto(`/chat/${conversation.id}`);
	const send = page.getByRole('button', { name: '发送', exact: true });
	await expect(send).toBeDisabled();
	const prompt = '想一个人找个地方散散步。\n只有两天，从上海出发。';
	await page.getByRole('textbox', { name: '旅行需求' }).fill(prompt);
	await expect(send).toBeEnabled();
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText(/收到你的旅行想法/)).toBeVisible();
	const id = page.url().split('/').at(-1);
	const detail = await (await page.request.get(`/api/conversations/${id}`)).json();
	const sentText = detail.messages[0].parts.find(
		(part: { type: string }) => part.type === 'text'
	).text;
	const userMessage = page.locator('article').first();
	await expect(userMessage.locator('p')).toHaveText(sentText);
	expect(sentText).toBe(prompt);
	await page.reload();
	await expect(userMessage.locator('p')).toHaveText(sentText);
	await page.getByRole('textbox', { name: '旅行需求' }).fill('目的地改成苏州');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText('收到你的旅行想法：目的地改成苏州。')).toBeVisible();
	await expect(page.getByRole('button', { name: '旅行安排', exact: true })).toHaveCount(0);
	expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
		true
	);
	await page.screenshot({ path: '/private/tmp/afield-mobile.png', fullPage: true });
});

test('连续工具记录自动滚动到底部且不提供结果详情', async ({ page }) => {
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('工具滚动测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText(/收到你的旅行想法/)).toBeVisible();
	await page.route('**/api/conversations/*', async (route) => {
		const response = await route.fetch();
		const detail = await response.json();
		detail.recovery = null;
		detail.messages = [
			{
				id: 'tools-scroll',
				role: 'assistant',
				parts: [
					...Array.from({ length: 20 }, (_, index) => ({
						type: 'tool-current_time',
						toolCallId: `clock-${index}`,
						state: 'output-available',
						input: {},
						output: '不应显示的工具原始结果'
					})),
					{ type: 'text', text: '后续行程说明\n\n'.repeat(100) }
				]
			}
		];
		await route.fulfill({ response, json: detail });
	});
	await page.reload();
	const records = page.getByRole('region', { name: '行程查询记录' });
	await expect(records.getByText('核对北京时间')).toHaveCount(20);
	expect(
		await records.evaluate((element) => {
			const rows = [...element.children].map((row) => row.getBoundingClientRect());
			return Math.abs(element.clientHeight - (rows[2].bottom - rows[0].top));
		})
	).toBeLessThan(1);
	await expect(page.getByText('行程查询记录', { exact: true })).toHaveCount(0);
	await expect(records.getByText(/^\d+ 项$/)).toHaveCount(0);
	await expect
		.poll(() =>
			records.evaluate(
				(element) =>
					element.scrollHeight > element.clientHeight &&
					Math.abs(element.scrollHeight - element.clientHeight - element.scrollTop) < 2
			)
		)
		.toBe(true);
	const history = page.getByRole('region', { name: '聊天记录', exact: true });
	await history.evaluate((element) => {
		element.scrollTop = 0;
	});
	await records.hover();
	await page.mouse.wheel(0, 400);
	await expect.poll(() => history.evaluate((element) => element.scrollTop)).toBeGreaterThan(0);
	await expect(records.getByRole('button')).toHaveCount(0);
	await expect(page.getByText('不应显示的工具原始结果')).toHaveCount(0);
});

for (const mobile of [false, true]) {
	test(`${mobile ? '手机' : '桌面'}聊天布局简化且回到底部按钮居中`, async ({ page }) => {
		await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
		await page.goto('/');
		await page.getByRole('textbox', { name: '旅行需求' }).fill('布局测试');
		await page.getByRole('button', { name: '发送', exact: true }).click();
		await expect(page.getByText(/收到你的旅行想法/)).toBeVisible();
		await page.route('**/api/conversations/*', async (route) => {
			const response = await route.fetch();
			const detail = await response.json();
			detail.recovery = null;
			detail.messages = [
				{
					id: 'long-message',
					role: 'assistant',
					parts: [
						{
							type: 'text',
							text: Array.from({ length: 50 }, (_, i) => `行程建议第 ${i + 1} 条。`).join('\n\n')
						}
					]
				}
			];
			await route.fulfill({ response, json: detail });
		});
		await page.reload();
		const article = page.locator('article').first();
		await expect(article).toContainText('行程建议第 50 条');
		expect(
			await article.evaluate(
				(el) =>
					el.children.length === 1 &&
					Math.abs(
						el.getBoundingClientRect().left - el.firstElementChild!.getBoundingClientRect().left
					) < 1
			)
		).toBe(true);
		const scroller = article.locator('../..');
		const viewportBox = (await scroller.boundingBox())!;
		const composerBox = (await page.locator('form').boundingBox())!;
		expect(viewportBox.y + viewportBox.height).toBeGreaterThan(composerBox.y + composerBox.height);
		await expect
			.poll(async () => {
				const lastLine = (await article.locator('p').last().boundingBox())!;
				return lastLine.y + lastLine.height <= composerBox.y;
			})
			.toBe(true);

		await scroller.evaluate((el) => {
			el.scrollTop = 0;
		});
		const button = page.getByRole('button', { name: '回到最新消息' });
		await expect(button).toBeVisible();
		const buttonBox = (await button.boundingBox())!;
		const chatBox = (await scroller.boundingBox())!;
		expect(
			Math.abs(buttonBox.x + buttonBox.width / 2 - chatBox.x - chatBox.width / 2)
		).toBeLessThan(1);
		await button.click();
		await expect(button).toBeHidden();
		for (const text of ['出走 · 旅行手札', '山水有信 · 出走相伴', '基础安排 · 行囊']) {
			await expect(page.getByText(text, { exact: true })).toHaveCount(0);
		}
	});
}

for (const mobile of [false, true]) {
	test(`${mobile ? '手机' : '桌面'}新旅行使用输入框直接发送想法`, async ({ page }) => {
		await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
		await page.goto('/');
		for (const newConversation of [false, true]) {
			if (newConversation) {
				if (mobile) await page.getByRole('button', { name: '打开旅行列表' }).click();
				await page.getByRole('button', { name: '开始一段旅行', exact: true }).click();
				if (mobile) await expect(page.getByRole('dialog', { name: '我的旅行' })).toBeHidden();
			}
			const composer = page.getByRole('textbox', { name: '旅行需求' });
			const ideas = page.getByRole('list', { name: '旅行想法示例' });
			await expect(ideas).toBeVisible();
			const inputBox = (await composer.boundingBox())!;
			const ideasBox = (await ideas.boundingBox())!;
			if (mobile) {
				expect(inputBox.y).toBeGreaterThan(ideasBox.y + ideasBox.height);
			} else {
				expect(ideasBox.y).toBeGreaterThan(inputBox.y + inputBox.height);
				const options = await ideas
					.getByRole('button')
					.evaluateAll((items) => items.map((item) => item.getBoundingClientRect().top));
				expect(new Set(options).size).toBe(1);
			}

			const lineCenterOffset = await composer.evaluate((element) => {
				const style = getComputedStyle(element);
				const box = element.getBoundingClientRect();
				const form = element.closest('form')!.getBoundingClientRect();
				const lineCenter = box.y + parseFloat(style.paddingTop) + parseFloat(style.lineHeight) / 2;
				return Math.abs(lineCenter - (form.y + form.height / 2));
			});
			expect(lineCenterOffset).toBeLessThan(1);

			await expect(composer).toBeInViewport();
			await expect(page.getByRole('button', { name: '发送', exact: true })).toBeDisabled();
			const prompt = newConversation ? '想住四姑娘山附近' : '这次想去四姑娘山';
			await composer.fill(prompt);
			await expect(page.getByRole('button', { name: '发送', exact: true })).toBeEnabled();
			if (newConversation) {
				await composer.press('Enter');
			} else {
				await page.screenshot({
					path: `/private/tmp/afield-new-${mobile ? 'mobile' : 'desktop'}.png`,
					fullPage: true
				});
				await page.getByRole('button', { name: '发送', exact: true }).click();
			}
			await expect(page.getByText(/收到你的旅行想法/)).toBeVisible();
			await expect(page.locator('article').first()).toContainText(prompt);
			await expect(composer).toBeInViewport();
			expect(
				await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
			).toBe(true);
		}
	});
}

async function startBackgroundReply(page: Page, withHistory = false) {
	await page.goto('/');
	if (withHistory) {
		await page.getByRole('textbox', { name: '旅行需求' }).fill('开始旅行');
		await page.getByRole('button', { name: '发送', exact: true }).click();
		await expect(page.getByText('收到你的旅行想法：开始旅行。', { exact: false })).toBeVisible();
		await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
	}
	await page.getByRole('textbox', { name: '旅行需求' }).fill('后台测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText('正在后台整理旅行…', { exact: false })).toBeVisible();
	return page.url();
}

test('切换会话和刷新会恢复正在执行的回复，输出不重复', async ({ page }) => {
	const url = await startBackgroundReply(page, true);
	await page.getByRole('button', { name: '开始一段旅行', exact: true }).click();
	await expect(page).toHaveURL('/');
	await page.goto(url);
	await expect(page.getByText('正在后台整理旅行…', { exact: false })).toBeVisible();
	await expect(page.getByRole('button', { name: '停止', exact: true })).toBeVisible();
	await page.reload();
	await expect(page.getByText('后台旅行建议已完成。', { exact: false })).toBeVisible();
	await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
	await expect(page.locator('article')).toHaveCount(4);
	await expect(page.getByText('核对北京时间', { exact: true })).toHaveCount(1);
	await expect(page.locator('article').last()).toHaveText('正在后台整理旅行…后台旅行建议已完成。');
});

test('关闭页面后后台继续执行，新页面能读取最终结果', async ({ page, context }) => {
	const url = await startBackgroundReply(page);
	const cid = url.split('/').at(-1);
	await page.close();
	const reopened = await context.newPage();
	await expect
		.poll(async () => {
			const response = await reopened.request.get(`/api/conversations/${cid}`);
			return (await response.json()).summary.outcome;
		})
		.toBe('completed');
	await reopened.goto(url);
	await expect(reopened.getByText('后台旅行建议已完成。', { exact: false })).toBeVisible();
	await expect(reopened.locator('article')).toHaveCount(2);
});

test('详情读取后任务恰好完成，重连仍能加载最终结果', async ({ page }) => {
	const url = await startBackgroundReply(page);
	const cid = url.split('/').at(-1);
	await page.route(`**/api/conversations/${cid}/chat/stream?*`, async (route) => {
		await expect
			.poll(async () => {
				const response = await page.request.get(`/api/conversations/${cid}`);
				return (await response.json()).summary.outcome;
			})
			.toBe('completed');
		await route.continue();
	});
	await page.reload();
	await expect(page.getByText('后台旅行建议已完成。', { exact: false })).toBeVisible();
	await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
});

for (const stopped of [false, true]) {
	test(`原生搜索后思考时切换会话和刷新，完整回放并${stopped ? '停止' : '完成'}`, async ({
		page
	}) => {
		const other = await (await page.request.post('/api/conversations')).json();
		const otherLoads: string[] = [];
		page.on('request', (request) => {
			if (
				request.method() === 'GET' &&
				new URL(request.url()).pathname === `/api/conversations/${other.id}`
			)
				otherLoads.push(request.url());
		});
		const prompt = `搜索恢复测试 ${Date.now()}`;
		await page.goto('/');
		await page.getByRole('textbox', { name: '旅行需求' }).fill('开始旅行');
		await page.getByRole('button', { name: '发送', exact: true }).click();
		await expect(page.getByText('收到你的旅行想法：开始旅行。', { exact: false })).toBeVisible();
		await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
		await page.getByRole('textbox', { name: '旅行需求' }).fill(prompt);
		await page.getByRole('button', { name: '发送', exact: true }).click();
		const reply = '好的，继续。最后核实回程班车的班次，确认后即可锁定方案。';
		const search = page.getByText('搜索旅行资讯', { exact: true });
		const records = page.getByRole('region', { name: '行程查询记录' }).filter({ has: search });
		const thinking = records.getByRole('status').filter({ hasText: '正在思考' });
		await expect(page.getByText(reply, { exact: true })).toBeVisible();
		await expect(search).toHaveCount(1);
		await expect(thinking).toBeVisible();
		const url = page.url();
		const cid = new URL(page.url()).pathname.split('/').at(-1);
		const state = await (await page.request.get(`/api/conversations/${cid}`)).json();
		expect(state.summary.outcome).toBe('running');
		expect(JSON.stringify(state.messages)).not.toContain(reply);

		// 使用客户端导航，与截图中的 session 切换保持一致。
		await page.locator(`a[href="/chat/${other.id}"]`).click();
		await expect(page).toHaveURL(new RegExp(`/chat/${other.id}$`));
		await page.locator(`a[href="${new URL(url).pathname}"]`).click();
		await expect(page).toHaveURL(url);
		await expect(thinking).toBeVisible();
		await expect(page.getByText(reply, { exact: true })).toBeVisible();
		await expect(search).toHaveCount(1);
		await page.reload();
		await expect(thinking).toBeVisible();
		await expect(page.getByText(reply, { exact: true })).toBeVisible();
		await expect(search).toHaveCount(1);
		await expect(page.locator('article')).toHaveCount(4);
		await expect(page.getByText('核对北京时间', { exact: true })).toHaveCount(1);

		if (stopped) {
			await page.getByRole('button', { name: '停止', exact: true }).click();
		} else {
			const finished = await page.request.post(
				`/api/__test/finish-search?prompt=${encodeURIComponent(prompt)}`
			);
			expect(finished.ok()).toBe(true);
			await expect(
				page.getByText('回程班车已核实，请确认交通和住宿。', { exact: true })
			).toBeVisible();
		}
		await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
		await page.reload();
		await expect(page.getByText(reply, { exact: true })).toBeVisible();
		await expect(search).toHaveCount(1);
		expect(otherLoads).toHaveLength(1);
	});
}

async function cachedConversation(page: Page, id: string) {
	return page.evaluate(async (id) => {
		const db = await new Promise<IDBDatabase>((resolve, reject) => {
			const request = indexedDB.open(
				`afield-${JSON.parse(localStorage.getItem('afield.auth')!).userId}`,
				1
			);
			request.onsuccess = () => resolve(request.result);
			request.onerror = () => reject(request.error);
		});
		try {
			return await new Promise<{ detail: Detail } | undefined>((resolve, reject) => {
				const request = db.transaction('conversations').objectStore('conversations').get(id);
				request.onsuccess = () => resolve(request.result);
				request.onerror = () => reject(request.error);
			});
		} finally {
			db.close();
		}
	}, id);
}

test('IndexedDB 先显示完整预览，慢速同步后接续后台结果', async ({ page }) => {
	const prompt = `搜索恢复测试 缓存 ${Date.now()}`;
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill(prompt);
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const text = '好的，继续。最后核实回程班车的班次，确认后即可锁定方案。';
	await expect(page.getByText(text, { exact: true })).toBeVisible();
	const url = page.url();
	const id = new URL(url).pathname.split('/').at(-1)!;
	await expect.poll(async () => JSON.stringify(await cachedConversation(page, id))).toContain(text);
	let release!: () => void;
	const gate = new Promise<void>((resolve) => {
		release = resolve;
	});
	await page.route(`**/api/conversations/${id}`, async (route) => {
		await gate;
		await route.continue();
	});
	await page.reload();
	await expect(page.getByText(text, { exact: true })).toBeVisible();
	await expect(page.getByText('正在同步最新进度…', { exact: true })).toHaveCount(0);
	await page.request.post(`/api/__test/finish-search?prompt=${encodeURIComponent(prompt)}`);
	release();
	await expect(page.getByText('回程班车已核实，请确认交通和住宿。', { exact: true })).toBeVisible();
	await expect(page.getByText('正在同步最新进度…', { exact: true })).toHaveCount(0);
	await expect(page.getByText(text, { exact: true })).toHaveCount(1);
	await expect(page.getByText('搜索旅行资讯', { exact: true })).toHaveCount(1);
});

for (const mode of ['清空 IndexedDB', 'IndexedDB 不可用', 'IndexedDB 写入失败']) {
	test(`${mode}仍能恢复原生搜索和当前文字`, async ({ page }) => {
		if (mode === 'IndexedDB 不可用')
			await page.addInitScript(() => {
				Object.defineProperty(window, 'indexedDB', {
					get() {
						throw new Error('缓存不可用');
					}
				});
			});
		if (mode === 'IndexedDB 写入失败')
			await page.addInitScript(() => {
				IDBObjectStore.prototype.put = () => {
					throw new DOMException('缓存空间不足', 'QuotaExceededError');
				};
			});
		const prompt = `搜索恢复测试 无缓存 ${Date.now()}`;
		await page.goto('/');
		await page.getByRole('textbox', { name: '旅行需求' }).fill(prompt);
		await page.getByRole('button', { name: '发送', exact: true }).click();
		const text = '好的，继续。最后核实回程班车的班次，确认后即可锁定方案。';
		await expect(page.getByText(text, { exact: true })).toBeVisible();
		if (mode === '清空 IndexedDB') {
			// reload 的新文档在路由加载前清空缓存，覆盖无预览的完整服务端恢复路径。
			await page.addInitScript(() => {
				const request = indexedDB.open(
					`afield-${JSON.parse(localStorage.getItem('afield.auth')!).userId}`,
					1
				);
				request.onsuccess = () => {
					const db = request.result;
					const transaction = db.transaction('conversations', 'readwrite');
					transaction.objectStore('conversations').clear();
					transaction.oncomplete = () => db.close();
				};
			});
		}
		await page.reload();
		await expect(page.getByText(text, { exact: true })).toBeVisible();
		await expect(page.getByText('搜索旅行资讯', { exact: true })).toHaveCount(1);
		await expect(page.getByRole('status').filter({ hasText: '正在思考' })).toBeVisible();
		await page.getByRole('button', { name: '停止', exact: true }).click();
		await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
	});
}

test('接口离线仍可读取缓存，重新同步后恢复正常', async ({ page }) => {
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('离线阅读测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const text = '收到你的旅行想法：离线阅读测试。';
	await expect(page.getByText(text, { exact: true })).toBeVisible();
	await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
	const id = new URL(page.url()).pathname.split('/').at(-1)!;
	await expect.poll(async () => JSON.stringify(await cachedConversation(page, id))).toContain(text);
	await page.route('**/api/**', (route) => route.abort());
	await page.reload();
	await expect(page.getByText(text, { exact: true })).toBeVisible();
	await expect(page.getByRole('button', { name: '重新同步', exact: true })).toBeVisible();
	await page.unroute('**/api/**');
	await page.getByRole('button', { name: '重新同步', exact: true }).click();
	await expect(page.getByRole('button', { name: '重新同步', exact: true })).toHaveCount(0);
	await expect(page.getByText(text, { exact: true })).toHaveCount(1);
});

test('旧运行缓存只作为预览，同步后以新运行完整进度为准且不重跑模型', async ({ page }) => {
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('旧运行缓存');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByText('收到你的旅行想法：旧运行缓存。', { exact: true })).toBeVisible();
	await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
	const url = page.url();
	const id = new URL(url).pathname.split('/').at(-1)!;
	await expect
		.poll(async () => (await cachedConversation(page, id))?.detail.summary.outcome)
		.toBe('completed');
	const old = await cachedConversation(page, id);
	const prompt = `搜索恢复测试 新运行 ${Date.now()}`;
	await page.getByRole('textbox', { name: '旅行需求' }).fill(prompt);
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const text = '好的，继续。最后核实回程班车的班次，确认后即可锁定方案。';
	await expect(page.getByText(text, { exact: true })).toBeVisible();
	// 新文档消除上一页面尚未提交的缓存写入，再注入真实的旧运行缓存。
	await page.goto('/');
	await page.evaluate(async (old) => {
		const db = await new Promise<IDBDatabase>((resolve) => {
			const request = indexedDB.open(
				`afield-${JSON.parse(localStorage.getItem('afield.auth')!).userId}`,
				1
			);
			request.onsuccess = () => resolve(request.result);
		});
		await new Promise<void>((resolve) => {
			const transaction = db.transaction('conversations', 'readwrite');
			transaction.objectStore('conversations').put(old);
			transaction.oncomplete = () => {
				db.close();
				resolve();
			};
		});
	}, old);
	let submissions = 0;
	page.on('request', (request) => {
		if (request.method() === 'POST' && request.url().endsWith(`/conversations/${id}/chat`))
			submissions++;
	});
	expect((await cachedConversation(page, id))!.detail.messages).toEqual(old!.detail.messages);
	await page.goto(url);
	await expect(page.getByText(text, { exact: true })).toBeVisible();
	await expect(page.getByText('搜索旅行资讯', { exact: true })).toHaveCount(1);
	await expect(page.getByRole('status').filter({ hasText: '正在思考' })).toBeVisible();
	expect(submissions).toBe(0);
	await page.getByRole('button', { name: '停止', exact: true }).click();
	await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
});

test('网络恢复后重新订阅后台运行，工具与文字不重复', async ({ page, context }) => {
	const prompt = `搜索恢复测试 网络 ${Date.now()}`;
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill(prompt);
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const text = '好的，继续。最后核实回程班车的班次，确认后即可锁定方案。';
	await expect(page.getByText(text, { exact: true })).toBeVisible();
	let subscriptions = 0;
	let submissions = 0;
	page.on('request', (request) => {
		if (request.url().includes('/chat/stream?')) subscriptions++;
		if (request.method() === 'POST' && request.url().endsWith('/chat')) submissions++;
	});
	await context.setOffline(true);
	await context.setOffline(false);
	await expect.poll(() => subscriptions).toBeGreaterThan(0);
	await expect(page.getByText(text, { exact: true })).toBeVisible();
	await page.request.post(`/api/__test/finish-search?prompt=${encodeURIComponent(prompt)}`);
	await expect(page.getByText('回程班车已核实，请确认交通和住宿。', { exact: true })).toBeVisible();
	await expect(page.getByText('搜索旅行资讯', { exact: true })).toHaveCount(1);
	await expect(page.getByText(text, { exact: true })).toHaveCount(1);
	expect(submissions).toBe(0);
});

test('失败运行刷新后保留已生成内容，恢复不会卡在同步状态', async ({ page }) => {
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('失败恢复测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByRole('alert')).toContainText('回复执行失败');
	await expect(page.getByText('失败前已经生成的建议。', { exact: true })).toBeVisible();
	await page.reload();
	await expect(page.getByText('失败前已经生成的建议。', { exact: true })).toBeVisible();
	await expect(page.getByRole('alert')).toContainText('回复执行失败');
	await expect(page.getByText('正在同步最新进度…', { exact: true })).toHaveCount(0);
});

test('服务端已删除会话返回 404 时清除本地预览和缓存', async ({ page }) => {
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('删除缓存测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const text = '收到你的旅行想法：删除缓存测试。';
	await expect(page.getByText(text, { exact: true })).toBeVisible();
	await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
	const url = page.url();
	const id = new URL(url).pathname.split('/').at(-1)!;
	await expect
		.poll(async () => (await cachedConversation(page, id))?.detail.summary.outcome)
		.toBe('completed');
	await page.goto('/');
	expect((await page.request.delete(`/api/conversations/${id}`)).status()).toBe(204);
	await page.goto(url);
	await expect(page.getByRole('alert')).toContainText('会话不存在');
	await expect(page.getByText(text, { exact: true })).toHaveCount(0);
	await expect.poll(() => cachedConversation(page, id)).toBeUndefined();
	await page.reload();
	await expect(page.getByText('暂时无法打开', { exact: true })).toBeVisible();
});

test('健康连接重新可见时不重连，回复完成后只读取一次详情', async ({ page }) => {
	// 禁用缓存，避免缓存命中掩盖路由重验证产生的重复详情请求。
	await page.addInitScript(() => {
		Object.defineProperty(window, 'indexedDB', {
			get() {
				throw new Error('缓存不可用');
			}
		});
	});
	const prompt = `搜索恢复测试 可见 ${Date.now()}`;
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill(prompt);
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByRole('status').filter({ hasText: '正在思考' })).toBeVisible();
	const id = new URL(page.url()).pathname.split('/').at(-1)!;
	let subscriptions = 0;
	let details = 0;
	page.on('request', (request) => {
		if (request.url().includes('/chat/stream?')) subscriptions++;
		if (new URL(request.url()).pathname === `/api/conversations/${id}`) details++;
	});
	await page.evaluate(async () => {
		document.dispatchEvent(new Event('visibilitychange'));
		await new Promise((resolve) => setTimeout(resolve, 100));
	});
	expect(subscriptions).toBe(0);
	expect(details).toBe(0);

	const list = page.waitForResponse(
		(response) => new URL(response.url()).pathname === '/api/conversations'
	);
	const detail = page.waitForResponse(
		(response) => new URL(response.url()).pathname === `/api/conversations/${id}`
	);
	await page.request.post(`/api/__test/finish-search?prompt=${encodeURIComponent(prompt)}`);
	await Promise.all([list, detail]);
	await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
	await expect(page.getByText('回程班车已核实，请确认交通和住宿。', { exact: true })).toBeVisible();
	expect(details).toBe(1);
	expect(subscriptions).toBe(0);
});

test('新会话在后台断流后重新可见时自动恢复', async ({ page }) => {
	// 仅在测试侧中断响应体，确定性覆盖浏览器后台丢失流连接的场景。
	await page.addInitScript(() => {
		const fetch = window.fetch.bind(window);
		window.fetch = async (input, init) => {
			const response = await fetch(input, init);
			if (init?.method !== 'POST' || !String(input).endsWith('/chat')) return response;
			const disconnected = new TransformStream({
				start(controller) {
					window.addEventListener(
						'test:disconnect-chat',
						() => {
							controller.error(new TypeError('network disconnected'));
						},
						{ once: true }
					);
				}
			});
			return new Response(response.body!.pipeThrough(disconnected), response);
		};
	});
	const prompt = `搜索恢复测试 后台 ${Date.now()}`;
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill(prompt);
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const text = '好的，继续。最后核实回程班车的班次，确认后即可锁定方案。';
	await expect(page.getByRole('status').filter({ hasText: '正在思考' })).toBeVisible();
	let submissions = 0;
	page.on('request', (request) => {
		if (request.method() === 'POST' && request.url().endsWith('/chat')) submissions++;
	});
	await page.evaluate(() => {
		Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' });
		window.dispatchEvent(new Event('test:disconnect-chat'));
	});
	await expect(page.getByRole('alert')).toContainText('network disconnected');
	const resumed = page.waitForRequest((request) => request.url().includes('/chat/stream?'));
	await page.evaluate(() => {
		Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' });
		document.dispatchEvent(new Event('visibilitychange'));
	});
	await resumed;
	await expect(page.getByRole('alert')).toHaveCount(0);
	await expect(page.getByText(text, { exact: true })).toHaveCount(1);
	await expect(page.getByText('搜索旅行资讯', { exact: true })).toHaveCount(1);
	await page.request.post(`/api/__test/finish-search?prompt=${encodeURIComponent(prompt)}`);
	await expect(page.getByText('回程班车已核实，请确认交通和住宿。', { exact: true })).toBeVisible();
	expect(submissions).toBe(0);
});

for (const mobile of [false, true]) {
	test(`${mobile ? '手机' : '桌面'}会话菜单重命名自动聚焦并持久保存`, async ({ page }) => {
		await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
		const conversation = await (await page.request.post('/api/conversations')).json();
		await page.goto(`/chat/${conversation.id}`);
		if (mobile) await page.getByRole('button', { name: '打开旅行列表' }).click();
		await page
			.getByRole('navigation', { name: '我的旅行' })
			.locator('a[aria-current="page"]')
			.locator('..')
			.getByRole('button', { name: `更多操作 ${conversation.title}`, exact: true })
			.click();
		await page.getByRole('button', { name: '重命名', exact: true }).click();
		const dialog = page.getByRole('dialog', { name: '重命名', exact: true });
		await expect(dialog).toBeVisible();
		await expect(dialog.getByRole('textbox', { name: '会话标题' })).toBeFocused();
		if (mobile)
			await page.screenshot({
				path: '/private/tmp/afield-rename-theme.png',
				animations: 'disabled'
			});
		await expect(page.getByRole('textbox', { name: '会话标题' })).toHaveValue(conversation.title);
		await page.getByRole('textbox', { name: '会话标题' }).fill('  杭州周末游  ');
		await page.getByRole('button', { name: '保存', exact: true }).click();
		await expect(dialog).toBeHidden();
		if (mobile) {
			await page.keyboard.press('Escape');
			await expect(page.locator('header h1')).toHaveText('杭州周末游');
		}
		await page.reload();
		const detail = await (await page.request.get(`/api/conversations/${conversation.id}`)).json();
		expect(detail.summary.title).toBe('杭州周末游');
		if (mobile) await expect(page.locator('header h1')).toHaveText('杭州周末游');
		else await expect(page.locator('a[aria-current="page"]')).toContainText('杭州周末游');
		const invalid = await page.request.patch(`/api/conversations/${conversation.id}`, {
			data: { title: '   ' }
		});
		expect(invalid.status()).toBe(422);
	});
}

test('住宿卡片按日期分组，刷新后可打开详情地图', async ({ page }) => {
	await page.setViewportSize({ width: 360, height: 844 });
	await page.route('https://example.com/hotel.png', (route) =>
		route.fulfill({
			contentType: 'image/svg+xml',
			body: '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800"><rect width="1200" height="800" fill="green"/></svg>'
		})
	);
	await page.route(/^https:\/\/www\.amap\.com\/ssr\/embed\/place\?/, (route) =>
		route.fulfill({ contentType: 'text/html; charset=utf-8', body: '<p>高德地图占位</p>' })
	);
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('住宿卡片测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	for (const reload of [false, true]) {
		if (reload) await page.reload();
		await expect(page.getByText('你更喜欢哪一家？')).toBeVisible();
		const hotels = page.getByRole('region', { name: '推荐住宿 杭州西湖' });
		const linan = page.getByRole('region', { name: '推荐住宿 临安' });
		await expect(hotels.getByText('入住 2026-12-01', { exact: true })).toBeVisible();
		await expect(hotels.getByText('退房 2026-12-03', { exact: true })).toBeVisible();
		await expect(linan.getByText('入住 2026-12-03', { exact: true })).toBeVisible();
		await expect(linan.getByText('退房 2026-12-04', { exact: true })).toBeVisible();
		await expect(linan.getByText('临安测试民宿')).toBeVisible();
		await expect(hotels.getByText('西湖测试酒店', { exact: true })).toBeVisible();
		await expect(hotels.getByText('西湖测试民宿', { exact: true })).toBeVisible();
		await expect(hotels.getByText('杭州西湖区测试路1号')).toHaveCount(0);
		await expect(hotels.getByText('评分 4.6')).toBeVisible();
		await expect(hotels.getByText(/评分/)).toHaveCount(1);
		await expect(hotels.getByText('¥513', { exact: true })).toBeVisible();
		await expect(hotels.getByText('适合沿湖散步。')).toBeVisible();
		const cover = hotels.getByRole('link', { name: '查看西湖测试酒店详情' }).locator('img');
		await expect(cover).toBeVisible();
		const { width, height } = (await cover.boundingBox())!;
		expect(width).toBeGreaterThan(64);
		expect(width / height).toBeCloseTo(4 / 3);
		expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
			true
		);
		await expect(hotels.getByRole('link', { name: '点击预订' })).toHaveAttribute(
			'href',
			'https://example.com/hotel?hotelId=001'
		);
		const order = await page.locator('article').last().innerText();
		expect(order.indexOf('这两家到西湖都方便')).toBeLessThan(order.indexOf('西湖测试酒店'));
		expect(order.indexOf('西湖测试民宿')).toBeLessThan(order.indexOf('你更喜欢哪一家'));
	}
	const details = page.getByRole('link', { name: '查看西湖测试酒店详情' });
	await details.click();
	await expect(page.getByRole('heading', { name: '西湖测试酒店' })).toBeVisible();
	await expect(page.locator('[data-detail-scroll]').getByText(/^(入住|退房)/)).toHaveCount(0);
	await expect(page.getByText('杭州西湖区测试路1号')).toBeVisible();
	const map = page.getByTitle('西湖测试酒店的高德地图');
	await expect(map).toHaveAttribute('src', /lng=120\.137519&lat=30\.224256/);
	await expect(map.contentFrame().getByText('高德地图占位')).toBeVisible();
	await expect(page.getByRole('link', { name: '去飞猪预订' })).toHaveAttribute(
		'href',
		'https://example.com/hotel?hotelId=001'
	);
	await page.reload();
	await expect(page.getByRole('heading', { name: '西湖测试酒店' })).toBeVisible();
	await page.getByRole('link', { name: '返回对话' }).click();
	await expect(details).toBeVisible();
});

for (const mobile of [false, true]) {
	test(`${mobile ? '手机' : '桌面'}商品卡片穿插正文并在刷新后恢复`, async ({ page }) => {
		await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
		await page.route('https://example.com/hotel.png', (route) =>
			route.fulfill({
				contentType: 'image/svg+xml',
				body: '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="1200"><rect width="800" height="1200" fill="#789080"/></svg>'
			})
		);
		await page.goto('/');
		await page.getByRole('textbox', { name: '旅行需求' }).fill('商品卡片测试');
		await page.getByRole('button', { name: '发送', exact: true }).click();
		const after = page.getByText('你更倾向这家酒店，还是希望再比较一下？');
		await expect(after).toBeVisible();
		for (const reload of [false, true]) {
			if (reload) await page.reload();
			const products = page.getByRole('region', { name: '推荐商品' });
			await expect(products.getByText('测试酒店', { exact: true })).toBeVisible();
			await expect(products.getByRole('link', { name: '点击预订' })).toHaveCount(2);
			await expect(products.getByRole('link', { name: '点击预订' }).first()).toHaveAttribute(
				'href',
				'https://example.com/hotel'
			);
			await expect(products.getByText('暂无图片')).toBeVisible();
			await expect(products.getByText('12月1日 ¥94 起 / 房 / 晚')).toBeVisible();
			const image = products.getByRole('img', { name: '测试酒店' });
			const box = await image.boundingBox();
			expect(box).not.toBeNull();
			expect(box!.width / box!.height).toBeCloseTo(mobile ? 3 / 4 : 4 / 3, 1);
			const booking = products.getByRole('link', { name: '点击预订' }).first();
			await expect(booking.locator('svg')).toHaveCount(0);
			if (mobile) {
				// 同一帧读取位置，避免聊天自动滚动影响多次 boundingBox 的比较。
				const layout = await products
					.locator('[data-slot="card"]')
					.first()
					.evaluate((card) => {
						const rect = (selector: string) => {
							const r = card.querySelector(selector)!.getBoundingClientRect();
							return { x: r.x, y: r.y, right: r.right, bottom: r.bottom };
						};
						return {
							image: rect('img'),
							title: rect('[data-slot="card-title"]'),
							price: rect('[data-slot="card-footer"] p'),
							link: rect('a')
						};
					});
				expect(layout.link.y).toBeGreaterThanOrEqual(layout.image.bottom);
				expect(layout.title.x).toBeGreaterThanOrEqual(layout.image.right);
				expect(layout.price.x).toBeCloseTo(layout.image.x, 0);
				expect(layout.price.y).toBeGreaterThanOrEqual(layout.image.bottom);
				expect(layout.link.x).toBeGreaterThanOrEqual(layout.price.right);
				await expect(booking).toHaveCSS('text-decoration-line', 'underline');
			}
			expect(box!.width).toBeLessThanOrEqual(160);
			const order = await page.locator('article').last().innerText();
			expect(order.indexOf('综合预算')).toBeLessThan(order.indexOf('测试酒店'));
			expect(order.indexOf('测试门票')).toBeLessThan(order.indexOf('你更倾向'));
			expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
				true
			);
		}
		await page.route('https://example.com/hotel.png', (route) => route.abort());
		await page.reload();
		await expect(page.getByRole('region', { name: '推荐商品' }).getByText('暂无图片')).toHaveCount(
			2
		);
	});
}

for (const mobile of [false, true]) {
	test(`${mobile ? '手机' : '桌面'}备选清单保存、移除和会话隔离`, async ({ page }) => {
		await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
		await page.route('https://example.com/hotel.png', (route) => route.abort());
		await page.goto('/');
		await page.getByRole('textbox', { name: '旅行需求' }).fill('商品卡片测试');
		await page.getByRole('button', { name: '发送', exact: true }).click();
		await expect(
			page.getByRole('button', { name: '打开备选清单（2）', exact: true })
		).toBeVisible();
		const original = page.url();
		await page.getByRole('button', { name: '打开备选清单（2）', exact: true }).click();
		const sheet = page.getByRole('dialog', { name: '备选清单（2）', exact: true });
		await expect(sheet).toBeVisible();
		await expect(sheet).toHaveAttribute('data-side', mobile ? 'bottom' : 'right');
		await expect(sheet.getByRole('link', { name: '点击预订' })).toHaveCount(2);
		await expect(sheet.getByText(/推荐于/)).toHaveCount(2);
		await page.screenshot({
			path: `/private/tmp/travel-products-${mobile ? 'mobile' : 'desktop'}.png`,
			animations: 'disabled'
		});
		await page.route('**/products/*', (route) =>
			route.fulfill({
				status: 500,
				contentType: 'application/json',
				body: JSON.stringify({ detail: '暂时无法移除' })
			})
		);
		await sheet.getByRole('button', { name: '移除测试酒店', exact: true }).click();
		await expect(sheet.getByRole('alert')).toContainText('暂时无法移除');
		await expect(sheet.getByText('测试酒店', { exact: true })).toBeVisible();
		await page.unroute('**/products/*');
		await sheet.getByRole('button', { name: '移除测试酒店', exact: true }).click();
		const remaining = page.getByRole('dialog', { name: '备选清单（1）', exact: true });
		await expect(remaining).toBeVisible();
		await expect(remaining.getByRole('link', { name: '点击预订' })).toHaveCount(1);
		await page.keyboard.press('Escape');
		await page.reload();
		await page.getByRole('button', { name: '打开备选清单（1）', exact: true }).click();
		await expect(remaining.getByText('测试门票', { exact: true })).toBeVisible();
		await page.keyboard.press('Escape');
		await expect(
			page.getByRole('region', { name: '推荐商品' }).getByText('测试酒店', { exact: true })
		).toBeVisible();
		const other = await (await page.request.post('/api/conversations')).json();
		await page.goto(`/chat/${other.id}`);
		await page.getByRole('button', { name: '打开备选清单（0）', exact: true }).click();
		await expect(
			page.getByText('还没有备选商品，咨询中推荐的商品会自动保存在这里。')
		).toBeVisible();
		await page.keyboard.press('Escape');
		await page.goto(original);
		await expect(
			page.getByRole('button', { name: '打开备选清单（1）', exact: true })
		).toBeVisible();
	});
}

test('换乘方案逐行展示车次并共用首末站、换乘箭头和报价', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('交通换乘卡片测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();

	const card = page.getByRole('region', { name: '火车 成都 到 贵阳' });
	await expect(card.getByRole('listitem')).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
	await expect(card.getByText('推荐', { exact: true })).toHaveCount(0);
	const firstTrain = card.getByText('D1234', { exact: true });
	const secondTrain = card.getByText('C2345', { exact: true });
	await expect(firstTrain).toBeVisible();
	await expect(secondTrain).toBeVisible();
	const firstTrainBox = (await firstTrain.boundingBox())!;
	const secondTrainBox = (await secondTrain.boundingBox())!;
	expect(secondTrainBox.x).toBe(firstTrainBox.x);
	expect(secondTrainBox.y).toBeGreaterThanOrEqual(firstTrainBox.y + firstTrainBox.height);
	await expect(card.getByText('D1234+C2345')).toHaveCount(0);
	const transfer = card.getByText('换乘站重庆北 / 重庆西', { exact: true });
	await expect(transfer).toBeVisible();
	await expect(transfer.locator('..')).toHaveClass(/duration-arrow/);
	const departure = card.getByText('成都东', { exact: true });
	await expect(departure).toBeVisible();
	expect((await departure.boundingBox())!.x - firstTrainBox.x).toBeLessThan(86);
	await expect(card.getByText('贵阳北', { exact: true })).toBeVisible();
	await expect(card.getByText('09:00', { exact: true })).toBeVisible();
	await expect(card.getByText('14:00', { exact: true })).toBeVisible();
	await expect(card.getByText('耗时5h', { exact: true })).toBeVisible();
	await expect(card.getByText(/一等座|二等座/)).toHaveCount(0);
	await expect(card.getByText('¥238 起', { exact: true })).toHaveCount(1);
	const purchase = card.getByRole('link', { name: '点击购票' });
	await expect(purchase).toHaveCount(1);
	await expect(purchase).toHaveAttribute('href', 'https://example.com/transfer');
	await expect(page.getByText('你更想坐哪一种？', { exact: true })).toBeVisible();
	expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
	await page.reload();
	await expect(transfer).toBeVisible();
});

test('交通卡片按正文顺序展示，刷新后保留候选班次和购票链接', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.goto('/');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('交通卡片测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();

	const trains = page.getByRole('region', { name: '火车 成都 到 重庆' });
	const flights = page.getByRole('region', { name: '航班 重庆 到 上海' });
	const closing = page.getByText('你更想坐哪一种？', { exact: true });
	await expect(closing).toBeVisible();
	for (const [first, second] of [
		[page.getByText('先看火车车次。'), trains],
		[trains, page.getByText('再比较一个航班。')],
		[page.getByText('再比较一个航班。'), flights],
		[flights, closing]
	]) {
		expect(
			await first.evaluate(
				(node, next) =>
					Boolean(node.compareDocumentPosition(next) & Node.DOCUMENT_POSITION_FOLLOWING),
				await second.elementHandle()
			)
		).toBe(true);
	}
	const trainArrow = trains
		.getByText('耗时1h30m', { exact: true })
		.locator('+ [aria-hidden="true"]');
	for (const [card, route] of [
		[trains, '成都 到 重庆'],
		[flights, '重庆 到 上海']
	] as const) {
		await expect(card.getByRole('heading', { name: route })).toBeVisible();
		await expect(card.locator('time[datetime="2026-12-01"]')).toHaveText('2026-12-01');
		await expect(card.getByText('推荐', { exact: true })).toHaveCount(0);
		for (const row of await card.getByRole('listitem').all()) {
			await expect(row).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
			const duration = row.getByText(/^耗时\d/);
			const arrow = duration.locator('+ [aria-hidden="true"]');
			await expect(arrow).toBeVisible();
			expect((await arrow.boundingBox())!.y).toBeGreaterThan((await duration.boundingBox())!.y);
		}
	}
	await expect(trains.getByText('重庆西', { exact: true })).toBeVisible();
	await expect(trains.getByText('耗时1h30m', { exact: true })).toBeVisible();
	await expect(trains.getByText('¥100.5', { exact: true })).toBeVisible();
	const purchase = trains.getByRole('link', { name: '点击购票' });
	await expect(purchase).toHaveAttribute('href', 'https://example.com/train');
	await expect(purchase).toHaveCSS('text-decoration-line', 'underline');
	await expect(
		trains.getByRole('listitem').filter({ hasText: 'D200' }).getByRole('link')
	).toHaveCount(0);
	for (const row of await trains.getByRole('listitem').all()) {
		expect((await row.boundingBox())!.height).toBeLessThan(80);
	}
	await page.setViewportSize({ width: 360, height: 844 });
	const flightNumber = flights.getByText('9C8868', { exact: true });
	const springFlight = flights.getByRole('listitem').filter({ hasText: '9C8868' });
	for (const [number, carrier] of [
		['9C8868', '春秋'],
		['PN6373', '新海航｜西部航空']
	]) {
		const row = flights.getByRole('listitem').filter({ hasText: number });
		const code = row.getByText(number, { exact: true });
		const airline = row.getByText(carrier, { exact: true });
		await expect(code).toHaveCSS('white-space', 'nowrap');
		await expect(code).toHaveCSS('font-size', '12px');
		await expect(airline).toBeVisible();
		const numberBox = (await code.boundingBox())!;
		const airlineBox = (await airline.boundingBox())!;
		const rowBox = (await row.boundingBox())!;
		expect(numberBox.x).toBe(airlineBox.x);
		expect(airlineBox.y).toBeGreaterThanOrEqual(numberBox.y + numberBox.height);
		const labelCenter = (numberBox.y + airlineBox.y + airlineBox.height) / 2;
		expect(Math.abs(labelCenter - (rowBox.y + rowBox.height / 2))).toBeLessThan(1);
	}
	await expect(flights.getByText('经济舱', { exact: true })).toHaveCount(0);
	await expect(flights.locator('time[datetime^="2026-12-02T00:50"]')).toHaveText(
		/00:50\s*（次日）/
	);
	await expect(flights.getByText('耗时2h30m', { exact: true })).toBeVisible();
	await expect(springFlight.getByText('T2', { exact: true })).toBeVisible();
	await expect(flights.getByText('¥230', { exact: true })).toBeVisible();
	for (const name of ['江北国际机场', '浦东国际机场']) {
		const airport = springFlight.getByText(name, { exact: true });
		await expect(airport).toBeVisible();
		expect((await airport.boundingBox())!.height).toBeLessThan(20);
	}
	expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
	const mobileArrowWidth = (await trainArrow.boundingBox())!.width;

	await page.setViewportSize({ width: 1440, height: 900 });
	await page.reload();
	await expect(trains.getByText('G100', { exact: true })).toBeVisible();
	expect((await trainArrow.boundingBox())!.width).toBeGreaterThan(mobileArrowWidth);
	const rows = trains.getByRole('listitem');
	await expect(rows).toHaveCount(2);
	const [firstRow, secondRow] = await Promise.all([
		rows.first().boundingBox(),
		rows.last().boundingBox()
	]);
	expect(firstRow).not.toBeNull();
	expect(secondRow).not.toBeNull();
	expect(secondRow!.x).toBe(firstRow!.x);
	expect(secondRow!.y).toBeGreaterThanOrEqual(firstRow!.y + firstRow!.height);
	await expect(flightNumber).toBeVisible();
	await expect(closing).toBeVisible();
});

test('手机商品标题和价格单行省略，介绍最多四行', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	const conversation = await (await page.request.post('/api/conversations')).json();
	await page.route(`**/api/conversations/${conversation.id}`, async (route) => {
		const response = await route.fetch();
		const detail = await response.json();
		detail.messages = [
			{
				id: 'long-product',
				role: 'assistant',
				parts: [
					{
						type: 'tool-present_products',
						toolCallId: 'long-product',
						state: 'output-available',
						input: {},
						output: [
							{
								name: '成都到四姑娘山景区直通车去程豪华大巴早班车',
								description:
									'可在春熙路集合发车，直达四姑娘山镇，指定日期及班次请在预订页面确认。'.repeat(8),
								price: '¥45/人起（单程，豪华大巴7:00班，具体价格以预订页面为准）',
								purchase_url: 'https://example.com/bus'
							}
						]
					}
				]
			}
		];
		await route.fulfill({ response, json: detail });
	});
	await page.goto(`/chat/${conversation.id}`);
	const card = page.getByRole('region', { name: '推荐商品' }).locator('[data-slot="card"]');
	await expect(card).toBeVisible();
	const layout = await card.evaluate((element) => {
		const title = element.querySelector('[data-slot="card-title"]')!;
		const description = element.querySelector('[data-slot="card-description"]')!;
		const price = element.querySelector('[data-slot="card-footer"] p')!;
		return {
			titleHeight: title.clientHeight,
			titleTruncated: title.scrollWidth > title.clientWidth,
			descriptionHeight: description.clientHeight,
			descriptionOverflow: description.scrollHeight > description.clientHeight,
			priceHeight: price.clientHeight,
			priceTruncated: price.scrollWidth > price.clientWidth
		};
	});
	expect(layout.titleHeight).toBe(24);
	expect(layout.titleTruncated).toBe(true);
	expect(layout.descriptionHeight).toBe(96);
	expect(layout.descriptionOverflow).toBe(true);
	expect(layout.priceHeight).toBe(24);
	expect(layout.priceTruncated).toBe(true);
	await expect(card.getByRole('link', { name: '点击预订' })).toBeVisible();
	expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('持久步骤重试时自动重新同步并替换旧的部分回复', async ({ page }) => {
	const user = { id: 'question', role: 'user', parts: [{ type: 'text', text: '恢复旅行建议' }] };
	const answer = {
		id: 'durable-run',
		role: 'assistant',
		parts: [{ type: 'text', text: '重试后的完整建议。' }]
	};
	let streams = 0;
	let completed = false;
	await page.route('**/api/**', async (route) => {
		const path = new URL(route.request().url()).pathname;
		const summary = {
			id: 'durable-retry',
			title: '恢复测试',
			outcome: completed ? 'completed' : 'running',
			updated_at: new Date().toISOString()
		};
		if (path.endsWith('/chat/stream')) {
			streams += 1;
			const chunks: object[] = [
				{ type: 'start', messageId: 'durable-run' },
				{ type: 'text-start', id: 'text' },
				{
					type: 'text-delta',
					id: 'text',
					delta: streams === 1 ? '旧的部分建议。' : '重试后的完整建议。'
				}
			];
			if (streams === 1) chunks.push({ type: 'error', errorText: '回复正在恢复，请重新同步' });
			else {
				completed = true;
				chunks.push({ type: 'text-end', id: 'text' }, { type: 'finish' });
			}
			await route.fulfill({
				headers: { 'content-type': 'text/event-stream', 'x-vercel-ai-ui-message-stream': 'v1' },
				body:
					chunks.map((chunk) => `data: ${JSON.stringify(chunk)}\n\n`).join('') + 'data: [DONE]\n\n'
			});
			return;
		}
		await route.fulfill({
			json:
				path === '/api/conversations'
					? [summary]
					: {
							summary,
							messages: completed ? [user, answer] : [user],
							recovery: completed ? null : { run_id: 'durable-run', cursor: null, messages: [user] }
						}
		});
	});
	await page.goto('/chat/durable-retry');
	await expect(page.getByText('重试后的完整建议。', { exact: true })).toBeVisible();
	await expect(page.getByText('旧的部分建议。', { exact: true })).toHaveCount(0);
	await expect(page.getByText('正在同步最新进度…', { exact: true })).toHaveCount(0);
	await expect(page.getByRole('alert')).toHaveCount(0);
	expect(streams).toBe(2);
});

test('客户端主动携带令牌完成发送、恢复和停止', async ({ page, context }) => {
	// 清除测试框架的默认认证，验证应用自身为普通请求和 AI SDK 流添加认证。
	await context.setExtraHTTPHeaders({});
	const requests: { path: string; authorization: string | undefined }[] = [];
	page.on('request', (request) => {
		const path = new URL(request.url()).pathname;
		if (path.startsWith('/api/conversations'))
			requests.push({ path, authorization: request.headers().authorization });
	});
	await startBackgroundReply(page);
	await page.reload();
	await expect(page.getByRole('button', { name: '停止', exact: true })).toBeVisible();
	await page.getByRole('button', { name: '停止', exact: true }).click();
	await expect(page.getByRole('button', { name: '停止', exact: true })).toHaveCount(0);
	expect(requests.some(({ path }) => path.endsWith('/chat'))).toBe(true);
	expect(requests.some(({ path }) => path.endsWith('/chat/stream'))).toBe(true);
	expect(requests.some(({ path }) => path.endsWith('/chat/stop'))).toBe(true);
	expect(requests.length).toBeGreaterThan(4);
	expect(
		requests.every(({ authorization }) =>
			/^Bearer eyJ[^.]+\.[^.]+\.[^.]+$/.test(authorization ?? '')
		)
	).toBe(true);
});
