<script lang="ts" module>
	type HotelItem = {
		item_id: string;
		name: string;
		reason: string;
		image_url: string | null;
		purchase_url: string | null;
		price: string | null;
	};
	export type HotelCard = {
		destination: string;
		check_in: string;
		check_out: string;
		recommendations: HotelItem[];
	};
</script>

<script lang="ts">
	import { BedDouble, ImageOff } from '@lucide/svelte';
	import { resolve } from '$app/paths';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Card from '#lib/components/ui/card/index.js';
	import RecommendationFooter from './RecommendationFooter.svelte';
	import type { RecommendationSelections } from './selections.svelte.js';

	let {
		hotels,
		conversationId,
		toolCallId,
		selections
	}: {
		hotels: HotelCard;
		conversationId: string;
		toolCallId?: string;
		selections?: RecommendationSelections;
	} = $props();
	let failedImages = $state<Record<string, boolean>>({});
	let interactive = $derived(Boolean(toolCallId && selections));
	let lockedItemId = $derived(
		toolCallId && selections ? selections.activeItemId(toolCallId) : undefined
	);
	let focusedItemId = $state<string | undefined>(undefined);
	let targetItemId = $derived.by(() => {
		const candidate = lockedItemId ?? focusedItemId;
		return candidate && hotels.recommendations.some((item) => item.item_id === candidate)
			? candidate
			: undefined;
	});
	let targetSelected = $derived(
		Boolean(
			toolCallId && selections && targetItemId && selections.isSelected(toolCallId, targetItemId)
		)
	);
	let targetItem = $derived(hotels.recommendations.find((entry) => entry.item_id === targetItemId));
	let targetPurchaseUrl = $derived(
		targetItem?.purchase_url?.startsWith('https://') ||
			targetItem?.purchase_url?.startsWith('http://')
			? targetItem.purchase_url
			: undefined
	);
	let detailHref = $derived(
		targetItemId
			? resolve('/chat/[id]/hotels/[itemId]', { id: conversationId, itemId: targetItemId })
			: undefined
	);
	let busy = $derived(Boolean(toolCallId && selections?.isPending(toolCallId)));
	let error = $derived(toolCallId && selections ? selections.errorOf(toolCallId) : undefined);

	function toggleItem(itemId: string) {
		if (!interactive || lockedItemId) return;
		focusedItemId = focusedItemId === itemId ? undefined : itemId;
	}

	async function applySelection(next: boolean) {
		if (!toolCallId || !selections || !targetItemId) return;
		const ok = await selections.setAdopted(toolCallId, targetItemId, next);
		if (ok && !next) focusedItemId = undefined;
	}
</script>

<section aria-label={`推荐住宿 ${hotels.destination}`} class="@container my-2 min-w-0">
	<Card.Root size="sm" class="gap-0 py-0">
		<Card.Header
			class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-border/70 bg-muted/20 px-3 pt-(--card-spacing) [--card-spacing:--spacing(3)] @lg:px-4"
		>
			<h3 class="flex min-w-0 items-center gap-2 text-sm font-semibold">
				<BedDouble aria-hidden="true" class="size-4 shrink-0 text-primary" />
				<span>{hotels.destination}</span>
			</h3>
			<div
				class="flex flex-wrap items-center gap-x-3 text-[13px] text-muted-foreground tabular-nums"
			>
				<span>入住 <time datetime={hotels.check_in}>{hotels.check_in}</time></span>
				<span>退房 <time datetime={hotels.check_out}>{hotels.check_out}</time></span>
			</div>
		</Card.Header>
		<Card.Content class="px-0">
			<ul role="list" class="divide-y divide-border/70">
				{#each hotels.recommendations as item (item.item_id)}
					{@const isTarget = interactive && targetItemId === item.item_id}
					{@const isLockedOut = Boolean(
						interactive && lockedItemId && lockedItemId !== item.item_id
					)}
					<li class={['transition-opacity', isLockedOut && 'opacity-70']}>
						{#snippet row()}
							<div class="flex min-w-0 flex-1 items-center gap-3">
								<div
									class="relative grid aspect-4/3 w-22 shrink-0 place-items-center overflow-hidden rounded-md bg-muted @lg:w-28"
								>
									{#if item.image_url && !failedImages[item.image_url]}
										<img
											src={item.image_url}
											alt=""
											class="absolute inset-0 size-full object-cover"
											loading="lazy"
											referrerpolicy="no-referrer"
											onerror={() => {
												if (item.image_url) failedImages[item.image_url] = true;
											}}
										/>
									{:else}
										<ImageOff aria-hidden="true" class="size-4 text-muted-foreground" />
									{/if}
								</div>
								<div class="flex min-w-0 flex-1 flex-col gap-0.5">
									<p class="text-sm leading-snug font-semibold wrap-anywhere">
										{item.name}
									</p>
									<p class="line-clamp-2 text-xs leading-relaxed text-muted-foreground">
										{item.reason}
									</p>
								</div>
							</div>
							{#if item.price || item.purchase_url}
								<div class="flex max-w-28 shrink-0 flex-col items-end gap-0.5 text-right">
									{#if item.price}
										<p class="text-sm font-medium wrap-anywhere text-primary tabular-nums">
											{item.price}
										</p>
									{/if}
									{#if item.purchase_url}
										<Button
											href={item.purchase_url}
											target="_blank"
											rel="noopener noreferrer"
											variant="link"
											size="sm"
											class="h-auto px-0 py-0.5 text-[11px] text-muted-foreground underline decoration-border underline-offset-2 hover:text-primary hover:decoration-primary"
											onclick={(event) => event.stopPropagation()}
										>
											点击预订
										</Button>
									{/if}
								</div>
							{/if}
						{/snippet}
						{#if interactive}
							<div
								role="button"
								tabindex={isLockedOut ? -1 : 0}
								aria-label={`选择 ${item.name}`}
								aria-pressed={isTarget}
								aria-disabled={isLockedOut || undefined}
								onclick={() => toggleItem(item.item_id)}
								onkeydown={(event) => {
									if (isLockedOut) return;
									if (event.key === 'Enter' || event.key === ' ') {
										event.preventDefault();
										toggleItem(item.item_id);
									}
								}}
								class={[
									'm-1 flex items-center gap-2 rounded-lg border-[1.5px] px-2 py-1.5 transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring @lg:mx-1.5 @lg:px-2.5',
									isTarget
										? targetSelected
											? 'border-solid border-primary/90'
											: 'border-dashed border-primary/90'
										: 'border-transparent',
									isLockedOut ? 'cursor-not-allowed' : 'cursor-pointer hover:bg-muted/35'
								]}
							>
								{@render row()}
							</div>
						{:else}
							<div class="flex items-center gap-2 px-3 py-2.5 @lg:px-4">
								{@render row()}
							</div>
						{/if}
					</li>
				{/each}
			</ul>
		</Card.Content>
		{#if interactive}
			<RecommendationFooter
				selected={targetSelected}
				hasTarget={Boolean(targetItemId)}
				purchaseUrl={targetPurchaseUrl}
				{busy}
				{error}
				showDetail={true}
				{detailHref}
				ontoggle={applySelection}
			/>
		{/if}
	</Card.Root>
</section>
