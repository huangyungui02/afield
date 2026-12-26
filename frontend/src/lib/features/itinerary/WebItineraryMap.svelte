<script lang="ts">
	import { X } from '@lucide/svelte';
	import { tick } from 'svelte';
	import { ApiError, type ItineraryMapData, type SavedDayItinerary } from '#lib/api.js';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import * as Alert from '#lib/components/ui/alert/index.js';
	import { itineraryMarkers, type AMap, type AMapInstance } from '#lib/features/maps/maps.js';
	import WebMap from '#lib/features/maps/WebMap.svelte';
	import Markdown from '#lib/components/Markdown.svelte';
	let {
		itinerary,
		data,
		requestError,
		loadStops
	}: {
		itinerary: SavedDayItinerary;
		data?: ItineraryMapData;
		requestError?: ApiError | Error;
		loadStops: () => Promise<void>;
	} = $props();
	const dialogId = $props.id();
	const placesByIndex = $derived(new Map(data?.stops.map((stop) => [stop.item_index, stop.place])));
	let selection = $state<number>();
	let map: AMapInstance | undefined;
	let setSelectedMarker: ReturnType<typeof itineraryMarkers>['setSelectedStop'] | undefined;
	let stopList = $state<HTMLOListElement>();

	async function selectStop(itemIndex: number) {
		selection = itemIndex;
		setSelectedMarker?.(itemIndex);
		await tick();
		if (selection !== itemIndex) return;
		stopList?.querySelector(`[data-stop="${itemIndex}"]`)?.scrollIntoView({ block: 'nearest' });
	}

	function configureItineraryMap(sdk: AMap, activeMap: AMapInstance) {
		if (!data) return { markers: [] };
		map = activeMap;
		const { markers, setSelectedStop } = itineraryMarkers(sdk, data.stops, selectStop);
		setSelectedMarker = setSelectedStop;
		return {
			markers,
			onComplete: () => {
				activeMap.setFitView(markers, true, [28, 28, 28, 28], 16);
				setSelectedStop(selection);
			},
			cleanup: () => {
				if (map === activeMap) {
					map = undefined;
					setSelectedMarker = undefined;
				}
			}
		};
	}
</script>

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
	{#if data}
		<div
			class="grid min-h-0 flex-1 grid-rows-[minmax(0,min(42dvh,23rem))_minmax(0,1fr)] gap-3 sm:h-[min(28rem,65dvh)] sm:flex-none sm:grid-cols-[minmax(0,1fr)_16rem] sm:grid-rows-1 sm:gap-4"
		>
			<WebMap
				label="高德行程地图"
				class="border-y sm:rounded-lg sm:border"
				options={{ viewMode: '2D' }}
				configure={configureItineraryMap}
			/>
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
</div>
