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
	class="grid min-h-dvh place-items-center px-5 py-[max(1.5rem,env(safe-area-inset-top),env(safe-area-inset-bottom))]"
>
	<div
		class="grid w-full max-w-md overflow-hidden rounded-3xl border border-border bg-card shadow-xs md:max-w-4xl md:grid-cols-2"
	>
		<div
			class="relative isolate flex min-h-40 items-end overflow-hidden bg-sand p-5 md:min-h-120 md:px-8 md:py-7"
		>
			<img
				src={asset('afield-landscape.webp')}
				alt=""
				width="768"
				height="768"
				class="absolute inset-0 -z-20 size-full object-cover object-[center_53%]"
			/>
			<div
				aria-hidden="true"
				class="absolute inset-0 -z-10 bg-linear-to-t from-foreground/90 via-foreground/25 to-transparent"
			></div>
			<p class="font-serif text-lg leading-relaxed text-primary-foreground md:text-2xl">
				发现世界更多的可能。
			</p>
		</div>
		<form
			class="mx-auto flex w-full max-w-sm flex-col justify-center gap-6 px-6 py-7 sm:px-8 md:px-9"
			onsubmit={submit}
		>
			<div class="flex items-center gap-3">
				<img src={asset('afield-icon.png')} alt="" width="44" height="44" class="rounded-xl" />
				<div>
					<h1 class="font-serif text-2xl leading-tight text-primary">{action}出走</h1>
					<p class="text-xs tracking-wide text-muted-foreground">Afield</p>
				</div>
			</div>
			<Field.Group>
				<Field.Field data-disabled={submitting}>
					<Field.Label for="username">用户名</Field.Label>
					<Input
						id="username"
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
				<Field.Field data-disabled={submitting}>
					<Field.Label for="password">密码</Field.Label>
					<Input
						id="password"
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
					<Field.Field data-disabled={submitting}>
						<Field.Label for="invite-code">邀请码</Field.Label>
						<Input
							id="invite-code"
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
			<Button type="submit" class="min-h-11 rounded-xl" disabled={submitting}>
				{submitting ? `${action}中…` : action}
			</Button>
			<p class="text-center text-sm text-muted-foreground">
				{registering ? '已有账号？' : '有邀请码？'}
				<a
					class="underline underline-offset-4"
					href={resolve(registering ? '/login' : '/register')}
				>
					{registering ? '登录' : '注册'}
				</a>
			</p>
		</form>
	</div>
</main>
