import { error } from '@sveltejs/kit';
import { api, ApiError, type PoiDetail } from '#lib/api.js';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ params, fetch }) => {
	const { id, itemId } = params;
	try {
		const poi = await api<PoiDetail>(
			`/conversations/${encodeURIComponent(id)}/pois/${encodeURIComponent(itemId)}`,
			undefined,
			fetch
		);
		return { conversationId: id, poi };
	} catch (cause) {
		if (cause instanceof ApiError) error(cause.status, cause.message);
		throw cause;
	}
};
