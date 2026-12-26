<script lang="ts">
	import { MapPin } from '@lucide/svelte';
	import { onMount } from 'svelte';
	import { api, ApiError, type ItineraryMapData, type SavedDayItinerary } from '#lib/api.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import { nativeMapAvailable } from '#lib/native/map.js';
	import { openNativeItinerary } from './native-itinerary-map.js';
	import WebItineraryMap from './WebItineraryMap.svelte';

	let { conversationId, itinerary }: { conversationId: string; itinerary: SavedDayItinerary } =
		$props();
	let open = $state(false);
	let openingNative = $state(false);
	let nativeTrigger = $state<HTMLButtonElement | null>(null);
	let data = $state.raw<ItineraryMapData>();
	let requestError = $state<ApiError | Error>();
	let request: AbortController | undefined;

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
		{#if open}<WebItineraryMap {itinerary} {data} {requestError} {loadStops} />{/if}
	</Dialog.Content>
</Dialog.Root>
