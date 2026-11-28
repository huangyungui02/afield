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

test('复制个人邀请链接，打开后自动填码并注册登录', async ({ page, context }) => {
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
	await expect(page).toHaveURL('/');
	await page.getByRole('link', { name: '邀请好友' }).click();
	await expect(page.getByLabel('我的邀请码', { exact: true })).toHaveValue(/^[a-f0-9]{24}$/);
	expect(await page.getByLabel('我的邀请码', { exact: true }).inputValue()).not.toBe(code);
});
