import { expect, test } from './fixtures';

test('iOS 行程清单在单个页面内拖动、展开和关闭', async ({ page }) => {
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
						name: 'NativeSheet',
						methods: ['show', 'hide'].map((name) => ({ name, rtype: 'promise' }))
					}
				],
				nativePromise: async (
					plugin: string,
					method: string,
					options: { data: string; id: string; grabber: { y: number } }
				) => {
					if (plugin === 'SecureStorage') {
						if (method === 'internalSetItem') localStorage.setItem('afield.auth', options.data);
						else return { data: localStorage.getItem('afield.auth') };
					}
					if (plugin === 'NativeSheet') {
						const attributes = document.documentElement.dataset;
						if (method === 'show') {
							attributes.sheetId = options.id;
							attributes.sheetY = String(options.grabber.y);
						} else if (attributes.sheetId === options.id) {
							delete attributes.sheetId;
						}
					}
					return {};
				}
			}
		});
	});
	await page.goto('/new');
	await page.getByRole('textbox', { name: '旅行需求' }).fill('商品卡片测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	await expect(page.getByRole('heading', { name: '景区直通车' })).toBeVisible();
	const open = page.getByRole('button', { name: '打开行程清单' });
	await open.click();
	const dialog = page.getByRole('dialog', { name: '行程清单' });
	const shell = page.locator('html');
	await expect(shell).toHaveAttribute('data-sheet-id', /.+/);
	const medium = (await dialog.boundingBox())!.height;
	expect(medium).toBeGreaterThan(440);
	expect(medium).toBeLessThan(500);
	const handle = page.getByRole('button', { name: '展开行程清单' });
	const position = (await handle.boundingBox())!;
	await page.mouse.move(position.x + position.width / 2, position.y + position.height / 2);
	await page.mouse.down();
	await page.mouse.move(position.x + position.width / 2, position.y - 120, { steps: 8 });
	await expect(shell).not.toHaveAttribute('data-sheet-id', /.+/);
	await page.mouse.up();
	await expect(shell).toHaveAttribute('data-sheet-id', /.+/);
	await expect.poll(async () => (await dialog.boundingBox())!.height).toBeGreaterThan(780);
	await expect(dialog.getByRole('heading', { name: '景区直通车' })).toBeVisible();
	await page.getByRole('button', { name: '收起行程清单' }).click();
	await expect.poll(async () => (await dialog.boundingBox())!.height).toBeLessThan(500);
	await expect(shell).toHaveAttribute('data-sheet-id', /.+/);
	const collapsed = (await handle.boundingBox())!;
	await page.mouse.move(collapsed.x + collapsed.width / 2, collapsed.y + collapsed.height / 2);
	await page.mouse.down();
	await page.mouse.move(collapsed.x + collapsed.width / 2, collapsed.y + 150, { steps: 8 });
	await page.mouse.up();
	await expect(dialog).not.toBeVisible();
	await expect(shell).not.toHaveAttribute('data-sheet-id', /.+/);
	await open.click();
	await expect(shell).toHaveAttribute('data-sheet-id', /.+/);
	await page.getByRole('button', { name: '关闭行程清单' }).click();
	await expect(dialog).not.toBeVisible();
	await expect(shell).not.toHaveAttribute('data-sheet-id', /.+/);
});
