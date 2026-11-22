<script lang="ts" module>
	export type PoiRecommendation = {
		poi_id?: string;
		name: string;
		image_url?: string | null;
		reason: string;
	};
</script>

<script lang="ts">
	import { ImageOff } from '@lucide/svelte';
	import { resolve } from '$app/paths';
	import * as Card from '#lib/components/ui/card/index.js';

	let { poi, conversationId }: { poi: PoiRecommendation; conversationId: string } = $props();
	let failedImage = $state<string>();
</script>

{#snippet card()}
	<Card.Root size="sm" class="h-full min-w-0 pt-0">
		{#if poi.image_url && poi.image_url !== failedImage}
			<img
				src={poi.image_url}
				alt={poi.name}
				class="aspect-video w-full object-cover"
				loading="lazy"
				referrerpolicy="no-referrer"
				onerror={() => (failedImage = poi.image_url ?? undefined)}
			/>
		{:else}
			<div
				class="grid aspect-video place-content-center justify-items-center gap-1 bg-muted text-muted-foreground"
			>
				<ImageOff class="size-5" aria-hidden="true" />
				<span class="text-xs">暂无封面</span>
			</div>
		{/if}
		<Card.Header class="wrap-anywhere">
			<Card.Title>{poi.name}</Card.Title>
			<Card.Description>{poi.reason}</Card.Description>
		</Card.Header>
	</Card.Root>
{/snippet}

{#if poi.poi_id}
	<a
		href={resolve('/chat/[id]/pois/[poiId]', { id: conversationId, poiId: poi.poi_id })}
		aria-label={`查看${poi.name}详情`}
		class="block min-w-0 rounded-xl transition-shadow hover:ring-2 hover:ring-primary/30 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
	>
		{@render card()}
	</a>
{:else}
	{@render card()}
{/if}
