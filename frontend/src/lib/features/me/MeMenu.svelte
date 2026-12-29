<script lang="ts">
	import { resolve } from '$app/paths';
	import { ChevronRight, LogOut, SlidersHorizontal, UserPlus } from '@lucide/svelte';
	import { logout } from '#lib/api.js';

	let loggingOut = $state(false);
	let error = $state('');

	async function handleLogout() {
		if (loggingOut) return;
		loggingOut = true;
		error = '';
		try {
			await logout();
			window.location.replace('/login');
		} catch (cause) {
			error = String(cause);
			loggingOut = false;
		}
	}
</script>

<div class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-6">
	<section
		data-navigation-content
		data-tabbar-content
		aria-labelledby="me-heading"
		class="mx-auto flex max-w-lg flex-col pt-5 pb-28"
	>
		<header data-web-navigation class="pb-7">
			<h1 id="me-heading" class="font-serif text-[2rem] leading-tight text-primary">我的</h1>
		</header>

		{#if error}
			<p role="alert" class="mb-4 text-sm text-destructive">{error}</p>
		{/if}

		<nav aria-label="个人设置" class="flex flex-col divide-y divide-border/60">
			<a
				href={resolve('/settings/preferences')}
				class="flex items-center justify-between gap-3 py-4 transition-colors active:bg-accent/40"
			>
				<span class="flex min-w-0 items-center gap-3.5">
					<SlidersHorizontal class="size-5 shrink-0 text-primary/85" aria-hidden="true" />
					<span class="min-w-0">
						<span class="block text-[15px] font-medium text-foreground">旅行偏好</span>
						<span class="mt-0.5 block text-xs text-muted-foreground/80">
							规划旅行时会参考这里的长期偏好
						</span>
					</span>
				</span>
				<ChevronRight class="size-4 shrink-0 text-muted-foreground/50" aria-hidden="true" />
			</a>

			<a
				href={resolve('/invite')}
				class="flex items-center justify-between gap-3 py-4 transition-colors active:bg-accent/40"
			>
				<span class="flex min-w-0 items-center gap-3.5">
					<UserPlus class="size-5 shrink-0 text-primary/85" aria-hidden="true" />
					<span class="min-w-0">
						<span class="block text-[15px] font-medium text-foreground">邀请好友</span>
						<span class="mt-0.5 block text-xs text-muted-foreground/80">
							获取你的专属邀请码与注册链接
						</span>
					</span>
				</span>
				<ChevronRight class="size-4 shrink-0 text-muted-foreground/50" aria-hidden="true" />
			</a>
		</nav>

		<div class="mt-10">
			<button
				type="button"
				disabled={loggingOut}
				onclick={handleLogout}
				class="flex w-full items-center gap-3.5 rounded-xl py-3 text-left text-[15px] text-muted-foreground transition-colors hover:text-destructive active:bg-accent/40 disabled:opacity-50"
			>
				<LogOut class="size-5 shrink-0" aria-hidden="true" />
				<span>{loggingOut ? '正在退出…' : '退出登录'}</span>
			</button>
		</div>
	</section>
</div>
