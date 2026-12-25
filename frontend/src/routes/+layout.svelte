<script lang="ts">
	import './layout.css';
	import { asset, resolve } from '$app/paths';
	import { goto, invalidate } from '$app/navigation';
	import { page } from '$app/state';
	import { Capacitor, type PluginListenerHandle } from '@capacitor/core';
	import { NativeNavigation } from '@capgo/capacitor-native-navigation';
	import { onMount } from 'svelte';
	import { MediaQuery } from 'svelte/reactivity';
	import {
		Ellipsis,
		LogOut,
		Menu,
		Pencil,
		Plus,
		SlidersHorizontal,
		Trash2,
		UserPlus
	} from '@lucide/svelte';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import * as Popover from '#lib/components/ui/popover/index.js';
	import * as Sheet from '#lib/components/ui/sheet/index.js';
	import * as Dialog from '#lib/components/ui/alert-dialog/index.js';
	import * as RenameDialog from '#lib/components/ui/dialog/index.js';
	import { api, logout, type Conversation } from '#lib/api.js';
	import { forgetConversation } from '#lib/chat/cache.js';
	import { setNativeOverlayOpen } from '#lib/chat/native-composer.js';
	import type { LayoutProps } from './$types';
	let { data, children }: LayoutProps = $props();
	let isDetail = $derived(Boolean(page.state.chatDetail || page.params.itemId));

	let title = $derived(
		data.conversations.find((conversation) => conversation.id === page.params.id)?.title ?? '出走'
	);
	const desktop = new MediaQuery('(min-width: 768px)');
	let nativeReady = $state(false);
	let overlayOpen = $state(false);
	setNativeOverlayOpen(() => overlayOpen || mobileOpen || Boolean(editing || deleting));
	let nativeActive = $derived(nativeReady && !desktop.current && !data.standalone);
	let detailTitle = $derived(
		page.state.chatDetail
			? 'poi' in page.state.chatDetail
				? page.state.chatDetail.poi.name
				: page.state.chatDetail.hotel.name
			: (page.data.poi?.name ?? page.data.hotel?.name ?? '')
	);

	onMount(() => {
		if (Capacitor.getPlatform() !== 'ios') return;
		const navigationAvailable = Capacitor.isPluginAvailable('NativeNavigation');
		if (!navigationAvailable && !Capacitor.isPluginAvailable('NativeComposer')) return;

		// Bits UI portals mount beneath body, above the application content.
		const overlaySelector =
			'[data-slot="sheet-content"], [data-slot="dialog-content"], [data-slot="alert-dialog-content"], [data-slot="popover-content"]';
		const updateOverlays = () => {
			overlayOpen = Boolean(document.querySelector(overlaySelector));
		};
		const observer = new MutationObserver((records) => {
			if (
				records.some(({ addedNodes, removedNodes }) =>
					[...addedNodes, ...removedNodes].some(
						(node) =>
							node instanceof Element &&
							(node.matches(overlaySelector) || node.querySelector(overlaySelector))
					)
				)
			)
				updateOverlays();
		});
		observer.observe(document.body, { childList: true, subtree: true });
		updateOverlays();
		if (!navigationAvailable) return () => observer.disconnect();

		let disposed = false;
		const listeners: PluginListenerHandle[] = [];
		async function setup() {
			try {
				await NativeNavigation.configure({ enabled: true, contentInsetMode: 'css' });
				listeners.push(
					await NativeNavigation.addListener('navbarItemTap', ({ id }) => {
						if (id === 'travel-list') mobileOpen = true;
					})
				);
				listeners.push(
					await NativeNavigation.addListener('navbarBack', () => {
						if (page.params.id && isDetail && !page.state.chatDetail)
							void goto(resolve('/chat/[id]', { id: page.params.id }));
					})
				);
				if (disposed) {
					for (const listener of listeners) void listener.remove();
				} else nativeReady = true;
			} catch (cause) {
				console.warn('原生导航栏初始化失败', cause);
				for (const listener of listeners) void listener.remove();
				void NativeNavigation.configure({ enabled: false }).catch(() => {});
			}
		}
		void setup();
		return () => {
			disposed = true;
			observer.disconnect();
			for (const listener of listeners) void listener.remove();
			void NativeNavigation.configure({ enabled: false }).catch(() => {});
		};
	});

	$effect(() => {
		if (!nativeReady) return;
		void NativeNavigation.setNavbar({
			hidden: !nativeActive || overlayOpen || mobileOpen || Boolean(editing || deleting),
			title: isDetail ? detailTitle : title,
			transparent: true,
			backButton: { visible: isDetail, title: '返回对话', display: 'icon' },
			leftItems: isDetail
				? []
				: [
						{
							id: 'travel-list',
							accessibilityLabel: '打开旅行列表',
							icon: { ios: { sfSymbol: 'line.3.horizontal' } }
						}
					],
			rightItems:
				!isDetail && page.route.id === '/chat/[id]'
					? [
							{
								id: 'travel-cart',
								accessibilityLabel: '打开行程清单',
								icon: { ios: { sfSymbol: 'checklist' } }
							}
						]
					: [],
			colors: { tint: '#465d43', foreground: '#303d30' }
		}).catch((cause) => {
			console.warn('原生导航栏更新失败', cause);
			nativeReady = false;
			void NativeNavigation.configure({ enabled: false }).catch(() => {});
		});
	});
	let editing = $state<string | null>(null);
	let draftTitle = $state('');
	let saving = $state(false);
	let editError = $state('');
	async function rename(id: string) {
		saving = true;
		editError = '';
		try {
			await api(`/conversations/${id}`, {
				method: 'PATCH',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ title: draftTitle })
			});
			await invalidate('app:conversations', Boolean(page.state.chatDetail));
			editing = null;
		} catch (cause) {
			editError = String(cause);
		} finally {
			saving = false;
		}
	}
	let mobileOpen = $state(false);
	let deleting = $state<Conversation | null>(null);
	let removing = $state(false);
	let error = $state('');
	async function remove() {
		if (!deleting) return;
		removing = true;
		try {
			await api(`/conversations/${deleting.id}`, { method: 'DELETE' });
			await forgetConversation(deleting.id);
			deleting = null;
			await goto(resolve('/'));
			await invalidate('app:conversations');
		} catch (cause) {
			error = String(cause);
		} finally {
			removing = false;
		}
	}
</script>

<svelte:head>
	<title>出走 Afield</title>
	<meta name="description" content="出走是从旅行开始的 AI 探索伙伴，陪你发现世界更多的可能。" />
	<link rel="icon" type="image/svg+xml" href={asset('afield-icon.svg')} />
</svelte:head>
{#snippet sidebar()}
	<div class="flex h-full flex-col gap-4 p-4 md:px-5 md:pt-7">
		<a
			href={resolve('/')}
			aria-label="出走首页"
			class="flex items-center gap-3 rounded-xl px-1 py-1"
		>
			<img src={asset('afield-icon.svg')} alt="" width="44" height="44" class="rounded-xl" />
			<span class="flex flex-col gap-0.5">
				<span class="font-serif text-xl leading-tight">出走</span>
				<span class="text-xs leading-tight tracking-wide text-muted-foreground">Afield</span>
			</span>
		</a>
		<Button
			class="mt-3 min-h-10 justify-start rounded-xl px-3 disabled:bg-accent disabled:text-accent-foreground disabled:opacity-100"
			onclick={() => {
				mobileOpen = false;
				void goto(resolve('/'));
			}}
			disabled={page.url.pathname === '/'}><Plus data-icon="inline-start" />开始一段旅行</Button
		>
		<p class="mt-3 px-2 text-xs font-medium text-muted-foreground">我的旅行</p>
		<nav aria-label="我的旅行" class="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
			{#each data.conversations as conversation (conversation.id)}
				<div class="group relative">
					<a
						href={resolve('/chat/[id]', { id: conversation.id })}
						onclick={() => (mobileOpen = false)}
						aria-current={page.params.id === conversation.id ? 'page' : undefined}
						class={[
							'block rounded-lg py-2.5 pr-10 pl-3 text-xs transition-colors',
							page.params.id === conversation.id
								? 'bg-sidebar-accent text-sidebar-accent-foreground'
								: 'text-muted-foreground hover:bg-sidebar-accent/50'
						]}
					>
						<span class="block truncate leading-5">{conversation.title}</span><span
							class="text-[10px] text-muted-foreground"
							>{new Date(conversation.updated_at).toLocaleDateString('zh-CN')}</span
						>
					</a>
					<Popover.Root>
						<Popover.Trigger
							class={buttonVariants({
								variant: 'ghost',
								size: 'icon-sm',
								class:
									'absolute top-1/2 right-1 -translate-y-1/2 opacity-40 hover:opacity-100 focus-visible:opacity-100 aria-expanded:opacity-100 md:opacity-0 md:group-focus-within:opacity-100 md:group-hover:opacity-60'
							})}
							aria-label={`更多操作 ${conversation.title}`}><Ellipsis /></Popover.Trigger
						>
						<Popover.Content align="end" class="w-36 gap-1 p-1">
							<Popover.Close
								class={buttonVariants({
									variant: 'ghost',
									size: 'sm',
									class: 'w-full justify-start'
								})}
								onclick={() => {
									draftTitle = conversation.title;
									editError = '';
									editing = conversation.id;
								}}><Pencil data-icon="inline-start" />重命名</Popover.Close
							>
							<Popover.Close
								class={buttonVariants({
									variant: 'ghost',
									size: 'sm',
									class: 'w-full justify-start text-destructive hover:text-destructive'
								})}
								aria-label={`删除 ${conversation.title}`}
								onclick={() => (deleting = conversation)}
								><Trash2 data-icon="inline-start" />删除</Popover.Close
							>
						</Popover.Content>
					</Popover.Root>
				</div>
			{:else}<p class="px-2 py-2 text-xs leading-relaxed text-muted-foreground">
					开始旅行对话后，会在这里留下记录。
				</p>{/each}
		</nav>
		<div class="flex flex-col gap-1 border-t border-sidebar-border pt-3">
			<a
				class={buttonVariants({ variant: 'ghost', class: 'justify-start rounded-xl' })}
				href={resolve('/settings/preferences')}
				aria-current={page.route.id === '/settings/preferences' ? 'page' : undefined}
				onclick={() => (mobileOpen = false)}
				><SlidersHorizontal data-icon="inline-start" />旅行偏好</a
			>
			<a
				class={buttonVariants({ variant: 'ghost', class: 'justify-start rounded-xl' })}
				href={resolve('/invite')}
				onclick={() => (mobileOpen = false)}><UserPlus data-icon="inline-start" />邀请好友</a
			>
			<Button
				variant="ghost"
				class="justify-start rounded-xl text-muted-foreground"
				onclick={async () => {
					try {
						await logout();
						window.location.replace('/login');
					} catch (cause) {
						error = String(cause);
					}
				}}><LogOut data-icon="inline-start" />退出登录</Button
			>
		</div>
	</div>
{/snippet}
{#if data.standalone}
	{@render children()}
{:else}
	<div
		class={[
			'flex h-dvh w-full overflow-hidden pt-[env(safe-area-inset-top)]',
			nativeActive && 'native-navigation'
		]}
	>
		<aside
			class="hidden w-60 shrink-0 border-r border-sidebar-border bg-sidebar text-sidebar-foreground md:block"
		>
			{@render sidebar()}
		</aside>
		<div class="relative flex min-w-0 flex-1 flex-col overflow-hidden">
			<header
				hidden={isDetail}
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
	<Sheet.Root bind:open={mobileOpen}
		><Sheet.Content
			side="left"
			showCloseButton={false}
			class="w-64 p-0 pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]"
			style="--popover: var(--sidebar); --popover-foreground: var(--sidebar-foreground); --border: var(--sidebar-border)"
			><Sheet.Header class="sr-only"
				><Sheet.Title>我的旅行</Sheet.Title><Sheet.Description
					>新建、切换或删除旅行会话</Sheet.Description
				></Sheet.Header
			>{@render sidebar()}</Sheet.Content
		></Sheet.Root
	>
	<Dialog.Root
		open={Boolean(deleting)}
		onOpenChange={(open) => {
			if (!open && !removing) deleting = null;
		}}
	>
		<Dialog.Content
			><Dialog.Header
				><Dialog.Title>移除这段旅行记录？</Dialog.Title><Dialog.Description
					>将从历史记录中移除「{deleting?.title}」。已确认的行程安排也将一并清理。</Dialog.Description
				></Dialog.Header
			>
			<Dialog.Footer
				><Dialog.Cancel disabled={removing}>保留</Dialog.Cancel><Dialog.Action
					disabled={removing}
					onclick={(event) => {
						event.preventDefault();
						void remove();
					}}>{removing ? '正在删除…' : '确认删除'}</Dialog.Action
				></Dialog.Footer
			>
		</Dialog.Content>
	</Dialog.Root>

	<RenameDialog.Root
		open={editing !== null}
		onOpenChange={(open) => {
			if (!open && !saving) editing = null;
		}}
	>
		<RenameDialog.Content
			showCloseButton={false}
			onOpenAutoFocus={(event) => {
				event.preventDefault();
				document.getElementById('conversation-title')?.focus();
			}}
		>
			<RenameDialog.Header>
				<RenameDialog.Title>重命名</RenameDialog.Title>
				<RenameDialog.Description>为这段旅行设置一个标题。</RenameDialog.Description>
			</RenameDialog.Header>
			<form
				class="flex flex-col gap-4"
				onsubmit={(event) => {
					event.preventDefault();
					if (editing) void rename(editing);
				}}
			>
				<Field.Field>
					<Field.Label for="conversation-title">会话标题</Field.Label>
					<Input
						id="conversation-title"
						bind:value={draftTitle}
						maxlength={100}
						required
						disabled={saving}
					/>
				</Field.Field>
				{#if editError}<p role="alert" class="text-xs text-destructive">{editError}</p>{/if}
				<RenameDialog.Footer>
					<Button variant="ghost" disabled={saving} onclick={() => (editing = null)}>取消</Button>
					<Button type="submit" disabled={saving || !draftTitle.trim()}
						>{saving ? '保存中…' : '保存'}</Button
					>
				</RenameDialog.Footer>
			</form>
		</RenameDialog.Content>
	</RenameDialog.Root>
{/if}
