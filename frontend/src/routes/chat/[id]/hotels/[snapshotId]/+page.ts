import { error } from '@sveltejs/kit';
import { api, ApiError, type SavedHotel } from '#lib/api.js';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ params, fetch }) => {
	const { id, snapshotId } = params;
	try {
		const hotel = await api<SavedHotel>(
			`/conversations/${encodeURIComponent(id)}/hotels/${encodeURIComponent(snapshotId)}`,
			undefined,
			fetch
		);
		return { conversationId: id, hotel };
	} catch (cause) {
		if (cause instanceof ApiError) error(cause.status, cause.message);
		throw cause;
	}
};
