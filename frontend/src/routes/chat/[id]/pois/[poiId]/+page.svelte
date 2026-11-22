<script lang="ts">
	import { ArrowLeft, ArrowUpRight, MapPin } from '@lucide/svelte';
	import { resolve } from '$app/paths';
	import { Button } from '#lib/components/ui/button/index.js';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let poi = $derived(data.poi);
	let failedImage = $state<string>();
	const dateFormat = new Intl.DateTimeFormat('zh-CN', {
		dateStyle: 'long',
		timeZone: 'Asia/Shanghai'
	});
</script>

<svelte:head>
	<title>{poi.name} · 出走</title>
</svelte:head>

<div class="min-h-0 flex-1 overflow-y-auto pt-20 md:pt-8">
	<article
		class="mx-auto max-w-5xl px-5 pb-[max(3rem,env(safe-area-inset-bottom))] sm:px-8 lg:px-12"
	>
		<Button variant="ghost" size="sm" href={resolve('/chat/[id]', { id: data.conversationId })}>
			<ArrowLeft data-icon="inline-start" /> 返回对话
		</Button>

		<header class="mt-6 flex flex-col gap-3 border-l-4 border-primary pl-4 sm:mt-8 sm:pl-6">
			{#if poi.category}
				<p class="text-xs font-semibold tracking-widest text-primary">{poi.category}</p>
			{/if}
			<h1 class="font-serif text-4xl leading-tight font-semibold sm:text-6xl">{poi.name}</h1>
			{#if poi.address}
				<p class="flex items-start gap-2 text-sm leading-relaxed text-muted-foreground">
					<MapPin class="mt-0.5 size-4 shrink-0" aria-hidden="true" />
					{poi.address}
				</p>
			{/if}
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

		<div class="mx-auto mt-8 flex max-w-prose flex-col gap-7 sm:mt-10">
			{#if poi.description}
				<p class="text-base leading-loose whitespace-pre-line sm:text-lg">{poi.description}</p>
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
