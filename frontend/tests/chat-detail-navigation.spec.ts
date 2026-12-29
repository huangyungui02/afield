import { expect, test } from './fixtures';

for (const platform of ['web', 'ios', 'android']) {
	test(`${platform} 详情页返回时保留原聊天页面，不重新加载会话或封面`, async ({
		page,
		context
	}) => {
		await page.setViewportSize({ width: 390, height: 640 });
		if (platform !== 'web')
			await page.addInitScript((platform) => {
				Object.assign(window, {
					CapacitorCustomPlatform: { name: platform },
					Capacitor: {
						PluginHeaders: [
							{
								name: 'SecureStorage',
								methods: [
									{ name: 'internalGetItem', rtype: 'promise' },
									{ name: 'internalSetItem', rtype: 'promise' }
								]
							}
						],
						nativePromise: async (_plugin: string, method: string, { data }: { data: string }) => {
							if (method === 'internalSetItem') localStorage.setItem('afield.auth', data);
							else return { data: localStorage.getItem('afield.auth') };
						}
					}
				});
			}, platform);
		await page.route('https://example.com/**', (route) => route.abort());
		const coverUrl = 'https://example.com/village.svg';
		let coverRequests = 0;
		await page.route(coverUrl, (route) => {
			coverRequests++;
			return route.fulfill({
				contentType: 'image/svg+xml',
				headers: { 'cache-control': 'no-store' },
				body: '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="9"/>'
			});
		});
		await page.route('https://www.amap.com/**', (route) => route.abort());
		const conversationRequests: string[] = [];
		page.on('request', (request) => {
			if (request.method() === 'GET') conversationRequests.push(new URL(request.url()).pathname);
		});
		await page.goto('/new');
		const composer = page.getByRole('textbox', { name: '旅行需求' });
		await expect(composer).toBeVisible();
		await composer.fill('景点卡片测试');
		await page.getByRole('button', { name: '发送', exact: true }).click();
		const detailLink = page.getByRole('link', { name: '查看桃坪羌寨详情' });
		await expect(detailLink).toBeVisible();
		expect(
			await page
				.locator('cap-router-outlet')
				.last()
				.evaluate((outlet) => outlet.matches(':defined'))
		).toBe(true);
		await expect(page.getByRole('link', { name: '查看小鱼洞详情' })).toBeAttached();
		const chatUrl = page.url();
		const conversationPath = new URL(chatUrl).pathname.replace('/chat/', '/api/conversations/');
		const countConversationRequests = () =>
			conversationRequests.filter((path) => path === conversationPath).length;
		// Wait for the original load and the chat's normal synchronization when the reply finishes.
		await expect.poll(countConversationRequests).toBeGreaterThanOrEqual(2);
		const cover = detailLink.getByRole('img', { name: '桃坪羌寨' });
		await expect
			.poll(() => cover.evaluate((image) => (image as HTMLImageElement).naturalWidth))
			.toBe(16);
		await composer.fill('还想去河边散步');
		const messages = page.getByRole('region', { name: '聊天记录' });
		await messages.evaluate((element) => {
			element.dispatchEvent(new WheelEvent('wheel', { deltaY: -1 }));
			element.scrollTop = 80;
		});
		const scrollTop = () => messages.evaluate((element) => element.scrollTop);
		await expect.poll(scrollTop).toBe(80);
		await expect(detailLink).toBeInViewport({ ratio: 1 });
		const originalComposer = await composer.elementHandle();
		const cartButton = await page.getByRole('button', { name: '打开行程清单' }).elementHandle();
		const originalViewport = await messages.elementHandle();
		const originalCover = await cover.elementHandle();
		const pageAnimationDurations =
			platform === 'web'
				? await page.evaluateHandle(() => {
						const durations: number[] = [];
						const animate = Element.prototype.animate;
						Element.prototype.animate = function (keyframes, options) {
							const animation = animate.call(this, keyframes, options);
							if (this.parentElement?.matches('cap-router-outlet')) {
								durations.push(Number(animation.effect?.getComputedTiming().duration));
							}
							return animation;
						};
						return durations;
					})
				: undefined;
		await detailLink.click();
		const detailHeading = page.getByRole('heading', { name: '桃坪羌寨' });
		await expect(detailHeading).toBeVisible();
		expect(await originalComposer.isVisible()).toBe(false);
		expect(await cartButton.isVisible()).toBe(false);
		expect(await originalComposer.evaluate((element) => Boolean(element.closest('[inert]')))).toBe(
			true
		);
		const detailCover = page.getByRole('article').filter({ has: detailHeading }).getByRole('img');
		await expect
			.poll(() => detailCover.evaluate((image) => (image as HTMLImageElement).naturalWidth))
			.toBe(16);
		const beforeReturn = { conversationRequests: countConversationRequests(), coverRequests };

		if (platform === 'ios') {
			const chatOutlet = page.locator('cap-router-outlet').last();
			await expect
				.poll(() =>
					chatOutlet.evaluate(
						(outlet) => (outlet as HTMLElement & { canGoBack: boolean }).canGoBack
					)
				)
				.toBe(true);
			const touch = await context.newCDPSession(page);
			await touch.send('Emulation.setTouchEmulationEnabled', { enabled: true });
			const detailPage = chatOutlet.locator(':scope > div').last();
			const detailOffset = () =>
				detailPage.evaluate(
					(element) =>
						element.getBoundingClientRect().left -
						element.parentElement!.getBoundingClientRect().left
				);
			// A short, stationary swipe settles back to the detail without consuming history.
			await touch.send('Input.dispatchTouchEvent', {
				type: 'touchStart',
				touchPoints: [{ x: 10, y: 130 }]
			});
			await touch.send('Input.dispatchTouchEvent', {
				type: 'touchMove',
				touchPoints: [{ x: 85, y: 130 }]
			});
			await expect.poll(detailOffset).toBeGreaterThan(40);
			await page.waitForTimeout(150);
			await touch.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
			await expect.poll(() => detailOffset().then(Math.abs)).toBeLessThan(1);
			await expect(detailHeading).toBeVisible();
			await expect(page).toHaveURL(/\/pois\/search-pois:1$/);
			await touch.send('Input.dispatchTouchEvent', {
				type: 'touchStart',
				touchPoints: [{ x: 10, y: 130 }]
			});
			for (const x of [40, 120, 220, 320]) {
				await touch.send('Input.dispatchTouchEvent', {
					type: 'touchMove',
					touchPoints: [{ x, y: 130 }]
				});
			}
			await expect(page.locator('[aria-label="聊天记录"]')).toBeVisible();
			await touch.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
		} else {
			await page.goBack();
		}
		await expect(page).toHaveURL(chatUrl);
		await expect(composer).toHaveValue('还想去河边散步');
		await expect(page.getByRole('button', { name: '打开行程清单' })).toBeVisible();
		await expect.poll(scrollTop).toBe(80);
		expect(
			await composer.evaluate((element, original) => element === original, originalComposer)
		).toBe(true);
		expect(
			await messages.evaluate((element, original) => element === original, originalViewport)
		).toBe(true);
		expect(await cover.evaluate((element, original) => element === original, originalCover)).toBe(
			true
		);
		expect({ conversationRequests: countConversationRequests(), coverRequests }).toEqual(
			beforeReturn
		);

		await detailLink.click();
		await expect(page).toHaveURL(/\/pois\/search-pois:1$/);
		const detailUrl = page.url();
		await page.getByRole('link', { name: '返回对话' }).click();
		await expect(page).toHaveURL(chatUrl);
		await expect(composer).toHaveValue('还想去河边散步');
		await page.goForward();
		await expect(page).toHaveURL(detailUrl);
		await expect(detailHeading).toBeVisible();
		if (pageAnimationDurations) {
			expect((await pageAnimationDurations.jsonValue()).filter((duration) => duration > 0)).toEqual(
				[]
			);
		}
		await page.reload();
		await expect(page.getByRole('heading', { name: '桃坪羌寨' })).toBeVisible();
		await page.getByRole('link', { name: '返回对话' }).click();
		await expect(page).toHaveURL(chatUrl);
	});
}

test('iOS 原生导航栏与标签栏在探索、我的、聊天和详情页之间同步', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.addInitScript(() => {
		const callbacks = new Map<string, EventListener>();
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
						name: 'NativeNavigation',
						methods: [
							{ name: 'configure', rtype: 'promise' },
							{ name: 'setNavbar', rtype: 'promise' },
							{ name: 'setTabbar', rtype: 'promise' },
							{ name: 'addListener', rtype: 'callback' },
							{ name: 'removeListener', rtype: 'callback' }
						]
					}
				],
				nativePromise: async (
					plugin: string,
					method: string,
					options: {
						data: string;
						hidden: boolean;
						title: string;
						large?: boolean;
						selectedId?: string;
					}
				) => {
					if (plugin === 'SecureStorage') {
						if (method === 'internalSetItem') localStorage.setItem('afield.auth', options.data);
						else return { data: localStorage.getItem('afield.auth') };
					}
					if (method === 'setNavbar') {
						document.documentElement.dataset.navbarHidden = String(options.hidden);
						document.documentElement.dataset.navbarTitle = options.title;
						document.documentElement.dataset.navbarLarge = String(Boolean(options.large));
					}
					if (method === 'setTabbar') {
						document.documentElement.dataset.tabbarHidden = String(options.hidden);
						document.documentElement.dataset.tabbarSelected = options.selectedId ?? '';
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
						const listener = callbacks.get(callbackId);
						if (listener) window.removeEventListener(eventName, listener);
						callbacks.delete(callbackId);
						return;
					}
					const id = String(++nextId);
					const listener: EventListener = (event) => callback((event as CustomEvent).detail);
					callbacks.set(id, listener);
					window.addEventListener(eventName, listener);
					return id;
				}
			}
		});
	});
	const navbar = page.locator('html');
	const itemTap = (id: string) =>
		page.evaluate(
			(id) => window.dispatchEvent(new CustomEvent('navbarItemTap', { detail: { id } })),
			id
		);
	const tabSelect = (id: string) =>
		page.evaluate(
			(id) => window.dispatchEvent(new CustomEvent('tabSelect', { detail: { id } })),
			id
		);
	await page.goto('/');
	await expect(navbar).toHaveAttribute('data-navbar-hidden', 'false');
	await expect(navbar).toHaveAttribute('data-navbar-title', '探索');
	await expect(navbar).toHaveAttribute('data-navbar-large', 'true');
	await expect(navbar).toHaveAttribute('data-tabbar-hidden', 'false');
	await expect(navbar).toHaveAttribute('data-tabbar-selected', 'explore');
	await expect(page.getByRole('navigation', { name: '主导航' })).toBeHidden();

	await tabSelect('me');
	await expect(page).toHaveURL('/me');
	await expect(navbar).toHaveAttribute('data-navbar-hidden', 'false');
	await expect(navbar).toHaveAttribute('data-navbar-title', '我的');
	await expect(navbar).toHaveAttribute('data-navbar-large', 'true');
	await expect(navbar).toHaveAttribute('data-tabbar-hidden', 'false');
	await expect(navbar).toHaveAttribute('data-tabbar-selected', 'me');
	await page.getByRole('link', { name: /旅行偏好/ }).click();
	await expect(page).toHaveURL('/settings/preferences');
	await expect(navbar).toHaveAttribute('data-navbar-hidden', 'false');
	await expect(navbar).toHaveAttribute('data-navbar-title', '旅行偏好');
	await expect(navbar).toHaveAttribute('data-navbar-large', 'false');
	await expect(navbar).toHaveAttribute('data-tabbar-hidden', 'true');
	await page.evaluate(() => window.dispatchEvent(new CustomEvent('navbarBack')));
	await expect(page).toHaveURL('/me');
	await expect(navbar).toHaveAttribute('data-navbar-hidden', 'false');
	await expect(navbar).toHaveAttribute('data-navbar-large', 'true');
	await expect(navbar).toHaveAttribute('data-tabbar-hidden', 'false');

	await tabSelect('explore');
	await expect(page).toHaveURL('/');
	await itemTap('new-journey');
	await expect(page).toHaveURL('/new');
	await expect(navbar).toHaveAttribute('data-tabbar-hidden', 'true');

	const composer = page.getByRole('textbox', { name: '旅行需求' });
	await composer.fill('景点卡片测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const detailLink = page.getByRole('link', { name: '查看桃坪羌寨详情' });
	await expect(detailLink).toBeVisible();
	await expect(navbar).toHaveAttribute('data-tabbar-hidden', 'true');
	await composer.fill('还想去河边散步');
	const chatUrl = page.url();
	await expect(page.getByRole('button', { name: '打开行程清单' })).toBeHidden();
	await itemTap('travel-cart');
	await expect(page.getByRole('dialog', { name: '行程清单' })).toBeVisible();
	await expect(navbar).toHaveAttribute('data-navbar-hidden', 'true');
	await page.keyboard.press('Escape');
	await expect(navbar).toHaveAttribute('data-navbar-hidden', 'false');
	await detailLink.click();
	await expect(navbar).toHaveAttribute('data-navbar-title', '桃坪羌寨');
	await expect(page.getByRole('link', { name: '返回对话' })).toBeHidden();
	await page.evaluate(() => window.dispatchEvent(new CustomEvent('navbarBack')));
	await expect(page).toHaveURL(chatUrl);
	await expect(composer).toHaveValue('还想去河边散步');
	await page.evaluate(() => window.dispatchEvent(new CustomEvent('navbarBack')));
	await expect(page).toHaveURL('/');
	await expect(navbar).toHaveAttribute('data-tabbar-hidden', 'false');
});

test('iOS 子页面支持边缘右滑返回探索和我的根标签页', async ({ page, context }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.addInitScript(() => {
		Object.assign(window, {
			CapacitorCustomPlatform: { name: 'ios' },
			Capacitor: {
				PluginHeaders: [
					{
						name: 'SecureStorage',
						methods: [
							{ name: 'internalGetItem', rtype: 'promise' },
							{ name: 'internalSetItem', rtype: 'promise' }
						]
					}
				],
				nativePromise: async (_plugin: string, method: string, { data }: { data: string }) => {
					if (method === 'internalSetItem') localStorage.setItem('afield.auth', data);
					else return { data: localStorage.getItem('afield.auth') };
				}
			}
		});
	});
	const conversation = await (await page.request.post('/api/conversations')).json();
	const touch = await context.newCDPSession(page);
	await touch.send('Emulation.setTouchEmulationEnabled', { enabled: true });
	const swipeBack = async () => {
		await touch.send('Input.dispatchTouchEvent', {
			type: 'touchStart',
			touchPoints: [{ x: 10, y: 200 }]
		});
		for (const x of [40, 120, 220, 320]) {
			await touch.send('Input.dispatchTouchEvent', {
				type: 'touchMove',
				touchPoints: [{ x, y: 200 }]
			});
		}
		await touch.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
	};

	await page.goto('/');
	const rootOutlet = page.locator('cap-router-outlet').first();
	const waitSettled = () =>
		expect
			.poll(() =>
				rootOutlet.evaluate(
					(outlet) =>
						outlet.getAnimations({ subtree: true }).filter((a) => a.playState === 'running').length
				)
			)
			.toBe(0);
	await page
		.getByRole('navigation', { name: '我的旅行' })
		.locator(`a[href="/chat/${conversation.id}"]`)
		.click();
	await expect(page).toHaveURL(`/chat/${conversation.id}`);
	await expect
		.poll(() =>
			rootOutlet.evaluate((outlet) => (outlet as HTMLElement & { canGoBack: boolean }).canGoBack)
		)
		.toBe(true);
	await waitSettled();
	await swipeBack();
	await expect(page).toHaveURL('/');
	await expect(page.getByRole('navigation', { name: '主导航' })).toBeVisible();

	await page
		.getByRole('navigation', { name: '主导航' })
		.getByRole('link', { name: '我的' })
		.click();
	await expect(page).toHaveURL('/me');
	await page.getByRole('link', { name: /旅行偏好/ }).click();
	await expect(page).toHaveURL('/settings/preferences');
	await expect
		.poll(() =>
			rootOutlet.evaluate((outlet) => (outlet as HTMLElement & { canGoBack: boolean }).canGoBack)
		)
		.toBe(true);
	await waitSettled();
	await swipeBack();
	await expect(page).toHaveURL('/me');
	await expect(page.getByRole('navigation', { name: '主导航' })).toBeVisible();
});
