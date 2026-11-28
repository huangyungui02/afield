<script lang="ts">
	import { ArrowLeft, ArrowUpRight } from '@lucide/svelte';
	import { resolve } from '$app/paths';
	import PlaceLocation from '#lib/components/PlaceLocation.svelte';
	import { Button } from '#lib/components/ui/button/index.js';
	import type { PageData } from './$types';

	let { data }: { data: Pick<PageData, 'conversationId' | 'hotel'> } = $props();
	let hotel = $derived(data.hotel);
	let failedImage = $state<string>();
	const dateFormat = new Intl.DateTimeFormat('zh-CN', {
		dateStyle: 'long',
		timeZone: 'Asia/Shanghai'
	});
</script>

<svelte:head>
	<title>{hotel.name} · 出走</title>
</svelte:head>

<Button
	data-chat-back
	variant="ghost"
	size="icon"
	class="liquid-glass absolute top-4 left-4 z-10 size-11 rounded-full"
	href={resolve('/chat/[id]', { id: data.conversationId })}
	aria-label="返回对话"
>
	<ArrowLeft aria-hidden="true" />
</Button>

<div data-detail-scroll class="min-h-0 flex-1 overflow-y-auto px-5 pt-20 sm:px-8 lg:px-12">
	<article class="mx-auto max-w-prose pb-[max(3rem,env(safe-area-inset-bottom))]">
		<header class="flex flex-col gap-3 border-l-4 border-primary pl-4 sm:pl-6">
			<h1 class="font-serif text-4xl leading-tight font-semibold sm:text-6xl">{hotel.name}</h1>
			{#if hotel.stay}
				<p class="flex flex-wrap gap-x-3 text-sm text-muted-foreground tabular-nums">
					<span>入住 <time datetime={hotel.stay.check_in}>{hotel.stay.check_in}</time></span>
					<span>退房 <time datetime={hotel.stay.check_out}>{hotel.stay.check_out}</time></span>
				</p>
			{/if}
		</header>

		{#if hotel.image_url && hotel.image_url !== failedImage}
			<img
				src={hotel.image_url}
				alt={hotel.name}
				class="mt-7 aspect-[4/3] w-full rounded-xl bg-muted object-cover sm:aspect-video"
				referrerpolicy="no-referrer"
				onerror={() => (failedImage = hotel.image_url ?? undefined)}
			/>
		{/if}

		<div class="mt-8 flex flex-col gap-7 sm:mt-10">
			<PlaceLocation place={hotel} showAddress />
			{#if hotel.price || hotel.purchase_url}
				<section
					aria-labelledby="booking-title"
					class="flex flex-col items-start gap-3 border-t border-border pt-5"
				>
					<h2 id="booking-title" class="font-serif text-xl font-semibold">价格与预订</h2>
					{#if hotel.price}<p class="text-sm text-muted-foreground">参考价格 {hotel.price}</p>{/if}
					{#if hotel.purchase_url}
						<Button
							href={hotel.purchase_url}
							target="_blank"
							rel="noopener noreferrer"
							variant="outline"
						>
							去飞猪预订 <ArrowUpRight data-icon="inline-end" />
						</Button>
					{/if}
				</section>
			{/if}
			<footer class="text-xs text-muted-foreground">
				资料来自飞猪 · 查询于 {dateFormat.format(new Date(hotel.fetched_at))}
			</footer>
		</div>
	</article>
</div>
