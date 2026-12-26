<script lang="ts">
	import { ArrowUpRight, MapPin, X } from '@lucide/svelte';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import { amapPlaceUrl, type AMap } from './maps.js';
	import WebMap from './WebMap.svelte';
	import { NativeMap, nativeMapAvailable } from '#lib/native/map.js';

	type Place = {
		name: string;
		address: string | null;
		longitude: number | null;
		latitude: number | null;
	};
	let { place }: { place: Place } = $props();
	let mapOpen = $state(false);
	let location = $derived.by(() => {
		const { longitude, latitude, name } = place;
		if (longitude == null || latitude == null) return null;

		return {
			name,
			latitude,
			longitude,
			marker: amapPlaceUrl({ longitude, latitude, name })
		};
	});

	function openMap() {
		if (!location) return;
		if (nativeMapAvailable()) {
			void NativeMap.openPlace({
				name: place.name,
				...(place.address ? { address: place.address } : {}),
				latitude: location.latitude,
				longitude: location.longitude
			});
			return;
		}
		mapOpen = true;
	}

	function configurePlaceMap(sdk: AMap) {
		const snapshot = location;
		if (!snapshot) return { markers: [] };
		const content = document.createElement('span');
		content.className =
			'block size-4 rounded-full border-2 border-card bg-primary shadow ring-4 ring-primary/25';
		return {
			markers: [
				new sdk.Marker({
					position: [snapshot.longitude, snapshot.latitude],
					content,
					title: snapshot.name,
					anchor: 'center'
				})
			]
		};
	}
</script>

{#if location || place.address}
	<section aria-labelledby="location-title" class="flex flex-col gap-3 border-t border-border pt-5">
		<h2 id="location-title" class="font-serif text-xl font-semibold">地理位置</h2>
		<div class="flex flex-wrap items-center justify-between gap-3">
			{#if place.address}
				<p class="min-w-0 flex-1 text-sm leading-relaxed text-muted-foreground">
					{place.address}
				</p>
			{/if}
			{#if location}
				<Button variant="outline" size="sm" onclick={openMap}>
					<MapPin data-icon="inline-start" />查看地图
				</Button>
			{/if}
		</div>
		{#if location}
			<Dialog.Root bind:open={mapOpen}>
				<Dialog.Content
					class="h-dvh max-w-none grid-rows-[auto_minmax(0,1fr)] gap-2 rounded-none bg-background p-0 pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] ring-0 sm:max-w-none"
					showCloseButton={false}
				>
					<Dialog.Header class="flex-row items-center justify-between gap-2 px-4 pt-2 text-left">
						<Dialog.Title class="min-w-0 truncate">{place.name}</Dialog.Title>
						<div class="flex shrink-0 items-center gap-2">
							<Button
								href={location.marker}
								target="_blank"
								rel="noopener noreferrer"
								variant="ghost"
								size="sm"
								class="liquid-glass h-11 rounded-full px-4"
							>
								在高德地图中打开 <ArrowUpRight data-icon="inline-end" />
							</Button>
							<Dialog.Close
								class={buttonVariants({
									variant: 'ghost',
									size: 'icon',
									class: 'liquid-glass size-11 rounded-full'
								})}
								aria-label="关闭地图"
							>
								<X aria-hidden="true" />
							</Dialog.Close>
						</div>
					</Dialog.Header>
					{#if mapOpen}
						<WebMap
							label={`${place.name}的高德地图`}
							options={{
								viewMode: '2D',
								center: [location.longitude, location.latitude],
								zoom: 15
							}}
							configure={configurePlaceMap}
						/>
					{/if}
				</Dialog.Content>
			</Dialog.Root>
		{/if}
	</section>
{/if}
