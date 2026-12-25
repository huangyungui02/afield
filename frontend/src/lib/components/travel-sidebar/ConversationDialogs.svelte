<script lang="ts">
	import { goto, invalidate } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { Capacitor } from '@capacitor/core';
	import { Dialog as NativeDialog } from '@capacitor/dialog';
	import { Button } from '#lib/components/ui/button/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import * as AlertDialog from '#lib/components/ui/alert-dialog/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import { api, type Conversation } from '#lib/api.js';
	import { forgetConversation } from '#lib/chat/cache.js';

	let { open = $bindable(false) }: { open?: boolean } = $props();
	let action = $state<{ kind: 'rename' | 'delete'; conversation: Conversation } | null>(null);
	let nativeDialogOpen = $state(false);
	let draftTitle = $state('');
	let titleInput = $state<HTMLInputElement | null>(null);
	let busy = $state(false);
	let error = $state('');
	let deleteMessage = $derived(
		`将从历史记录中移除「${action?.conversation.title ?? ''}」。已确认的行程安排也将一并清理。`
	);
	const canUseNativeDialog = () =>
		Capacitor.isNativePlatform() && Capacitor.isPluginAvailable('Dialog');

	export async function startRename(conversation: Conversation) {
		if (open || busy || nativeDialogOpen) return;
		draftTitle = conversation.title;
		error = '';
		action = { kind: 'rename', conversation };
		open = true;
		if (!canUseNativeDialog()) return;
		nativeDialogOpen = true;
		try {
			const result = await NativeDialog.prompt({
				title: '重命名',
				message: '为这段旅行设置一个标题。',
				inputPlaceholder: '会话标题',
				inputText: draftTitle,
				okButtonTitle: '保存',
				cancelButtonTitle: '取消'
			});
			if (result.cancelled) {
				open = false;
				return;
			}
			draftTitle = result.value.trim();
			if (!draftTitle || draftTitle.length > 100) {
				error = '请输入 1–100 个字符的标题。';
				return;
			}
			await rename();
		} catch (cause) {
			console.warn('原生重命名弹窗不可用', cause);
		} finally {
			// Retain the draft in the Svelte dialog if validation or saving failed.
			nativeDialogOpen = false;
		}
	}

	async function rename() {
		if (busy || action?.kind !== 'rename') return;
		busy = true;
		error = '';
		try {
			await api(`/conversations/${action.conversation.id}`, {
				method: 'PATCH',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ title: draftTitle })
			});
			await invalidate('app:conversations', Boolean(page.state.chatDetail));
			open = false;
		} catch (cause) {
			error = String(cause);
		} finally {
			busy = false;
		}
	}

	export async function startDelete(conversation: Conversation) {
		if (open || busy || nativeDialogOpen) return;
		error = '';
		action = { kind: 'delete', conversation };
		open = true;
		if (!canUseNativeDialog()) return;
		nativeDialogOpen = true;
		try {
			const result = await NativeDialog.confirm({
				title: '移除这段旅行记录？',
				message: deleteMessage,
				okButtonTitle: '确认删除',
				cancelButtonTitle: '保留'
			});
			if (result.value) await remove();
			else open = false;
		} catch (cause) {
			console.warn('原生删除确认弹窗不可用', cause);
		} finally {
			nativeDialogOpen = false;
		}
	}

	async function remove() {
		if (busy || action?.kind !== 'delete') return;
		busy = true;
		error = '';
		try {
			await api(`/conversations/${action.conversation.id}`, { method: 'DELETE' });
			await forgetConversation(action.conversation.id);
			open = false;
			await goto(resolve('/'));
			await invalidate('app:conversations');
		} catch (cause) {
			error = String(cause);
		} finally {
			busy = false;
		}
	}
</script>

<AlertDialog.Root
	open={open && action?.kind === 'delete' && !nativeDialogOpen}
	onOpenChange={(value) => {
		if (!value && action?.kind === 'delete' && !busy) open = false;
	}}
>
	<AlertDialog.Content
		><AlertDialog.Header
			><AlertDialog.Title>移除这段旅行记录？</AlertDialog.Title><AlertDialog.Description
				>{deleteMessage}</AlertDialog.Description
			></AlertDialog.Header
		>
		{#if error}<p role="alert" class="text-xs text-destructive">{error}</p>{/if}
		<AlertDialog.Footer
			><AlertDialog.Cancel disabled={busy}>保留</AlertDialog.Cancel><AlertDialog.Action
				disabled={busy}
				onclick={(event) => {
					event.preventDefault();
					void remove();
				}}>{busy ? '正在删除…' : '确认删除'}</AlertDialog.Action
			></AlertDialog.Footer
		>
	</AlertDialog.Content>
</AlertDialog.Root>

<Dialog.Root
	open={open && action?.kind === 'rename' && !nativeDialogOpen}
	onOpenChange={(value) => {
		if (!value && action?.kind === 'rename' && !busy) open = false;
	}}
>
	<Dialog.Content
		showCloseButton={false}
		onOpenAutoFocus={(event) => {
			event.preventDefault();
			titleInput?.focus();
		}}
	>
		<Dialog.Header>
			<Dialog.Title>重命名</Dialog.Title>
			<Dialog.Description>为这段旅行设置一个标题。</Dialog.Description>
		</Dialog.Header>
		<form
			class="flex flex-col gap-4"
			onsubmit={(event) => {
				event.preventDefault();
				void rename();
			}}
		>
			<Field.Field>
				<Field.Label for="conversation-title">会话标题</Field.Label>
				<Input
					id="conversation-title"
					bind:ref={titleInput}
					bind:value={draftTitle}
					maxlength={100}
					required
					disabled={busy}
				/>
			</Field.Field>
			{#if error}<p role="alert" class="text-xs text-destructive">{error}</p>{/if}
			<Dialog.Footer>
				<Button variant="ghost" disabled={busy} onclick={() => (open = false)}>取消</Button>
				<Button type="submit" disabled={busy || !draftTitle.trim() || draftTitle.length > 100}
					>{busy ? '保存中…' : '保存'}</Button
				>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
