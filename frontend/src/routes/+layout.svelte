<script lang="ts">
	import './layout.css';
	import { asset, resolve } from '$app/paths';
	import { page } from '$app/state';
	import { MediaQuery } from 'svelte/reactivity';
	import { ChevronLeft, Compass, Plus, User } from '@lucide/svelte';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.js';
	import TravelSidebar from '#lib/features/conversations/TravelSidebar.svelte';
	import MobileTabStack from '#lib/features/navigation/MobileTabStack.svelte';
	import { createNativeShell } from '#lib/native/shell.svelte.js';
	import type { LayoutProps } from './$types';

	let { data, children }: LayoutProps = $props();
	const desktop = new MediaQuery('(min-width: 768px)');
	let mobileStack = $state<MobileTabStack | undefined>();
	let stackTransitioning = $state(false);
	let conversationTitle = $derived(
		data.conversations.find((conversation) => conversation.id === page.params.id)?.title ?? '出走'
	);
	let error = $state('');
	const shell = createNativeShell({
		enabled: () => !data.standalone,
		title: () => conversationTitle,
		composerSuppressed: () => stackTransitioning,
		onBeforeBack: () => mobileStack?.popChild()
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
		<TravelSidebar conversations={data.conversations} bind:error />
		<div class="relative flex min-w-0 flex-1 flex-col overflow-hidden">
			{#if !shell.isDetail && page.route.id !== '/me'}
				<header
					data-web-navigation
					class="pointer-events-none absolute inset-x-0 top-0 z-10 grid grid-cols-[2.75rem_minmax(0,1fr)_2.75rem] items-center gap-3 px-4 pt-4 md:hidden"
				>
					{#if !shell.isTabRoot}
						<Button
							variant="ghost"
							size="icon"
							class="liquid-glass pointer-events-auto size-11 rounded-full"
							aria-label={shell.backLabel}
							onclick={() => void shell.navigateBack()}
						>
							<ChevronLeft />
						</Button>
					{:else}
						<span></span>
					{/if}
					{#if !shell.isTabRoot && shell.title}
						<svelte:element
							this={page.params.id ? 'h1' : 'p'}
							class="liquid-glass mx-auto max-w-full truncate rounded-full px-4 py-2 text-center text-sm font-medium"
							title={shell.title}
						>
							{shell.title}
						</svelte:element>
					{:else}
						<span></span>
					{/if}
					{#if page.route.id === '/'}
						<a
							href={resolve('/new')}
							aria-label="开始一段旅行"
							class={buttonVariants({
								variant: 'ghost',
								size: 'icon',
								class: 'liquid-glass pointer-events-auto size-11 rounded-full'
							})}
						>
							<Plus />
						</a>
					{:else}
						<span></span>
					{/if}
				</header>
			{/if}
			{#if error}<p role="alert" class="p-3 text-sm text-destructive">
					{error}<Button variant="ghost" onclick={() => (error = '')}>关闭错误提示</Button>
				</p>{/if}
			<main class="relative flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
				{#if desktop.current}
					{@render children()}
				{:else}
					<MobileTabStack
						bind:this={mobileStack}
						bind:transitioning={stackTransitioning}
						conversations={data.conversations}
						activeTab={shell.activeTab}
						isTabRoot={shell.isTabRoot}
						isDetail={shell.isDetail}
						{children}
					/>
				{/if}
			</main>
			{#if shell.isTabRoot}
				<nav
					aria-label="主导航"
					data-web-navigation
					class="pointer-events-none fixed inset-x-0 bottom-0 z-20 flex justify-center px-6 pb-[max(0.75rem,env(safe-area-inset-bottom))] md:hidden"
				>
					<div
						class="liquid-glass pointer-events-auto grid w-52 grid-cols-2 gap-1 rounded-full p-1"
					>
						<a
							href={resolve('/')}
							aria-current={shell.activeTab === 'explore' ? 'page' : undefined}
							class={[
								'flex min-h-11 flex-col items-center justify-center gap-0.5 rounded-full px-3 py-1.5 text-[11px] font-medium transition-colors',
								shell.activeTab === 'explore'
									? 'bg-accent text-primary'
									: 'text-muted-foreground hover:text-foreground'
							]}
						>
							<Compass class="size-[18px]" aria-hidden="true" />
							<span>探索</span>
						</a>
						<a
							href={resolve('/me')}
							aria-current={shell.activeTab === 'me' ? 'page' : undefined}
							class={[
								'flex min-h-11 flex-col items-center justify-center gap-0.5 rounded-full px-3 py-1.5 text-[11px] font-medium transition-colors',
								shell.activeTab === 'me'
									? 'bg-accent text-primary'
									: 'text-muted-foreground hover:text-foreground'
							]}
						>
							<User class="size-[18px]" aria-hidden="true" />
							<span>我的</span>
						</a>
					</div>
				</nav>
			{/if}
		</div>
	</div>
{/if}
