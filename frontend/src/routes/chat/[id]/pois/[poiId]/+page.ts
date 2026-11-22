import { error } from '@sveltejs/kit';
import { api, ApiError, type SavedPoi } from '#lib/api.js';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ params, fetch }) => {
	const { id, poiId } = params;
	try {
		const poi = await api<SavedPoi>(
			`/conversations/${encodeURIComponent(id)}/pois/${encodeURIComponent(poiId)}`,
			undefined,
			fetch
		);
		return { conversationId: id, poi };
	} catch (cause) {
		if (cause instanceof ApiError) error(cause.status, cause.message);
		throw cause;
	}
};
