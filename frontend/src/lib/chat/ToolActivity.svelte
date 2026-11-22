<script lang="ts">
	import type { ToolUIPart, DynamicToolUIPart } from 'ai';
	import { Check, CircleAlert, LoaderCircle } from '@lucide/svelte';
	let { tools }: { tools: (ToolUIPart | DynamicToolUIPart)[] } = $props();
	let count = $derived(tools.length);
	const names: Record<string, string> = {
		current_time: '核对北京时间',
		save_day_itinerary: '整理每日行程',
		present_products: '展示推荐商品',
		display_places: '展示推荐景点',
		display_pois: '展示推荐景点',
		display_trains: '展示火车车次',
		display_flights: '展示航班',
		load_capability: '准备旅行查询',
		read_skill_file: '查阅旅行查询说明',
		call_flyai: '查询交通与酒店',
		consult_map: '查询地点与路线',
		get_weather_forecast: '查询天气预报',
		web_search: '搜索旅行资讯',
		run_command: '查询交通与酒店'
	};
	function scroll(node: HTMLElement) {
		if (count > 1) node.scrollTop = node.scrollHeight;
	}
</script>

<div
	{@attach scroll}
	role="region"
	aria-label="行程查询记录"
	class="my-1.5 flex max-h-36 flex-col gap-1 overflow-y-auto rounded-xl bg-muted/20 p-2.5"
>
	{#each tools as part (part.toolCallId)}
		{@const name = part.type === 'dynamic-tool' ? part.toolName : part.type.slice(5)}
		{@const args = (part.input as { args?: string[] } | undefined)?.args}
		<div class="flex items-center gap-2 px-2 py-1 text-xs text-muted-foreground">
			{#if part.state === 'output-error'}
				<CircleAlert aria-hidden="true" class="size-3 shrink-0 text-destructive" />
			{:else if part.state === 'output-available'}
				<Check aria-hidden="true" class="size-3 shrink-0 text-primary" />
			{:else}
				<LoaderCircle
					aria-hidden="true"
					class="size-3 shrink-0 animate-spin text-primary motion-reduce:animate-none"
				/>
			{/if}
			<span
				>{name === 'call_flyai' && args?.[0] === 'search-poi'
					? '查询飞猪景点'
					: (names[name] ?? (name.startsWith('amap') ? '查询地点与路线' : name))}</span
			><span class="sr-only"
				>{part.state === 'output-error'
					? '未完成'
					: part.state === 'output-available'
						? '已完成'
						: '进行中'}</span
			>
		</div>
	{/each}
</div>
