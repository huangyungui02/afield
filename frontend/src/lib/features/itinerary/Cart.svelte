<script lang="ts">
	import { iosPluginAvailable } from '#lib/native/platform.js';
	import { MediaQuery } from 'svelte/reactivity';
	import { onMount } from 'svelte';
	import { NativeNavigation } from '@capgo/capacitor-native-navigation';
	import { ListChecks } from '@lucide/svelte';
	import { ToggleGroup } from 'bits-ui';
	import { api, type SelectionMap } from '#lib/api.js';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.js';
	import * as Sheet from '#lib/components/ui/sheet/index.js';
	import NativeSheetControls from './NativeSheetControls.svelte';
	import HotelCards, { type HotelCard } from '#lib/features/recommendations/HotelCards.svelte';
	import ProductCard, {
		type ProductCard as ProductCardData
	} from '#lib/features/recommendations/ProductCard.svelte';
	import type { RecommendationSelections } from '#lib/features/recommendations/selections.svelte.js';
	import TransportCards, {
		type TransportCards as TransportCard
	} from '#lib/features/recommendations/TransportCards.svelte';

	type Group =
		| {
				tool_call_id: string;
				adopted_item_ids: string[];
				kind: 'train' | 'flight';
				card: TransportCard;
		  }
		| { tool_call_id: string; adopted_item_ids: string[]; kind: 'hotel'; card: HotelCard }
		| { tool_call_id: string; kind: 'product'; card: ProductCardData };
	const categories = [
		['transport', '交通'],
		['lodging', '住宿'],
		['other', '其他']
	] as const;
	type Cart = Record<(typeof categories)[number][0], Group[]>;
	const filters = [['all', '全部'], ...categories] as const;

	let {
		conversationId,
		recommendationVersion,
		selections
	}: {
		conversationId: string;
		recommendationVersion: string;
		selections: RecommendationSelections;
	} = $props();
	const desktop = new MediaQuery('(min-width: 768px)');
	let open = $state(false);
	let nativeSheet = $derived(!desktop.current && iosPluginAvailable('NativeSheet'));
	onMount(() => {
		if (!iosPluginAvailable('NativeNavigation')) return;
		const listener = NativeNavigation.addListener('navbarItemTap', ({ id }) => {
			if (id === 'travel-cart') open = true;
		});
		void listener.catch((cause) => console.warn('原生行程清单按钮初始化失败', cause));
		return () => {
			void listener.then(
				(handle) => handle.remove(),
				() => {}
			);
		};
	});
	let cart = $state<Cart>();
	let loadFailed = $state(false);
	let refresh = $state(0);
	let filter = $state<string>('all');
	let list: HTMLDivElement;
	let cartPath = $derived(`/conversations/${encodeURIComponent(conversationId)}`);
	let visibleCategories = $derived(
		categories.filter(([key]) => filter === 'all' || filter === key)
	);
	let empty = $derived(cart && visibleCategories.every(([key]) => !cart?.[key].length));

	function selectFilter(value: string) {
		if (!value) return;
		filter = value;
		list.scrollTop = 0;
	}

	function loadCart() {
		if (!open) return;
		// React to completed recommendation tools and discard any superseded load.
		void recommendationVersion;
		const revision = refresh;
		const abort = new AbortController();
		void api<Cart>(`${cartPath}/cart`, { signal: abort.signal }).then(
			(data) => {
				if (abort.signal.aborted || revision !== refresh) return;
				cart = data;
				const snapshot: SelectionMap = {};
				for (const [key] of categories) {
					for (const group of data[key]) {
						if (group.kind !== 'product') {
							snapshot[group.tool_call_id] = group.adopted_item_ids;
						}
					}
				}
				selections.applySnapshot(snapshot);
				loadFailed = false;
			},
			() => {
				if (!abort.signal.aborted) loadFailed = true;
			}
		);
		return () => abort.abort();
	}
</script>

<Sheet.Root bind:open>
	<Sheet.Trigger
		data-web-navigation
		class={buttonVariants({
			variant: 'ghost',
			size: 'icon',
			class: 'liquid-glass absolute top-4 right-4 z-10 size-11 rounded-full'
		})}
		aria-label="打开行程清单"
	>
		<ListChecks />
	</Sheet.Trigger>
	<Sheet.Content
		side={desktop.current ? 'right' : 'bottom'}
		showCloseButton={!nativeSheet}
		class={[
			'gap-3 rounded-t-2xl pb-[env(safe-area-inset-bottom)] md:max-h-none md:w-full md:rounded-none md:pt-[env(safe-area-inset-top)] md:data-[side=right]:max-w-xl',
			nativeSheet
				? 'max-h-[calc(100dvh-env(safe-area-inset-top)-12px)] gap-0 rounded-t-3xl border-t-0 transition-[height] duration-200 data-[side=bottom]:h-[55dvh] motion-reduce:transition-none'
				: 'max-h-[85dvh]'
		]}
	>
		{#if nativeSheet}
			<NativeSheetControls {open} onclose={() => (open = false)} />
		{/if}
		<Sheet.Header class={nativeSheet ? 'pt-0 pr-16 pb-3' : 'pr-12 pb-0'}>
			<Sheet.Title>行程清单</Sheet.Title>
			<Sheet.Description class="sr-only">本次旅行的推荐与行程选择</Sheet.Description>
		</Sheet.Header>
		<ToggleGroup.Root
			type="single"
			bind:value={() => filter, selectFilter}
			aria-label="行程分类"
			class="flex flex-wrap gap-1 px-4"
		>
			{#snippet child({ props })}
				<div {...props} role="radiogroup">
					{#each filters as [key, label] (key)}
						<ToggleGroup.Item
							value={key}
							class={buttonVariants({
								variant: filter === key ? 'secondary' : 'ghost',
								size: 'lg',
								class: 'rounded-full px-4'
							})}>{label}</ToggleGroup.Item
						>
					{/each}
				</div>
			{/snippet}
		</ToggleGroup.Root>
		<div
			{@attach (element) => {
				list = element;
			}}
			{@attach loadCart}
			class="flex min-h-0 flex-col gap-6 overflow-y-auto overscroll-contain px-4 py-1 pb-4"
		>
			{#if loadFailed}
				<p class="text-muted-foreground" role="status">
					未能加载行程清单。<Button variant="link" onclick={() => (refresh += 1)}>重试</Button>
				</p>
			{:else if !cart}
				<p class="text-muted-foreground" role="status">正在加载…</p>
			{:else if empty}
				<p class="text-muted-foreground">
					{filter === 'all' ? '行程清单暂无推荐。' : '该分类暂无推荐。'}
				</p>
			{/if}
			{#each visibleCategories as [key, label] (key)}
				{@const groups = cart?.[key]}
				{#if groups?.length}
					<section aria-label={label} class="flex flex-col gap-3">
						{#if filter === 'all'}<h2 class="text-sm font-semibold text-muted-foreground">
								{label}
							</h2>{/if}
						<div class="grid gap-4">
							{#each groups as group (group.tool_call_id)}
								<div class="min-w-0 [&>section]:my-0">
									{#if group.kind === 'hotel'}
										<HotelCards
											hotels={group.card}
											{conversationId}
											toolCallId={group.tool_call_id}
											{selections}
										/>
									{:else if group.kind === 'product'}
										<ProductCard products={group.card} />
									{:else}
										<TransportCards
											name={group.kind === 'train' ? 'display_trains' : 'display_flights'}
											transport={group.card}
											toolCallId={group.tool_call_id}
											{selections}
										/>
									{/if}
								</div>
							{/each}
						</div>
					</section>
				{/if}
			{/each}
		</div>
	</Sheet.Content>
</Sheet.Root>
