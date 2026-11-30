import { error } from '@sveltejs/kit';
import { api, ApiError, type HotelDetail } from '#lib/api.js';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ params, fetch }) => {
	const { id, itemId } = params;
	try {
		const hotel = await api<HotelDetail>(
			`/conversations/${encodeURIComponent(id)}/hotels/${encodeURIComponent(itemId)}`,
			undefined,
			fetch
		);
		return { conversationId: id, hotel };
	} catch (cause) {
		if (cause instanceof ApiError) error(cause.status, cause.message);
		throw cause;
	}
};
