import type { ItineraryMapData, SavedDayItinerary } from '#lib/api.js';
import { NativeMap } from '#lib/native/map.js';

export function openNativeItinerary(itinerary: SavedDayItinerary, data: ItineraryMapData) {
	const places = new Map(data.stops.map(({ item_index, place }) => [item_index, place]));
	return NativeMap.openItinerary({
		title: itinerary.title,
		date: itinerary.date,
		items: itinerary.items.map((item, index) => {
			const place = places.get(index);
			return {
				title: item.title,
				time: `${item.start_time.slice(0, 5)}${item.end_time ? `–${item.end_time.slice(0, 5)}` : ''}`,
				description: item.description,
				...(place && {
					place: {
						id: place.amap_place_id,
						name: place.name,
						latitude: place.latitude,
						longitude: place.longitude
					}
				})
			};
		})
	});
}
