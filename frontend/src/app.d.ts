import type { HotelDetail, PoiDetail } from '#lib/api.js';

declare global {
	namespace App {
		interface PageState {
			prompt?: string;
			chatDetail?: { conversationId: string } & ({ poi: PoiDetail } | { hotel: HotelDetail });
		}
	}
}
export {};
