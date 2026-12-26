import { listConversations } from '#lib/features/conversations/cache.js';
import { ApiError, currentLogin } from '#lib/api.js';
import { error, redirect } from '@sveltejs/kit';
import type { LayoutLoad } from './$types';

export const ssr = false;
export const prerender = false;
export const load: LayoutLoad = async ({ depends, fetch, route }) => {
	if (route.id === '/login' || route.id === '/register') {
		return { conversations: [], standalone: true };
	}
	const login = await currentLogin();
	if (!login) redirect(307, '/login');
	if (route.id === '/onboarding') {
		if (!login.onboardingRequired) redirect(307, '/');
		return { conversations: [], standalone: true };
	}
	if (login.onboardingRequired) redirect(307, '/onboarding');

	depends('app:conversations');
	try {
		return { conversations: await listConversations(fetch), standalone: false };
	} catch (cause) {
		error(
			cause instanceof ApiError ? cause.status : 503,
			cause instanceof ApiError
				? cause.message
				: '无法连接服务器，请检查网络及后端地址、HTTPS 证书和跨域配置后重新打开。'
		);
	}
};
