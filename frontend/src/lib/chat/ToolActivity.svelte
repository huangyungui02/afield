<script lang="ts">
	import type { ToolUIPart, DynamicToolUIPart } from 'ai';
	import { Check, CircleAlert, LoaderCircle } from '@lucide/svelte';
	type Tool = ToolUIPart | DynamicToolUIPart;
	let { tools = [], thinking = false }: { tools?: Tool[]; thinking?: boolean } = $props();
	let count = $derived(tools.length + Number(thinking));
	const names: Record<string, string> = {
		current_time: '核对北京时间',
		save_day_itinerary: '整理每日行程',
		present_products: '展示推荐商品',
		display_hotels: '展示推荐住宿',
		display_places: '展示推荐景点',
		display_poi: '展示推荐景点',
		display_pois: '展示推荐景点',
		display_trains: '展示火车车次',
		display_flights: '展示航班',
		load_capability: '准备旅行查询',
		read_skill_file: '查阅旅行查询说明',
		call_flyai: '查询交通与酒店',
		delegate_task: '查询地点与路线',
		get_weather_forecast: '查询天气预报',
		web_search: '搜索旅行资讯',
		run_command: '查询交通与酒店'
	};
	const flyaiNames = new Map([
		['search-flight', '查询飞猪航班'],
		['search-hotel', '查询飞猪住宿'],
		['search-train', '查询飞猪火车票'],
		['search-poi', '查询飞猪景点']
	]);
	function scroll(node: HTMLElement) {
		if (count > 3) node.scrollTop = node.scrollHeight;
	}
</script>

{#snippet activity(label: string, state?: Tool['state'])}
	<div
		role={state === undefined ? 'status' : undefined}
		class="flex h-6 shrink-0 items-center gap-2 px-2 text-xs text-muted-foreground"
	>
		{#if state === 'output-error'}
			<CircleAlert aria-hidden="true" class="size-3 shrink-0 text-destructive" />
		{:else if state === 'output-available'}
			<Check aria-hidden="true" class="size-3 shrink-0 text-primary" />
		{:else}
			<LoaderCircle
				aria-hidden="true"
				class="size-3 shrink-0 animate-spin text-primary motion-reduce:animate-none"
			/>
		{/if}
		<span class="truncate" title={label}>{label}</span>
		{#if state !== undefined}
			<span class="sr-only"
				>{state === 'output-error'
					? '未完成'
					: state === 'output-available'
						? '已完成'
						: '进行中'}</span
			>
		{/if}
	</div>
{/snippet}

<div class="my-1.5 rounded-xl bg-muted/20 p-2.5">
	<!-- svelte-ignore a11y_no_noninteractive_tabindex (Allow keyboard scrolling when the list overflows.) -->
	<div
		{@attach scroll}
		role="region"
		aria-label="行程查询记录"
		tabindex={count > 3 ? 0 : undefined}
		class="flex max-h-20 flex-col gap-1 overflow-y-auto"
	>
		{#each tools as part (part.toolCallId)}
			{@const name = part.type === 'dynamic-tool' ? part.toolName : part.type.slice(5)}
			{@const args = (part.input as { args?: string[] } | undefined)?.args}
			{@const command = name === 'call_flyai' ? args?.[0] : undefined}
			{@const flyaiName = command === undefined ? undefined : flyaiNames.get(command)}
			{@render activity(
				flyaiName ?? names[name] ?? (name.startsWith('amap') ? '查询地点与路线' : name),
				part.state
			)}
		{/each}
		{#if thinking}
			{@render activity('正在思考')}
		{/if}
	</div>
</div>
