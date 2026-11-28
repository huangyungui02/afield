<script lang="ts" module>
	import type { HotelStay } from '#lib/api.js';

	type HotelOption = {
		snapshot_id: string;
		name: string;
		reason: string;
		image_url: string | null;
		purchase_url: string | null;
		price: string | null;
		rating: number | null;
	};
	type LegacyHotel = Omit<HotelOption, 'snapshot_id' | 'reason' | 'rating'> & {
		hotel_id: string;
		description: string;
	};
	export type HotelCards = (HotelStay & { options: HotelOption[] }) | LegacyHotel[];
</script>

<script lang="ts">
	import { BedDouble, ImageOff } from '@lucide/svelte';
	import { resolve } from '$app/paths';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Card from '#lib/components/ui/card/index.js';

	let { hotels, conversationId }: { hotels: HotelCards; conversationId: string } = $props();
	let stay = $derived(Array.isArray(hotels) ? null : hotels);
	let options = $derived(
		Array.isArray(hotels)
			? hotels.map((hotel) => ({
					...hotel,
					snapshot_id: hotel.hotel_id,
					reason: hotel.description,
					rating: null
				}))
			: hotels.options
	);
	let failedImages = $state<Record<string, boolean>>({});
	const scoreFormat = new Intl.NumberFormat('zh-CN', {
		minimumFractionDigits: 1,
		maximumFractionDigits: 2
	});
</script>

<section
	aria-label={stay ? `推荐住宿 ${stay.destination}` : '推荐住宿'}
	class="@container my-2 min-w-0"
>
	<Card.Root size="sm" class="gap-0 py-0">
		<Card.Header
			class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-border/70 bg-muted/20 px-3 py-2 @lg:px-4"
		>
			<h3 class="flex min-w-0 items-center gap-2 text-sm font-semibold">
				<BedDouble aria-hidden="true" class="size-4 shrink-0 text-primary" />
				<span>{stay?.destination ?? '住宿'}</span>
			</h3>
			{#if stay}
				<div
					class="flex flex-wrap items-center gap-x-3 text-[13px] text-muted-foreground tabular-nums"
				>
					<span>入住 <time datetime={stay.check_in}>{stay.check_in}</time></span>
					<span>退房 <time datetime={stay.check_out}>{stay.check_out}</time></span>
				</div>
			{/if}
		</Card.Header>
		<Card.Content class="px-0">
			<ul role="list" class="divide-y divide-border/70">
				{#each options as option (option)}
					<li class="flex items-center gap-2 px-3 py-2.5 @lg:px-4">
						<a
							data-chat-detail
							href={resolve('/chat/[id]/hotels/[snapshotId]', {
								id: conversationId,
								snapshotId: option.snapshot_id
							})}
							aria-label={`查看${option.name}详情`}
							class="group flex min-w-0 flex-1 items-center gap-3 rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
						>
							<div
								class="relative grid aspect-4/3 w-22 shrink-0 place-items-center overflow-hidden rounded-md bg-muted @lg:w-28"
							>
								{#if option.image_url && !failedImages[option.image_url]}
									<img
										src={option.image_url}
										alt=""
										class="absolute inset-0 size-full object-cover"
										loading="lazy"
										referrerpolicy="no-referrer"
										onerror={() => {
											if (option.image_url) failedImages[option.image_url] = true;
										}}
									/>
								{:else}
									<ImageOff aria-hidden="true" class="size-4 text-muted-foreground" />
								{/if}
							</div>
							<div class="flex min-w-0 flex-1 flex-col gap-0.5">
								<p class="text-sm leading-snug font-semibold wrap-anywhere group-hover:underline">
									{option.name}
								</p>
								{#if option.rating != null}
									<p class="text-xs font-medium text-primary tabular-nums">
										评分 {scoreFormat.format(option.rating)}
									</p>
								{/if}
								<p class="line-clamp-2 text-xs leading-relaxed text-muted-foreground">
									{option.reason}
								</p>
							</div>
						</a>
						{#if option.price || option.purchase_url}
							<div class="flex max-w-28 shrink-0 flex-col items-end text-right">
								{#if option.price}
									<p class="text-sm font-medium wrap-anywhere text-primary tabular-nums">
										{option.price}
									</p>
								{/if}
								{#if option.purchase_url}
									<Button
										href={option.purchase_url}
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
