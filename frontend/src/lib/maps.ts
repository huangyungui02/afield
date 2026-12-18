import type { MapStop, ItineraryMapStop } from '#lib/api.js';

type LngLat = [number, number];

export interface ItineraryMapInstance {
	add(markers: Marker[]): void;
	setFitView(markers: Marker[], immediately: boolean, padding: number[], maxZoom: number): void;
	setCenter(position: LngLat): void;
	on(event: 'complete', listener: () => void): void;
	destroy(): void;
}

interface Marker {
	on(event: 'click', listener: () => void): void;
	setTop(isTop: boolean): void;
}

interface ItineraryMarker {
	marker: Marker;
	content: HTMLElement;
	firstIndex: number;
}

interface AMap {
	Map: new (
		container: HTMLElement,
		options: { viewMode: '2D'; center?: LngLat; zoom?: number }
	) => ItineraryMapInstance;
	Marker: new (options: {
		position: LngLat;
		content: HTMLElement;
		title: string;
		anchor: 'center';
	}) => Marker;
}

let sdk: Promise<AMap> | undefined;

export function loadMapSdk(serviceHost: string): Promise<AMap> {
	const key = import.meta.env.VITE_AMAP_JSAPI_KEY;
	if (!key) return Promise.reject(new Error('未配置高德 JS API Key'));
	const config = window as Window & { _AMapSecurityConfig?: { serviceHost: string } };
	config._AMapSecurityConfig = { serviceHost };
	sdk ??= import('@amap/amap-jsapi-loader')
		.then(async ({ default: loader }) => {
			try {
				return (await loader.load({ key, version: '2.0' })) as AMap;
			} catch (error) {
				// The official loader stays in a failed state until reset.
				(loader as typeof loader & { reset(): void }).reset();
				throw error;
			}
		})
		.catch((error) => {
			sdk = undefined;
			throw error;
		});
	return sdk;
}

export function itineraryMarkers(
	sdk: AMap,
	stops: ItineraryMapStop[],
	select: (itemIndex: number) => void
) {
	const markersByPlace = new Map<string, ItineraryMarker>();
	const markersByStop = new Map<number, ItineraryMarker>();
	let selectedIndex: number | undefined;
	for (const { place, item_index } of stops) {
		const sharedMarker = markersByPlace.get(place.amap_place_id);
		if (sharedMarker) {
			markersByStop.set(item_index, sharedMarker);
			continue;
		}
		const content = document.createElement('span');
		content.className =
			'grid size-7 place-items-center rounded-full border-2 border-primary/55 bg-card text-xs font-semibold text-primary shadow data-selected:border-card data-selected:bg-primary data-selected:text-primary-foreground';
		content.textContent = String(item_index + 1);
		const marker = new sdk.Marker({
			position: [place.longitude, place.latitude],
			content,
			title: place.name,
			anchor: 'center'
		});
		const stop = { marker, content, firstIndex: item_index };
		marker.on('click', () => {
			select(
				selectedIndex !== undefined && markersByStop.get(selectedIndex) === stop
					? selectedIndex
					: stop.firstIndex
			);
		});
		markersByPlace.set(place.amap_place_id, stop);
		markersByStop.set(item_index, stop);
	}

	return {
		markers: [...markersByPlace.values()].map(({ marker }) => marker),
		setSelectedStop(itemIndex: number | undefined) {
			if (itemIndex === selectedIndex) return;
			const previous = selectedIndex === undefined ? undefined : markersByStop.get(selectedIndex);
			const next = itemIndex === undefined ? undefined : markersByStop.get(itemIndex);
			selectedIndex = itemIndex;

			if (previous && previous !== next) {
				previous.marker.setTop(false);
				delete previous.content.dataset.selected;
				previous.content.textContent = String(previous.firstIndex + 1);
			}
			if (next && itemIndex !== undefined) {
				next.content.dataset.selected = '';
				next.content.textContent = String(itemIndex + 1);
				if (next !== previous) next.marker.setTop(true);
			}
		}
	};
}

export function amapPlaceUrl(place: Pick<MapStop, 'name' | 'longitude' | 'latitude'>): string {
	const url = new URL('https://uri.amap.com/marker');
	url.search = new URLSearchParams({
		position: `${place.longitude},${place.latitude}`,
		name: place.name,
		coordinate: 'gaode',
		src: 'afield',
		callnative: '1'
	}).toString();
	return url.href;
}
