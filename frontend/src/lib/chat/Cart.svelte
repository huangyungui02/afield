<script lang="ts">
	import { MediaQuery, SvelteSet } from 'svelte/reactivity';
	import { Circle, CircleCheck, ListChecks } from '@lucide/svelte';
	import { ToggleGroup } from 'bits-ui';
	import { api } from '#lib/api.js';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.js';
	import * as Sheet from '#lib/components/ui/sheet/index.js';
	import HotelCards, { type HotelCard } from './HotelCards.svelte';
	import ProductCard, { type ProductCard as ProductCardData } from './ProductCard.svelte';
	import TransportCards, { type TransportCards as TransportCard } from './TransportCards.svelte';

	type Adoption = { adopted_item_ids: string[] };
	type Group = { tool_call_id: string } & Adoption &
		(
			| { kind: 'train' | 'flight'; card: TransportCard }
			| { kind: 'hotel'; card: HotelCard }
			| { kind: 'product'; card: ProductCardData }
		);
	const categories = [
		['transport', '交通'],
		['lodging', '住宿'],
		['other', '其他']
	] as const;
	type Cart = Record<(typeof categories)[number][0], Group[]>;
	const filters = [['all', '全部'], ...categories] as const;

	let {
		conversationId,
		recommendationVersion
	}: { conversationId: string; recommendationVersion: string } = $props();
	const desktop = new MediaQuery('(min-width: 768px)');
	let open = $state(false);
	let cart = $state<Cart>();
	let loadFailed = $state(false);
	let refresh = $state(0);
	let filter = $state<string>('all');
	let list: HTMLDivElement;
	const pending = new SvelteSet<string>();
	const saveFailed = new SvelteSet<string>();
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
				loadFailed = false;
			},
			() => {
				if (!abort.signal.aborted) loadFailed = true;
			}
		);
		return () => abort.abort();
	}

	async function adopt(group: Group, itemId: string, adopted: boolean) {
		const callId = group.tool_call_id;
		if (pending.has(callId)) return;
		pending.add(callId);
		saveFailed.delete(callId);
		try {
			const result = await api<Adoption>(
				`${cartPath}/recommendations/${encodeURIComponent(callId)}/items/${encodeURIComponent(itemId)}/adoption`,
				{
					method: 'PUT',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify({ adopted })
				}
			);
			const current = categories
				.flatMap(([key]) => cart?.[key] ?? [])
				.find((entry) => entry.tool_call_id === callId);
			if (current) current.adopted_item_ids = result.adopted_item_ids;
			refresh += 1;
		} catch {
			saveFailed.add(callId);
		} finally {
			pending.delete(callId);
		}
	}
</script>

<Sheet.Root bind:open>
	<Sheet.Trigger
		class={buttonVariants({
			variant: 'ghost',
			size: 'icon',
			class: 'liquid-glass absolute top-4 right-4 z-10 size-11 rounded-full'
		})}
		aria-label="打开候选清单"
	>
		<ListChecks />
	</Sheet.Trigger>
	<Sheet.Content
		side={desktop.current ? 'right' : 'bottom'}
		class="max-h-[85dvh] gap-3 rounded-t-2xl pb-[env(safe-area-inset-bottom)] md:max-h-none md:w-full md:rounded-none md:pt-[env(safe-area-inset-top)] md:data-[side=right]:max-w-xl"
	>
		<Sheet.Header class="pr-12 pb-0">
			<Sheet.Title>候选清单</Sheet.Title>
			<Sheet.Description class="sr-only">本次旅行的推荐候选</Sheet.Description>
		</Sheet.Header>
		<ToggleGroup.Root
			type="single"
			bind:value={() => filter, selectFilter}
			aria-label="候选分类"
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
					未能加载候选清单。<Button variant="link" onclick={() => (refresh += 1)}>重试</Button>
				</p>
			{:else if !cart}
				<p class="text-muted-foreground" role="status">正在加载…</p>
			{:else if empty}
				<p class="text-muted-foreground">
					{filter === 'all' ? '候选清单暂无推荐。' : '该分类暂无推荐。'}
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
								{#snippet action(itemId: string, name: string)}
									{@const selected = group.adopted_item_ids.includes(itemId)}
									<Button
										variant="ghost"
										size="icon"
										class="relative start-2 size-11 rounded-full text-muted-foreground aria-pressed:text-primary"
										aria-label={`采用 ${name}`}
										aria-pressed={selected}
										aria-disabled={pending.has(group.tool_call_id) || undefined}
										onclick={() => adopt(group, itemId, !selected)}
									>
										{#if selected}<CircleCheck aria-hidden="true" />{:else}<Circle
												aria-hidden="true"
											/>{/if}
									</Button>
								{/snippet}
								<div class="min-w-0 [&>section]:my-0">
									{#if group.kind === 'hotel'}
										<HotelCards hotels={group.card} {conversationId} {action} />
									{:else if group.kind === 'product'}
										<ProductCard products={group.card} {action} />
									{:else}
										<TransportCards
											name={group.kind === 'train' ? 'display_trains' : 'display_flights'}
											transport={group.card}
											{action}
										/>
									{/if}
									{#if saveFailed.has(group.tool_call_id)}
										<p role="alert" class="mt-2 text-xs text-destructive">未能保存，请重试</p>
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
