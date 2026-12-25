import { expect, test } from './fixtures';

test('原生重命名和删除确认共享会话状态，并在输入错误时保留草稿', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.addInitScript(() => {
		Object.assign(window, {
			CapacitorCustomPlatform: { name: 'ios' },
			Capacitor: {
				PluginHeaders: [
					{
						name: 'SecureStorage',
						methods: ['internalGetItem', 'internalSetItem'].map((name) => ({
							name,
							rtype: 'promise'
						}))
					},
					{
						name: 'Dialog',
						methods: ['prompt', 'confirm'].map((name) => ({ name, rtype: 'promise' }))
					}
				],
				nativePromise: async (
					plugin: string,
					method: string,
					options: { data: string; inputText: string; message: string; title: string }
				) => {
					if (plugin === 'SecureStorage') {
						if (method === 'internalSetItem') localStorage.setItem('afield.auth', options.data);
						else return { data: localStorage.getItem('afield.auth') };
					}
					if (plugin === 'Dialog') {
						const attributes = document.documentElement.dataset;
						attributes.dialogMethod = method;
						attributes.dialogTitle = options.title;
						attributes.dialogMessage = options.message;
						attributes.dialogInput = options.inputText ?? '';
						return await new Promise((resolve) => {
							window.addEventListener(
								'test:dialog-result',
								(event) => {
									delete attributes.dialogMethod;
									resolve((event as CustomEvent).detail);
								},
								{ once: true }
							);
						});
					}
					return {};
				}
			}
		});
	});
	const conversation = await (await page.request.post('/api/conversations')).json();
	const detailUrl = `/api/conversations/${conversation.id}`;
	await page.goto(`/chat/${conversation.id}`);
	await page.getByRole('button', { name: '打开旅行列表' }).click();
	const nav = page.getByRole('navigation', { name: '我的旅行' });
	const shell = page.locator('html');
	const menu = () =>
		nav
			.locator('a[aria-current="page"]')
			.locator('..')
			.getByRole('button', { name: /更多操作/ })
			.click();
	const prompt = async () => {
		await menu();
		await page.getByRole('button', { name: '重命名', exact: true }).click();
		await expect(shell).toHaveAttribute('data-dialog-method', 'prompt');
		await expect(page.getByRole('dialog', { name: '重命名' })).toHaveCount(0);
	};
	const respond = (detail: { value: string | boolean; cancelled?: boolean }) =>
		page.evaluate(
			(detail) => window.dispatchEvent(new CustomEvent('test:dialog-result', { detail })),
			detail
		);

	await prompt();
	await expect(shell).toHaveAttribute('data-dialog-input', conversation.title);
	await respond({ value: '', cancelled: true });
	await expect(shell).not.toHaveAttribute('data-dialog-method', /.+/);
	await expect(nav.locator('a[aria-current="page"]')).toContainText(conversation.title);
	await prompt();
	await respond({ value: '  杭州周末游  ', cancelled: false });
	await expect(nav.locator('a[aria-current="page"]')).toContainText('杭州周末游');
	const detail = await (await page.request.get(detailUrl)).json();
	expect(detail.summary.title).toBe('杭州周末游');

	await prompt();
	await respond({ value: '   ', cancelled: false });
	const fallback = page.getByRole('dialog', { name: '重命名' });
	await expect(fallback.getByRole('alert')).toContainText('请输入');
	await expect(fallback.getByRole('textbox', { name: '会话标题' })).toHaveValue('');
	await fallback.getByRole('button', { name: '取消' }).click();
	await expect(fallback).toBeHidden();

	const confirm = async () => {
		await menu();
		await page.getByRole('button', { name: '删除 杭州周末游' }).click();
		await expect(shell).toHaveAttribute('data-dialog-method', 'confirm');
		await expect(shell).toHaveAttribute('data-dialog-message', /杭州周末游/);
		await expect(page.getByRole('alertdialog')).toHaveCount(0);
	};
	await confirm();
	await respond({ value: false });
	await expect(shell).not.toHaveAttribute('data-dialog-method', /.+/);
	expect((await page.request.get(detailUrl)).ok()).toBeTruthy();
	await confirm();
	await respond({ value: true });
	await expect(page).toHaveURL('/');
	expect((await page.request.get(detailUrl)).status()).toBe(404);
});
