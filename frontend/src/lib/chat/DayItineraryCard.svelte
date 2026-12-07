<script lang="ts">
	import type { SavedDayItinerary } from '#lib/api.js';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import DayItineraryMapDialog from './DayItineraryMapDialog.svelte';
	import Markdown from './Markdown.svelte';

	let {
		itinerary,
		conversationId,
		replaced = false
	}: {
		itinerary: SavedDayItinerary;
		conversationId: string;
		replaced?: boolean;
	} = $props();
</script>

<section
	aria-label="每日行程"
	class="flex min-w-0 flex-col gap-4 rounded-xl bg-card/70 p-4 shadow-xs"
>
	<header class="flex flex-wrap items-center justify-between gap-2">
		<div class="flex min-w-0 flex-col gap-1">
			<time datetime={itinerary.date} class="text-sm text-muted-foreground">{itinerary.date}</time>
			<h3 class="font-medium break-words">{itinerary.title}</h3>
		</div>
		{#if replaced}
			<Badge variant="outline">已有新版行程</Badge>
		{:else if itinerary.items.some((item) => item.map_stop != null)}
			<DayItineraryMapDialog {conversationId} {itinerary} />
		{/if}
	</header>
	<ol class="flex flex-col gap-5 border-l border-border pl-4">
		{#each itinerary.items as item (item)}
			<li class="flex min-w-0 flex-col gap-1">
				<p class="text-xs text-muted-foreground">
					<time datetime={item.start_time}>{item.start_time.slice(0, 5)}</time
					>{#if item.end_time}–<time datetime={item.end_time}>{item.end_time.slice(0, 5)}</time
						>{/if}
				</p>
				<h4 class="text-sm font-medium break-words">{item.title}</h4>
				<Markdown text={item.description} />
			</li>
		{/each}
	</ol>
	{#if itinerary.notes}
		<footer class="flex flex-col gap-1 rounded-lg bg-muted/30 p-3">
			<p class="text-sm font-medium">当天提醒</p>
			<Markdown text={itinerary.notes} />
		</footer>
	{/if}
</section>
