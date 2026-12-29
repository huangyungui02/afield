import { expect, test } from './fixtures';

for (const platform of ['web', 'ios', 'android']) {
	test(`${platform} 详情页返回时保留原聊天页面，不重新加载会话或封面`, async ({ page }) => {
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

		await page.goBack();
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
		await page.reload();
		await expect(page.getByRole('heading', { name: '桃坪羌寨' })).toBeVisible();
		await page.getByRole('link', { name: '返回对话' }).click();
		await expect(page).toHaveURL(chatUrl);
	});
}

test('iOS 原生导航壳在探索、我的、聊天和详情页之间同步', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await page.addInitScript(() => {
		const callbacks = new Map<string, EventListener>();
		const calls: Array<{ method: string; options: Record<string, unknown> }> = [];
		let nextId = 0;
		Object.assign(window, {
			__nativeShellCalls: calls,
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
						name: 'NativeShell',
						methods: [
							{ name: 'setMode', rtype: 'promise' },
							{ name: 'push', rtype: 'promise' },
							{ name: 'replace', rtype: 'promise' },
							{ name: 'pop', rtype: 'promise' },
							{ name: 'selectTab', rtype: 'promise' },
							{ name: 'updateTopBar', rtype: 'promise' },
							{ name: 'routeRendered', rtype: 'promise' },
							{ name: 'addListener', rtype: 'callback' },
							{ name: 'removeListener', rtype: 'callback' }
						]
					}
				],
				nativePromise: async (
					plugin: string,
					method: string,
					options: Record<string, unknown> = {}
				) => {
					if (plugin === 'SecureStorage') {
						if (method === 'internalSetItem')
							localStorage.setItem('afield.auth', String(options.data));
						else return { data: localStorage.getItem('afield.auth') };
					}
					if (plugin === 'NativeShell') {
						calls.push({ method, options });
						if (method === 'setMode') {
							document.documentElement.dataset.shellMode = String(options.mode ?? '');
							document.documentElement.dataset.shellInitialTab = String(options.initialTab ?? '');
						}
						if (method === 'updateTopBar') {
							document.documentElement.dataset.navbarHidden = String(Boolean(options.hidden));
							document.documentElement.dataset.navbarTitle = String(options.title ?? '');
							document.documentElement.dataset.navbarLarge = String(Boolean(options.large));
							document.documentElement.dataset.navbarRight = String(options.rightItem ?? '');
							document.documentElement.dataset.interactivePop = String(
								Boolean(options.interactivePopEnabled)
							);
						}
						if (method === 'routeRendered') {
							document.documentElement.dataset.lastRenderedToken = String(options.token ?? '');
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
	const html = page.locator('html');
	const shellCalls = () =>
		page.evaluate(
			() =>
				(
					window as unknown as {
						__nativeShellCalls: Array<{ method: string; options: Record<string, unknown> }>;
					}
				).__nativeShellCalls
		);
	const navItemTap = (id: string) =>
		page.evaluate(
			(id) => window.dispatchEvent(new CustomEvent('navItemTap', { detail: { id } })),
			id
		);
	const tabSelect = (id: string, path: string, token: string) =>
		page.evaluate((detail) => window.dispatchEvent(new CustomEvent('tabSelect', { detail })), {
			id,
			path,
			token
		});
	const popCommitted = (path: string, tab: string, token: string) =>
		page.evaluate((detail) => window.dispatchEvent(new CustomEvent('popCommitted', { detail })), {
			path,
			tab,
			token
		});

	await page.goto('/');
	await expect(html).toHaveAttribute('data-shell-mode', 'tabs');
	await expect(html).toHaveAttribute('data-shell-initial-tab', 'explore');
	await expect(html).toHaveAttribute('data-navbar-hidden', 'false');
	await expect(html).toHaveAttribute('data-navbar-title', '探索');
	await expect(html).toHaveAttribute('data-navbar-large', 'true');
	await expect(html).toHaveAttribute('data-navbar-right', 'new-journey');
	await expect(page.getByRole('navigation', { name: '主导航' })).toBeHidden();

	await tabSelect('me', '/me', 'tab-me');
	await expect(page).toHaveURL('/me');
	await expect(html).toHaveAttribute('data-last-rendered-token', 'tab-me');
	await expect(html).toHaveAttribute('data-navbar-title', '我的');
	await expect(html).toHaveAttribute('data-navbar-large', 'true');
	await expect(html).toHaveAttribute('data-navbar-right', '');

	await page.getByRole('link', { name: /旅行偏好/ }).click();
	await expect(page).toHaveURL('/settings/preferences');
	await expect(html).toHaveAttribute('data-navbar-title', '旅行偏好');
	await expect(html).toHaveAttribute('data-navbar-large', 'false');
	await expect
		.poll(async () =>
			(await shellCalls()).some(
				(call) => call.method === 'push' && call.options.path === '/settings/preferences'
			)
		)
		.toBe(true);

	await popCommitted('/me', 'me', 'pop-me');
	await expect(page).toHaveURL('/me');
	await expect(html).toHaveAttribute('data-last-rendered-token', 'pop-me');
	await expect(html).toHaveAttribute('data-navbar-large', 'true');

	await tabSelect('explore', '/', 'tab-explore');
	await expect(page).toHaveURL('/');
	await expect(html).toHaveAttribute('data-last-rendered-token', 'tab-explore');

	await navItemTap('new-journey');
	await expect(page).toHaveURL('/new');
	await expect
		.poll(async () =>
			(await shellCalls()).some((call) => call.method === 'push' && call.options.path === '/new')
		)
		.toBe(true);

	const composer = page.getByRole('textbox', { name: '旅行需求' });
	await composer.fill('景点卡片测试');
	await page.getByRole('button', { name: '发送', exact: true }).click();
	const detailLink = page.getByRole('link', { name: '查看桃坪羌寨详情' });
	await expect(detailLink).toBeVisible();
	const chatUrl = page.url();
	const chatPath = new URL(chatUrl).pathname;
	await expect
		.poll(async () =>
			(await shellCalls()).some(
				(call) => call.method === 'replace' && call.options.path === chatPath
			)
		)
		.toBe(true);
	await expect(html).toHaveAttribute('data-navbar-right', 'travel-cart');

	await composer.fill('还想去河边散步');
	await expect(page.getByRole('button', { name: '打开行程清单' })).toBeHidden();
	await navItemTap('travel-cart');
	await expect(page.getByRole('dialog', { name: '行程清单' })).toBeVisible();
	await expect(html).toHaveAttribute('data-navbar-hidden', 'true');
	await expect(html).toHaveAttribute('data-interactive-pop', 'false');
	await page.keyboard.press('Escape');
	await expect(html).toHaveAttribute('data-navbar-hidden', 'false');
	await expect(html).toHaveAttribute('data-interactive-pop', 'true');

	await detailLink.click();
	await expect(html).toHaveAttribute('data-navbar-title', '桃坪羌寨');
	await expect(page.getByRole('link', { name: '返回对话' })).toBeHidden();
	await expect
		.poll(async () =>
			(await shellCalls()).some(
				(call) =>
					call.method === 'push' &&
					typeof call.options.path === 'string' &&
					call.options.path.endsWith('/pois/search-pois:1')
			)
		)
		.toBe(true);

	await popCommitted(chatPath, 'explore', 'pop-chat');
	await expect(page).toHaveURL(chatUrl);
	await expect(html).toHaveAttribute('data-last-rendered-token', 'pop-chat');
	await expect(composer).toHaveValue('还想去河边散步');

	await popCommitted('/', 'explore', 'pop-root');
	await expect(page).toHaveURL('/');
	await expect(html).toHaveAttribute('data-last-rendered-token', 'pop-root');
	await expect(html).toHaveAttribute('data-navbar-large', 'true');
});
