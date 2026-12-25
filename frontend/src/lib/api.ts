import type { UIMessage } from 'ai';
import { Capacitor } from '@capacitor/core';
import { SecureStorage } from '@aparajita/capacitor-secure-storage';

export function apiUrl(path: string): string {
	return `${(import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')}/api${path}`;
}

export function apiHeaders(headers?: HeadersInit): Record<string, string> {
	const result = new Headers(headers);
	result.set('Authorization', `Bearer ${accessToken ?? ''}`);
	return Object.fromEntries(result);
}

export interface Conversation {
	id: string;
	title: string;
	outcome: string;
	updated_at: string;
}
export interface Recovery {
	run_id: string;
	cursor: string | null;
	messages: UIMessage[];
}
export interface DayItinerary {
	date: string;
	title: string;
	items: {
		start_time: string;
		end_time?: string | null;
		title: string;
		description: string;
		amap_place_id?: string | null;
	}[];
	notes: string | null;
}
export interface SavedDayItinerary extends DayItinerary {
	id: string;
}
export interface MapStop {
	amap_place_id: string;
	name: string;
	longitude: number;
	latitude: number;
}
export interface ItineraryMapStop {
	item_index: number;
	title: string;
	start_time: string;
	place: MapStop;
}
export interface ItineraryMapData {
	stops: ItineraryMapStop[];
}
export type SelectionMap = Record<string, string[]>;
export interface Detail {
	itineraries?: SavedDayItinerary[];
	recommendations?: SelectionMap;
	recovery: Recovery | null;
	summary: Conversation;
	messages: UIMessage[];
}

export interface PoiDetail {
	item_id: string;
	name: string;
	image_url: string | null;
	category: string | null;
	address: string | null;
	longitude: number | null;
	latitude: number | null;
	description: string | null;
	booking_url: string | null;
	ticket: { name: string | null; price: string | null; price_date: string | null } | null;
	fetched_at: string;
}

export interface HotelDetail {
	item_id: string;
	name: string;
	image_url: string | null;
	address: string | null;
	longitude: number | null;
	latitude: number | null;
	rating: number | null;
	price: string | null;
	purchase_url: string | null;
	fetched_at: string;
}

export class ApiError extends Error {
	constructor(
		public status: number,
		message: string
	) {
		super(message);
	}
}

export async function api<T>(
	path: string,
	init?: RequestInit,
	request: typeof fetch = fetch
): Promise<T> {
	const response = await authenticatedFetch(apiUrl(path), init, request);
	if (!response.ok) {
		const body = await response.json().catch(() => ({}));
		throw new ApiError(
			response.status,
			typeof body.detail === 'string' ? body.detail : `请求失败 (${response.status})`
		);
	}
	return response.status === 204 ? (undefined as T) : response.json();
}

interface Tokens {
	access_token: string;
	refresh_token: string;
}
export interface UserInfo {
	id: string;
	username: string;
	invite_code: string;
	onboarding_required: boolean;
}
type LoginState = {
	refreshToken: string;
	userId: string;
	onboardingRequired?: boolean;
};
const storageKey = 'afield.auth';
let accessToken: string | null = null;
let identity: LoginState | null = null;
let refreshing: Promise<void> | null = null;

export async function currentLogin(): Promise<LoginState | null> {
	if (identity) return identity;
	identity = Capacitor.isNativePlatform()
		? ((await SecureStorage.get(storageKey)) as unknown as LoginState | null)
		: JSON.parse(localStorage.getItem(storageKey) ?? 'null');
	return identity;
}

async function saveLoginState(state: LoginState) {
	if (Capacitor.isNativePlatform()) await SecureStorage.set(storageKey, state);
	else localStorage.setItem(storageKey, JSON.stringify(state));
	identity = state;
}

async function saveLogin(tokens: Tokens, userId: string, onboardingRequired?: boolean) {
	await saveLoginState({ refreshToken: tokens.refresh_token, userId, onboardingRequired });
	accessToken = tokens.access_token;
}

export async function completePreferencesOnboarding() {
	const state = await currentLogin();
	if (state?.onboardingRequired) await saveLoginState({ ...state, onboardingRequired: false });
}

export async function clearLogin() {
	accessToken = null;
	identity = null;
	if (Capacitor.isNativePlatform()) await SecureStorage.remove(storageKey);
	else localStorage.removeItem(storageKey);
}

export async function currentUserId(): Promise<string | null> {
	return (await currentLogin())?.userId ?? null;
}

async function authRequest<T>(path: 'login' | 'register' | 'refresh', body: unknown): Promise<T> {
	const response = await fetch(apiUrl(`/auth/${path}`), {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body)
	});
	if (!response.ok) {
		const data = await response.json().catch(() => ({}));
		if (path === 'register' && response.status === 422 && Array.isArray(data.detail)) {
			switch (data.detail[0]?.loc?.[1]) {
				case 'username':
					throw new ApiError(422, '用户名只能包含字母、数字、下划线、点和连字符');
				case 'password':
					throw new ApiError(422, '密码须为 8 至 128 个字符');
				case 'invite_code':
					throw new ApiError(422, '邀请码无效');
			}
		}
		throw new ApiError(
			response.status,
			typeof data.detail === 'string' ? data.detail : '账号请求失败'
		);
	}
	return response.json();
}

async function establishLogin(tokens: Tokens) {
	const response = await fetch(apiUrl('/auth/me'), {
		headers: { Authorization: `Bearer ${tokens.access_token}` }
	});
	if (!response.ok) throw new ApiError(response.status, '无法读取账号信息');
	const user: UserInfo = await response.json();
	await saveLogin(tokens, user.id, user.onboarding_required);
}

export async function login(username: string, password: string) {
	await establishLogin(await authRequest<Tokens>('login', { username, password }));
}

export async function register(username: string, password: string, inviteCode: string) {
	await establishLogin(
		await authRequest<Tokens>('register', { username, password, invite_code: inviteCode })
	);
}

async function refreshLogin() {
	if (!refreshing) {
		refreshing = (async () => {
			const state = await currentLogin();
			if (!state) throw new ApiError(401, '请先登录');
			try {
				const tokens = await authRequest<Tokens>('refresh', { refresh_token: state.refreshToken });
				await saveLogin(tokens, state.userId, identity?.onboardingRequired);
			} catch (error) {
				if (error instanceof ApiError && error.status === 401) await clearLogin();
				throw error;
			}
		})().finally(() => {
			refreshing = null;
		});
	}
	return refreshing;
}

export async function authenticatedFetch(
	input: RequestInfo | URL,
	init?: RequestInit,
	request: typeof fetch = fetch
): Promise<Response> {
	try {
		if (!accessToken) await refreshLogin();
		const usedToken = accessToken;
		let response = await request(input, { ...init, headers: apiHeaders(init?.headers) });
		if (response.status === 401) {
			// 其他并发请求可能已经刷新成功，避免重复轮换。
			if (accessToken === usedToken) await refreshLogin();
			response = await request(input, { ...init, headers: apiHeaders(init?.headers) });
			if (response.status === 401) {
				await clearLogin();
				throw new ApiError(401, '请重新登录');
			}
		}
		return response;
	} catch (error) {
		if (error instanceof ApiError && error.status === 401 && location.pathname !== '/login') {
			location.replace('/login');
		}
		throw error;
	}
}

export async function logout() {
	await api('/auth/logout', { method: 'POST' });
	await clearLogin();
}
