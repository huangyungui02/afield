<script lang="ts">
	import { asset } from '$app/paths';
	import { login } from '#lib/api.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	let username = $state('');
	let password = $state('');
	let submitting = $state(false);
	let error = $state('');
	async function submit(event: SubmitEvent) {
		event.preventDefault();
		submitting = true;
		error = '';
		try {
			await login(username, password);
			window.location.replace('/');
		} catch (cause) {
			error = cause instanceof Error ? cause.message : '登录失败，请重试';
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
				src={asset('outset-landscape.webp')}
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
				<img src={asset('outset-icon.png')} alt="" width="44" height="44" class="rounded-xl" />
				<div>
					<h1 class="font-serif text-2xl leading-tight text-primary">登录出走</h1>
					<p class="text-xs tracking-wide text-muted-foreground">Afield</p>
				</div>
			</div>
			<Field.Group>
				<Field.Field>
					<Field.Label for="username">用户名</Field.Label>
					<Input
						id="username"
						autocomplete="username"
						bind:value={username}
						required
						maxlength={64}
						disabled={submitting}
					/>
				</Field.Field>
				<Field.Field>
					<Field.Label for="password">密码</Field.Label>
					<Input
						id="password"
						type="password"
						autocomplete="current-password"
						bind:value={password}
						required
						maxlength={128}
						disabled={submitting}
					/>
				</Field.Field>
			</Field.Group>
			{#if error}<p role="alert" class="text-sm text-destructive">{error}</p>{/if}
			<Button type="submit" class="min-h-11 rounded-xl" disabled={submitting}>
				{submitting ? '登录中…' : '登录'}
			</Button>
		</form>
	</div>
</main>
