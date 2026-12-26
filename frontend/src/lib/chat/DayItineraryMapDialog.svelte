<script lang="ts">
	import { MapPin, X } from '@lucide/svelte';
	import { onMount, tick } from 'svelte';
	import {
		api,
		apiUrl,
		ApiError,
		type ItineraryMapData,
		type SavedDayItinerary
	} from '#lib/api.js';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import * as Alert from '#lib/components/ui/alert/index.js';
	import { itineraryMarkers, loadMapSdk, type ItineraryMapInstance } from '#lib/maps.js';
	import { nativeMapAvailable, openNativeItinerary } from '#lib/native-map.js';
	import Markdown from './Markdown.svelte';

	let { conversationId, itinerary }: { conversationId: string; itinerary: SavedDayItinerary } =
		$props();
	const dialogId = $props.id();
	let open = $state(false);
	let openingNative = $state(false);
	let nativeTrigger = $state<HTMLButtonElement | null>(null);
	let data = $state.raw<ItineraryMapData>();
	const placesByIndex = $derived(new Map(data?.stops.map((stop) => [stop.item_index, stop.place])));
	let requestError = $state<ApiError | Error>();
	let selection = $state<number>();
	let mapStatus = $state<'loading' | 'ready' | 'failed'>('loading');
	let mapAttempt = $state(0);
	let map: ItineraryMapInstance | undefined;
	let setSelectedMarker: ReturnType<typeof itineraryMarkers>['setSelectedStop'] | undefined;
	let request: AbortController | undefined;
	let stopList = $state<HTMLOListElement>();

	async function loadStops() {
		request?.abort();
		const controller = new AbortController();
		request = controller;
		requestError = undefined;
		const query = new URLSearchParams({ itinerary_id: itinerary.id });
		try {
			const result = await api<ItineraryMapData>(
				`/conversations/${encodeURIComponent(conversationId)}/itineraries/${itinerary.date}/map?${query}`,
				{ signal: controller.signal }
			);
			if (!controller.signal.aborted) data = result;
		} catch (error) {
			if (!controller.signal.aborted) {
				requestError = error instanceof ApiError ? error : new Error('无法读取行程地点');
			}
		}
	}

	function changeOpen(value: boolean) {
		open = value;
		if (value) {
			void loadStops();
		} else {
			request?.abort();
			data = undefined;
			selection = undefined;
		}
	}

	async function openNativeMap() {
		if (openingNative) return;
		openingNative = true;
		try {
			await loadStops();
			if (request?.signal.aborted) return;
			if (data) {
				const result = await openNativeItinerary(itinerary, data);
				if (request?.signal.aborted) return;
				if (!result?.useWeb) {
					data = undefined;
					return;
				}
			}
			open = true;
		} catch (error) {
			console.warn('原生行程地图打开失败', error);
			if (!request?.signal.aborted) open = true;
		} finally {
			openingNative = false;
		}
	}

	onMount(() => () => request?.abort());

	async function selectStop(itemIndex: number) {
		selection = itemIndex;
		setSelectedMarker?.(itemIndex);
		await tick();
		if (selection !== itemIndex) return;
		stopList?.querySelector(`[data-stop="${itemIndex}"]`)?.scrollIntoView({ block: 'nearest' });
	}

	function mountMap(container: HTMLElement) {
		const snapshot = data;
		if (!snapshot) return;
		const serviceHost = new URL('/_AMapService', new URL(apiUrl(''), location.href)).href;
		let disposed = false;
		let instance: ItineraryMapInstance | undefined;
		mapStatus = 'loading';
		const timer = setTimeout(() => (mapStatus = 'failed'), 15_000);

		void loadMapSdk(serviceHost)
			.then((sdk) => {
				if (disposed) return;
				const activeMap = new sdk.Map(container, { viewMode: '2D' });
				instance = map = activeMap;
				const { markers, setSelectedStop } = itineraryMarkers(sdk, snapshot.stops, selectStop);
				activeMap.on('complete', () => {
					if (disposed) return;
					activeMap.setFitView(markers, true, [28, 28, 28, 28], 16);
					clearTimeout(timer);
					mapStatus = 'ready';
				});
				activeMap.add(markers);
				setSelectedMarker = setSelectedStop;
				setSelectedStop(selection);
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
			if (map === instance) {
				map = undefined;
				setSelectedMarker = undefined;
			}
		};
	}
</script>

<Dialog.Root {open} onOpenChange={changeOpen}>
	{#if nativeMapAvailable()}
		<Button
			bind:ref={nativeTrigger}
			variant="outline"
			size="sm"
			aria-haspopup="dialog"
			disabled={openingNative}
			onclick={openNativeMap}
		>
			<MapPin data-icon="inline-start" />查看地图
		</Button>
	{:else}
		<Dialog.Trigger>
			{#snippet child({ props })}
				<Button {...props} variant="outline" size="sm">
					<MapPin data-icon="inline-start" />查看地图
				</Button>
			{/snippet}
		</Dialog.Trigger>
	{/if}
	<Dialog.Content
		class="max-sm:h-dvh max-sm:max-w-full max-sm:grid-rows-[minmax(0,1fr)] max-sm:rounded-none max-sm:px-0 max-sm:pt-[calc(1rem+env(safe-area-inset-top))] max-sm:pb-[max(0.5rem,env(safe-area-inset-bottom))] max-sm:ring-0 sm:max-h-[90dvh] sm:max-w-4xl"
		showCloseButton={false}
		onCloseAutoFocus={(event) => {
			if (nativeTrigger) {
				event.preventDefault();
				nativeTrigger.focus();
			}
		}}
	>
		<div class="flex min-h-0 flex-col gap-3 sm:gap-4">
			<Dialog.Header class="flex-row items-start justify-between gap-3 text-left max-sm:px-4">
				<div class="flex min-w-0 flex-col gap-1.5">
					<Dialog.Title
						class="text-base leading-snug font-semibold wrap-anywhere max-sm:line-clamp-2 sm:text-lg"
					>
						{itinerary.title}
					</Dialog.Title>
					<Dialog.Description class="order-first text-xs leading-4">
						行程地图 · <time datetime={itinerary.date}>{itinerary.date}</time>
					</Dialog.Description>
				</div>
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
			</Dialog.Header>
			{#if open}
				{#if data}
					<div
						class="grid min-h-0 flex-1 grid-rows-[minmax(0,min(42dvh,23rem))_minmax(0,1fr)] gap-3 sm:h-[min(28rem,65dvh)] sm:flex-none sm:grid-cols-[minmax(0,1fr)_16rem] sm:grid-rows-1 sm:gap-4"
					>
						<div class="relative min-h-0 overflow-hidden border-y bg-muted sm:rounded-lg sm:border">
							{#key mapAttempt}<div
									class="size-full"
									aria-label="高德行程地图"
									{@attach mountMap}
								></div>{/key}
							{#if mapStatus !== 'ready'}
								<div class="absolute inset-0 grid place-items-center bg-muted p-4">
									{#if mapStatus === 'failed'}
										<div class="flex flex-col items-center gap-3" role="status">
											<p>地图加载失败</p>
											<Button variant="outline" size="sm" onclick={() => (mapAttempt += 1)}
												>重试地图</Button
											>
										</div>
									{:else}<p role="status">正在加载地图…</p>{/if}
								</div>
							{/if}
						</div>
						<div class="min-h-0 overflow-y-auto max-sm:px-3">
							<ol bind:this={stopList} aria-label="行程地点" class="flex flex-col gap-2">
								{#each itinerary.items as item, index (item)}
									{@const place = placesByIndex.get(index)}
									{@const selected = selection === index}
									{@const descriptionId = `${dialogId}-stop-${index}`}
									<li
										data-stop={index}
										data-selected={selected || undefined}
										class="group/stop rounded-lg hover:bg-secondary/35 data-selected:bg-secondary/35"
									>
										<Button
											class="h-auto w-full items-start justify-start gap-2.5 bg-transparent! px-2.5 py-2 text-left whitespace-normal"
											variant="ghost"
											aria-current={selected ? 'step' : undefined}
											aria-expanded={item.description ? selected : undefined}
											aria-controls={item.description ? descriptionId : undefined}
											onclick={() => {
												void selectStop(index);
												if (place) map?.setCenter([place.longitude, place.latitude]);
											}}
										>
											<span
												class="grid size-6 shrink-0 place-items-center rounded-full text-xs text-muted-foreground tabular-nums group-data-selected/stop:bg-primary group-data-selected/stop:text-primary-foreground"
												>{index + 1}</span
											>
											<span class="flex min-w-0 flex-col gap-1 pt-0.5">
												<span class="leading-snug wrap-anywhere">{item.title}</span>
												<span class="text-xs text-muted-foreground">
													<span class="whitespace-nowrap">
														<time datetime={item.start_time}>{item.start_time.slice(0, 5)}</time
														>{#if item.end_time}–<time datetime={item.end_time}
																>{item.end_time.slice(0, 5)}</time
															>{/if}
													</span>
													{#if place}· {place.name}{/if}
												</span>
											</span>
										</Button>
										{#if item.description}
											<div
												id={descriptionId}
												hidden={!selected}
												class="mr-3 ml-11 min-w-0 border-t pt-2 pb-3"
											>
												{#if selected}
													<Markdown
														text={item.description}
														class="text-[0.8125rem] leading-relaxed [--tw-prose-body:var(--muted-foreground)] prose-p:my-1.5 prose-li:my-0.5"
													/>
												{/if}
											</div>
										{/if}
									</li>
								{/each}
							</ol>
						</div>
					</div>
				{:else if requestError}
					<div class="flex flex-col gap-3 max-sm:px-4">
						<Alert.Root><Alert.Description>{requestError.message}</Alert.Description></Alert.Root>
						{#if !(requestError instanceof ApiError && requestError.status === 409)}
							<Button variant="outline" class="self-start" onclick={loadStops}>重新读取</Button>
						{/if}
					</div>
				{:else}<p class="max-sm:px-4" role="status">正在读取行程地点…</p>{/if}
			{/if}
		</div>
	</Dialog.Content>
</Dialog.Root>
