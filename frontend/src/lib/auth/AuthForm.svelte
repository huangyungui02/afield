<script lang="ts">
	import { asset, resolve } from '$app/paths';
	import { login, register } from '#lib/api.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import * as Field from '#lib/components/ui/field/index.js';

	let { mode, invite = '' }: { mode: 'login' | 'register'; invite?: string } = $props();
	let registering = $derived(mode === 'register');
	let action = $derived(registering ? '注册' : '登录');
	let inviteCode = $derived(invite);
	let username = $state('');
	let password = $state('');
	let submitting = $state(false);
	let error = $state('');
	async function submit(event: SubmitEvent) {
		event.preventDefault();
		submitting = true;
		error = '';
		try {
			if (registering) await register(username, password, inviteCode);
			else await login(username, password);
			window.location.replace(resolve('/'));
		} catch (cause) {
			error = cause instanceof Error ? cause.message : `${action}失败，请重试`;
		} finally {
			submitting = false;
		}
	}
</script>

<main
	class="relative isolate flex min-h-dvh flex-col bg-card lg:grid lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]"
>
	<div class="absolute inset-0 -z-10 bg-muted lg:relative lg:z-auto">
		<img
			src={asset('auth-mountain-trail.webp')}
			alt=""
			width="1120"
			height="1120"
			fetchpriority="high"
			class="absolute inset-0 size-full object-cover object-[38%_center]"
		/>
	</div>
	<div
		class="flex flex-1 items-center justify-center pt-[calc(1rem+env(safe-area-inset-top))] pr-[max(1rem,env(safe-area-inset-right))] pb-[calc(1rem+env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))] lg:bg-card lg:px-12 lg:py-12 xl:px-16"
	>
		<form
			class="flex w-full max-w-sm flex-col gap-5 rounded-4xl bg-card/95 px-5 pt-6 pb-4 shadow-lg lg:gap-7 lg:rounded-none lg:bg-transparent lg:p-0 lg:shadow-none"
			onsubmit={submit}
		>
			<header class="flex items-center gap-3">
				<img src={asset('afield-icon.png')} alt="" width="40" height="40" class="rounded-xl" />
				<h1 class="font-serif text-3xl leading-tight text-primary lg:text-4xl">{action}出走</h1>
			</header>
			<Field.Group class="gap-4 lg:gap-5">
				<Field.Field class="gap-1.5" data-disabled={submitting}>
					<Field.Label for="username">用户名</Field.Label>
					<Input
						id="username"
						class="h-12 px-3.5"
						autocomplete="username"
						aria-describedby={registering ? 'username-hint' : undefined}
						bind:value={username}
						required
						maxlength={64}
						disabled={submitting}
					/>
					{#if registering}
						<Field.Description id="username-hint">
							可使用英文字母、数字、下划线、点和连字符。
						</Field.Description>
					{/if}
				</Field.Field>
				<Field.Field class="gap-1.5" data-disabled={submitting}>
					<Field.Label for="password">密码</Field.Label>
					<Input
						id="password"
						class="h-12 px-3.5"
						type="password"
						autocomplete={registering ? 'new-password' : 'current-password'}
						aria-describedby={registering ? 'password-hint' : undefined}
						bind:value={password}
						required
						minlength={registering ? 8 : undefined}
						maxlength={128}
						disabled={submitting}
					/>
					{#if registering}
						<Field.Description id="password-hint">8 至 128 个字符。</Field.Description>
					{/if}
				</Field.Field>
				{#if registering}
					<Field.Field class="gap-1.5" data-disabled={submitting}>
						<Field.Label for="invite-code">邀请码</Field.Label>
						<Input
							id="invite-code"
							class="h-12 px-3.5"
							autocomplete="off"
							autocapitalize="none"
							spellcheck={false}
							bind:value={inviteCode}
							required
							disabled={submitting}
						/>
					</Field.Field>
				{/if}
			</Field.Group>
			{#if error}<p role="alert" class="text-sm text-destructive">{error}</p>{/if}
			<div class="flex flex-col gap-1">
				<Button type="submit" class="min-h-12 rounded-xl" disabled={submitting}>
					{submitting ? `${action}中…` : action}
				</Button>
				<p class="flex min-h-11 items-center justify-center text-sm text-muted-foreground">
					{registering ? '已有账号？' : '有邀请码？'}
					<a
						class="inline-flex min-h-11 items-center px-2 font-medium text-primary underline underline-offset-4"
						href={resolve(registering ? '/login' : '/register')}
					>
						{registering ? '登录' : '注册'}
					</a>
				</p>
			</div>
		</form>
	</div>
</main>
