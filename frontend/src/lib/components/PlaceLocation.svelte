<script lang="ts">
	import { ArrowUpRight } from '@lucide/svelte';
	import { Button } from '#lib/components/ui/button/index.js';

	type Place = {
		name: string;
		address: string | null;
		longitude: number | null;
		latitude: number | null;
	};
	let { place, showAddress = false }: { place: Place; showAddress?: boolean } = $props();
	let location = $derived.by(() => {
		const { longitude, latitude, name, address } = place;
		if (longitude == null || latitude == null) return null;

		const embed = new URL('https://www.amap.com/ssr/embed/place');
		embed.search = new URLSearchParams({
			lng: String(longitude),
			lat: String(latitude),
			name,
			...(address ? { address } : {}),
			zoom: '15',
			platform: 'pc',
			src: 'afield'
		}).toString();

		const marker = new URL('https://uri.amap.com/marker');
		marker.search = new URLSearchParams({
			position: `${longitude},${latitude}`,
			name,
			coordinate: 'gaode',
			src: 'afield',
			callnative: '1'
		}).toString();

		return { embed: embed.href, marker: marker.href };
	});
</script>

{#if location || (showAddress && place.address)}
	<section aria-labelledby="location-title" class="flex flex-col gap-3 border-t border-border pt-5">
		<div class="flex flex-wrap items-center justify-between gap-2">
			<h2 id="location-title" class="font-serif text-xl font-semibold">地理位置</h2>
			{#if location}<Button
					href={location.marker}
					target="_blank"
					rel="noopener noreferrer"
					variant="outline"
					size="sm"
				>
					在高德地图中打开 <ArrowUpRight data-icon="inline-end" />
				</Button>{/if}
		</div>
		{#if showAddress && place.address}
			<p class="text-sm text-muted-foreground">{place.address}</p>
		{/if}
		{#if location}<iframe
				src={location.embed}
				title={`${place.name}的高德地图`}
				class="h-72 w-full rounded-xl border border-border bg-muted sm:h-96"
				loading="lazy"
				referrerpolicy="strict-origin-when-cross-origin"
				allowfullscreen
			></iframe>{/if}
	</section>
{/if}
