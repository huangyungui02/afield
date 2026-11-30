<script lang="ts" module>
	type HotelItem = {
		item_id: string;
		name: string;
		reason: string;
		image_url: string | null;
		purchase_url: string | null;
		price: string | null;
		rating: number | null;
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

	let { hotels, conversationId }: { hotels: HotelCard; conversationId: string } = $props();
	let failedImages = $state<Record<string, boolean>>({});
	const scoreFormat = new Intl.NumberFormat('zh-CN', {
		minimumFractionDigits: 1,
		maximumFractionDigits: 2
	});
</script>

<section aria-label={`推荐住宿 ${hotels.destination}`} class="@container my-2 min-w-0">
	<Card.Root size="sm" class="gap-0 py-0">
		<Card.Header
			class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-border/70 bg-muted/20 px-3 py-2 @lg:px-4"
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
				{#each hotels.recommendations as item (item)}
					<li class="flex items-center gap-2 px-3 py-2.5 @lg:px-4">
						<a
							href={resolve('/chat/[id]/hotels/[itemId]', {
								id: conversationId,
								itemId: item.item_id
							})}
							aria-label={`查看${item.name}详情`}
							class="group flex min-w-0 flex-1 items-center gap-3 rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
						>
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
								<p class="text-sm leading-snug font-semibold wrap-anywhere group-hover:underline">
									{item.name}
								</p>
								{#if item.rating != null}
									<p class="text-xs font-medium text-primary tabular-nums">
										评分 {scoreFormat.format(item.rating)}
									</p>
								{/if}
								<p class="line-clamp-2 text-xs leading-relaxed text-muted-foreground">
									{item.reason}
								</p>
							</div>
						</a>
						{#if item.price || item.purchase_url}
							<div class="flex max-w-28 shrink-0 flex-col items-end text-right">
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
										class="px-0 text-xs underline"
									>
										点击预订
									</Button>
								{/if}
							</div>
						{/if}
					</li>
				{/each}
			</ul>
		</Card.Content>
	</Card.Root>
</section>
