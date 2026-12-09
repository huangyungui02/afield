import { randomUUID } from 'node:crypto';
import { test, expect } from './fixtures';

test('登录失败、成功登录和退出后撤销会话', async ({ page, tokens, context }) => {
	await context.setExtraHTTPHeaders({});
	await page.goto('/login');
	await page.getByLabel('用户名', { exact: true }).fill('offline');
	await page.getByLabel('密码', { exact: true }).fill('wrong-password');
	await page.getByRole('button', { name: '登录', exact: true }).click();
	await expect(page.getByRole('alert')).toBeVisible();
	await page.getByLabel('密码', { exact: true }).fill('offline-test-password');
	await page.getByRole('button', { name: '登录', exact: true }).click();
	await expect(page).toHaveURL('/');
	await expect(page.getByRole('button', { name: '退出登录', exact: true })).toBeVisible();
	const stored = await page.evaluate(() => JSON.parse(localStorage.getItem('afield.auth')!));
	expect(stored.userId).toBe(tokens.userId);
	await page.getByRole('button', { name: '退出登录', exact: true }).click();
	await expect(page).toHaveURL('/login');
	expect(await page.evaluate(() => localStorage.getItem('afield.auth'))).toBeNull();
	const response = await page.request.post('/api/auth/refresh', {
		data: { refresh_token: stored.refreshToken }
	});
	expect(response.status()).toBe(401);
});

test('启动合并并发刷新，access 失效后自动重试，撤销后跳转登录', async ({
	page,
	tokens,
	context
}) => {
	await context.setExtraHTTPHeaders({});
	let refreshes = 0;
	page.on('request', (request) => {
		if (request.url().endsWith('/api/auth/refresh')) refreshes++;
	});
	await page.goto('/');
	await expect(page.getByRole('button', { name: '退出登录', exact: true })).toBeVisible();
	expect(refreshes).toBe(1);
	const before = await page.evaluate(
		() => JSON.parse(localStorage.getItem('afield.auth')!).refreshToken
	);
	expect(before).not.toBe(tokens.refresh_token);
	const result = await page.evaluate(async () => {
		const { api } = await import('/src/lib/api.ts');
		await Promise.all([api('/auth/me'), api('/auth/me')]);
		return true;
	});
	expect(result).toBe(true);
	expect(refreshes).toBe(1);
	let rejected = false;
	await page.route('**/api/auth/me', async (route) => {
		if (!rejected) {
			rejected = true;
			await route.fulfill({ status: 401, json: { detail: 'expired' } });
		} else await route.continue();
	});
	await page.evaluate(async () => {
		const { api } = await import('/src/lib/api.ts');
		await api('/auth/me');
	});
	expect(refreshes).toBe(2);
	await page.request.post('/api/auth/logout', {
		headers: { Authorization: `Bearer ${tokens.access_token}` }
	});
	await page.reload();
	await expect(page).toHaveURL('/login');
});

test('受邀注册后填写问卷，随后可以自由修改和清空偏好', async ({ page, context }) => {
	await context.setExtraHTTPHeaders({});
	await context.grantPermissions(['clipboard-read', 'clipboard-write']);
	await page.goto('/');
	await page.getByRole('link', { name: '邀请好友' }).click();
	await expect(page).toHaveURL('/invite');
	const code = await page.getByLabel('我的邀请码', { exact: true }).inputValue();
	expect(code).toMatch(/^[a-f0-9]{24}$/);
	await page.getByRole('button', { name: '复制邀请码', exact: true }).click();
	await expect(page.getByRole('status')).toHaveText('已复制邀请码');
	expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(code);
	await page.getByRole('button', { name: '复制邀请链接', exact: true }).click();
	await expect(page.getByRole('status')).toHaveText('已复制邀请链接');
	const link = await page.evaluate(() => navigator.clipboard.readText());
	expect(link).toBe(new URL(`/register?invite=${code}`, page.url()).href);

	await page.getByRole('button', { name: '退出登录', exact: true }).click();
	await expect(page).toHaveURL('/login');
	await page.getByRole('link', { name: '注册', exact: true }).click();
	await expect(page).toHaveURL('/register');
	await expect(page.getByLabel('邀请码', { exact: true })).toBeEmpty();
	await page.goto(link);
	const invite = page.getByLabel('邀请码', { exact: true });
	await expect(invite).toHaveValue(code);
	await page.getByLabel('用户名', { exact: true }).fill(`invite-${randomUUID()}`);
	await page.getByLabel('密码', { exact: true }).fill('offline-test-password');
	await invite.fill('invalid-code');
	await page.getByRole('button', { name: '注册', exact: true }).click();
	await expect(page.getByRole('alert')).toHaveText('邀请码无效');
	await invite.fill(code);
	await page.getByRole('button', { name: '注册', exact: true }).click();
	await expect(page).toHaveURL('/onboarding');
	await page.goto('/');
	await expect(page).toHaveURL('/onboarding');
	await page.getByLabel('你常住在哪座城市？', { exact: true }).fill('杭州');
	await page.getByLabel('旅行时，喜欢做些什么？', { exact: true }).fill('森林徒步');
	await page.getByRole('button', { name: '保存并开始', exact: true }).click();
	await expect(page).toHaveURL('/');
	await page.getByRole('link', { name: '邀请好友' }).click();
	await expect(page.getByLabel('我的邀请码', { exact: true })).toHaveValue(/^[a-f0-9]{24}$/);
	expect(await page.getByLabel('我的邀请码', { exact: true }).inputValue()).not.toBe(code);

	await page.getByRole('link', { name: '旅行偏好', exact: true }).click();
	const preferences = page.getByLabel('我的偏好', { exact: true });
	await expect(preferences).toHaveValue(/杭州[\s\S]*森林徒步/);
	await preferences.fill('喜欢清晨可以步行到海边的地方。');
	await page.getByRole('button', { name: '保存偏好', exact: true }).click();
	await expect(page.getByRole('status')).toHaveText('已保存旅行偏好');
	await page.reload();
	await expect(preferences).toHaveValue('喜欢清晨可以步行到海边的地方。');
	await preferences.clear();
	await page.getByRole('button', { name: '保存偏好', exact: true }).click();
	await expect(page.getByRole('status')).toHaveText('已保存旅行偏好');
	await page.reload();
	await expect(preferences).toBeEmpty();
});

test('未完成问卷的用户重新登录可以跳过问卷', async ({ page, context }) => {
	const account = await page.request.get('/api/auth/me');
	const { invite_code } = await account.json();
	const username = `skip-${randomUUID()}`;
	const password = 'offline-test-password';
	const registered = await page.request.post('/api/auth/register', {
		data: { username, password, invite_code }
	});
	expect(registered.status()).toBe(201);

	await context.setExtraHTTPHeaders({});
	await page.goto('/login');
	await page.getByLabel('用户名', { exact: true }).fill(username);
	await page.getByLabel('密码', { exact: true }).fill(password);
	await page.getByRole('button', { name: '登录', exact: true }).click();
	await expect(page).toHaveURL('/onboarding');
	await page.setViewportSize({ width: 390, height: 844 });
	const questionnaire = page.getByRole('region', { name: '你的旅行偏好' });
	await expect(questionnaire).toBeVisible();
	const bounds = (await questionnaire.boundingBox())!;
	expect(Math.abs(bounds.x + bounds.width / 2 - 195)).toBeLessThan(2);
	expect(Math.abs(bounds.y + bounds.height / 2 - 422)).toBeLessThan(2);

	await page.setViewportSize({ width: 390, height: 500 });
	await expect(page.getByRole('heading', { name: '你的旅行偏好' })).toBeInViewport();
	await page.getByLabel('你常住在哪座城市？', { exact: true }).fill('苏州');
	const skip = page.getByRole('button', { name: '暂时跳过', exact: true });
	await skip.scrollIntoViewIfNeeded();
	await expect(skip).toBeInViewport();
	await skip.click();
	await expect(page).toHaveURL('/');
	await page.setViewportSize({ width: 1280, height: 720 });
	await page.getByRole('link', { name: '旅行偏好', exact: true }).click();
	await expect(page.getByLabel('我的偏好', { exact: true })).toBeEmpty();
});
