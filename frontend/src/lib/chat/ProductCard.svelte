<script lang="ts" module>
	type ProductItem = {
		item_id: string;
		title: string;
		image_url: string | null;
		price: string | null;
		purchase_url: string | null;
	};
	export type ProductCard = {
		category: string;
		recommendations: ProductItem[];
	};
</script>

<script lang="ts">
	import { ImageOff, Ticket } from '@lucide/svelte';
	import type { Snippet } from 'svelte';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Card from '#lib/components/ui/card/index.js';

	let { products, action }: { products: ProductCard; action?: Snippet<[string, string]> } =
		$props();
	let failedImages = $state<Record<string, boolean>>({});
</script>

<section aria-label="推荐商品" class="@container my-2 min-w-0">
	<Card.Root size="sm" class="gap-0 py-0">
		<Card.Header
			class="border-b border-border/70 bg-muted/20 px-3 pt-(--card-spacing) [--card-spacing:--spacing(3)] @lg:px-4"
		>
			<h3 class="flex min-w-0 items-center gap-2 text-sm font-semibold">
				<Ticket aria-hidden="true" class="size-4 shrink-0 text-primary" />
				<span>{products.category}</span>
			</h3>
		</Card.Header>
		<Card.Content class="px-0">
			<ul role="list" class="divide-y divide-border/70">
				{#each products.recommendations as product (product.item_id)}
					{@const image = product.image_url}
					<li class="flex items-center gap-2 px-3 py-2.5 @lg:px-4">
						<div class="flex min-w-0 flex-1 items-center gap-3">
							<div
								class="relative grid aspect-4/3 w-22 shrink-0 place-items-center overflow-hidden rounded-md bg-muted @lg:w-28"
							>
								{#if image && !failedImages[image]}
									<img
										src={image}
										alt=""
										class="absolute inset-0 size-full object-cover"
										loading="lazy"
										referrerpolicy="no-referrer"
										onerror={() => (failedImages[image] = true)}
									/>
								{:else}
									<ImageOff aria-hidden="true" class="size-4 text-muted-foreground" />
								{/if}
							</div>
							<p class="min-w-0 flex-1 text-sm leading-snug font-semibold wrap-anywhere">
								{product.title}
							</p>
						</div>
						{#if product.price || product.purchase_url}
							<div class="flex max-w-28 shrink-0 flex-col items-end text-right">
								{#if product.price}
									<p class="text-sm font-medium wrap-anywhere text-primary tabular-nums">
										{product.price}
									</p>
								{/if}
								{#if product.purchase_url}
									<Button
										href={product.purchase_url}
										target="_blank"
										rel="noopener noreferrer"
										variant="link"
										size="sm"
										class="px-0 text-xs underline"
									>
										查看预订
									</Button>
								{/if}
							</div>
						{/if}
						{@render action?.(product.item_id, product.title)}
					</li>
				{/each}
			</ul>
		</Card.Content>
	</Card.Root>
</section>
