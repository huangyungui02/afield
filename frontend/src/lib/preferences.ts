import { api } from '#lib/api.js';

export interface TravelPreferences {
	content: string;
	onboarding_required: boolean;
	updated_at: string | null;
}

export type PreferenceAnswers = Partial<
	Record<'city' | 'transport' | 'accommodation' | 'interests' | 'budget', string>
>;

export function getPreferences(request?: typeof fetch) {
	return api<TravelPreferences>('/me/preferences', undefined, request);
}

export function savePreferences(
	update: { answers: PreferenceAnswers } | Pick<TravelPreferences, 'content' | 'updated_at'>
) {
	return api<TravelPreferences>('/me/preferences', {
		method: 'PATCH',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(update)
	});
}
