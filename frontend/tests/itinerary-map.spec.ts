import { expect, test } from './fixtures';

const amapScript = 'https://webapi.amap.com/maps?*';
const offlineMap = `
	window.AMap = {
		Map: class {
			constructor(container) {
				this.container = container;
				container.style.position = 'relative';
			}
			add(markers) {
				for (const marker of markers) this.container.append(marker.element);
				this.complete();
			}
			on(event, listener) { this.complete = listener; }
			setFitView() {}
			setCenter(position) { this.container.dataset.center = position.join(','); }
			destroy() { this.container.replaceChildren(); }
		},
		Marker: class {
			constructor({ content, title }) {
				this.element = document.createElement('button');
				this.element.title = title;
				this.element.append(content);
			}
			on(event, listener) { this.element.addEventListener(event, listener); }
			setTop(isTop) { this.element.dataset.top = String(isTop); }
		}
	};
	window.___onAPILoaded();
`;

for (const mobile of [false, true]) {
	test(`${mobile ? '手机' : '桌面'}行程地图按需加载、联动并识别旧版`, async ({ page }) => {
		await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
		let sdkRequests = 0;
		await page.route(amapScript, async (route) => {
			expect(new URL(route.request().url()).searchParams.get('key')).toBe('test-jsapi-key');
			sdkRequests += 1;
			if (mobile && sdkRequests === 1) await route.abort();
			else await route.fulfill({ contentType: 'application/javascript', body: offlineMap });
		});
		const conversation = await (await page.request.post('/api/conversations')).json();
		await page.goto(`/chat/${conversation.id}`);
		const send = async (text: string) => {
			await page.getByRole('textbox', { name: '旅行需求' }).fill(text);
			await page.getByRole('button', { name: '发送', exact: true }).click();
		};
		await send('行程地图测试');
		const open = page.getByRole('button', { name: '查看地图' });
		await expect(open).toBeVisible();
		expect(sdkRequests).toBe(0);
		await open.click();
		const dialog = page.getByRole('dialog');
		const close = dialog.getByRole('button', { name: '关闭地图' });
		await expect(close).toHaveText('');
		await expect(close).toHaveClass(/\bliquid-glass\b/);
		await expect(close).toHaveCSS('width', '44px');
		await expect(close).toHaveCSS('height', '44px');
		const stops = dialog.getByRole('list', { name: '行程地点' });
		await expect(stops.getByRole('listitem')).toHaveCount(5);
		const lunch = stops.getByRole('button', { name: /午餐/ });
		await expect(lunch).toHaveAccessibleName('2 午餐 12:00–13:00');
		await expect(stops.getByRole('button', { name: /西湖散步/ })).toContainText(
			'09:30–12:00 · 西湖'
		);
		await expect(stops.getByRole('button', { name: /逛植物园/ })).toContainText(
			'13:30–15:30 · 杭州植物园'
		);
		await expect(stops.getByText('位置待核实', { exact: false })).toHaveCount(0);
		if (mobile) {
			await expect(dialog.getByText('地图加载失败')).toBeVisible();
			await stops.getByRole('button', { name: /逛植物园/ }).click();
			await expect(stops.getByText('在园内散步。')).toBeVisible();
			await dialog.getByRole('button', { name: '重试地图' }).click();
		}
		const map = dialog.getByLabel('高德行程地图');
		await expect(map.getByRole('button')).toHaveCount(2);
		await expect(map.getByTitle('杭州植物园')).toHaveText('3');
		if (mobile) await expect(map.getByTitle('杭州植物园')).toHaveAttribute('data-top', 'true');
		const mapSize = await map.evaluate((element) => ({
			width: element.clientWidth,
			height: element.clientHeight,
			frameHeight: element.parentElement?.clientHeight
		}));
		expect(mapSize.height).toBeGreaterThan(0);
		expect(mapSize.height).toBe(mapSize.frameHeight);
		if (mobile) expect(mapSize.width).toBe(390);
		expect(await page.evaluate(() => Reflect.get(window, '_AMapSecurityConfig'))).toEqual({
			serviceHost: `${new URL(page.url()).origin}/_AMapService`
		});
		const proxyResponse = await page.request.post('/_AMapService/v3/map/example');
		expect(proxyResponse.status()).toBe(405);
		expect(proxyResponse.headers().allow).toBe('GET');
		const invalidKey = await page.request.get('/_AMapService/v3/map/example?key=invalid');
		expect(invalidKey.status()).toBe(404);
		const lakeMarker = map.getByTitle('西湖');
		const lakeNumber = lakeMarker.locator('span');
		const defaultColor = await lakeNumber.evaluate(
			(element) => getComputedStyle(element).backgroundColor
		);
		await lakeMarker.click();
		await expect(lakeMarker).toHaveAttribute('data-top', 'true');
		await expect(lakeNumber).not.toHaveCSS('background-color', defaultColor);
		await expect(stops.getByRole('button', { name: /西湖散步/ })).toHaveAttribute(
			'aria-expanded',
			'true'
		);
		await expect(stops.getByText('打车约30分钟，预留休息时间。')).toBeVisible();
		await stops.getByRole('button', { name: /傍晚再去湖边/ }).click();
		await expect(lakeMarker).toHaveText('5');
		await expect(lakeMarker).toHaveAttribute('data-top', 'true');
		await lakeMarker.click();
		await expect(stops.getByText('留时间看日落。')).toBeVisible();
		await stops.getByRole('button', { name: /逛植物园/ }).click();
		await expect(lakeMarker).toHaveAttribute('data-top', 'false');
		await expect(lakeMarker).toHaveText('1');
		await expect(lakeNumber).toHaveCSS('background-color', defaultColor);
		await expect(map.getByTitle('杭州植物园')).toHaveAttribute('data-top', 'true');
		await expect(map).toHaveAttribute('data-center', '120.126,30.254');
		await expect(stops.getByText('在园内散步。')).toBeVisible();
		await expect(stops.getByText('打车约30分钟，预留休息时间。')).toHaveCount(0);
		await lunch.click();
		await expect(map.getByTitle('杭州植物园')).toHaveAttribute('data-top', 'false');
		await expect(stops.getByText('按当天情况选择餐厅。')).toBeVisible();
		await expect(map).toHaveAttribute('data-center', '120.126,30.254');
		await expect(dialog.getByRole('link', { name: '在高德地图中打开' })).toHaveCount(0);
		await close.click();
		await expect(dialog).toHaveCount(0);
		await page.reload();
		await open.click();
		await expect(map.getByRole('button')).toHaveCount(2);
		await close.click();
		await send('修改当天行程');
		await expect(page.getByText('已有新版行程')).toBeVisible();
		await expect(open).toHaveCount(0);
	});
}

test('iOS 行程地图传递完整行程并支持原生关闭和 Web 回退', async ({ page }) => {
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
					{ name: 'NativeMap', methods: [{ name: 'openItinerary', rtype: 'promise' }] }
				],
				nativePromise: async (plugin: string, method: string, options: { data: string }) => {
					if (plugin === 'SecureStorage') {
						if (method === 'internalSetItem') localStorage.setItem('afield.auth', options.data);
						else return { data: localStorage.getItem('afield.auth') };
					}
					if (plugin === 'NativeMap') {
						document.documentElement.dataset.nativeItinerary = JSON.stringify(options);
						return await new Promise((resolve, reject) => {
							window.addEventListener(
								'test:map-close',
								(event) => {
									delete document.documentElement.dataset.nativeItinerary;
									if ((event as CustomEvent).detail === 'failed')
										reject(new Error('Native map unavailable'));
									else resolve({ useWeb: (event as CustomEvent).detail === 'web' });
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
	let sdkRequests = 0;
	await page.route(amapScript, async (route) => {
		sdkRequests += 1;
		await route.fulfill({ contentType: 'application/javascript', body: offlineMap });
	});
	const conversation = await (await page.request.post('/api/conversations')).json();
	await page.goto(`/chat/${conversation.id}`);
	await page.getByRole('textbox', { name: '旅行需求' }).fill('行程地图测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const open = page.getByRole('button', { name: '查看地图' });
	const shell = page.locator('html');
	await open.click();
	await expect(shell).toHaveAttribute('data-native-itinerary', /西湖/);
	const payload = JSON.parse((await shell.getAttribute('data-native-itinerary'))!);
	expect(payload.items).toHaveLength(5);
	expect(payload.items[0]).toMatchObject({
		title: '西湖散步',
		time: '09:30–12:00',
		place: { name: '西湖' }
	});
	expect(payload.items[1].place).toBeUndefined();
	expect(payload.items[4].place.id).toBe(payload.items[0].place.id);
	await expect(open).toBeDisabled();
	await expect(page.getByRole('dialog')).toHaveCount(0);
	expect(sdkRequests).toBe(0);
	await page.evaluate(() => window.dispatchEvent(new CustomEvent('test:map-close')));
	await expect(open).toBeEnabled();
	await open.click();
	await expect(shell).toHaveAttribute('data-native-itinerary', /西湖/);
	await page.evaluate(() =>
		window.dispatchEvent(new CustomEvent('test:map-close', { detail: 'failed' }))
	);
	await expect(page.getByRole('dialog').getByLabel('高德行程地图').getByRole('button')).toHaveCount(
		2
	);
	expect(sdkRequests).toBe(1);
	await page.getByRole('button', { name: '关闭地图' }).click();
	await open.click();
	await expect(shell).toHaveAttribute('data-native-itinerary', /西湖/);
	await page.evaluate(() =>
		window.dispatchEvent(new CustomEvent('test:map-close', { detail: 'web' }))
	);
	await expect(page.getByRole('dialog').getByLabel('高德行程地图').getByRole('button')).toHaveCount(
		2
	);
	expect(sdkRequests).toBe(1);
});
