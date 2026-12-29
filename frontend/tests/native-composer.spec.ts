import { expect, test } from './fixtures';

test('iOS 原生输入框同步草稿、发送、停止及弹层和详情页', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.addInitScript(() => {
		const listeners = new Map<string, EventListener>();
		let nextId = 0;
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
						name: 'NativeComposer',
						methods: [
							{ name: 'update', rtype: 'promise' },
							{ name: 'hide', rtype: 'promise' },
							{ name: 'addListener', rtype: 'callback' },
							{ name: 'removeListener', rtype: 'callback' }
						]
					}
				],
				nativePromise: async (
					plugin: string,
					method: string,
					options: { id: string; data: string; text: string; revision: number; busy: boolean }
				) => {
					if (plugin === 'SecureStorage') {
						if (method === 'internalSetItem') localStorage.setItem('afield.auth', options.data);
						else return { data: localStorage.getItem('afield.auth') };
					}
					if (plugin === 'NativeComposer') {
						const attributes = document.documentElement.dataset;
						if (method === 'update') {
							attributes.composerId = options.id;
							attributes.composerText = options.text;
							attributes.composerRevision = String(options.revision);
							attributes.composerBusy = String(options.busy);
						} else if (attributes.composerId === options.id) {
							delete attributes.composerId;
						}
					}
					return {};
				},
				nativeCallback: (
					_plugin: string,
					method: string,
					{ eventName, callbackId }: { eventName: string; callbackId: string },
					callback: (detail: unknown) => void
				) => {
					if (method === 'removeListener') {
						const listener = listeners.get(callbackId);
						if (listener) window.removeEventListener(eventName, listener);
						listeners.delete(callbackId);
						return;
					}
					const id = String(++nextId);
					const listener: EventListener = (event) => callback((event as CustomEvent).detail);
					listeners.set(id, listener);
					window.addEventListener(eventName, listener);
					return id;
				}
			}
		});
	});
	const shell = page.locator('html');
	const emit = (event: string, detail: Record<string, unknown> = {}) =>
		page.evaluate(
			({ event, detail }) => {
				const { composerId, composerRevision } = document.documentElement.dataset;
				window.dispatchEvent(
					new CustomEvent(event, {
						detail: { id: composerId, revision: Number(composerRevision) + 1, ...detail }
					})
				);
			},
			{ event, detail }
		);
	await page.goto('/new');
	await expect(shell).toHaveAttribute('data-composer-id', /.+/);
	await expect(page.getByRole('textbox', { name: '旅行需求' })).toBeHidden();
	await page.getByRole('button', { name: '想找个安静的地方放空两天。' }).click();
	await expect(shell).toHaveAttribute('data-composer-text', '想找个安静的地方放空两天。');
	await emit('textChange', { text: '景点卡片测试' });
	await expect(shell).toHaveAttribute('data-composer-text', '景点卡片测试');
	await emit('submit', { text: '景点卡片测试' });
	const detail = page.getByRole('link', { name: '查看桃坪羌寨详情' });
	await expect(detail).toBeVisible();
	await expect(shell).toHaveAttribute('data-composer-id', /.+/);
	await expect(shell).toHaveAttribute('data-composer-busy', 'false');

	await emit('textChange', { text: '还想去河边散步' });
	await expect(shell).toHaveAttribute('data-composer-text', '还想去河边散步');
	await emit('layout', { height: 108, keyboardOffset: 180 });
	const hiddenForm = page.locator('form').filter({ has: page.locator('[aria-label="旅行需求"]') });
	await expect(hiddenForm).toHaveCSS('height', '108px');
	await expect
		.poll(() =>
			hiddenForm.evaluate((element) =>
				parseFloat(
					element.parentElement!.parentElement!.style.getPropertyValue('--composer-height')
				)
			)
		)
		.toBeGreaterThanOrEqual(288);

	await page.getByRole('button', { name: '打开行程清单' }).click();
	await expect(shell).not.toHaveAttribute('data-composer-id', /.+/);
	await page.keyboard.press('Escape');
	await expect(shell).toHaveAttribute('data-composer-id', /.+/);
	await expect(shell).toHaveAttribute('data-composer-text', '还想去河边散步');
	await detail.click();
	await expect(shell).not.toHaveAttribute('data-composer-id', /.+/);
	await page.getByRole('link', { name: '返回对话' }).click();
	await expect(shell).toHaveAttribute('data-composer-id', /.+/);
	await expect(shell).toHaveAttribute('data-composer-text', '还想去河边散步');

	await emit('submit', { text: '停止测试' });
	await expect(shell).toHaveAttribute('data-composer-busy', 'true');
	await expect(page.getByText('正在安排这次旅行…')).toBeVisible();
	await emit('stop');
	await expect(shell).toHaveAttribute('data-composer-busy', 'false');
});
