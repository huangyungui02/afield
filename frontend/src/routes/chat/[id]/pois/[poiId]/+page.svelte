<script lang="ts">
	import { ArrowLeft, ArrowUpRight } from '@lucide/svelte';
	import { resolve } from '$app/paths';
	import { Button } from '#lib/components/ui/button/index.js';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let poi = $derived(data.poi);
	let location = $derived.by(() => {
		const { longitude, latitude, name, address } = poi;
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
	let failedImage = $state<string>();
	const dateFormat = new Intl.DateTimeFormat('zh-CN', {
		dateStyle: 'long',
		timeZone: 'Asia/Shanghai'
	});
</script>

<svelte:head>
	<title>{poi.name} · 出走</title>
</svelte:head>

<Button
	variant="ghost"
	size="icon"
	class="liquid-glass absolute top-4 left-4 z-10 size-11 rounded-full"
	href={resolve('/chat/[id]', { id: data.conversationId })}
	aria-label="返回对话"
>
	<ArrowLeft aria-hidden="true" />
</Button>

<div class="min-h-0 flex-1 overflow-y-auto px-5 pt-20 sm:px-8 lg:px-12">
	<article class="mx-auto max-w-prose pb-[max(3rem,env(safe-area-inset-bottom))]">
		<header class="border-l-4 border-primary pl-4 sm:pl-6">
			<h1 class="font-serif text-4xl leading-tight font-semibold sm:text-6xl">{poi.name}</h1>
		</header>

		{#if poi.image_url && poi.image_url !== failedImage}
			<img
				src={poi.image_url}
				alt={poi.name}
				class="mt-7 aspect-[4/3] w-full rounded-xl bg-muted object-cover sm:aspect-video"
				referrerpolicy="no-referrer"
				onerror={() => (failedImage = poi.image_url ?? undefined)}
			/>
		{/if}

		<div class="mt-8 flex flex-col gap-7 sm:mt-10">
			{#if poi.description}
				<p class="text-base leading-loose whitespace-pre-line sm:text-lg">{poi.description}</p>
			{/if}
			{#if location}
				<section
					aria-labelledby="location-title"
					class="flex flex-col gap-3 border-t border-border pt-5"
				>
					<div class="flex flex-wrap items-center justify-between gap-2">
						<h2 id="location-title" class="font-serif text-xl font-semibold">地理位置</h2>
						<Button
							href={location.marker}
							target="_blank"
							rel="noopener noreferrer"
							variant="outline"
							size="sm"
						>
							在高德地图中打开 <ArrowUpRight data-icon="inline-end" />
						</Button>
					</div>
					<iframe
						src={location.embed}
						title={`${poi.name}的高德地图`}
						class="h-72 w-full rounded-xl border border-border bg-muted sm:h-96"
						loading="lazy"
						referrerpolicy="strict-origin-when-cross-origin"
						allowfullscreen
					></iframe>
				</section>
			{/if}
			{#if poi.ticket?.name || poi.ticket?.price || poi.booking_url}
				<section
					aria-labelledby="ticket-title"
					class="flex flex-col items-start gap-3 border-t border-border pt-5"
				>
					<h2 id="ticket-title" class="font-serif text-xl font-semibold">门票与预订</h2>
					{#if poi.ticket?.name}<p class="text-sm">{poi.ticket.name}</p>{/if}
					{#if poi.ticket?.price}
						<p class="text-sm text-muted-foreground">
							参考票价 {poi.ticket.price}
							{#if poi.ticket.price_date}（{poi.ticket.price_date}）{/if}
						</p>
					{/if}
					{#if poi.booking_url}
						<Button
							href={poi.booking_url}
							target="_blank"
							rel="noopener noreferrer"
							variant="outline"
						>
							去飞猪查看 <ArrowUpRight data-icon="inline-end" />
						</Button>
					{/if}
				</section>
			{/if}
			<footer class="text-xs text-muted-foreground">
				资料来自飞猪 · 查询于 {dateFormat.format(new Date(poi.fetched_at))}
			</footer>
		</div>
	</article>
</div>
