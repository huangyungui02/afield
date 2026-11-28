import type { SavedHotel, SavedPoi } from '#lib/api.js';

declare global {
	namespace App {
		interface PageState {
			prompt?: string;
			chatDetail?: { conversationId: string } & ({ poi: SavedPoi } | { hotel: SavedHotel });
		}
	}
}
export {};
