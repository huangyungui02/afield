<script lang="ts" module>
	export type PoiCard = {
		item_id: string;
		name: string;
		image_url: string | null;
		reason: string;
		list_rank?: string | null;
	};
</script>

<script lang="ts">
	import { ImageOff } from '@lucide/svelte';
	import { resolve } from '$app/paths';
	import * as Card from '#lib/components/ui/card/index.js';

	let { poi, conversationId }: { poi: PoiCard; conversationId: string } = $props();
	let failedImage = $state<string>();
</script>

<a
	href={resolve('/chat/[id]/pois/[itemId]', { id: conversationId, itemId: poi.item_id })}
	aria-label={`查看${poi.name}详情`}
	class="block min-w-0 rounded-xl transition-shadow hover:ring-2 hover:ring-primary/30 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
>
	<Card.Root
		size="sm"
		class="h-full min-w-0 pt-0 md:grid md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] md:gap-0 md:py-0"
	>
		<div class="relative aspect-video md:aspect-[3/2] md:min-h-28 md:self-stretch">
			{#if poi.image_url && poi.image_url !== failedImage}
				<img
					src={poi.image_url}
					alt={poi.name}
					class="absolute inset-0 size-full object-cover"
					loading="lazy"
					referrerpolicy="no-referrer"
					onerror={() => (failedImage = poi.image_url ?? undefined)}
				/>
			{:else}
				<div
					class="absolute inset-0 grid place-content-center justify-items-center gap-1 bg-muted text-muted-foreground"
				>
					<ImageOff class="size-5" aria-hidden="true" />
					<span class="text-xs">暂无封面</span>
				</div>
			{/if}
		</div>
		<Card.Header class="wrap-anywhere md:content-center md:py-4">
			<Card.Title
				class="leading-6 font-semibold group-data-[size=sm]/card:text-[15px] sm:group-data-[size=sm]/card:text-base"
			>
				{poi.name}
			</Card.Title>
			{#if poi.list_rank}
				<p class="text-xs font-medium text-primary">{poi.list_rank}</p>
			{/if}
			<Card.Description>{poi.reason}</Card.Description>
		</Card.Header>
	</Card.Root>
</a>
