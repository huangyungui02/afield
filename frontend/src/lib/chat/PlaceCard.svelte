<script lang="ts" module>
	export type PlaceRecommendation = {
		name: string;
		image_url?: string | null;
		reason: string;
	};
</script>

<script lang="ts">
	import { ImageOff } from '@lucide/svelte';
	import * as Card from '#lib/components/ui/card/index.js';

	let { place }: { place: PlaceRecommendation } = $props();
	let failedImage = $state<string>();
</script>

<Card.Root size="sm" class="min-w-0 pt-0">
	{#if place.image_url && place.image_url !== failedImage}
		<img
			src={place.image_url}
			alt={place.name}
			class="aspect-video w-full object-cover"
			loading="lazy"
			referrerpolicy="no-referrer"
			onerror={() => (failedImage = place.image_url ?? undefined)}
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
		<Card.Title>{place.name}</Card.Title>
		<Card.Description>{place.reason}</Card.Description>
	</Card.Header>
</Card.Root>
