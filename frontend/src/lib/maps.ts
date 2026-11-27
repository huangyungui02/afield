import type { ItineraryMapPlace, ItineraryMapStop } from '#lib/api.js';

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
}

interface AMap {
	Map: new (container: HTMLElement, options: { viewMode: '2D' }) => ItineraryMapInstance;
	Marker: new (options: {
		position: LngLat;
		content: HTMLElement;
		title: string;
		anchor: 'center';
	}) => Marker;
}

let sdk: Promise<AMap> | undefined;

export function loadMapSdk(key: string, serviceHost: string): Promise<AMap> {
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
): Marker[] {
	const seen = new Set<string>();
	return stops.flatMap(({ place, item_index }, index) => {
		if (!place || seen.has(place.id)) return [];
		seen.add(place.id);
		const content = document.createElement('span');
		content.className =
			'grid size-7 place-items-center rounded-full border-2 border-background bg-primary text-xs font-semibold text-primary-foreground shadow';
		content.textContent = String(index + 1);
		const marker = new sdk.Marker({
			position: [place.longitude, place.latitude],
			content,
			title: place.name,
			anchor: 'center'
		});
		marker.on('click', () => select(item_index));
		return [marker];
	});
}

export function amapPlaceUrl(
	place: Pick<ItineraryMapPlace, 'name' | 'longitude' | 'latitude'>
): string {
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
