<script lang="ts">
	import { ArrowUpRight, Maximize, X } from '@lucide/svelte';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import { amapPlaceUrl } from '#lib/maps.js';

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

		const query = new URLSearchParams({
			lng: String(longitude),
			lat: String(latitude),
			name,
			...(address ? { address } : {}),
			zoom: '15',
			platform: 'pc',
			src: 'afield'
		});

		return {
			embed: `https://www.amap.com/ssr/embed/place?${query}`,
			marker: amapPlaceUrl({ longitude, latitude, name })
		};
	});
</script>

{#snippet map(src: string, className: string)}
	<iframe
		{src}
		title={`${place.name}的高德地图`}
		class={className}
		loading="lazy"
		referrerpolicy="strict-origin-when-cross-origin"
		allow="fullscreen 'none'"
	></iframe>
{/snippet}

{#if location || (showAddress && place.address)}
	<section aria-labelledby="location-title" class="flex flex-col gap-3 border-t border-border pt-5">
		<Dialog.Root>
			<div class="flex flex-wrap items-center justify-between gap-2">
				<h2 id="location-title" class="font-serif text-xl font-semibold">地理位置</h2>
				{#if location}
					<div class="flex flex-wrap gap-2">
						<Button
							href={location.marker}
							target="_blank"
							rel="noopener noreferrer"
							variant="outline"
							size="sm"
						>
							在高德地图中打开 <ArrowUpRight data-icon="inline-end" />
						</Button>
						<Dialog.Trigger
							class={buttonVariants({ variant: 'outline', size: 'icon-sm' })}
							aria-label="全屏查看地图"
						>
							<Maximize />
						</Dialog.Trigger>
					</div>
				{/if}
			</div>
			{#if showAddress && place.address}
				<p class="text-sm text-muted-foreground">{place.address}</p>
			{/if}
			{#if location}
				{@render map(
					location.embed,
					'h-72 w-full rounded-xl border border-border bg-muted sm:h-96'
				)}
				<Dialog.Content
					class="h-dvh max-w-none grid-rows-[auto_minmax(0,1fr)] gap-2 rounded-none bg-background p-0 pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] ring-0 sm:max-w-none"
					showCloseButton={false}
				>
					<Dialog.Header class="flex-row items-center justify-between gap-2 px-4 pt-2 text-left">
						<Dialog.Title>{place.name}</Dialog.Title>
						<Dialog.Close
							class={buttonVariants({ variant: 'ghost', size: 'icon' })}
							aria-label="关闭地图"
						>
							<X />
						</Dialog.Close>
					</Dialog.Header>
					{@render map(location.embed, 'size-full bg-muted')}
				</Dialog.Content>
			{/if}
		</Dialog.Root>
	</section>
{/if}
