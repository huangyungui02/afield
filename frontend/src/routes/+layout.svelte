<script lang="ts">
	import './layout.css';
	import { asset } from '$app/paths';
	import { page } from '$app/state';
	import { Menu } from '@lucide/svelte';
	import { Button } from '#lib/components/ui/button/index.js';
	import TravelSidebar from '#lib/components/travel-sidebar/TravelSidebar.svelte';
	import { createNativeShell } from '#lib/native-shell.svelte.js';
	import type { LayoutProps } from './$types';

	let { data, children }: LayoutProps = $props();
	let title = $derived(
		data.conversations.find((conversation) => conversation.id === page.params.id)?.title ?? '出走'
	);
	let mobileOpen = $state(false);
	let dialogOpen = $state(false);
	let error = $state('');
	const shell = createNativeShell({
		enabled: () => !data.standalone,
		title: () => title,
		overlayOpen: () => mobileOpen || dialogOpen,
		onOpenTravelList: () => (mobileOpen = true)
	});
</script>

<svelte:head>
	<title>出走 Afield</title>
	<meta name="description" content="出走是从旅行开始的 AI 探索伙伴，陪你发现世界更多的可能。" />
	<link rel="icon" type="image/svg+xml" href={asset('afield-icon.svg')} />
</svelte:head>
{#if data.standalone}
	{@render children()}
{:else}
	<div
		class={[
			'flex h-dvh w-full overflow-hidden pt-[env(safe-area-inset-top)]',
			shell.active && 'native-navigation'
		]}
	>
		<TravelSidebar
			conversations={data.conversations}
			bind:open={mobileOpen}
			bind:dialogOpen
			bind:error
		/>
		<div class="relative flex min-w-0 flex-1 flex-col overflow-hidden">
			<header
				hidden={shell.isDetail}
				data-web-navigation
				class="pointer-events-none absolute inset-x-0 top-0 z-10 grid grid-cols-[2.75rem_minmax(0,1fr)_2.75rem] items-center gap-3 px-4 pt-4 md:hidden"
			>
				<Button
					variant="ghost"
					size="icon"
					class="liquid-glass pointer-events-auto size-11 rounded-full"
					aria-label="打开旅行列表"
					onclick={() => (mobileOpen = true)}><Menu /></Button
				>
				<svelte:element
					this={page.params.id ? 'h1' : 'p'}
					class="liquid-glass mx-auto max-w-full truncate rounded-full px-4 py-2 text-center text-sm font-medium"
					{title}
				>
					{title}
				</svelte:element>
			</header>
			{#if error}<p role="alert" class="p-3 text-sm text-destructive">
					{error}<Button variant="ghost" onclick={() => (error = '')}>关闭错误提示</Button>
				</p>{/if}
			<main class="relative flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
				{@render children()}
			</main>
		</div>
	</div>
{/if}
