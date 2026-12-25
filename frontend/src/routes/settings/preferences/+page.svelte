<script lang="ts">
	import { ApiError } from '#lib/api.js';
	import { getPreferences, savePreferences } from '#lib/preferences.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Textarea } from '#lib/components/ui/textarea/index.js';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let content = $derived(data.preferences.content);
	let updatedAt = $derived(data.preferences.updated_at);
	let submitting = $state(false);
	let status = $state('');
	let error = $state('');
	let conflict = $state(false);

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		submitting = true;
		error = '';
		status = '';
		try {
			const saved = await savePreferences({ content, updated_at: updatedAt });
			content = saved.content;
			updatedAt = saved.updated_at;
			status = '已保存旅行偏好';
		} catch (cause) {
			conflict = cause instanceof ApiError && cause.status === 409;
			error = conflict
				? '旅行偏好已在其他会话中更新。可以先复制当前编辑，再载入最新偏好。'
				: cause instanceof Error
					? cause.message
					: '无法保存旅行偏好，请重试';
		} finally {
			submitting = false;
		}
	}

	async function reloadPreferences() {
		submitting = true;
		try {
			const saved = await getPreferences();
			content = saved.content;
			updatedAt = saved.updated_at;
			conflict = false;
			error = '';
			status = '已载入最新偏好';
		} catch (cause) {
			error = cause instanceof Error ? cause.message : '无法载入最新偏好，请重试';
		} finally {
			submitting = false;
		}
	}
</script>

<section
	data-navigation-content
	aria-labelledby="preference-title"
	class="min-h-0 flex-1 overflow-y-auto px-6 pt-24 pb-[max(2rem,env(safe-area-inset-bottom))] sm:px-8 md:pt-20"
>
	<div class="mx-auto flex w-full max-w-xl flex-col gap-8">
		<header class="flex flex-col gap-3">
			<h1 id="preference-title" class="font-serif text-3xl leading-tight text-primary sm:text-4xl">
				旅行偏好
			</h1>
			<p id="preference-description" class="text-sm leading-relaxed text-muted-foreground">
				规划旅行时会参考这里的长期偏好。
			</p>
		</header>
		<form class="flex flex-col gap-6" onsubmit={submit}>
			<Field.Group>
				<Field.Field data-disabled={submitting}>
					<Field.Label for="preference-content" class="sr-only">我的偏好</Field.Label>
					<Textarea
						id="preference-content"
						class="writing-area max-h-[50dvh] min-h-28 resize-y p-0 placeholder:text-sm placeholder:text-muted-foreground/90 supports-[field-sizing:content]:resize-none md:text-base"
						bind:value={content}
						rows={4}
						maxlength={10000}
						placeholder="比如喜欢清晨安静的海边，短途优先坐高铁。"
						aria-describedby="preference-description"
						disabled={submitting}
						oninput={() => (status = '')}
					/>
				</Field.Field>
			</Field.Group>
			{#if error}<p role="alert" class="text-sm text-destructive">{error}</p>{/if}
			<div class="flex flex-wrap items-center gap-3">
				<Button type="submit" class="h-11 rounded-full px-5" disabled={submitting || conflict}>
					保存偏好
				</Button>
				{#if conflict}
					<Button
						variant="ghost"
						class="h-11 rounded-full px-4"
						disabled={submitting}
						onclick={reloadPreferences}
					>
						载入最新偏好
					</Button>
				{/if}
				<p role="status" class="text-sm text-muted-foreground">{status}</p>
			</div>
		</form>
	</div>
</section>

<style>
	form :global(.writing-area) {
		--writing-line: 1.75rem;
		appearance: none;
		border: 0;
		border-bottom: 1px solid color-mix(in oklab, var(--input) 60%, transparent);
		border-radius: 0;
		outline: none;
		box-shadow: none;
		line-height: var(--writing-line);
		background-color: transparent;
		background-image: linear-gradient(
			to bottom,
			transparent calc(100% - 1px),
			color-mix(in oklab, var(--border) 64%, transparent) 0
		);
		background-size: 100% var(--writing-line);
		background-clip: padding-box;
		background-attachment: local;
	}

	@media (forced-colors: active) {
		form :global(.writing-area:focus) {
			outline: 1px solid Highlight;
			outline-offset: 3px;
		}
	}
</style>
