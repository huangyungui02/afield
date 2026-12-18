<script lang="ts">
	import { Capacitor, registerPlugin } from '@capacitor/core';
	import { ArrowUpRight, MapPin, X } from '@lucide/svelte';
	import { apiUrl } from '#lib/api.js';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import { amapPlaceUrl, loadMapSdk, type ItineraryMapInstance } from '#lib/maps.js';

	interface NativeMapPlugin {
		openPlace(options: {
			name: string;
			address?: string;
			latitude: number;
			longitude: number;
		}): Promise<void>;
	}

	const NativeMap = registerPlugin<NativeMapPlugin>('NativeMap');

	type Place = {
		name: string;
		address: string | null;
		longitude: number | null;
		latitude: number | null;
	};
	let { place }: { place: Place } = $props();
	let mapOpen = $state(false);
	let mapStatus = $state<'loading' | 'ready' | 'failed'>('loading');
	let mapAttempt = $state(0);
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
		if (Capacitor.getPlatform() === 'ios' && Capacitor.isPluginAvailable('NativeMap')) {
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

	function mountMap(container: HTMLElement) {
		const snapshot = location;
		if (!snapshot) return;
		const serviceHost = new URL('/_AMapService', new URL(apiUrl(''), window.location.href)).href;
		let disposed = false;
		let instance: ItineraryMapInstance | undefined;
		mapStatus = 'loading';
		const timer = setTimeout(() => (mapStatus = 'failed'), 15_000);

		void loadMapSdk(serviceHost)
			.then((sdk) => {
				if (disposed) return;
				const position: [number, number] = [snapshot.longitude, snapshot.latitude];
				const activeMap = new sdk.Map(container, {
					viewMode: '2D',
					center: position,
					zoom: 15
				});
				instance = activeMap;
				const content = document.createElement('span');
				content.className =
					'block size-4 rounded-full border-2 border-card bg-primary shadow ring-4 ring-primary/25';
				const marker = new sdk.Marker({
					position,
					content,
					title: snapshot.name,
					anchor: 'center'
				});
				activeMap.on('complete', () => {
					if (disposed) return;
					clearTimeout(timer);
					mapStatus = 'ready';
				});
				activeMap.add([marker]);
			})
			.catch(() => {
				if (disposed) return;
				clearTimeout(timer);
				mapStatus = 'failed';
			});

		return () => {
			disposed = true;
			clearTimeout(timer);
			instance?.destroy();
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
						<div class="relative min-h-0 overflow-hidden bg-muted">
							{#key mapAttempt}
								<div
									class="size-full"
									aria-label={`${place.name}的高德地图`}
									{@attach mountMap}
								></div>
							{/key}
							{#if mapStatus !== 'ready'}
								<div class="absolute inset-0 grid place-items-center bg-muted p-4">
									{#if mapStatus === 'failed'}
										<div class="flex flex-col items-center gap-3" role="status">
											<p>地图加载失败</p>
											<Button variant="outline" size="sm" onclick={() => (mapAttempt += 1)}>
												重试地图
											</Button>
										</div>
									{:else}
										<p role="status">正在加载地图…</p>
									{/if}
								</div>
							{/if}
						</div>
					{/if}
				</Dialog.Content>
			</Dialog.Root>
		{/if}
	</section>
{/if}
