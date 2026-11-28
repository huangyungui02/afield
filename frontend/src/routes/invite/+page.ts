import { resolve } from '$app/paths';
import { Capacitor } from '@capacitor/core';
import { api, ApiError, type UserInfo } from '#lib/api.js';
import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ fetch, url }) => {
	try {
		const user = await api<UserInfo>('/auth/me', undefined, fetch);
		const origin =
			(Capacitor.isNativePlatform() && import.meta.env.VITE_API_BASE_URL) || url.origin;
		const link = new URL(resolve('/register'), origin);
		link.searchParams.set('invite', user.invite_code);
		return { code: user.invite_code, link: link.href };
	} catch (cause) {
		if (cause instanceof ApiError) error(cause.status, cause.message);
		throw cause;
	}
};
