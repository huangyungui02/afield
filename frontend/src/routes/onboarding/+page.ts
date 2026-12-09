import { completePreferencesOnboarding, ApiError } from '#lib/api.js';
import { getPreferences } from '#lib/preferences.js';
import { error, redirect } from '@sveltejs/kit';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ fetch, parent }) => {
	await parent();
	const preferences = await getPreferences(fetch).catch((cause) => {
		if (cause instanceof ApiError) error(cause.status, cause.message);
		error(503, '无法加载旅行偏好，请检查网络后刷新。');
	});
	if (!preferences.onboarding_required) {
		await completePreferencesOnboarding();
		redirect(307, '/');
	}
};
