<script lang="ts">
	import { resolve } from '$app/paths';
	import { goto } from '$app/navigation';
	import { Ellipsis, Pencil, Plus, Trash2 } from '@lucide/svelte';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.js';
	import * as Popover from '#lib/components/ui/popover/index.js';
	import type { Conversation } from '#lib/api.js';
	import ConversationDialogs from './ConversationDialogs.svelte';

	let {
		conversations,
		dialogOpen = $bindable(false)
	}: {
		conversations: Conversation[];
		dialogOpen?: boolean;
	} = $props();

	let dialogs: ConversationDialogs;
</script>

<div class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-6">
	<section
		data-navigation-content
		data-tabbar-content
		aria-labelledby="explore-heading"
		class="mx-auto flex min-h-full max-w-lg flex-col pt-5 pb-28"
	>
		<header data-web-navigation class="pr-14 pb-7">
			<h1 id="explore-heading" class="font-serif text-[2rem] leading-tight text-primary">探索</h1>
		</header>

		{#if conversations.length === 0}
			<div class="flex flex-1 flex-col items-start justify-center pb-16">
				<p class="font-serif text-2xl leading-snug text-primary">这次，想怎样出走？</p>
				<p class="mt-2.5 text-sm leading-relaxed text-muted-foreground">
					说说你为什么想出发，或这次想体验什么。
				</p>
				<Button class="mt-6 h-11 rounded-full px-5" onclick={() => void goto(resolve('/new'))}>
					<Plus data-icon="inline-start" />开始第一段旅行
				</Button>
			</div>
		{:else}
			<nav aria-label="我的旅行" class="flex flex-col divide-y divide-border/60">
				{#each conversations as conversation (conversation.id)}
					<div class="relative flex items-center gap-2 py-1">
						<a
							href={resolve('/chat/[id]', { id: conversation.id })}
							class="min-w-0 flex-1 rounded-xl py-3.5 pr-2 transition-colors active:bg-accent/40"
						>
							<span class="block truncate text-[15px] leading-snug font-medium text-foreground">
								{conversation.title}
							</span>
							<span class="mt-1 block text-xs text-muted-foreground/80">
								{new Date(conversation.updated_at).toLocaleDateString('zh-CN')}
							</span>
						</a>
						<Popover.Root>
							<Popover.Trigger
								class={buttonVariants({
									variant: 'ghost',
									size: 'icon-sm',
									class: 'size-9 shrink-0 rounded-full text-muted-foreground/70'
								})}
								aria-label={`更多操作 ${conversation.title}`}
							>
								<Ellipsis />
							</Popover.Trigger>
							<Popover.Content align="end" class="w-36 gap-1 p-1">
								<Popover.Close
									class={buttonVariants({
										variant: 'ghost',
										size: 'sm',
										class: 'w-full justify-start'
									})}
									onclick={() => void dialogs.startRename(conversation)}
								>
									<Pencil data-icon="inline-start" />重命名
								</Popover.Close>
								<Popover.Close
									class={buttonVariants({
										variant: 'ghost',
										size: 'sm',
										class: 'w-full justify-start text-destructive hover:text-destructive'
									})}
									aria-label={`删除 ${conversation.title}`}
									onclick={() => void dialogs.startDelete(conversation)}
								>
									<Trash2 data-icon="inline-start" />删除
								</Popover.Close>
							</Popover.Content>
						</Popover.Root>
					</div>
				{/each}
			</nav>
		{/if}
	</section>
</div>

<ConversationDialogs bind:this={dialogs} bind:open={dialogOpen} />
