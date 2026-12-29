<script lang="ts">
	import { asset, resolve } from '$app/paths';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import {
		Ellipsis,
		LogOut,
		Pencil,
		Plus,
		SlidersHorizontal,
		Trash2,
		UserPlus
	} from '@lucide/svelte';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.js';
	import * as Popover from '#lib/components/ui/popover/index.js';
	import { logout, type Conversation } from '#lib/api.js';
	import ConversationDialogs from './ConversationDialogs.svelte';

	let {
		conversations,
		error = $bindable('')
	}: {
		conversations: Conversation[];
		error?: string;
	} = $props();
	let dialogs: ConversationDialogs;
</script>

<aside
	class="hidden w-60 shrink-0 border-r border-sidebar-border bg-sidebar text-sidebar-foreground md:block"
>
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
			onclick={() => void goto(resolve('/'))}
			disabled={page.url.pathname === '/'}><Plus data-icon="inline-start" />开始一段旅行</Button
		>
		<p class="mt-3 px-2 text-xs font-medium text-muted-foreground">我的旅行</p>
		<nav aria-label="我的旅行" class="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
			{#each conversations as conversation (conversation.id)}
				<div class="group relative">
					<a
						href={resolve('/chat/[id]', { id: conversation.id })}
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
								onclick={() => void dialogs.startRename(conversation)}
								><Pencil data-icon="inline-start" />重命名</Popover.Close
							>
							<Popover.Close
								class={buttonVariants({
									variant: 'ghost',
									size: 'sm',
									class: 'w-full justify-start text-destructive hover:text-destructive'
								})}
								aria-label={`删除 ${conversation.title}`}
								onclick={() => void dialogs.startDelete(conversation)}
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
				><SlidersHorizontal data-icon="inline-start" />旅行偏好</a
			>
			<a
				class={buttonVariants({ variant: 'ghost', class: 'justify-start rounded-xl' })}
				href={resolve('/invite')}><UserPlus data-icon="inline-start" />邀请好友</a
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
</aside>
<ConversationDialogs bind:this={dialogs} />
